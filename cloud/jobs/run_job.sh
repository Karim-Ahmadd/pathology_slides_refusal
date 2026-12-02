#!/usr/bin/env bash
# M5 job on the rented machine (started detached by `cloud/ssh.sh run JOB`; status in /workspace/m5/status, read by
# the guard). JOB = smoke (results/m5/selection/smoke_slides.csv) | full (results/m5/selection/selected.csv).
# Order keeps the read-only HF token on the machine as briefly as possible: setup (gated weights) -> release h5
# downloads (gated dataset) -> token deleted -> Track M + own TRIDENT -> Track T. The token is never printed.
set -uo pipefail
JOB=${1:?job}
M5=/workspace/m5
CACHE=$M5/cache
OUT=$M5/out
cd "$M5"
export HF_HOME=$CACHE/hf TORCH_HOME=$CACHE/torch PYTHONPATH=$M5/src PYTHONUNBUFFERED=1
TOKEN_FILE=/root/.m5/hf_token
drop_token() { rm -f "$TOKEN_FILE"; unset HF_TOKEN; }
fail() { echo "FAILED: $1"; drop_token; echo FAILED > "$M5/status"; exit 1; }
trap 'fail "unexpected error (line $LINENO)"' ERR
set -E

case "$JOB" in
  smoke) SLIDES=results/m5/selection/smoke_slides.csv ;;
  full)  SLIDES=results/m5/selection/selected.csv ;;
  *) fail "unknown job $JOB" ;;
esac
mkdir -p "$OUT"
echo "job,$JOB,start,$(date -u +%FT%TZ)" >> "$OUT/job_timing.csv"

[ -f "$TOKEN_FILE" ] || fail "no token file"
HF_TOKEN="$(cat "$TOKEN_FILE")"; export HF_TOKEN
t0=$SECONDS
bash cloud/jobs/setup.sh > "$OUT/setup.log" 2>&1 || fail "setup (see out/setup.log)"
echo "setup,$((SECONDS - t0))" >> "$OUT/job_timing.csv"

# release CONCHv1.5 h5 files for the job's slides (pinned revision) -> $CACHE/release (never copied home)
t0=$SECONDS
/opt/titan/bin/python - "$SLIDES" <<'PY' > "$OUT/release_download.log" 2>&1 || fail "release download"
import sys, pandas as pd
from huggingface_hub import hf_hub_download
s = pd.read_csv(sys.argv[1]).merge(pd.read_csv("results/m5/selection/trident_coverage.csv")[["file_name",
    "trident_path", "feature_source"]], on="file_name", how="left", suffixes=("_x", ""))
rel = s[s.feature_source == "release"].trident_path
for p in rel:
    hf_hub_download("sofieneb/conch_v15_features", p, repo_type="dataset",
                    revision="3e42c35a170e01820943b36c06701eeec925c147", local_dir="/workspace/m5/cache/release")
print("release files", len(rel))
PY
echo "release_download,$((SECONDS - t0))" >> "$OUT/job_timing.csv"
drop_token
echo "token,deleted,$(date -u +%FT%TZ)" >> "$OUT/job_timing.csv"

t0=$SECONDS
# chunks of 150 slides, each a fresh process (full run 2026-12-02: one process for all slides grew until the container's
# memory limit killed it after ~5 h); resumable: done slides are skipped, unfinished TRIDENT batches redone
pkill -f "scripts/m5_track_m.py" || true            # orphaned pool workers of a killed earlier run
pkill -f "run_batch_of_slides.py" || true
pkill -f "^/opt/conda/bin/python -c from multiprocessing" || true   # spawn-pool workers of a killed run
while :; do
  python scripts/m5_track_m.py --slides "$SLIDES" --out "$OUT" --cache "$CACHE" --max-slides 150 \
    --gdc-client "$CACHE/gdc/gdc-client" --trident-python /opt/trident/bin/python \
    --trident-script /opt/TRIDENT/run_batch_of_slides.py --conch-ckpt "$(cat "$CACHE/conch_v15_ckpt.txt")" \
    >> "$OUT/track_m.log" 2>&1 || fail "track M (see out/track_m.log)"
  [ "$(cat "$OUT/track_m_remaining.txt")" = "0" ] && break
done
echo "track_m,$((SECONDS - t0))" >> "$OUT/job_timing.csv"

t0=$SECONDS
python - "$SLIDES" <<'PY'
import sys, pandas as pd
s = pd.read_csv(sys.argv[1])
cov = pd.read_csv("results/m5/selection/trident_coverage.csv")[["file_name", "trident_path", "feature_source"]]
keep = [c for c in ("file_name", "label", "role") if c in s]
s[keep].merge(cov, on="file_name").to_csv("/workspace/m5/cache/track_t_slides.csv", index=False)
PY
HF_HUB_OFFLINE=1 /opt/titan/bin/python scripts/m5_track_t.py --slides "$CACHE/track_t_slides.csv" \
  --release-dir "$CACHE/release" --own-dir "$CACHE/trident_out/20x_512px_0px_overlap/features_conch_v15" \
  --pkl "$(cat "$CACHE/titan_pkl.txt")" --out "$OUT/track_t" > "$OUT/track_t.log" 2>&1 || fail "track T (see out/track_t.log)"
echo "track_t,$((SECONDS - t0))" >> "$OUT/job_timing.csv"
echo "job,$JOB,end,$(date -u +%FT%TZ)" >> "$OUT/job_timing.csv"
du -sb "$CACHE" 2>/dev/null | awk '{print "cache_bytes," $1}' >> "$OUT/job_timing.csv"
echo DONE > "$M5/status"
