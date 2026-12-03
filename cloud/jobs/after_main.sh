#!/usr/bin/env bash
# Runs on the rented machine next to the full job (started detached, 2026-12-03). The guard destroys the machine once
# /workspace/m5/status is DONE, which would leave no time to retry the slides whose GDC download failed during the
# GDC /data outages of 2026-12-03. This script polls the status every 2 s (the guard: every 5 min); when the main job
# writes DONE it sets RUNNING again, runs up to two retry rounds (cloud/jobs/retry_downloads.sh retry2, retry3; 10 min
# apart), reruns Track T exactly as run_job.sh does (so retried own-extraction slides are included), then writes DONE.
# A FAILED main job is left alone.
set -uo pipefail
M5=/workspace/m5
CACHE=$M5/cache
OUT=$M5/out
cd "$M5"
export HF_HOME=$CACHE/hf TORCH_HOME=$CACHE/torch PYTHONPATH=$M5/src PYTHONUNBUFFERED=1
while [ "$(cat status)" = RUNNING ]; do sleep 2; done
[ "$(cat status)" = DONE ] || exit 0
echo RUNNING > status
echo "after_main,start,$(date -u +%FT%TZ)" >> "$OUT/job_timing.csv"
bash cloud/jobs/retry_downloads.sh retry2 > "$OUT/after_main_retry2.log" 2>&1 || true
sleep 600
bash cloud/jobs/retry_downloads.sh retry3 > "$OUT/after_main_retry3.log" 2>&1 || true
echo "after_main,retries_end,$(date -u +%FT%TZ)" >> "$OUT/job_timing.csv"
# Track T again (same commands as run_job.sh); overwrites out/track_t
python - results/m5/selection/selected.csv <<'PY'
import sys, pandas as pd
s = pd.read_csv(sys.argv[1])
cov = pd.read_csv("results/m5/selection/trident_coverage.csv")[["file_name", "trident_path", "feature_source"]]
keep = [c for c in ("file_name", "label", "role") if c in s]
s[keep].merge(cov, on="file_name").to_csv("/workspace/m5/cache/track_t_slides.csv", index=False)
PY
if HF_HUB_OFFLINE=1 /opt/titan/bin/python scripts/m5_track_t.py --slides "$CACHE/track_t_slides.csv" \
  --release-dir "$CACHE/release" --own-dir "$CACHE/trident_out/20x_512px_0px_overlap/features_conch_v15" \
  --pkl "$(cat "$CACHE/titan_pkl.txt")" --out "$OUT/track_t" > "$OUT/track_t_after_retry.log" 2>&1; then
  echo "after_main,end,$(date -u +%FT%TZ)" >> "$OUT/job_timing.csv"
  echo DONE > status
else
  echo FAILED > status
fi
