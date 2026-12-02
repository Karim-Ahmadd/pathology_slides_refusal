#!/usr/bin/env bash
# Retry the slides whose GDC download failed in the running full job (2026-12-02: the GDC /data endpoint reset every
# connection from ~12:20 to ~13:24 UTC, from the rented machine and from the PI's PC alike; 37 slides were recorded as
# "download failed"). Runs NEXT TO the main job on the same machine (started detached, like run_job.sh):
#   - same code, config and pinned tools as the main job; its own cache (raw slides, TRIDENT folders) so the two never
#     delete each other's files; outputs in out/retry/ (copied home by the guard with the rest of out/);
#   - gentler on the GDC: 3 slides ahead, 4 connections per slide;
#   - TRIDENT features of retried own-extraction slides are then copied (no overwrite) into the main job's
#     trident_out, which Track T of the main job reads at its end.
# Phase 4 merges out/track_m_slides.csv and out/retry/track_m_slides.csv by file_name (retry row wins for these slides).
set -euo pipefail
M5=/workspace/m5
CACHE=$M5/cache
RC=$M5/cache_retry
OUT=$M5/out/retry
cd "$M5"
export HF_HOME=$CACHE/hf TORCH_HOME=$CACHE/torch PYTHONPATH=$M5/src PYTHONUNBUFFERED=1
mkdir -p "$OUT" "$RC"
echo RUNNING > "$OUT/status"
trap 'echo FAILED > "$OUT/status"' ERR

python - <<'PY'
import pandas as pd
t = pd.read_csv("/workspace/m5/out/track_m_slides.csv")
bad = set(t[t.status.astype(str).str.contains("download failed")].file_name)
s = pd.read_csv("results/m5/selection/selected.csv")
s[s.file_name.isin(bad)].to_csv("/workspace/m5/out/retry/retry_slides.csv", index=False)
print("retry slides", len(bad))
PY

python scripts/m5_track_m.py --slides "$OUT/retry_slides.csv" --out "$OUT" --cache "$RC" \
  --gdc-client "$CACHE/gdc/gdc-client" --trident-python /opt/trident/bin/python \
  --trident-script /opt/TRIDENT/run_batch_of_slides.py --conch-ckpt "$(cat "$CACHE/conch_v15_ckpt.txt")" \
  --ahead 3 --connections 4 > "$OUT/track_m.log" 2>&1

F=20x_512px_0px_overlap/features_conch_v15
mkdir -p "$CACHE/trident_out/$F"
if compgen -G "$RC/trident_out/$F/*.h5" > /dev/null; then
  cp -n "$RC/trident_out/$F/"*.h5 "$CACHE/trident_out/$F/"
fi
ls "$RC/trident_out/$F" 2>/dev/null | wc -l | awk '{print "trident_h5_copied," $1}' >> "$OUT/retry_timing.csv"
echo DONE > "$OUT/status"
