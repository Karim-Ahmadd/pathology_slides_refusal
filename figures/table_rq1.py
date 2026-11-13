"""RQ1 decision rule per track, encoder and level (methodology §13): does r₂ or r₃ beat the r₁ baseline?

From results/<track>/wilcoxon.csv (paired over seeds) and differences.csv (patient-bootstrap CI of the mean
difference). A cell is "better" / "worse" only if Wilcoxon p < 0.05 AND the 95% CI excludes 0 in that
direction (§13: "Wilcoxon p < 0.05, CI shows improvement"); otherwise "n.s.".

Output figures/out/rq1_decision.{csv,md,tex,json}.

    python figures/table_rq1.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, LEVEL_ORDER, SCORE_NAMES, TRACK_NAMES, available_tracks, save_table  # noqa: E402

METRICS = [("auroc", "AUROC"), ("fnir_at_fpir_0.05", "FNIR@FPIR 5%"), ("aurc", "AURC")]
P_MAX = 0.05


def verdict(r) -> str:
    if r.p_value < P_MAX and r.ci_excludes_0:
        return "better" if r.a_better else "worse"
    return "n.s."


def main() -> int:
    rows, inputs = [], []
    for track, d in available_tracks().items():
        inputs += [d / "wilcoxon.csv"]
        w = pd.read_csv(d / "wilcoxon.csv")
        w = w[w.comparison.isin(["r2 vs r1", "r3 vs r1"])]
        for (enc, level, comp), g in w.groupby(["encoder", "level", "comparison"]):
            gi = g.set_index("metric")
            score = comp.split()[0]
            row = {"Track": TRACK_NAMES[track], "Encoder": ENCODER_NAMES[enc], "Level": level,
                   "Score vs r₁": SCORE_NAMES[score],
                   **{name: verdict(gi.loc[m]) for m, name in METRICS}}
            row["Better on ≥1 metric, worse on none"] = (
                "yes" if any(row[n] == "better" for _, n in METRICS) and not any(row[n] == "worse" for _, n in METRICS)
                else "no")
            rows.append(row)
    df = pd.DataFrame(rows)
    df["_t"] = df.Track.map(list(TRACK_NAMES.values()).index)
    df["_l"] = df.Level.map(LEVEL_ORDER.index)
    df = df.sort_values(["_t", "Encoder", "_l", "Score vs r₁"], kind="mergesort").drop(columns=["_t", "_l"])
    save_table(df, "rq1_decision", __file__, inputs,
               "RQ1 (§13): r₂ / r₃ vs the r₁ baseline on Level-1 metrics. 'better' / 'worse' = Wilcoxon p < 0.05 "
               "across the 10 seeds and the 95% patient-bootstrap CI of the mean difference excludes 0; else 'n.s.'.")
    print("RQ1 table")
    return 0


if __name__ == "__main__":
    sys.exit(main())
