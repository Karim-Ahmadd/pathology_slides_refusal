#!/usr/bin/env bash
# Retry the slides whose GDC download failed in the full job. Usage: retry_downloads.sh [NAME]   (NAME = retry, retry2, …)
# 2026-12-02: the GDC /data endpoint reset every connection from ~12:20 to ~13:24 UTC (from the rented machine and the
# PI's PC alike; 37 slides "download failed") -> round "retry", run next to the main job.
# 2026-12-03: /data down again ~02:20-03:12 and ~03:30-04:10 UTC, then intermittent -> rounds retry2, retry3 run by
# cloud/jobs/after_main.sh once the main job is done.
#   - same code, config and pinned tools as the main job; its own cache (raw slides, TRIDENT folders) so jobs never
#     delete each other's files; outputs in out/NAME/ (copied home by the guard with the rest of out/);
#   - candidates: "download failed" in out/track_m_slides.csv and not yet ok in an earlier round (out/retry*/);
#   - gentler on the GDC: 3 slides ahead, 4 connections per slide;
#   - TRIDENT features of retried own-extraction slides are then copied (no overwrite) into the main job's trident_out.
# Phase 4 merges out/track_m_slides.csv and out/retry*/track_m_slides.csv by file_name: the ok row of the latest round
# wins (retry < retry2 < retry3).
set -euo pipefail
NAME=${1:-retry}
M5=/workspace/m5
CACHE=$M5/cache
RC=$M5/cache_$NAME
OUT=$M5/out/$NAME
cd "$M5"
export HF_HOME=$CACHE/hf TORCH_HOME=$CACHE/torch PYTHONPATH=$M5/src PYTHONUNBUFFERED=1
mkdir -p "$OUT" "$RC"
echo RUNNING > "$OUT/status"
trap 'echo FAILED > "$OUT/status"' ERR

python - "$NAME" <<'PY'
import glob, sys, pandas as pd
name = sys.argv[1]
t = pd.read_csv("/workspace/m5/out/track_m_slides.csv")
bad = set(t[t.status.astype(str).str.contains("download failed")].file_name)
for f in glob.glob("/workspace/m5/out/retry*/track_m_slides.csv"):
    if f.split("/")[-2] != name:
        r = pd.read_csv(f)
        bad -= set(r[r.status == "ok"].file_name)
s = pd.read_csv("results/m5/selection/selected.csv")
s[s.file_name.isin(bad)].to_csv(f"/workspace/m5/out/{name}/retry_slides.csv", index=False)
print("retry slides", len(bad))
PY

if [ "$(wc -l < "$OUT/retry_slides.csv")" -gt 1 ]; then
  python scripts/m5_track_m.py --slides "$OUT/retry_slides.csv" --out "$OUT" --cache "$RC" \
    --gdc-client "$CACHE/gdc/gdc-client" --trident-python /opt/trident/bin/python \
    --trident-script /opt/TRIDENT/run_batch_of_slides.py --conch-ckpt "$(cat "$CACHE/conch_v15_ckpt.txt")" \
    --ahead 3 --connections 4 >> "$OUT/track_m.log" 2>&1
fi

F=20x_512px_0px_overlap/features_conch_v15
mkdir -p "$CACHE/trident_out/$F"
if compgen -G "$RC/trident_out/$F/*.h5" > /dev/null; then
  cp -n "$RC/trident_out/$F/"*.h5 "$CACHE/trident_out/$F/"
fi
ls "$RC/trident_out/$F" 2>/dev/null | wc -l | awk '{print "trident_h5_copied," $1}' >> "$OUT/retry_timing.csv"
echo DONE > "$OUT/status"
