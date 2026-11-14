"""Stage 2 results per Group B hospital (M4a task 5): do a few unseen hospitals drive the cross-site drop?

From the unseen-site per-query files (results/m4a_stage2/<encoder>/per_query, v2.3 splits). For each encoder and
Group B hospital, pooled over every split (all levels) in which it is in Group B, with the encoder's primary
score (figures/out/primary_score.json, §5 v2.4):
- splits in Group B, query patients (pooled), no-match share;
- AUROC (pooled over those splits);
- at the frozen risk-controlled threshold, α = 10% and 20%: share of queries answered and test risk among them
  (pooled answered errors / answered).
A final row per encoder pools all Group B hospitals.

Output figures/out/stage2_hospitals.{csv,md,tex,json}.

    python figures/table_stage2_hospitals.py      (after figures/primary_score.py)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, OUT, SCORE_NAMES, TRACKS, save_table  # noqa: E402

from refusal.metrics import auroc  # noqa: E402

ALPHAS = ["0.1", "0.2"]


def summarise(q: pd.DataFrame, sc: str, n_splits: int) -> dict:
    nm = q.is_nomatch.to_numpy(bool)
    er = nm | ~q.vote_correct.to_numpy(bool)
    v = q[sc].to_numpy(float)
    row = {"Splits in Group B": n_splits, "Query patients (pooled)": len(q),
           "No-match share (%)": f"{100 * nm.mean():.1f}",
           "AUROC (pooled)": f"{auroc(v[~nm], v[nm]):.3f}" if nm.any() and (~nm).any() else "–"}
    for a in ALPHAS:
        ans = q[f"answer_{sc}_risk_controlled_{a}"].to_numpy(bool)
        row[f"Answered at RC α={a} (%)"] = f"{100 * ans.mean():.1f}"
        row[f"Risk among answered, α={a} (%)"] = f"{100 * er[ans].mean():.1f} ({int(er[ans].sum())}/{int(ans.sum())})" \
            if ans.any() else "–"
    return row


def main() -> int:
    base = TRACKS["unseen"]
    if not base.is_dir():
        print("no Stage 2 results yet; skipped")
        return 0
    primary_file = OUT / "primary_score.json"
    primary = json.loads(primary_file.read_text(encoding="utf-8"))["primary_score"]
    rows, inputs = [], [primary_file]
    for enc in sorted(primary):
        files = sorted((base / enc / "per_query").glob("*.csv.gz"))
        inputs += files
        q = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
        sc = primary[enc]
        for h, g in q.groupby("hospital", sort=True):
            rows.append({"Encoder": ENCODER_NAMES[enc], "Score": SCORE_NAMES[sc], "Group B hospital": h,
                         **summarise(g, sc, g.split.nunique())})
        rows.append({"Encoder": ENCODER_NAMES[enc], "Score": SCORE_NAMES[sc], "Group B hospital": "all Group B",
                     **summarise(q, sc, q.split.nunique())})
    save_table(pd.DataFrame(rows), "stage2_hospitals", __file__, inputs,
               "Stage 2 per Group B hospital (v2.3 splits, all levels pooled; primary score per encoder): AUROC and "
               "behaviour at the frozen risk-controlled (RC) thresholds. Patients appear once per split in which "
               "their hospital is in Group B.")
    print("Stage 2 hospital table")
    return 0


if __name__ == "__main__":
    sys.exit(main())
