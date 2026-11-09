"""Generate the M2 leave-diagnosis-out splits (10 seeds x difficulty levels) for PathoROB-TCGA.

Writes, per split, results/splits/<level>_seed<k>.csv (one row per patient: hospital, diagnosis, group,
role, no-match flag, calibration tile) and <level>_seed<k>.json (Group B eligible / chosen, held-out
diagnoses, counts, share of no-match queries), plus summary.csv. Every split passes the leakage
assertions in refusal.splits.check_split before it is written.

    python scripts/make_splits.py --config configs/m2_splits.yaml
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
import yaml

from refusal.data.pathorob import load_tile_metadata
from refusal.runinfo import start_run, write_json
from refusal.splits import make_split, patient_table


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
    for level in cfg["levels"]:
        used: set[tuple[str, ...]] = set()   # 10 distinct held-out sets per level
        for seed in cfg["seeds"]:
            s = make_split(meta, p, seed, level, cfg, diag["sibling_groups"], exclude_held_out=used)
            used.add(tuple(s.held_out))
            name = f"{level}_seed{seed}"
            cols = ["patient_id", "hospital", "broker", "label", "organ", "group", "role", "is_nomatch", "cal_tile_id"]
            s.patients[cols].to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
            write_json(out / f"{name}.json", s.info)
            c = s.info["counts"]
            rows.append({
                "split": name, "level": level, "seed": seed,
                "group_b": "; ".join(s.group_b), "n_group_b_eligible": len(s.group_b_eligible),
                "held_out": "; ".join(diag["diagnoses"][d]["abbr"] for d in s.held_out),
                "held_out_attempt": s.info["held_out_attempt"],
                **{f"{r}_patients": v["patients"] for r, v in c.items()},
                **{f"{r}_tiles": v["tiles"] for r, v in c.items()},
                **{f"nomatch_share_{r}": round(v, 3) for r, v in s.info["nomatch_query_share"].items() if v is not None},
            })
            print(f"{name}: B={s.group_b} held_out={rows[-1]['held_out']} "
                  f"no-match share seen-test={rows[-1].get('nomatch_share_test_seen')}", flush=True)
    pd.DataFrame(rows).to_csv(out / "summary.csv", index=False, lineterminator="\n")
    print(f"wrote {len(rows)} splits to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
