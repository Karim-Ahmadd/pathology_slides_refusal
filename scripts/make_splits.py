"""Generate the M2 / M2b leave-diagnosis-out splits (10 seeds x difficulty levels) for PathoROB-TCGA.

Writes, per split, results/splits/<level>_seed<k>.csv (one row per patient: hospital, diagnosis, group,
role, no-match flag, calibration tile) and <level>_seed<k>.json (Group B eligible / chosen, held-out
diagnoses, counts, share of no-match queries), plus summary.csv. Every split passes the leakage
assertions in refusal.splits.check_split before it is written.

    python scripts/make_splits.py --config configs/m2_splits.yaml      # v2.2 -> results/splits/
    python scripts/make_splits.py --config configs/m2b_splits.yaml     # v2.3 -> results/splits_v23/
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
import yaml

from refusal.data.pathorob import load_tile_metadata
from refusal.runinfo import start_run, write_json
from refusal.splits import NoValidHeldOut, make_split, patient_table


def load_yaml(path: str) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default="configs/m2_splits.yaml")
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    args = ap.parse_args(argv)
    cfg = load_yaml(args.config)
    hosp, diag = load_yaml(cfg["hospitals"]), load_yaml(cfg["diagnoses"])
    data_cfg = load_yaml(args.data_config)

    out = Path(cfg["out_dir"])
    start_run(out.name, {"splits": cfg, "hospitals": hosp, "diagnoses": diag, "data": data_cfg}, results_root=out.parent)
    meta = load_tile_metadata(data_cfg["root"], cfg["dataset"])
    p = patient_table(meta, hosp["centres"], diag["diagnoses"])

    rows = []
    used: dict[str, set[tuple[str, ...]]] = {lv: set() for lv in cfg["levels"]}   # 10 distinct sets per level
    cols = ["patient_id", "hospital", "broker", "label", "organ", "group", "role", "is_nomatch", "cal_tile_id"]
    if cfg.get("difficulty") == "v2.3":
        cols.insert(5, "histotype")
    for seed in cfg["seeds"]:
        # all levels of a seed share Group B; if a level has no valid held-out set, Group B of the whole
        # seed is redrawn deterministically (v2.3 §8 minimum of Group B no-match patients)
        for b_attempt in range(cfg.get("max_group_b_attempts", 1)):
            try:
                specs = {lv: make_split(meta, p, seed, lv, cfg, diag["sibling_groups"], exclude_held_out=used[lv],
                                        max_attempts=cfg.get("max_attempts", 100), group_b_attempt=b_attempt)
                         for lv in cfg["levels"]}
                break
            except NoValidHeldOut as e:
                print(f"seed {seed}: {e}; redrawing Group B", flush=True)
        else:
            raise RuntimeError(f"seed {seed}: no Group B draw gives valid splits for every level")
        for level, s in specs.items():
            used[level].add(tuple(s.held_out))
            name = f"{level}_seed{seed}"
            s.patients[cols].to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
            write_json(out / f"{name}.json", s.info)
            c = s.info["counts"]
            rows.append({
                "split": name, "level": level, "seed": seed,
                "group_b": "; ".join(s.group_b), "n_group_b_eligible": len(s.group_b_eligible),
                "held_out": "; ".join(diag["diagnoses"][d]["abbr"] for d in s.held_out),
                "held_out_attempt": s.info["held_out_attempt"],
                **({"group_b_attempt": s.info["group_b_attempt"]} if cfg.get("difficulty") == "v2.3" else {}),
                **{f"{r}_patients": v["patients"] for r, v in c.items()},
                **{f"{r}_tiles": v["tiles"] for r, v in c.items()},
                **({f"{r}_nomatch_patients": v["nomatch_patients"] for r, v in c.items()}
                   if cfg.get("difficulty") == "v2.3" else {}),
                **{f"nomatch_share_{r}": round(v, 3) for r, v in s.info["nomatch_query_share"].items() if v is not None},
            })
            print(f"{name}: B={s.group_b} held_out={rows[-1]['held_out']} "
                  f"no-match share seen-test={rows[-1].get('nomatch_share_test_seen')}", flush=True)
    rows.sort(key=lambda r: (cfg["levels"].index(r["level"]), cfg["seeds"].index(r["seed"])))
    pd.DataFrame(rows).to_csv(out / "summary.csv", index=False, lineterminator="\n")
    print(f"wrote {len(rows)} splits to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
