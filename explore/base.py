"""EXPLORATION: base tables for one encoder (every role of every sandbox split scored once + LRJ simulation rows).

Checks on the first split that the sandbox scoring reproduces the study pipeline (refusal.stage1.run_split_patient
with the M7 candidates) exactly for the seen-site and Group B queries.

    python explore/base.py --encoder conch_v15           # -> explore/results/base/<encoder>/<split>.csv.gz
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sandbox  # noqa: E402


def check_against_study(e: sandbox.EncoderInputs, name: str, t: pd.DataFrame) -> float:
    from refusal.stage1 import run_split_patient
    cfg = {"k": 5, "scores": ["r1", "r2", "r3", "tc", "r4", "cn"], "maha": {"archive_folds": 5},
           "thresholds": {"grid_points": 100, "alphas": [0.1], "delta": 0.05, "min_coverage_start": 0.1,
                          "main_rules": ["risk_controlled"], "sensitivity_rules": []},
           "fpir": [0.05], "tpr_for_fpr": 0.95}
    r = run_split_patient(e.sim, e.xmean, e.patients, sandbox.load_split(name), cfg, e.label_names, unseen=True, m7=e.m7)
    worst = 0.0
    for role, per in (("test_seen", r.per_query), ("test_unseen", r.per_query_unseen)):
        mine = t[t.role == role].set_index("patient_id").loc[per.patient_id]
        assert (mine.vote.to_numpy() == per.vote.to_numpy()).all()
        for s in cfg["scores"]:
            worst = max(worst, float(np.max(np.abs(mine[s].to_numpy() - per[s].to_numpy()))))
    assert worst < 1e-6, f"sandbox scoring differs from the study pipeline ({worst})"
    return worst


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--encoder", required=True)
    ap.add_argument("--splits", nargs="*")
    args = ap.parse_args()
    names = args.splits or sandbox.split_names()
    for n in names:
        sandbox.seed_of(n)
    t0 = time.time()
    meta = sandbox.load_meta()
    e = sandbox.encoder_inputs(args.encoder, meta)
    print(f"{args.encoder}: inputs {time.time() - t0:.0f} s", flush=True)
    out = sandbox.RESULTS / "base" / args.encoder
    out.mkdir(parents=True, exist_ok=True)
    info = {"encoder": args.encoder, "splits": names, "seconds": {}}
    for i, n in enumerate(names):
        t1 = time.time()
        t = sandbox.base_table(e, sandbox.load_split(n))
        if i == 0:
            info["max_abs_diff_vs_study_pipeline"] = check_against_study(e, n, t)
        t.to_csv(sandbox.base_path(args.encoder, n), index=False, lineterminator="\n")
        info["seconds"][n] = round(time.time() - t1, 1)
        print(f"[{i + 1}/{len(names)}] {n}: {len(t)} rows ({time.time() - t1:.0f} s)", flush=True)
    sandbox.write_run(out / "run.json", info)
    return 0


if __name__ == "__main__":
    sys.exit(main())
