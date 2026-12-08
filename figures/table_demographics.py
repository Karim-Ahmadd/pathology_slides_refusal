"""Demographics per partition (CLAIM 2024 item 36; M6b), from results/demographics/paper_partitions.csv only.

Descriptive, no significance test. Study rows show the representative v2.3 split (seed in the row); the n range over
all seeds of that level is given in brackets. Every seed is in results/demographics/partitions_long.csv.

    python figures/table_demographics.py      # -> figures/out/table_demographics.{csv,md,tex,json}
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ROOT, save_table  # noqa: E402

LEVELS = {"far": "far", "near": "near", "very_near": "very near"}
ROLES = {"archive": "archive", "calibration": "calibration", "test_seen": "seen-site test",
         "test_unseen": "unseen-site test (Group B)"}


def label(r: pd.Series) -> str:
    if r.partition == "cohort":
        return "PathoROB-TCGA cohort (all study patients)"
    if r.partition == "study":
        return f"{LEVELS[r.level]}, seed {int(float(r.seed))}: {ROLES[r.role]}"
    if r.partition == "vault":
        same = str(r.get("same_patients_as_cohort", "")).lower() == "true"
        return ("Vault: same patients as the cohort, new splits (seeds 400–409)" if same
                else "Vault (all patients in the vault splits, seeds 400–409)")
    if r.partition == "m5":
        return "M5 analysis set (GDC whole slides)"
    raise ValueError(r.partition)


def n_text(r: pd.Series) -> str:
    n = f"{int(r.n_patients):,}"
    if r.partition == "study":
        lo, hi = int(r.n_patients_min_over_seeds), int(r.n_patients_max_over_seeds)
        n += f" ({lo:,}–{hi:,})" if lo != hi else ""
    return n


def main() -> int:
    f = ROOT / "results" / "demographics" / "paper_partitions.csv"
    p = pd.read_csv(f, keep_default_na=True)
    out = pd.DataFrame({
        "Partition": p.apply(label, axis=1),
        "Patients (range over seeds)": p.apply(n_text, axis=1),
        "Age, median [IQR]": [f"{m:.0f} [{a:.0f}–{b:.0f}]" for m, a, b in zip(p.age_median, p.age_q1, p.age_q3)],
        "Female, %": [f"{v:.1f}" for v in p.pct_female],
        "Missing age / sex": [f"{int(a)} / {int(s)}" for a, s in zip(p.n_missing_age, p.n_missing_sex)],
        "Hospitals": p.n_hospitals.astype(int),
        "Diagnoses": p.n_diagnoses.astype(int),
    })
    save_table(out, "table_demographics", __file__, [f],
               "Demographics per partition (descriptive; TCGA clinical data from the GDC). Age at index in years; "
               "% female among patients with recorded sex. Study rows: the representative v2.3 split; brackets give "
               "the range of the patient count over the 10 seeds of that level.")
    print(out.to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
