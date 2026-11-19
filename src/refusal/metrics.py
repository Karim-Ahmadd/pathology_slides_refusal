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
# Upper bound (methodology §6 step 5)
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


def clopper_pearson_interval(k: int, n: int, level: float = 0.95) -> tuple[float, float]:
    """Two-sided Clopper–Pearson interval for k successes in n (reporting only; NaN when n == 0)."""
    if n == 0:
        return float("nan"), float("nan")
    a = (1 - level) / 2
    lo = float(stats.beta.ppf(a, k, n - k + 1)) if k > 0 else 0.0
    hi = float(stats.beta.ppf(1 - a, k + 1, n - k)) if k < n else 1.0
    return lo, hi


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


def auroc_weighted(match_scores: ArrayLike, nomatch_scores: ArrayLike, match_weights: ArrayLike,
                   nomatch_weights: ArrayLike) -> float:
    """AUROC with non-negative query weights: sum_ij w_i v_j ([m_i > u_j] + ½[m_i = u_j]) / (sum w · sum v).

    Integer weights give the AUROC of the data with each query repeated (patient bootstrap); real weights give a
    reweighted query mix (v2.5 diagnosis-standardised ΔAUROC). NaN if a side has zero total weight.
    """
    m = _finite(match_scores, "match_scores")
    u = _finite(nomatch_scores, "nomatch_scores")
    w = np.asarray(match_weights, dtype=float)
    v = np.asarray(nomatch_weights, dtype=float)
    if w.shape != m.shape or v.shape != u.shape or np.any(w < 0) or np.any(v < 0):
        raise ValueError("weights must be non-negative and match the scores")
    sw, sv = w.sum(), v.sum()
    if sw == 0 or sv == 0:
        return float("nan")
    order = np.argsort(u, kind="mergesort")
    us, cv = u[order], np.r_[0.0, np.cumsum(v[order])]
    below = cv[np.searchsorted(us, m, side="left")]           # weight of no-match scores < m_i
    tied = cv[np.searchsorted(us, m, side="right")] - below    # weight of no-match scores == m_i
    return float(np.sum(w * (below + 0.5 * tied)) / (sw * sv))


def auroc_weighted_many(match_scores: ArrayLike, nomatch_scores: ArrayLike, match_weights: np.ndarray,
                        nomatch_weights: np.ndarray) -> np.ndarray:
    """``auroc_weighted`` for many weight vectors at once (one row per bootstrap replicate; v2.9 pooled cluster
    bootstrap). ``match_weights``: (B, n_match), ``nomatch_weights``: (B, n_nomatch). NaN where a side has zero weight."""
    m = _finite(match_scores, "match_scores")
    u = _finite(nomatch_scores, "nomatch_scores")
    w = np.atleast_2d(np.asarray(match_weights, dtype=float))
    v = np.atleast_2d(np.asarray(nomatch_weights, dtype=float))
    if w.shape[1] != m.size or v.shape[1] != u.size or w.shape[0] != v.shape[0] or (w < 0).any() or (v < 0).any():
        raise ValueError("weights must be non-negative, (B, n) and match the scores")
    order = np.argsort(u, kind="mergesort")
    us = u[order]
    cv = np.concatenate([np.zeros((v.shape[0], 1)), np.cumsum(v[:, order], axis=1)], axis=1)
    lo, hi = np.searchsorted(us, m, side="left"), np.searchsorted(us, m, side="right")
    below, tied = cv[:, lo], cv[:, hi] - cv[:, lo]
    den = w.sum(axis=1) * v.sum(axis=1)
    num = np.sum(w * (below + 0.5 * tied), axis=1)
    return np.divide(num, den, out=np.full(den.shape, np.nan), where=den > 0)


def aurc_weighted_many(scores: ArrayLike, errors: ArrayLike, weights: np.ndarray) -> np.ndarray:
    """AURC (§12, as ``risk_coverage``) for many non-negative weight vectors at once (one row per bootstrap replicate;
    M7 v2.10 decision rule). Each query's weight is spread over its coverage positions, and every position takes the
    risk of its tie group:  AURC_w = Σ_i w_i · risk(group of i) / Σ_i w_i, risk(group) = weighted errors / weight
    answered at that group's threshold. All weights 1 give ``risk_coverage(...).aurc``; integer weights give the AURC
    of the data with each query repeated. ``weights``: (B, n). NaN where the total weight is 0."""
    s = _finite(scores, "scores")
    err = np.asarray(errors, dtype=bool)
    w = np.atleast_2d(np.asarray(weights, dtype=float))
    if s.shape != err.shape or s.size == 0 or w.shape[1] != s.size or (w < 0).any():
        raise ValueError("scores, errors must be non-empty and the same shape; weights (B, n), non-negative")
    order = np.argsort(-s, kind="mergesort")
    ss, ws, es = s[order], w[:, order], err[order]
    group_end = np.searchsorted(-ss, -ss, side="right") - 1        # last position of each query's tie group
    cw, ce = np.cumsum(ws, axis=1), np.cumsum(ws * es, axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        risk = np.nan_to_num(ce[:, group_end] / cw[:, group_end])  # 0/0 only where every weight so far is 0
    tot = ws.sum(axis=1)
    return np.divide((ws * risk).sum(axis=1), tot, out=np.full(tot.shape, np.nan), where=tot > 0)


def risk_coverage_weighted(scores: ArrayLike, errors: ArrayLike, weights: ArrayLike) -> tuple[np.ndarray, np.ndarray]:
    """(coverage, risk) at every unique score used as tau (strict -> loose), with query weights.

    coverage = answered weight / total weight; risk = error weight among answered / answered weight. With all
    weights 1 this equals ``risk_coverage(...).coverage / .risk``. Used for the prevalence-standardised
    risk–coverage curves (v2.5 §13): unseen-site queries reweighted to the seen-site no-match share.
    """
    s = _finite(scores, "scores")
    err = np.asarray(errors, dtype=bool)
    w = np.asarray(weights, dtype=float)
    if s.shape != err.shape or s.shape != w.shape or s.size == 0 or np.any(w < 0) or w.sum() == 0:
        raise ValueError("scores, errors and weights must be non-empty, the same shape, weights >= 0")
    order = np.argsort(-s, kind="mergesort")
    ss, cw, ce = s[order], np.cumsum(w[order]), np.cumsum(w[order] * err[order])
    last = np.r_[np.nonzero(np.diff(ss))[0], ss.size - 1]
    with np.errstate(invalid="ignore", divide="ignore"):
        return cw[last] / cw[-1], ce[last] / cw[last]


def fpr_at_tpr(match_scores: ArrayLike, nomatch_scores: ArrayLike, tpr: float = 0.95) -> float:
    """Share of no-match queries answered at the strictest tau that answers >= ``tpr`` of match queries (§12)."""
    m = np.sort(_finite(match_scores, "match_scores"))[::-1]
    u = _finite(nomatch_scores, "nomatch_scores")
    if m.size == 0 or u.size == 0:
        raise ValueError("need at least one match and one no-match score")
    tau = m[math.ceil(tpr * m.size - 1e-12) - 1]
    return float(np.mean(u >= tau))


def macro_f1(y_true: ArrayLike, y_pred: ArrayLike, labels: str = "union") -> float:
    """Unweighted mean F1 over diagnoses (closed-set check, §12).

    ``labels="union"``: diagnoses present in y_true or y_pred (M2/M2b definition). ``labels="true"``: diagnoses
    present in y_true only (M4a): a query set that covers only some archive diagnoses (Group B hospitals) is not
    penalised by an F1 of 0 for every other diagnosis a wrong vote happens to name; wrong votes still lower the
    recall of the true diagnosis. Use "true" to compare query sets with different diagnosis mixes.
    """
    t, p = np.asarray(y_true), np.asarray(y_pred)
    if t.shape != p.shape or t.size == 0:
        raise ValueError("y_true and y_pred must be non-empty and the same shape")
    if labels not in ("union", "true"):
        raise ValueError(f"labels must be 'union' or 'true', not {labels!r}")
    f1 = []
    for c in (np.union1d(t, p) if labels == "union" else np.unique(t)):
        tp = np.sum((t == c) & (p == c))
        denom = np.sum(t == c) + np.sum(p == c)
        f1.append(2 * tp / denom)
    return float(np.mean(f1))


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
# Threshold selection on calibration data (methodology §6, v2.2)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ThresholdChoice:
    tau: float            # +inf when nothing passes (refuse everything: "not certifiable at this alpha")
    n_answered: int
    n_errors: int
    bound: float          # CP upper bound (risk-controlled/SGR) or observed risk (hand-set); 1.0 if nothing passes
    delta_adj: float | None
    n_candidates: int

    @property
    def certified(self) -> bool:
        return math.isfinite(self.tau)


def threshold_grid_from_scores(
    unlabelled_scores: ArrayLike, n_points: int = 100, append_neg_inf: bool = True
) -> np.ndarray:
    """Label-free threshold grid, strict -> loose (methodology §6 step 2).

    ``n_points`` quantiles (0 .. 1) of scores that carry no calibration labels,
    e.g. the archive's leave-one-patient-out refusal scores. Duplicate quantiles
    (ties) are dropped, so the grid can be shorter. v2.2: -inf is appended as the
    loosest point (answer everything), because no-match queries can score below
    every archive score.
    """
    s = _finite(unlabelled_scores, "unlabelled_scores")
    if s.size == 0 or n_points < 2:
        raise ValueError("need scores and n_points >= 2")
    q = np.unique(np.quantile(s, np.linspace(0.0, 1.0, n_points)))[::-1]
    return np.r_[q, -math.inf] if append_neg_inf else q


def _grid(thresholds: ArrayLike) -> np.ndarray:
    """Unique grid points strict -> loose; -inf (answer everything) is allowed, NaN/+inf are not."""
    t = np.asarray(thresholds, dtype=float)
    if np.isnan(t).any() or np.isposinf(t).any():
        raise ValueError("thresholds contain NaN or +inf")
    return np.unique(t)[::-1]


def coverage_start_n(n_total: int, min_coverage_start: float) -> int:
    """Smallest n answered with coverage n / n_total >= min_coverage_start (§6 step 4, v2.2).

    Counted from calibration scores only (no labels), so it is fixed before any error is seen.
    """
    if not 0.0 <= min_coverage_start <= 1.0:
        raise ValueError(f"min_coverage_start must be in [0, 1], got {min_coverage_start}")
    return math.ceil(min_coverage_start * n_total - 1e-9)


def _grid_counts(scores, errors, thresholds):
    """(taus strict -> loose, n answered, e errors) at each grid point."""
    s = _finite(scores, "scores")
    err = np.asarray(errors, dtype=bool)
    if s.shape != err.shape or s.size == 0:
        raise ValueError("scores and errors must be non-empty and the same shape")
    taus = _grid(thresholds)
    if taus.size == 0:
        raise ValueError("empty threshold grid")
    # answered at tau = #{s >= tau}; count via sorted scores instead of one pass per tau
    order = np.argsort(s, kind="mergesort")
    s_sorted, cum_e = s[order], np.r_[0, np.cumsum(err[order])]
    first = np.searchsorted(s_sorted, taus, side="left")
    n = s.size - first
    e = cum_e[-1] - cum_e[first]
    return taus, n.astype(int), e.astype(int)


def _fixed_sequence_scan(taus, n_answered, n_errors, alpha, n_min, stat, delta_adj, early_stop=True):
    """Strict -> loose scan (methodology §6 steps 4–6).

    Grid points with n < n_min (the start: max of n_min and the coverage start)
    are skipped; from there on the loosest tau with
    stat(e, n) <= alpha is kept and, with ``early_stop``, the scan stops at the
    first failure.
    """
    taus = np.asarray(taus, dtype=float)
    n_arr = np.asarray(n_answered, dtype=int)
    e_arr = np.asarray(n_errors, dtype=int)
    best = ThresholdChoice(math.inf, 0, 0, 1.0, delta_adj, int(taus.size))
    for i in np.argsort(-taus, kind="mergesort"):
        n_i, e_i = int(n_arr[i]), int(e_arr[i])
        if n_i == 0 or n_i < n_min:
            continue
        value = stat(e_i, n_i)
        if value > alpha:
            if early_stop:
                break
            continue
        best = ThresholdChoice(float(taus[i]), n_i, e_i, value, delta_adj, int(taus.size))
    return best


def _observed_risk(e: int, n: int) -> float:
    return e / n


def select_threshold_from_counts(
    taus: ArrayLike,
    n_answered: ArrayLike,
    n_errors: ArrayLike,
    alpha: float,
    delta_adj: float,
    skip_uncertifiable: bool = True,
) -> ThresholdChoice:
    """Risk-controlled rule on precomputed grid counts (methodology §6 steps 4–6).

    Fixed-sequence testing: skip grid points with n < n_min, then keep the
    loosest tau with Clopper–Pearson U(e, n; delta_adj) <= alpha and stop at
    the first failure. ``skip_uncertifiable=False`` gives the literal v2 scan,
    where the strictest point (n ≈ 1) usually fails at once. v2.1-only path
    (no ``n_start``); kept for hand-computed tests on count tables.
    """
    n_min = min_n_certifiable(alpha, delta_adj) if skip_uncertifiable else 0
    return _fixed_sequence_scan(
        taus, n_answered, n_errors, alpha, n_min,
        stat=lambda e, n: clopper_pearson_upper(e, n, delta_adj), delta_adj=delta_adj,
    )


def select_threshold_risk_controlled(
    scores: ArrayLike,
    errors: ArrayLike,
    thresholds: ArrayLike,
    *,
    alpha: float,
    delta: float = 0.05,
    correction: str = "none",
    skip_uncertifiable: bool = True,
    min_coverage_start: float = 0.0,
    n_start: int = 0,
) -> ThresholdChoice:
    """Risk-controlled threshold (methodology §6, v2.2).

    ``thresholds`` is the label-free grid (see ``threshold_grid_from_scores``).
    ``correction="none"`` (default): fixed-sequence testing at full delta, which
    keeps the guarantee because the grid order is fixed in advance and the scan
    stops at the first failure. ``"bonferroni"`` (delta / m for m grid points)
    is kept only as a non-default, more conservative option.
    ``min_coverage_start`` (§6 step 4): begin the scan at the first grid
    point with calibration coverage >= this share **and** n >= n_min. The main
    rule uses the pre-registered start from the run config (v2.2 tile track 0.30;
    v2.3 patient track 0.10, with 0.30 as a sensitivity check); 0.0 gives the plain n_min
    start (sensitivity check). ``n_start`` is the same idea as an absolute count
    (M0 Q5 simulation only). Both are label-free and fixed in advance.
    """
    taus, n, e = _grid_counts(scores, errors, thresholds)
    if correction == "none":
        delta_adj = delta
    elif correction == "bonferroni":
        delta_adj = delta / taus.size
    else:
        raise ValueError(f"unknown correction {correction!r}")
    n_min = max(
        min_n_certifiable(alpha, delta_adj) if skip_uncertifiable else 0,
        coverage_start_n(len(scores), min_coverage_start),
        n_start,
    )
    return _fixed_sequence_scan(
        taus, n, e, alpha, n_min,
        stat=lambda e_, n_: clopper_pearson_upper(e_, n_, delta_adj), delta_adj=delta_adj,
    )


def select_threshold_handset(
    scores: ArrayLike,
    errors: ArrayLike,
    thresholds: ArrayLike,
    *,
    alpha: float,
    delta: float = 0.05,
    no_early_stop: bool = False,
    min_coverage_start: float = 0.0,
    n_start: int = 0,
) -> ThresholdChoice:
    """Hand-set rule (methodology §6, v2.2): no promise.

    Same grid, same start (n_min from alpha and delta, plus ``min_coverage_start``) and same strict -> loose
    scan with stop at the first failure as the risk-controlled rule, but with
    the observed risk e/n <= alpha instead of the bound, so the two rules differ
    only in the bound. ``no_early_stop=True`` continues past failures (loosest grid
    point with observed risk <= alpha), a sensitivity check that keeps the same
    grid and start (v2.2). ``min_coverage_start`` / ``n_start`` mirror the
    risk-controlled options so both rules share one scan.
    """
    taus, n, e = _grid_counts(scores, errors, thresholds)
    n_min = max(min_n_certifiable(alpha, delta), coverage_start_n(len(scores), min_coverage_start), n_start)
    return _fixed_sequence_scan(taus, n, e, alpha, n_min, _observed_risk, None, early_stop=not no_early_stop)


def select_threshold_sgr(
    scores: ArrayLike,
    errors: ArrayLike,
    thresholds: ArrayLike,
    *,
    alpha: float,
    delta: float = 0.05,
) -> ThresholdChoice:
    """SGR binary search (Geifman & El-Yaniv 2017): sensitivity check only (§6).

    Binary search over the strict -> loose grid for the loosest point with
    Clopper–Pearson U(e, n; delta / ceil(log2 m)) <= alpha. Uses the SGR
    interval update (mid rounded up; pass -> lo = mid, fail -> hi = mid), which
    narrows m points to one in exactly ceil(log2 m) bound evaluations. The
    strictest point is never evaluated: if every evaluated point fails, refuse all.
    """
    taus, n, e = _grid_counts(scores, errors, thresholds)
    m = taus.size
    k = max(1, math.ceil(math.log2(m)))
    delta_adj = delta / k
    best = ThresholdChoice(math.inf, 0, 0, 1.0, delta_adj, m)
    lo, hi = 0, m - 1
    for _ in range(k):
        if lo >= hi:
            break
        mid = (lo + hi + 1) // 2
        u = clopper_pearson_upper(int(e[mid]), int(n[mid]), delta_adj)
        if u <= alpha:
            best = ThresholdChoice(float(taus[mid]), int(n[mid]), int(e[mid]), u, delta_adj, m)
            lo = mid  # passes: search looser
        else:
            hi = mid - 1  # fails: search stricter (mid > lo, so hi >= lo)
    return best


# ---------------------------------------------------------------------------
# Paired bootstrap tests (methodology v2.8 §13, H6: post hoc)
# ---------------------------------------------------------------------------
def bootstrap_p_two_sided(replicates: ArrayLike) -> float:
    """Two-sided bootstrap p-value for "the difference is 0" from replicates of a paired difference.

    p = min(1, 2 · min((1 + #{D_b ≤ 0}) / (B + 1), (1 + #{D_b ≥ 0}) / (B + 1))), non-finite replicates dropped.
    The +1 keeps p > 0 with B replicates (smallest possible p = 2 / (B + 1)).
    """
    d = np.asarray(replicates, dtype=float)
    d = d[np.isfinite(d)]
    if d.size == 0:
        return float("nan")
    b = d.size
    lo = (1 + np.sum(d <= 0)) / (b + 1)
    hi = (1 + np.sum(d >= 0)) / (b + 1)
    return float(min(1.0, 2 * min(lo, hi)))


def holm_adjust(p_values: ArrayLike) -> np.ndarray:
    """Holm step-down adjusted p-values (family-wise error), in the input order; NaN stays NaN and is not counted."""
    p = np.asarray(p_values, dtype=float)
    out = np.full(p.shape, np.nan)
    ok = np.flatnonzero(np.isfinite(p))
    m = ok.size
    if m == 0:
        return out
    order = ok[np.argsort(p[ok], kind="mergesort")]
    adj = np.minimum(1.0, np.maximum.accumulate((m - np.arange(m)) * p[order]))
    out[order] = adj
    return out
