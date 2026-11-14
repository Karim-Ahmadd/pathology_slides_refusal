"""Results by held-out diagnosis (M4a decision 3): is a level driven by one held-out unit, e.g. kidney at far?

From the per-query files of the patient track (seen sites, results/m2b_stage1) and Stage 2 (unseen sites,
results/m4a_stage2). For each encoder, level and held-out diagnosis, over the splits where it is held out:
- AUROC of its no-match patients against all match patients of the same split (mean over those splits);
- share of its no-match patients answered at the frozen risk-controlled threshold, α = 20% (false acceptance),
  pooled over those splits.
Scores: each encoder's primary score (figures/out/primary_score.json, §5 v2.4) and the Mahalanobis gate.

Output figures/out/heldout_units.{csv,md,tex,json}.

    python figures/table_heldout_units.py      (after figures/primary_score.py)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, LEVEL_ORDER, OUT, ROOT, SCORE_NAMES, TRACKS, save_table  # noqa: E402

from refusal.metrics import auroc  # noqa: E402

SIDES = {"seen": "patient", "unseen": "unseen"}
ALPHA = "0.2"
DIAGNOSES = ROOT / "configs" / "diagnoses_tcga.yaml"


def main() -> int:
    primary_file = OUT / "primary_score.json"
    primary = json.loads(primary_file.read_text(encoding="utf-8"))["primary_score"]
    abbr = {d: v["abbr"] for d, v in yaml.safe_load(DIAGNOSES.read_text(encoding="utf-8"))["diagnoses"].items()}
    rows, inputs = [], [primary_file, DIAGNOSES]
    for side, track in SIDES.items():
        base = TRACKS[track]
        if not base.is_dir():
            continue
        for enc in sorted(primary):
            files = sorted((base / enc / "per_query").glob("*.csv.gz"))
            inputs += files
            acc: dict = {}
            for f in files:
                q = pd.read_csv(f)
                level = q.level.iloc[0]
                match = ~q.is_nomatch.to_numpy(bool)
                for sc in [primary[enc], "maha"]:
                    v = q[sc].to_numpy(float)
                    ans_col = f"answer_{sc}_risk_controlled_{ALPHA}"
                    for dx in sorted(q.loc[q.is_nomatch, "true_label"].unique()):
                        nm = (q.true_label == dx).to_numpy() & ~match
                        a = acc.setdefault((level, dx, sc), {"auroc": [], "n": 0, "answered": 0})
                        a["auroc"].append(auroc(v[match], v[nm]) if match.any() else np.nan)
                        a["n"] += int(nm.sum())
                        a["answered"] += int(q[ans_col].to_numpy()[nm].sum())
            for (level, dx, sc), a in acc.items():
                rows.append({"Queries": f"{side} sites", "Encoder": ENCODER_NAMES[enc], "Level": level,
                             "Held-out diagnosis": abbr[dx],
                             "Score": SCORE_NAMES[sc] + (" (primary)" if sc == primary[enc] else ""),
                             "Splits held out": len(a["auroc"]), "No-match patients (pooled)": a["n"],
                             "AUROC (mean over splits)": f"{np.nanmean(a['auroc']):.3f}",
                             f"Answered at RC α={ALPHA} (%)": f"{100 * a['answered'] / a['n']:.1f}" if a["n"] else "–"})
    df = pd.DataFrame(rows)
    df["_l"] = df.Level.map(LEVEL_ORDER.index)
    df = df.sort_values(["Queries", "Encoder", "_l", "Score", "Held-out diagnosis"], kind="mergesort").drop(columns="_l")
    save_table(df, "heldout_units", __file__, inputs,
               "Results by held-out diagnosis: AUROC of that diagnosis's no-match patients vs all match patients of "
               f"the split (mean over the splits holding it out) and share of them answered at the frozen "
               f"risk-controlled threshold (α = {ALPHA}), seen-site (Stage 1) and unseen-site (Stage 2) queries.")
    print("held-out unit table")
    return 0


if __name__ == "__main__":
    sys.exit(main())
