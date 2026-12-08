"""TCGA clinical data (sex, age) from the GDC for exactly the patients in the committed split files (M6b, CLAIM item 36).

Public, open-access GDC metadata (a few hundred kB); no image, no controlled data, no token. Used only for the
descriptive demographics table (scripts/demographics.py -> results/demographics/); never by any analysis.

Patients: the union of `patient_id` over every committed split file (results/splits*/, results/vault/splits/,
results/m7/splits_*/, results/m5/splits/) and the M5 patient list (results/m5/analysis/patients.csv). Patient = TCGA
barcode (first 12 characters) = GDC case `submitter_id`.

Fields per case (GDC /cases): case_id, submitter_id, project.project_id, demographic.sex_at_birth,
demographic.gender, demographic.age_at_index, demographic.days_to_birth. Sex: the GDC data dictionary replaced
`gender` by `sex_at_birth` (Data Release 46.0 returns `gender` empty for these cases), so `sex_at_birth` is used and
`gender` only where `sex_at_birth` is missing. Every requested patient gets one row; `gdc_record` = False marks
a patient without a GDC case record (reported, never dropped from any analysis).

Writes (git-ignored):
- data/clinical/gdc_clinical.csv   one row per patient, sorted (checksum recorded in data/MANIFEST.yaml)
- data/clinical/download.json      download date, GDC data release, counts

    python scripts/download_clinical.py                 # download (GDC API), then compare with data/MANIFEST.yaml
    python scripts/download_clinical.py --verify-only   # no network: check the file against data/MANIFEST.yaml

The GDC updates clinical records between data releases, so a later download can differ from the recorded checksum;
the download prints the release and both checksums. Level 1 never needs this file (it reads results/demographics/).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.gdc.cancer.gov"
OUT_DIR = ROOT / "data" / "clinical"
OUT_CSV = OUT_DIR / "gdc_clinical.csv"
MANIFEST_NAME = "gdc-clinical-split-patients"
SPLIT_GLOBS = ["results/splits*/*_seed*.csv", "results/vault/splits/*_seed*.csv", "results/m7/splits_*/*_seed*.csv",
               "results/m5/splits/*/*_seed*.csv"]
M5_PATIENTS = "results/m5/analysis/patients.csv"
FIELDS = ["case_id", "submitter_id", "project.project_id", "demographic.sex_at_birth", "demographic.gender",
          "demographic.age_at_index", "demographic.days_to_birth"]
COLUMNS = ["patient_id", "gdc_record", "case_id", "project", "sex_at_birth", "gender", "age_at_index",
           "days_to_birth"]


def split_patients(root: Path = ROOT) -> list[str]:
    """Sorted union of patient_id over every committed split file and the M5 patient list."""
    files = sorted({f for g in SPLIT_GLOBS for f in root.glob(g)})
    assert files, "no split files found"
    ids: set[str] = set()
    for f in files:
        ids |= set(pd.read_csv(f, usecols=["patient_id"]).patient_id.astype(str))
    ids |= set(pd.read_csv(root / M5_PATIENTS, usecols=["patient_id"]).patient_id.astype(str))
    bad = sorted(i for i in ids if len(i) != 12 or not i.startswith("TCGA-"))
    assert not bad, f"not a TCGA patient barcode: {bad[:5]}"
    return sorted(ids)


def _post(endpoint: str, body: dict) -> dict:
    req = urllib.request.Request(f"{API}/{endpoint}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=300).read())


def fetch(patients: list[str], batch: int = 500) -> list[dict]:
    hits: list[dict] = []
    for i in range(0, len(patients), batch):
        chunk = patients[i:i + batch]
        body = {"filters": {"op": "in", "content": {"field": "submitter_id", "value": chunk}},
                "fields": ",".join(FIELDS), "format": "JSON", "size": str(4 * len(chunk))}
        d = _post("cases", body)["data"]
        assert d["pagination"]["total"] <= 4 * len(chunk), "page too small"
        hits += d["hits"]
    return hits


def to_table(patients: list[str], hits: list[dict]) -> tuple[pd.DataFrame, list[str]]:
    """One row per requested patient. Duplicated case records for one barcode are reported and the first by case_id
    is kept (deterministic)."""
    rows = {}
    dups = []
    for h in sorted(hits, key=lambda h: h["case_id"]):
        pid = h["submitter_id"]
        if pid in rows:
            dups.append(pid)
            continue
        demo = h.get("demographic") or {}
        rows[pid] = {"patient_id": pid, "gdc_record": True, "case_id": h["case_id"],
                     "project": (h.get("project") or {}).get("project_id"),
                     "sex_at_birth": demo.get("sex_at_birth"), "gender": demo.get("gender"),
                     "age_at_index": demo.get("age_at_index"), "days_to_birth": demo.get("days_to_birth")}
    out = [rows.get(p, {"patient_id": p, "gdc_record": False}) for p in patients]
    df = pd.DataFrame(out, columns=COLUMNS)
    for c in ("age_at_index", "days_to_birth"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    return df, sorted(set(dups))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest_entry() -> dict | None:
    m = yaml.safe_load((ROOT / "data" / "MANIFEST.yaml").read_text(encoding="utf-8"))
    for e in m.get("sources", []):
        if e.get("name") == MANIFEST_NAME:
            return e
    return None


def verify() -> bool:
    e = manifest_entry()
    if e is None:
        print(f"FAIL: no '{MANIFEST_NAME}' entry in data/MANIFEST.yaml")
        return False
    if not OUT_CSV.is_file():
        print(f"FAIL: {OUT_CSV.relative_to(ROOT).as_posix()} missing (run python scripts/download_clinical.py)")
        return False
    size, digest = OUT_CSV.stat().st_size, sha256(OUT_CSV)
    ok = size == e["size_bytes"] and digest == e["sha256"]
    print(f"{'PASS' if ok else 'FAIL'}: {OUT_CSV.relative_to(ROOT).as_posix()} size {size} (manifest "
          f"{e['size_bytes']}), sha256 {digest[:16]}… (manifest {str(e['sha256'])[:16]}…)")
    return ok


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--verify-only", action="store_true", help="no network: check the file against the manifest")
    args = ap.parse_args(argv)
    if args.verify_only:
        return 0 if verify() else 1
    patients = split_patients()
    status = json.loads(urllib.request.urlopen(f"{API}/status", timeout=60).read())
    hits = fetch(patients)
    df, dups = to_table(patients, hits)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_CSV, index=False, lineterminator="\n")
    info = {"downloaded_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
            "gdc_data_release": status.get("data_release"), "gdc_api_version": status.get("tag"),
            "patients_requested": len(patients), "patients_with_record": int(df.gdc_record.sum()),
            "patients_without_record": int((~df.gdc_record).sum()), "duplicate_case_records": dups,
            "file": OUT_CSV.relative_to(ROOT).as_posix(), "size_bytes": OUT_CSV.stat().st_size,
            "sha256": sha256(OUT_CSV)}
    (OUT_DIR / "download.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(info, indent=2))
    if manifest_entry() is not None:
        verify()
    return 0


if __name__ == "__main__":
    sys.exit(main())
