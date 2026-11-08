"""Hand-computed checks for src/refusal/metrics.py (values from CLAUDE.md and docs/concepts.md)."""

import math

import numpy as np
import pytest

from refusal.metrics import (
    auroc,
    clopper_pearson_upper,
    fnir_at_fpir,
    min_n_certifiable,
    risk_coverage,
    select_threshold_from_counts,
    select_threshold_handset,
    select_threshold_risk_controlled,
)


# --- Clopper–Pearson (CLAUDE.md; concepts §5) -------------------------------
@pytest.mark.parametrize(
    "e, n, expected",
    [(0, 50, 0.0582), (8, 200, 0.0710), (1, 120, 0.0389)],
)
def test_clopper_pearson_reference_values(e, n, expected):
    assert clopper_pearson_upper(e, n, 0.05) == pytest.approx(expected, abs=5e-5)


def test_clopper_pearson_zero_errors_closed_form():
    # 0 errors: (1 - p)^n = delta  ->  p = 1 - delta^(1/n)
    assert clopper_pearson_upper(0, 30, 0.05) == pytest.approx(1 - 0.05 ** (1 / 30))
    assert clopper_pearson_upper(0, 30, 0.05) == pytest.approx(0.0950, abs=5e-5)  # methodology §9


def test_clopper_pearson_edge_cases():
    assert clopper_pearson_upper(0, 0, 0.05) == 1.0
    assert clopper_pearson_upper(5, 5, 0.05) == 1.0
    with pytest.raises(ValueError):
        clopper_pearson_upper(6, 5, 0.05)


def test_min_n_certifiable():
    # 0/58 -> 0.0503 > 5%, 0/59 -> 0.0495 <= 5%
    assert min_n_certifiable(0.05, 0.05) == 59
    assert min_n_certifiable(0.10, 0.05) == 29


# --- AUROC (CLAUDE.md; concepts §17) ----------------------------------------
def test_auroc_reference():
    assert auroc([0.9, 0.8, 0.6], [0.7, 0.5, 0.4]) == pytest.approx(8 / 9)


def test_auroc_ties_count_half():
    assert auroc([0.5], [0.5]) == pytest.approx(0.5)
    assert auroc([0.5, 0.9], [0.5]) == pytest.approx(0.75)


def test_auroc_uniform_shift_unchanged_and_squeeze():
    # concepts §17 "How AUROC changes"
    assert auroc([0.7, 0.6, 0.4], [0.5, 0.3, 0.2]) == pytest.approx(8 / 9)
    assert auroc([0.62, 0.58, 0.50], [0.60, 0.55, 0.48]) == pytest.approx(6 / 9)


def test_auroc_concepts_r1_example():
    # concepts §17: r1 for M1, M2 vs N1, N2 -> 0.75
    assert auroc([0.88, 0.81], [0.84, 0.76]) == pytest.approx(0.75)


# --- Risk-controlled selection (CLAUDE.md; concepts §4 table) ----------------
CONCEPTS_TABLE = dict(
    taus=[0.70, 0.75, 0.80, 0.85, 0.90],
    n=[280, 250, 220, 180, 120],
    e=[45, 30, 15, 6, 1],
)


def test_risk_controlled_concepts_table_picks_085():
    c = select_threshold_from_counts(
        CONCEPTS_TABLE["taus"], CONCEPTS_TABLE["n"], CONCEPTS_TABLE["e"], alpha=0.10, delta_adj=0.05
    )
    assert c.tau == 0.85
    assert c.bound == pytest.approx(0.065, abs=1e-3)


def test_risk_controlled_stops_at_first_failure():
    # strict -> loose: 0.9 pass, 0.8 FAIL, 0.7 would pass again -> must keep 0.9
    c = select_threshold_from_counts(
        [0.9, 0.8, 0.7], [200, 200, 400], [0, 30, 2], alpha=0.10, delta_adj=0.05
    )
    assert c.tau == 0.9


def test_risk_controlled_picks_loosest_passing():
    c = select_threshold_from_counts(
        [0.9, 0.8, 0.7, 0.6], [100, 200, 300, 400], [0, 1, 2, 80], alpha=0.10, delta_adj=0.05
    )
    assert c.tau == 0.7


def test_risk_controlled_skips_uncertifiable_strict_end():
    # n = 1 at the strictest tau can never reach U <= 10%; it must not stop the scan
    c = select_threshold_from_counts([0.95, 0.9], [1, 100], [0, 2], alpha=0.10, delta_adj=0.05)
    assert c.tau == 0.9
    c_strict = select_threshold_from_counts(
        [0.95, 0.9], [1, 100], [0, 2], alpha=0.10, delta_adj=0.05, skip_uncertifiable=False
    )
    assert math.isinf(c_strict.tau)


def test_risk_controlled_nothing_passes_refuses_all():
    c = select_threshold_from_counts([0.9, 0.8], [100, 200], [50, 100], alpha=0.10, delta_adj=0.05)
    assert math.isinf(c.tau) and c.n_answered == 0


def test_risk_controlled_from_scores_bonferroni():
    # 100 clean high scores, then 100 all-error low scores
    scores = np.r_[np.linspace(1.0, 0.6, 100), np.linspace(0.5, 0.1, 100)]
    errors = np.r_[np.zeros(100, bool), np.ones(100, bool)]
    c = select_threshold_risk_controlled(scores, errors, alpha=0.10, delta=0.05)
    assert c.delta_adj == pytest.approx(0.05 / 200)
    # 0/100 -> U ≈ 0.0796 passes; 1/101 at δ' = 2.5e-4 -> U ≈ 0.1015 fails and stops the scan
    assert c.tau == pytest.approx(0.6)
    assert c.n_answered == 100 and c.n_errors == 0
    assert c.bound == pytest.approx(0.0796, abs=1e-4)
    c_none = select_threshold_risk_controlled(scores, errors, alpha=0.10, delta=0.05, correction="none")
    # without correction the scan goes looser: 5 errors in 105, U ≈ 0.0975
    assert c_none.n_answered == 105 and c_none.n_errors == 5
    assert c_none.tau < c.tau


def test_handset_concepts_table_picks_080():
    # concepts §4: observed-risk rule would pick 0.80
    taus, n, e = CONCEPTS_TABLE["taus"], CONCEPTS_TABLE["n"], CONCEPTS_TABLE["e"]
    scores, errors = [], []
    # build scores so that counts at each tau match the table exactly
    prev_n, prev_e = 0, 0
    for t, n_i, e_i in sorted(zip(taus, n, e), reverse=True):
        k, ke = n_i - prev_n, e_i - prev_e
        scores += [t] * k
        errors += [True] * ke + [False] * (k - ke)
        prev_n, prev_e = n_i, e_i
    c = select_threshold_handset(scores, errors, alpha=0.10, thresholds=taus)
    assert c.tau == 0.80
    rc = select_threshold_risk_controlled(scores, errors, 0.10, 0.05, thresholds=taus, correction="none")
    assert rc.tau == 0.85


def test_handset_continues_past_failure():
    # strict -> loose observed risk: 0.9 -> 0/10, 0.8 -> 5/20 (fail), 0.7 -> 5/60 (pass) -> loosest = 0.7
    scores = [0.9] * 10 + [0.8] * 10 + [0.7] * 40
    errors = [False] * 10 + [True] * 5 + [False] * 5 + [False] * 40
    c = select_threshold_handset(scores, errors, alpha=0.10)
    assert c.tau == 0.7 and c.n_answered == 60 and c.n_errors == 5


def test_candidate_counts_match_brute_force():
    rng = np.random.default_rng(0)
    scores = rng.integers(0, 20, 300) / 20.0  # many ties
    errors = rng.random(300) < 0.3
    grid = np.linspace(-0.1, 1.1, 37)
    c = select_threshold_handset(scores, errors, alpha=0.30, thresholds=grid)
    n_bf = (scores >= c.tau).sum()
    assert c.n_answered == n_bf and c.n_errors == (errors & (scores >= c.tau)).sum()
    assert not any((scores >= t).sum() > n_bf and (errors & (scores >= t)).sum() / (scores >= t).sum() <= 0.30
                   for t in grid)


def test_non_finite_scores_rejected():
    with pytest.raises(ValueError):
        auroc([np.nan, 0.5], [0.4])
    with pytest.raises(ValueError):
        select_threshold_risk_controlled([np.inf, 0.5], [False, True], 0.1, 0.05)


# --- Risk–coverage (concepts §3) ---------------------------------------------
def test_risk_coverage_simple():
    rc = risk_coverage([0.9, 0.8, 0.7, 0.6], [False, True, False, True])
    np.testing.assert_allclose(rc.coverage, [0.25, 0.5, 0.75, 1.0])
    np.testing.assert_allclose(rc.risk, [0.0, 0.5, 1 / 3, 0.5])
    assert rc.aurc == pytest.approx((0 + 0.5 + 1 / 3 + 0.5) / 4)


def test_risk_coverage_ties_grouped():
    rc = risk_coverage([0.9, 0.9, 0.5], [False, True, True])
    np.testing.assert_allclose(rc.thresholds, [0.9, 0.5])
    np.testing.assert_allclose(rc.risk, [0.5, 2 / 3])
    assert rc.aurc == pytest.approx((0.5 + 0.5 + 2 / 3) / 3)


# --- FNIR@FPIR (concepts §16) -------------------------------------------------
def test_fnir_at_fpir():
    nomatch = np.arange(1, 101) / 100.0  # 0.01 .. 1.00
    # FPIR 5%: 5 no-match queries pass (0.96..1.00); tau just above 0.95
    match = np.array([0.995, 0.97, 0.955, 0.95, 0.5])
    correct = np.array([True, False, True, True, True])
    fnir, tau, achieved = fnir_at_fpir(match, correct, nomatch, 0.05)
    assert achieved == pytest.approx(0.05)
    assert 0.95 < tau < 0.951
    # lost: 0.97 (wrong vote), 0.95 (refused), 0.5 (refused) -> 3/5
    assert fnir == pytest.approx(3 / 5)
    fnir1, _, achieved1 = fnir_at_fpir(match, correct, nomatch, 0.01)
    assert achieved1 == pytest.approx(0.01)
    assert fnir1 == pytest.approx(4 / 5)  # tau just above 0.99: only 0.995 survives
    # a match score equal to the (k+1)-th no-match score is refused
    fnir_tie, _, _ = fnir_at_fpir([0.99], [True], nomatch, 0.01)
    assert fnir_tie == 1.0
