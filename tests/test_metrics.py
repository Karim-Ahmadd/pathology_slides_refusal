"""Hand-computed checks for src/refusal/metrics.py (values from CLAUDE.md and docs/concepts.md)."""

import math

import numpy as np
import pytest

from refusal.metrics import (
    auroc,
    auroc_weighted,
    clopper_pearson_upper,
    coverage_start_n,
    fnir_at_fpir,
    fpr_at_tpr,
    macro_f1,
    min_n_certifiable,
    risk_coverage,
    risk_coverage_weighted,
    select_threshold_from_counts,
    select_threshold_handset,
    select_threshold_risk_controlled,
    select_threshold_sgr,
    threshold_grid_from_scores,
)
from refusal.simulation import simulate_guarantee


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


def test_fpr_at_tpr():
    # 20 match scores 1..20; 95% TPR -> answer the top 19 -> tau = 2; no-match 0, 1.5, 2, 3 -> 2 of 4 answered
    assert fpr_at_tpr(np.arange(1, 21), [0, 1.5, 2, 3]) == 0.5
    assert fpr_at_tpr([0.9, 0.8, 0.6], [0.7, 0.5, 0.4], tpr=2 / 3) == 0.0     # tau = 0.8
    assert fpr_at_tpr([0.9, 0.8, 0.6], [0.7, 0.5, 0.4], tpr=1.0) == 1 / 3     # tau = 0.6: only 0.7 passes


def test_macro_f1():
    # class a: tp 1, |t| 2, |p| 1 -> 2/3; class b: tp 1, |t| 1, |p| 2 -> 2/3
    assert macro_f1(["a", "a", "b"], ["a", "b", "b"]) == pytest.approx(2 / 3)
    assert macro_f1(["a", "b"], ["c", "c"]) == 0.0
    # labels="true": F1 only over diagnoses present in y_true. a: tp 1, 1 true, 1 pred -> 1; b: tp 1, 2 true, 1 pred
    # -> 2/3; predicted-only class c is not averaged in (union would add F1 = 0 for c)
    assert macro_f1(["a", "b", "b"], ["a", "b", "c"], "true") == pytest.approx((1 + 2 / 3) / 2)
    assert macro_f1(["a", "b", "b"], ["a", "b", "c"]) == pytest.approx((1 + 2 / 3 + 0) / 3)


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


def test_risk_controlled_default_is_fixed_sequence_full_delta():
    # 100 clean high scores, then 100 all-error low scores; grid = every score
    scores = np.r_[np.linspace(1.0, 0.6, 100), np.linspace(0.5, 0.1, 100)]
    errors = np.r_[np.zeros(100, bool), np.ones(100, bool)]
    grid = np.unique(scores)
    c = select_threshold_risk_controlled(scores, errors, grid, alpha=0.10, delta=0.05)
    assert c.delta_adj == 0.05
    # full delta: the scan goes on to 5 errors in 105, U ≈ 0.0975
    assert c.n_answered == 105 and c.n_errors == 5
    assert c.bound == pytest.approx(0.0975, abs=1e-4)


def test_risk_controlled_bonferroni_option():
    scores = np.r_[np.linspace(1.0, 0.6, 100), np.linspace(0.5, 0.1, 100)]
    errors = np.r_[np.zeros(100, bool), np.ones(100, bool)]
    grid = np.unique(scores)
    c = select_threshold_risk_controlled(scores, errors, grid, alpha=0.10, delta=0.05, correction="bonferroni")
    assert c.delta_adj == pytest.approx(0.05 / 200)
    # 0/100 -> U ≈ 0.0796 passes; 1/101 at δ' = 2.5e-4 -> U ≈ 0.1015 fails and stops the scan
    assert c.tau == pytest.approx(0.6)
    assert c.n_answered == 100 and c.n_errors == 0
    assert c.bound == pytest.approx(0.0796, abs=1e-4)
    full = select_threshold_risk_controlled(scores, errors, grid, alpha=0.10, delta=0.05)
    assert full.tau < c.tau  # Bonferroni is stricter


def _scores_from_table(taus, n, e):
    """Calibration scores whose counts at each tau match a (tau, n, e) table exactly."""
    scores, errors = [], []
    prev_n, prev_e = 0, 0
    for t, n_i, e_i in sorted(zip(taus, n, e), reverse=True):
        k, ke = n_i - prev_n, e_i - prev_e
        scores += [t] * k
        errors += [True] * ke + [False] * (k - ke)
        prev_n, prev_e = n_i, e_i
    return np.array(scores), np.array(errors)


def test_handset_concepts_table_picks_080():
    # concepts §4: observed-risk rule picks 0.80, risk-controlled 0.85
    taus = CONCEPTS_TABLE["taus"]
    scores, errors = _scores_from_table(taus, CONCEPTS_TABLE["n"], CONCEPTS_TABLE["e"])
    assert select_threshold_handset(scores, errors, taus, alpha=0.10).tau == 0.80
    assert select_threshold_risk_controlled(scores, errors, taus, alpha=0.10).tau == 0.85


def test_handset_stops_at_first_failure_by_default():
    # strict -> loose observed risk: 0.9 -> 0/30, 0.8 -> 5/40 (fail), 0.7 -> 5/80 (pass)
    scores = [0.9] * 30 + [0.8] * 10 + [0.7] * 40
    errors = [False] * 30 + [True] * 5 + [False] * 5 + [False] * 40
    grid = [0.9, 0.8, 0.7]
    c = select_threshold_handset(scores, errors, grid, alpha=0.10)
    assert c.tau == 0.9 and c.n_answered == 30
    # v2 behaviour as a sensitivity option: continues past the failure to 0.7
    c2 = select_threshold_handset(scores, errors, grid, alpha=0.10, no_early_stop=True)
    assert c2.tau == 0.7 and c2.n_answered == 80 and c2.n_errors == 5


def test_handset_uses_same_n_min_start():
    # 1/1 answered at 0.95 (observed risk 100%) is below n_min = 29 and must be skipped
    scores = [0.95] + [0.9] * 40
    errors = [True] + [False] * 40
    c = select_threshold_handset(scores, errors, [0.95, 0.9], alpha=0.10)
    assert c.tau == 0.9 and c.n_answered == 41 and c.n_errors == 1


def test_handset_brute_force_no_early_stop():
    rng = np.random.default_rng(0)
    scores = rng.integers(0, 20, 300) / 20.0  # many ties
    errors = rng.random(300) < 0.3
    grid = np.linspace(-0.1, 1.1, 37)
    c = select_threshold_handset(scores, errors, grid, alpha=0.30, no_early_stop=True)
    n_bf = (scores >= c.tau).sum()
    assert c.n_answered == n_bf and c.n_errors == (errors & (scores >= c.tau)).sum()
    assert not any((scores >= t).sum() > n_bf and (errors & (scores >= t)).sum() / (scores >= t).sum() <= 0.30
                   for t in grid)


def test_sgr_binary_search_concepts_table():
    # m = 5 -> ceil(log2 5) = 3 steps allowed, delta' = 0.05/3.
    # path (mid rounded up): 0.80 (15/220, U ≈ 0.107) fail -> 0.85 (6/180, U ≈ 0.072) pass -> done
    taus = CONCEPTS_TABLE["taus"]
    scores, errors = _scores_from_table(taus, CONCEPTS_TABLE["n"], CONCEPTS_TABLE["e"])
    c = select_threshold_sgr(scores, errors, taus, alpha=0.10, delta=0.05)
    assert c.delta_adj == pytest.approx(0.05 / 3)
    assert c.tau == 0.85
    assert c.bound == pytest.approx(clopper_pearson_upper(6, 180, 0.05 / 3))


@pytest.mark.parametrize("m", [2, 4, 8, 64, 100, 128])
def test_sgr_reaches_loosest_point(m):
    # every grid point passes -> SGR must pick the loosest within ceil(log2 m) steps
    scores = np.linspace(0, 1, 500)
    grid = np.linspace(0, 1, m)
    c = select_threshold_sgr(scores, np.zeros(500, bool), grid, alpha=0.10)
    assert c.tau == 0.0 and c.n_answered == 500


@pytest.mark.parametrize("m", [4, 7, 8, 16])
def test_sgr_matches_exhaustive_on_monotone_bounds(m):
    # errors only at low scores -> U is monotone along the grid; SGR = loosest passing point
    scores = np.linspace(0, 1, 400)
    errors = scores < 0.3
    grid = np.linspace(0, 1, m)
    c = select_threshold_sgr(scores, errors, grid, alpha=0.10)
    k = max(1, int(np.ceil(np.log2(m))))
    passing = [t for t in grid
               if (scores >= t).sum() and clopper_pearson_upper(int((errors & (scores >= t)).sum()),
                                                                 int((scores >= t).sum()), 0.05 / k) <= 0.10]
    assert c.tau == min(passing)


def test_sgr_nothing_passes():
    scores = np.linspace(0, 1, 100)
    errors = np.ones(100, bool)
    assert not select_threshold_sgr(scores, errors, np.linspace(0, 1, 16), alpha=0.10).certified


def test_threshold_grid_from_scores():
    grid = threshold_grid_from_scores(np.arange(101) / 100.0, n_points=11)
    np.testing.assert_allclose(grid[:-1], np.linspace(1.0, 0.0, 11))
    assert grid[-1] == -np.inf  # v2.2: loosest point answers everything
    assert np.all(np.diff(grid) < 0)  # strict -> loose
    # ties collapse
    assert threshold_grid_from_scores([0.5] * 50 + [0.7] * 50, n_points=100, append_neg_inf=False).tolist() == [0.7, 0.5]


def test_neg_inf_grid_point_answers_everything():
    # all calibration scores lie below the archive grid; only -inf can answer them
    scores = np.full(100, -5.0)
    grid = threshold_grid_from_scores(np.linspace(0, 1, 50), n_points=10)
    c = select_threshold_risk_controlled(scores, np.zeros(100, bool), grid, alpha=0.10)
    assert c.tau == -np.inf and c.n_answered == 100
    with pytest.raises(ValueError):
        select_threshold_risk_controlled(scores, np.zeros(100, bool), [np.inf, 0.5], alpha=0.10)


def test_coverage_start_n():
    assert coverage_start_n(600, 0.30) == 180
    assert coverage_start_n(10, 0.30) == 3
    assert coverage_start_n(7, 0.0) == 0


def test_min_coverage_start_skips_strict_points():
    # 200 queries; 0.9 -> 1 error in 30 answered (U fails at alpha 0.10), 0.5 -> 1/100, 0.1 -> 5/200
    scores = [0.9] * 30 + [0.5] * 70 + [0.1] * 100
    errors = [True] + [False] * 29 + [False] * 70 + [True] * 4 + [False] * 96
    grid = [0.9, 0.5, 0.1]
    plain = select_threshold_risk_controlled(scores, errors, grid, alpha=0.10)
    assert not plain.certified  # n_min start: tested at 0.9 (n = 30 >= 29), fails, stops
    started = select_threshold_risk_controlled(scores, errors, grid, alpha=0.10, min_coverage_start=0.30)
    # coverage start = 60 answered: 0.9 (30) skipped, 0.5 (1/100, U ≈ 0.046) and 0.1 (5/200, U ≈ 0.052) pass
    assert started.tau == 0.1 and started.n_answered == 200 and started.n_errors == 5
    hs = select_threshold_handset(scores, errors, grid, alpha=0.10, min_coverage_start=0.30)
    assert hs.tau == 0.1
    # the no-early-stop variant keeps the same start (v2.2)
    hs2 = select_threshold_handset(scores, errors, grid, alpha=0.10, min_coverage_start=0.30, no_early_stop=True)
    assert hs2.tau == 0.1


def test_non_finite_scores_rejected():
    with pytest.raises(ValueError):
        auroc([np.nan, 0.5], [0.4])
    with pytest.raises(ValueError):
        select_threshold_risk_controlled([np.inf, 0.5], [False, True], [0.5], alpha=0.1)


# --- §6 required check: simulation of the guarantee (methodology v2.2) --------
def _simulate(rule, alpha, vote_err=0.0, runs=300, **kw):
    return simulate_guarantee(rule, alpha, vote_err=vote_err, runs=runs, **kw)


def test_simulation_auroc_is_095():
    from scipy.stats import norm

    rng = np.random.default_rng(0)
    d = np.sqrt(2) * norm.ppf(0.95)
    assert auroc(rng.normal(d, 1, 4000), rng.normal(0, 1, 4000)) == pytest.approx(0.95, abs=0.01)


@pytest.mark.parametrize("alpha", [0.10, 0.20])
def test_simulation_guarantee_and_coverage(alpha):
    # AUROC 0.95, no wrong votes: guarantee holds and coverage is close to the oracle
    viol, cov = _simulate(select_threshold_risk_controlled, alpha)
    assert viol <= 0.05                           # P(test risk > alpha) <= delta
    assert cov > (0.55 if alpha == 0.10 else 0.70)


@pytest.mark.parametrize("alpha", [0.10, 0.20])
def test_simulation_guarantee_with_wrong_votes(alpha):
    # 3% wrong votes among matches: the guarantee still holds ...
    viol, cov = _simulate(select_threshold_risk_controlled, alpha, vote_err=0.03)
    assert viol <= 0.05
    # ... but the n_min start (0 errors needed in ~29 answers at alpha 0.10) costs coverage:
    # documented limitation, open question in reports/M0_environment.md
    assert cov > 0.05


def test_simulation_later_start_keeps_guarantee():
    # absolute label-free start at n >= 200 (M0 Q5): guarantee holds, coverage recovers
    viol, cov = _simulate(select_threshold_risk_controlled, 0.10, vote_err=0.03, n_start=200)
    viol_def, cov_def = _simulate(select_threshold_risk_controlled, 0.10, vote_err=0.03)
    assert viol <= 0.05 and cov > cov_def + 0.2


@pytest.mark.parametrize("alpha", [0.05, 0.10, 0.20])
@pytest.mark.parametrize("vote_err", [0.0, 0.03])
def test_simulation_v22_coverage_start(alpha, vote_err):
    # main rule (v2.2 §6): start at >= 30% calibration coverage and n >= n_min; guarantee in every cell
    viol, cov = _simulate(select_threshold_risk_controlled, alpha, vote_err=vote_err, min_coverage_start=0.30)
    assert viol <= 0.05
    if alpha >= 0.10:
        assert cov > 0.40


def test_simulation_sgr_guarantee():
    viol, cov = _simulate(select_threshold_sgr, 0.10, vote_err=0.03)
    assert viol <= 0.05 and cov > 0.05


def test_simulation_handset_has_no_guarantee():
    # same scan with observed risk instead of the bound: violations far above delta
    viol, _ = _simulate(select_threshold_handset, 0.10, runs=200)
    assert viol > 0.2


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


# --- Weighted AUROC / risk–coverage (v2.5 post hoc: diagnosis- and prevalence-standardised) ----------------
def test_auroc_weighted_unit_weights_match_auroc():
    m, u = [0.9, 0.8, 0.6, 0.7], [0.7, 0.5, 0.4]
    assert auroc_weighted(m, u, np.ones(4), np.ones(3)) == pytest.approx(auroc(m, u))


def test_auroc_weighted_integer_weights_equal_repetition():
    m, u = np.array([0.9, 0.8, 0.6]), np.array([0.7, 0.5, 0.4, 0.8])
    w, v = np.array([2, 0, 3]), np.array([1, 2, 0, 1])
    assert auroc_weighted(m, u, w, v) == pytest.approx(auroc(np.repeat(m, w), np.repeat(u, v)))


def test_auroc_weighted_hand_example():
    # match 0.9 (w=1), 0.6 (w=3); no-match 0.7 (v=1), 0.6 (v=1): pairs 0.9>both (1*2), 0.6<0.7 (0), 0.6=0.6 (3*0.5)
    assert auroc_weighted([0.9, 0.6], [0.7, 0.6], [1, 3], [1, 1]) == pytest.approx((2 + 1.5) / (4 * 2))
    assert math.isnan(auroc_weighted([0.9], [0.1], [0.0], [1.0]))


def test_risk_coverage_weighted():
    cov, risk = risk_coverage_weighted([0.9, 0.8, 0.7, 0.6], [False, True, False, True], [1, 1, 1, 1])
    rc = risk_coverage([0.9, 0.8, 0.7, 0.6], [False, True, False, True])
    np.testing.assert_allclose(cov, rc.coverage)
    np.testing.assert_allclose(risk, rc.risk)
    # error weighted x3: coverage 1/6, 4/6, 5/6, 1; risk 0, 3/4, 3/5, 4/6
    cov, risk = risk_coverage_weighted([0.9, 0.8, 0.7, 0.6], [False, True, False, True], [1, 3, 1, 1])
    np.testing.assert_allclose(cov, [1 / 6, 4 / 6, 5 / 6, 1.0])
    np.testing.assert_allclose(risk, [0.0, 0.75, 0.6, 4 / 6])
    cov, risk = risk_coverage_weighted([0.9, 0.9, 0.5], [False, True, True], [1, 2, 1])   # ties grouped
    np.testing.assert_allclose(cov, [0.75, 1.0])
    np.testing.assert_allclose(risk, [2 / 3, 0.75])


def test_holm_adjust_hand_computed():
    from refusal.metrics import holm_adjust
    # sorted 0.01, 0.02, 0.04, 0.30 -> 4*0.01, 3*0.02, max(0.06, 2*0.04), max(0.08, 1*0.30)
    got = holm_adjust([0.04, 0.01, 0.30, 0.02])
    np.testing.assert_allclose(got, [0.08, 0.04, 0.30, 0.06])
    np.testing.assert_allclose(holm_adjust([0.5, 0.6]), [1.0, 1.0])     # capped at 1, monotone
    got = holm_adjust([np.nan, 0.01, 0.03])                              # NaN not counted in the family
    assert np.isnan(got[0])
    np.testing.assert_allclose(got[1:], [0.02, 0.03])


def test_bootstrap_p_two_sided_hand_computed():
    from refusal.metrics import bootstrap_p_two_sided
    # 9 replicates, 1 <= 0, 8 >= 0: p = 2 * (1 + 1) / 10 = 0.4
    assert bootstrap_p_two_sided([-1, 1, 2, 3, 4, 5, 6, 7, 8]) == pytest.approx(0.4)
    assert bootstrap_p_two_sided(np.ones(99)) == pytest.approx(2 / 100)    # all positive: smallest possible p
    assert bootstrap_p_two_sided([-1, 1]) == 1.0
    assert np.isnan(bootstrap_p_two_sided([np.nan]))


def test_auroc_weighted_many_equals_rowwise():
    from refusal.metrics import auroc_weighted, auroc_weighted_many
    rng = np.random.default_rng(0)
    m, u = np.round(rng.normal(1, 1, 40), 1), np.round(rng.normal(0, 1, 30), 1)      # rounding makes ties
    W, V = rng.poisson(1.0, (25, 40)).astype(float), rng.poisson(1.0, (25, 30)).astype(float)
    V[3] = 0                                                                          # zero weight -> NaN
    got = auroc_weighted_many(m, u, W, V)
    exp = np.array([auroc_weighted(m, u, W[b], V[b]) for b in range(25)])
    np.testing.assert_allclose(got, exp, equal_nan=True)
    assert np.isnan(got[3])
    # unit weights: the plain AUROC of the methodology example (8/9)
    assert auroc_weighted_many([0.9, 0.8, 0.6], [0.7, 0.5, 0.4], np.ones((1, 3)), np.ones((1, 3)))[0] == pytest.approx(8 / 9)


def test_aurc_weighted_many_equals_unweighted_and_repeated_rows():
    # M7 (v2.10): weighted AURC for the bootstrap replicates
    from refusal.metrics import aurc_weighted_many
    rng = np.random.default_rng(5)
    s = np.round(rng.random(40), 1)                     # many ties
    e = rng.random(40) < 0.3
    assert aurc_weighted_many(s, e, np.ones((1, 40)))[0] == pytest.approx(risk_coverage(s, e).aurc)
    W = rng.poisson(1.0, size=(6, 40))
    got = aurc_weighted_many(s, e, W)
    for b in range(6):
        idx = np.repeat(np.arange(40), W[b])
        assert got[b] == pytest.approx(risk_coverage(s[idx], e[idx]).aurc)
    assert np.isnan(aurc_weighted_many(s, e, np.zeros((1, 40)))[0])
    # hand example: scores 0.9 0.8 0.8 0.1, errors F T F T -> risks per position 0, 1/3, 1/3, 1/2 -> AURC 7/24
    assert aurc_weighted_many([0.9, 0.8, 0.8, 0.1], [False, True, False, True], np.ones((1, 4)))[0] == pytest.approx(7 / 24)
