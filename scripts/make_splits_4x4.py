"""Splits for the confound-free RQ2 check on PathoROB's balanced TCGA 4x4 design (methodology v2.4 §8).

The design is used as published: its 4 ID centres x 4 diagnoses (fully crossed) are Group A (seen), its 4 OOD
centres are Group B (unseen), brokers included (the documented exception in §8). One split = (held-out
diagnosis, seed): the held-out diagnosis is removed from the archive; its Group A patients become no-match
queries (calibration / seen-site test, 50/50), the other Group A patients go to archive / calibration /
seen-site test (60/20/20), stratified by (centre, diagnosis); Group B patients are the unseen-site queries.
Level name = "ho_<ABBR>" (held-out diagnosis), so every level has the 10 seeds.

Writes results/splits_4x4/ho_<ABBR>_seed<k>.{csv,json} and summary.csv, each split checked by assertions.

    python scripts/make_splits_4x4.py --config configs/m4a_tcga4x4.yaml
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.data.pathorob import load_tile_metadata
from refusal.runinfo import start_run, write_json
from refusal.splits import _stratified_roles, patient_table


def load_yaml(path: str) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def design_patients(meta: pd.DataFrame, hosp: dict, diag: dict, cfg: dict) -> pd.DataFrame:
    """Patient table of the 4x4 design with group A (ID centres) / B (OOD centres), checked against the config."""
    m = meta[meta.pathorob_subset.isin(["ID", "OOD"])]
    p = patient_table(m, hosp, diag)
    centre = m.drop_duplicates("patient_id").set_index("patient_id").centre
    subset = m.drop_duplicates("patient_id").set_index("patient_id").pathorob_subset
    p["centre"] = p.patient_id.map(centre)
    p["group"] = np.where(p.patient_id.map(subset) == "ID", "A", "B")
    assert set(p.loc[p.group == "A", "centre"]) == set(cfg["group_a_centres"]), "ID centres differ from the config"
    assert set(p.loc[p.group == "B", "centre"]) == set(cfg["group_b_centres"]), "OOD centres differ from the config"
    assert set(p.label) == set(cfg["diagnoses_4x4"])
    return p


def make_split_4x4(p: pd.DataFrame, seed: int, held_out: str, k: int, cfg: dict) -> pd.DataFrame:
    p = p.copy()
    rng = np.random.default_rng([seed, 40 + k])
    p["is_nomatch"] = p.label == held_out
    p["role"] = "test_unseen"
    a_match = p[(p.group == "A") & ~p.is_nomatch]
    a_nomatch = p[(p.group == "A") & p.is_nomatch]
    p.loc[a_match.index, "role"] = _stratified_roles(a_match, cfg["match_shares"], rng)
    p.loc[a_nomatch.index, "role"] = _stratified_roles(a_nomatch, cfg["nomatch_shares"], rng)
    check_split_4x4(p, held_out)
    return p


def check_split_4x4(p: pd.DataFrame, held_out: str) -> None:
    """Leakage assertions (CLAUDE.md rule 1; §8): disjoint patients, held-out diagnosis absent from the archive,
    Group B never in archive / calibration / seen-site test, seen-site hospitals present in the archive."""
    assert p.patient_id.is_unique
    arch = p[p.role == "archive"]
    assert held_out not in set(arch.label)
    assert set(p.loc[p.is_nomatch, "label"]) == {held_out}
    assert (p.loc[p.group == "B", "role"] == "test_unseen").all() and (p.loc[p.group == "A", "role"] != "test_unseen").all()
    assert not set(p.loc[p.group == "B", "centre"]) & set(p.loc[p.group == "A", "centre"])
    assert set(p.loc[p.role.isin(["calibration", "test_seen"]), "hospital"]) <= set(arch.hospital)
    assert set(p.loc[~p.is_nomatch, "label"]) <= set(arch.label)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m4a_tcga4x4.yaml")
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    args = ap.parse_args(argv)
    cfg = load_yaml(args.config)
    sp = cfg["splits"]
    hosp, diag = load_yaml(sp["hospitals"]), load_yaml(sp["diagnoses"])
    data_cfg = load_yaml(args.data_config)
    out = Path(cfg["splits_dir"])
    start_run(out.name, {"splits_4x4": cfg, "hospitals": hosp, "diagnoses": diag, "data": data_cfg},
              results_root=out.parent)
    meta = load_tile_metadata(data_cfg["root"], cfg["dataset"])
    p = design_patients(meta, hosp["centres"], diag["diagnoses"], sp)
    rows = []
    for k, dx in enumerate(sp["diagnoses_4x4"]):
        level = f"ho_{diag['diagnoses'][dx]['abbr']}"
        for seed in cfg["seeds"]:
            s = make_split_4x4(p, seed, dx, k, sp)
            name = f"{level}_seed{seed}"
            cols = ["patient_id", "hospital", "centre", "broker", "label", "organ", "group", "role", "is_nomatch"]
            s[cols].to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
            counts = {r: {"patients": int((s.role == r).sum()), "nomatch_patients": int(((s.role == r) & s.is_nomatch).sum())}
                      for r in ["archive", "calibration", "test_seen", "test_unseen"]}
            write_json(out / f"{name}.json", {"seed": seed, "level": level, "held_out": [dx], "counts": counts,
                                              "group_b_centres": sorted(set(s.loc[s.group == "B", "centre"]))})
            rows.append({"split": name, "level": level, "seed": seed, "held_out": diag["diagnoses"][dx]["abbr"],
                         **{f"{r}_patients": c["patients"] for r, c in counts.items()},
                         **{f"{r}_nomatch_patients": c["nomatch_patients"] for r, c in counts.items()}})
    pd.DataFrame(rows).to_csv(out / "summary.csv", index=False, lineterminator="\n")
    print(f"wrote {len(rows)} splits to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
