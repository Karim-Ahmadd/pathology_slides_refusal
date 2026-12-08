"""Descriptive demographics per partition (M6b; CLAIM 2024 item 36). No significance test.

Inputs: the git-ignored GDC clinical file (scripts/download_clinical.py; sex = `sex_at_birth`, else `gender`; age =
`age_at_index`, else
-days_to_birth / 365.25) and the committed split files listed in configs/demographics.yaml. Outputs aggregates only
(no per-patient clinical value) to results/demographics/:
- partitions_long.csv   every split set x level x seed x role (and "all" per split file)
- paper_partitions.csv  the paper rows: PathoROB-TCGA cohort; v2.3 archive / calibration / seen-site test /
                        unseen-site test per level (representative seed, with the n range over all seeds); vault; M5
                        analysis set
- run.json, config_demographics.yaml, clinical_download.json (GDC release, date, counts, file checksum)

Patients without a GDC record or without age / sex are counted, never dropped from any partition.

    python scripts/demographics.py --config configs/demographics.yaml
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from refusal.runinfo import start_run, write_json  # noqa: E402

SPLIT_FILE = re.compile(r"^(?P<level>.+)_seed(?P<seed>\d+)\.csv$")
STAT_COLUMNS = ["n_patients", "age_median", "age_q1", "age_q3", "n_female", "n_male", "pct_female",
                "n_missing_age", "n_missing_sex", "n_hospitals", "n_diagnoses", "n_without_gdc_record",
                "suppressed_small_cell"]
SUPPRESSED = ["age_median", "age_q1", "age_q3", "n_female", "n_male", "pct_female", "n_missing_age", "n_missing_sex",
              "n_without_gdc_record"]


def clinical_table(path: Path, days_per_year: float) -> pd.DataFrame:
    """patient_id -> age (years, float or NaN), sex ('female'/'male'/NaN), gdc_record."""
    c = pd.read_csv(path, dtype={"patient_id": str})
    assert c.patient_id.is_unique, "one row per patient expected"
    age = pd.to_numeric(c.age_at_index, errors="coerce").astype(float)
    fallback = -pd.to_numeric(c.days_to_birth, errors="coerce").astype(float) / days_per_year
    c["age"] = age.where(age.notna(), fallback)
    sab = c.sex_at_birth.astype(str).str.lower()                 # GDC: sex_at_birth replaced gender
    gen = c.gender.astype(str).str.lower()
    sex = sab.where(sab.isin(["female", "male"]), gen)
    c["sex"] = sex.where(sex.isin(["female", "male"]), np.nan)
    c["gdc_record"] = c.gdc_record.astype(str).str.lower() == "true"
    return c.set_index("patient_id")[["age", "sex", "gdc_record"]]


def describe(patients: pd.DataFrame, clin: pd.DataFrame, min_cell: int = 10) -> dict:
    """Statistics of one partition. `patients` has patient_id, hospital, label (one row per patient).

    Small-cell suppression: with fewer than `min_cell` patients the age and sex statistics are not reported (NA,
    `suppressed_small_cell` = True), because the patient IDs of every partition are in the committed split files and
    a median of 1-3 patients would reveal individual values."""
    assert patients.patient_id.is_unique, "a partition lists each patient once"
    missing = sorted(set(patients.patient_id) - set(clin.index))
    assert not missing, f"patients not in the clinical file (rerun scripts/download_clinical.py): {missing[:5]}"
    c = clin.loc[patients.patient_id]
    age = c.age.dropna()
    n_sex = int(c.sex.notna().sum())
    n_f = int((c.sex == "female").sum())
    s = {"n_patients": len(patients),
         "age_median": float(age.median()) if len(age) else np.nan,
         "age_q1": float(age.quantile(0.25)) if len(age) else np.nan,
         "age_q3": float(age.quantile(0.75)) if len(age) else np.nan,
         "n_female": n_f, "n_male": int((c.sex == "male").sum()),
         "pct_female": 100.0 * n_f / n_sex if n_sex else np.nan,
         "n_missing_age": int(c.age.isna().sum()), "n_missing_sex": int(c.sex.isna().sum()),
         "n_hospitals": int(patients.hospital.nunique()), "n_diagnoses": int(patients.label.nunique()),
         "n_without_gdc_record": int((~c.gdc_record).sum()),
         "suppressed_small_cell": len(patients) < min_cell}
    if s["suppressed_small_cell"]:
        for k in SUPPRESSED:
            s[k] = np.nan
    return s


def split_files(folder: Path) -> list[tuple[str, int, Path]]:
    out = []
    for f in sorted(folder.glob("*_seed*.csv")):
        m = SPLIT_FILE.match(f.name)
        if m:
            out.append((m["level"], int(m["seed"]), f))
    assert out, f"no split files in {folder}"
    return sorted(out, key=lambda t: (t[0], t[1]))


def long_table(sets: dict[str, str], clin: pd.DataFrame, min_cell: int) -> pd.DataFrame:
    rows = []
    for name, folder in sets.items():
        for level, seed, f in split_files(ROOT / folder):
            s = pd.read_csv(f, dtype={"patient_id": str})
            parts = [("all", s)] + [(r, g) for r, g in s.groupby("role", sort=True)]
            for role, g in parts:
                rows.append({"set": name, "split_dir": folder, "level": level, "seed": seed, "role": role,
                             **describe(g[["patient_id", "hospital", "label"]], clin, min_cell)})
    return pd.DataFrame(rows)


def union_patients(folder: Path) -> pd.DataFrame:
    """Every patient in a set's split files, once (hospital and diagnosis are fixed per patient: asserted)."""
    s = pd.concat([pd.read_csv(f, dtype={"patient_id": str}, usecols=["patient_id", "hospital", "label"])
                   for _, _, f in split_files(folder)]).drop_duplicates()
    assert s.patient_id.is_unique, "a patient has two hospitals or diagnoses across split files"
    return s


def paper_table(cfg: dict, long: pd.DataFrame, clin: pd.DataFrame) -> pd.DataFrame:
    p = cfg["paper"]
    sets = cfg["split_sets"]
    rows = [{"partition": "cohort", "level": "", "role": "all", "seed": "",
             "description": "PathoROB-TCGA, every patient in the v2.3 study splits",
             **describe(union_patients(ROOT / sets[p["study_set"]]), clin, cfg["min_cell"])}]
    st = long[long.set == p["study_set"]]
    for level in p["study_levels"]:
        for role in p["study_roles"]:
            sub = st[(st.level == level) & (st.role == role)]
            assert len(sub), (level, role)
            rep = sub[sub.seed == p["representative_seed"]]
            assert len(rep) == 1, (level, role)
            rows.append({"partition": "study", "level": level, "role": role, "seed": p["representative_seed"],
                         "description": f"v2.3 split {level}_seed{p['representative_seed']}, role {role}",
                         **rep.iloc[0][STAT_COLUMNS].to_dict(),
                         "n_patients_min_over_seeds": int(sub.n_patients.min()),
                         "n_patients_max_over_seeds": int(sub.n_patients.max()),
                         "n_seeds": int(sub.seed.nunique())})
    cohort_ids = set(union_patients(ROOT / sets[p["study_set"]]).patient_id)
    vault = union_patients(ROOT / sets[p["vault_set"]])
    rows.append({"partition": "vault", "level": "", "role": "all", "seed": "",
                 "description": "vault: every patient in the vault split files (seeds 400-409)",
                 **describe(vault, clin, cfg["min_cell"]),
                 "same_patients_as_cohort": set(vault.patient_id) == cohort_ids})
    m5 = pd.read_csv(ROOT / p["m5_patients"], dtype={"patient_id": str})
    m5 = m5[m5[p["m5_flag"]].astype(str).str.lower() == "true"][["patient_id", "hospital", "label"]]
    assert len(m5) == p["m5_expected"], f"M5 analysis set has {len(m5)} patients, expected {p['m5_expected']}"
    rows.append({"partition": "m5", "level": "", "role": "all", "seed": "",
                 "description": f"M5 analysis set ({p['m5_flag']}; TCGA whole slides from the GDC)",
                 **describe(m5, clin, cfg["min_cell"])})
    return pd.DataFrame(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/demographics.yaml")
    ap.add_argument("--results-root", default="results")
    args = ap.parse_args(argv)
    cfg = yaml.safe_load((ROOT / args.config).read_text(encoding="utf-8"))
    clin_path = ROOT / cfg["clinical_csv"]
    assert clin_path.is_file(), f"{cfg['clinical_csv']} missing: run python scripts/download_clinical.py"
    clin = clinical_table(clin_path, cfg["days_per_year"])
    out = start_run(cfg["run_id"], {"demographics": cfg}, ROOT / args.results_root)
    long = long_table(cfg["split_sets"], clin, cfg["min_cell"])
    paper = paper_table(cfg, long, clin)
    long.to_csv(out / "partitions_long.csv", index=False, lineterminator="\n", float_format="%.6g")
    paper.to_csv(out / "paper_partitions.csv", index=False, lineterminator="\n", float_format="%.6g")
    info = json.loads((ROOT / cfg["clinical_info"]).read_text(encoding="utf-8"))
    # against the local download record; `make demographics` first checks the file against data/MANIFEST.yaml
    info["sha256_verified"] = hashlib.sha256(clin_path.read_bytes()).hexdigest() == info["sha256"]
    write_json(out / "clinical_download.json", info)
    print(paper[["partition", "level", "role", "n_patients", "age_median", "pct_female", "n_missing_age",
                 "n_missing_sex", "n_hospitals", "n_diagnoses", "n_without_gdc_record"]].to_string(index=False))
    no_record = int((~clin.gdc_record).sum())          # every patient of every split file is in the clinical file
    print(f"patients without a GDC record (all split patients): {no_record}; partitions with suppressed age / sex "
          f"(n < {cfg['min_cell']}): {int(long.suppressed_small_cell.sum())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
