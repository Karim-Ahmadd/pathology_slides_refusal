"""Synthetic check of the §6 risk guarantee (methodology §6 "Required check", v2.2).

Used by tests/test_metrics.py and scripts/simulate_thresholds.py (table in the reports).
"""

from __future__ import annotations

from typing import Callable

import numpy as np
from scipy.stats import norm

from refusal.metrics import threshold_grid_from_scores


def simulate_guarantee(
    rule: Callable,
    alpha: float,
    vote_err: float = 0.0,
    runs: int = 300,
    n_cal: int = 600,
    n_test: int = 20_000,
    seed: int = 2026,
    **kw,
) -> tuple[float, float]:
    """Synthetic calibration/test draws -> (share of runs with test risk > alpha, mean coverage).

    Scores: match ~ N(d, 1), no-match ~ N(0, 1), d = sqrt(2)·Φ⁻¹(0.95) so AUROC = 0.95;
    1/3 no-match queries (always errors if answered); ``vote_err`` = share of match
    queries with a wrong top-5 vote. The grid is 100 quantiles of an independent
    unlabelled sample (stand-in for the archive's leave-one-patient-out scores), plus -inf.
    Oracle coverage at true risk <= alpha with vote_err = 0: 0.64 (alpha 0.10), 0.79 (0.20).
    """
    rng = np.random.default_rng(seed)
    d = np.sqrt(2) * norm.ppf(0.95)

    def draw(n):
        nomatch = rng.random(n) < 1 / 3
        s = rng.normal(np.where(nomatch, 0.0, d), 1.0)
        return s, nomatch | (rng.random(n) < vote_err)

    violations, coverage = 0, []
    for _ in range(runs):
        grid = threshold_grid_from_scores(draw(2000)[0], n_points=100)
        cal_s, cal_e = draw(n_cal)
        tau = rule(cal_s, cal_e, grid, alpha=alpha, **kw).tau
        test_s, test_e = draw(n_test)
        answered = test_s >= tau
        coverage.append(answered.mean())
        if answered.any() and test_e[answered].mean() > alpha:
            violations += 1
    return violations / runs, float(np.mean(coverage))
