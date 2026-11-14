"""The leave-diagnosis-out splits, one row per split (methodology §7, §8, §13), from results/<splits>/summary.csv.

Outputs figures/out/splits_<dir>.{csv,md,tex,json} for results/splits (v2.2) and results/splits_v23 (v2.3).

    python figures/table_splits.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ROOT, save_table  # noqa: E402

DIRS = {"splits": "v2.2 (M2)", "splits_v23": "v2.3 (M2b)", "splits_4x4": "TCGA 4x4 design (M4a)"}


def main() -> int:
    for d, name in DIRS.items():
        f = ROOT / "results" / d / "summary.csv"
        if not f.is_file():
            continue
        s = pd.read_csv(f)
        out = pd.DataFrame({
            "Split": s.split, "Held-out diagnoses": s.held_out,
            "Group B hospitals": s.group_b.str.count(";") + 1 if "group_b" in s else pd.NA,
            "Archive": s.archive_patients, "Calibration": s.calibration_patients,
            "Seen-site test": s.test_seen_patients,
            "Seen-site test no-match": s.get("test_seen_nomatch_patients", pd.Series(pd.NA, index=s.index)),
            "Group B": s.test_unseen_patients,
            "Group B no-match": s.get("test_unseen_nomatch_patients", pd.Series(pd.NA, index=s.index)),
            "Held-out attempt": s.get("held_out_attempt", pd.Series(pd.NA, index=s.index)),
            "Group B attempt": s.get("group_b_attempt", pd.Series(pd.NA, index=s.index)),
        }).dropna(axis=1, how="all")
        save_table(out, f"splits_{d}", __file__, [f],
                   f"Splits {name}: held-out diagnoses and patient counts per role (patients).")
        print(f"split table {d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
