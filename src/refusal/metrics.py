"""Metrics and threshold-selection rules (methodology §4, §6, §12).

Conventions used throughout:
- A refusal score is a *confidence*: higher = more likely an adequate match.
- A query is **answered** when ``score >= tau``; otherwise it is refused.
- "Strict" means a high tau (few answers), "loose" a low tau (many answers).
- ``errors[i]`` is True when query i *would be* an error if answered
  (match query with a wrong top-5 vote, or any no-match query; methodology §4).
  It never enters a refusal score, only these evaluation/calibration counts.
- "No threshold passes" is returned as ``tau = +inf`` (refuse everything).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy import stats

ArrayLike = np.ndarray | list[float] | list[bool]


def _finite(x: ArrayLike, name: str) -> np.ndarray:
    a = np.asarray(x, dtype=float)
    if not np.all(np.isfinite(a)):
        raise ValueError(f"{name} contain NaN or inf")
    return a


# ---------------------------------------------------------------------------
# Upper bound (methodology §6 step 4)
# ---------------------------------------------------------------------------
def clopper_pearson_upper(e: int, n: int, delta: float) -> float:
    """One-sided (1 - delta) Clopper–Pearson upper bound on a binomial rate.

    ``beta.ppf(1 - delta, e + 1, n - e)``; 1.0 when n == 0 or e == n.
    """
    if n < 0 or e < 0 or e > n:
        raise ValueError(f"need 0 <= e <= n, got e={e}, n={n}")
    if not 0.0 < delta < 1.0:
        raise ValueError(f"delta must be in (0, 1), got {delta}")
    if n == 0 or e == n:
        return 1.0
    return float(stats.beta.ppf(1.0 - delta, e + 1, n - e))


def min_n_certifiable(alpha: float, delta: float) -> int:
    """Smallest n for which 0 errors in n gives a CP upper bound <= alpha.

    With 0 errors U = 1 - delta**(1/n), so U <= alpha  <=>  n >= ln(delta)/ln(1-alpha).
    """
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must be in (0, 1), got {alpha}")
    n = math.ceil(math.log(delta) / math.log(1.0 - alpha) - 1e-12)
    # guard against floating-point edge cases
    while clopper_pearson_upper(0, n, delta) > alpha:
        n += 1
    while n > 1 and clopper_pearson_upper(0, n - 1, delta) <= alpha:
        n -= 1
    return n


# ---------------------------------------------------------------------------
# Level-1 metrics: score quality over all thresholds (methodology §12)
# ---------------------------------------------------------------------------
def auroc(match_scores: ArrayLike, nomatch_scores: ArrayLike) -> float:
    """P(match score > no-match score), ties counting one half (methodology §12)."""
    m = _finite(match_scores, "match_scores")
    u = _finite(nomatch_scores, "nomatch_scores")
    if m.size == 0 or u.size == 0:
        raise ValueError("need at least one match and one no-match score")
    # Mann–Whitney U via mid-ranks: exact pairwise count with ties = 1/2.
    ranks = stats.rankdata(np.concatenate([m, u]))
    u_stat = ranks[: m.size].sum() - m.size * (m.size + 1) / 2.0
    return float(u_stat / (m.size * u.size))


@dataclass(frozen=True)
class RiskCoverage:
    thresholds: np.ndarray  # unique scores, strict -> loose
    coverage: np.ndarray    # answered / all at each threshold
    risk: np.ndarray        # errors among answered / answered at each threshold
    n_answered: np.ndarray
    n_errors: np.ndarray
    aurc: float


def _counts_at_unique_thresholds(scores: np.ndarray, errors: np.ndarray):
    """(n_answered, n_errors) for every unique score used as tau, strict -> loose."""
    order = np.argsort(-scores, kind="mergesort")
    s, e = scores[order], errors[order].astype(int)
    cum_n = np.arange(1, s.size + 1)
    cum_e = np.cumsum(e)
    # last position of each tie group (answered set for tau = that score is ">= tau")
    last = np.r_[np.nonzero(np.diff(s))[0], s.size - 1]
    return s[last], cum_n[last], cum_e[last], cum_n, cum_e, s


def risk_coverage(scores: ArrayLike, errors: ArrayLike) -> RiskCoverage:
    """Risk–coverage curve and AURC (methodology §12; Zenk 2024, Jürgens 2026).

    AURC = mean selective risk over coverage levels k/N, k = 1..N; queries tied
    in score are answered together, so every k inside a tie group takes the
    group's risk.
    """
    s = _finite(scores, "scores")
    err = np.asarray(errors, dtype=bool)
    if s.shape != err.shape or s.size == 0:
        raise ValueError("scores and errors must be non-empty and the same shape")
    taus, n_ans, n_err, cum_n, cum_e, s_sorted = _counts_at_unique_thresholds(s, err)
    # per-position risk using the tie group's final counts
    group_end = np.searchsorted(-s_sorted, -s_sorted, side="right") - 1
    risk_per_k = cum_e[group_end] / cum_n[group_end]
    return RiskCoverage(
        thresholds=taus,
        coverage=n_ans / s.size,
        risk=n_err / n_ans,
        n_answered=n_ans,
        n_errors=n_err,
        aurc=float(risk_per_k.mean()),
    )


def fnir_at_fpir(
    match_scores: ArrayLike,
    match_vote_correct: ArrayLike,
    nomatch_scores: ArrayLike,
    fpir: float,
) -> tuple[float, float, float]:
    """FNIR at a target FPIR, oracle threshold set on the no-match scores (§12).

    The threshold is the loosest one that lets at most floor(fpir * N_nomatch)
    no-match queries through. FNIR counts match queries that are refused **or**
    answered with a wrong vote. Returns (fnir, tau, achieved_fpir).
    """
    m = _finite(match_scores, "match_scores")
    ok = np.asarray(match_vote_correct, dtype=bool)
    u = np.sort(_finite(nomatch_scores, "nomatch_scores"))[::-1]
    if m.shape != ok.shape or m.size == 0 or u.size == 0:
        raise ValueError("need non-empty match scores/correctness of equal shape and no-match scores")
    k = int(math.floor(fpir * u.size + 1e-12))
    if k >= u.size:
        tau = -math.inf
    else:
        # answered iff score >= tau, so tau sits just above the (k+1)-th highest no-match score
        tau = float(np.nextafter(u[k], math.inf))
    achieved = float(np.mean(u >= tau))
    answered = m >= tau
    fnir = float(np.mean(~(answered & ok)))
    return fnir, tau, achieved


# ---------------------------------------------------------------------------
# Threshold selection on calibration data (methodology §6)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ThresholdChoice:
    tau: float            # +inf when nothing passes (refuse everything)
    n_answered: int
    n_errors: int
    bound: float          # CP upper bound (risk-controlled) or observed risk (hand-set); 1.0 if nothing passes
    delta_adj: float | None
    n_candidates: int


def _candidate_counts(scores, errors, thresholds):
    s = _finite(scores, "scores")
    err = np.asarray(errors, dtype=bool)
    if s.shape != err.shape or s.size == 0:
        raise ValueError("scores and errors must be non-empty and the same shape")
    if thresholds is None:
        taus = np.unique(s)[::-1]
    else:
        taus = np.unique(_finite(thresholds, "thresholds"))[::-1]
    # answered at tau = #{s >= tau}; count via sorted scores instead of one pass per tau
    order = np.argsort(s, kind="mergesort")
    s_sorted, cum_e = s[order], np.r_[0, np.cumsum(err[order])]
    first = np.searchsorted(s_sorted, taus, side="left")
    n = s.size - first
    e = cum_e[-1] - cum_e[first]
    return taus, n.astype(int), e.astype(int)  # strict -> loose


def select_threshold_from_counts(
    taus: ArrayLike,
    n_answered: ArrayLike,
    n_errors: ArrayLike,
    alpha: float,
    delta_adj: float,
    skip_uncertifiable: bool = True,
) -> ThresholdChoice:
    """Risk-controlled rule on precomputed counts (methodology §6 step 5).

    Candidates are scanned strict -> loose; the loosest tau with U <= alpha is
    kept and the scan stops at the first failure. Candidates with too few
    answers to ever be certified (n < min_n_certifiable) are skipped instead of
    counting as failures; otherwise the strictest candidate (n ≈ 1) would always
    fail and no threshold could ever be chosen.
    """
    taus = np.asarray(taus, dtype=float)
    n_arr = np.asarray(n_answered, dtype=int)
    e_arr = np.asarray(n_errors, dtype=int)
    order = np.argsort(-taus, kind="mergesort")
    n_min = min_n_certifiable(alpha, delta_adj) if skip_uncertifiable else 0
    best = ThresholdChoice(math.inf, 0, 0, 1.0, delta_adj, int(taus.size))
    for i in order:
        n_i, e_i = int(n_arr[i]), int(e_arr[i])
        if n_i < n_min:
            continue
        u = clopper_pearson_upper(e_i, n_i, delta_adj)
        if u > alpha:
            break
        best = ThresholdChoice(float(taus[i]), n_i, e_i, u, delta_adj, int(taus.size))
    return best


def select_threshold_risk_controlled(
    scores: ArrayLike,
    errors: ArrayLike,
    alpha: float,
    delta: float,
    thresholds: ArrayLike | None = None,
    correction: str = "bonferroni",
) -> ThresholdChoice:
    """Risk-controlled threshold (methodology §6, SGR-style).

    ``correction``: "bonferroni" uses delta' = delta / K for K candidate
    thresholds (methodology §6 step 4: "delta' adjusted for the number of
    thresholds tried"); "none" uses delta' = delta. Candidates default to all
    unique calibration scores; pass a fixed grid to keep K small.
    """
    taus, n, e = _candidate_counts(scores, errors, thresholds)
    if correction == "bonferroni":
        delta_adj = delta / taus.size
    elif correction == "none":
        delta_adj = delta
    else:
        raise ValueError(f"unknown correction {correction!r}")
    return select_threshold_from_counts(taus, n, e, alpha, delta_adj)


def select_threshold_handset(
    scores: ArrayLike,
    errors: ArrayLike,
    alpha: float,
    thresholds: ArrayLike | None = None,
) -> ThresholdChoice:
    """Hand-set rule: loosest tau whose observed calibration risk <= alpha (§6).

    No upper bound and no promise; every candidate is checked (no early stop).
    """
    taus, n, e = _candidate_counts(scores, errors, thresholds)
    best = ThresholdChoice(math.inf, 0, 0, 1.0, None, int(taus.size))
    for t, n_i, e_i in zip(taus, n, e):  # strict -> loose
        if n_i > 0 and e_i / n_i <= alpha:
            best = ThresholdChoice(float(t), int(n_i), int(e_i), e_i / n_i, None, int(taus.size))
    return best
