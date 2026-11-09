"""Table of the §6 guarantee simulation for the reports (methodology §6 "Required check", v2.2).

For each alpha, share of wrong votes and scan start: share of runs with test risk > alpha
(must be <= delta = 0.05 for the risk-controlled rule) and mean test coverage.

    python scripts/simulate_thresholds.py --run-id m2_threshold_simulation
"""

from __future__ import annotations

import argparse
import sys
from functools import partial

import pandas as pd

from refusal.metrics import select_threshold_handset, select_threshold_risk_controlled, select_threshold_sgr
from refusal.runinfo import start_run
from refusal.simulation import simulate_guarantee

RULES = {
    "risk_controlled_cov30": partial(select_threshold_risk_controlled, min_coverage_start=0.30),
    "risk_controlled_nmin": select_threshold_risk_controlled,
    "sgr": select_threshold_sgr,
    "handset_cov30": partial(select_threshold_handset, min_coverage_start=0.30),
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run-id", default="m2_threshold_simulation")
    ap.add_argument("--runs", type=int, default=300)
    args = ap.parse_args(argv)
    out = start_run(args.run_id, {"simulation": {"runs": args.runs, "n_cal": 600, "n_test": 20000, "seed": 2026,
                                                 "auroc": 0.95, "nomatch_share": 1 / 3, "grid": "100 quantiles + -inf"}})
    rows = []
    for alpha in (0.05, 0.10, 0.20):
        for vote_err in (0.0, 0.03):
            for name, rule in RULES.items():
                viol, cov = simulate_guarantee(rule, alpha, vote_err=vote_err, runs=args.runs)
                rows.append({"rule": name, "alpha": alpha, "vote_err": vote_err,
                             "share_risk_gt_alpha": viol, "mean_coverage": round(cov, 4)})
                print(rows[-1], flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(out / "simulation.csv", index=False)
    print(f"wrote {out / 'simulation.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
