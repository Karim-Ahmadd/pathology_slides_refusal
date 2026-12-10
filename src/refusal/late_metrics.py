"""Late metrics (M6e): planned in methodology §12/§13 but not computed before M6e.

Late addition (M6e), planned in methodology §12/§13 but not computed before; computed after all other results were
known. Pure functions on one test set (one split file of per-query results); weights are patient bootstrap counts
(one row per replicate) or ones for the point estimate.

- selective macro-F1 at a fixed coverage (§12 Level 1): answer the queries with the highest refusal scores until the
  coverage is reached exactly (the tied group at the cut answered fractionally: expected counts under random ties), then the true-label macro-F1 of the top-5 vote over the answered MATCH queries (no-match queries
  have no correct class);
- operating-point FPIR / FNIR at the frozen threshold (§12 Level 2): FPIR = share of no-match queries answered,
  FNIR = share of match queries refused or answered with a wrong vote (the §12 FNIR definition);
- percentile score rank and rarity terciles for the breakdown by diagnosis and rarity (§13, Oakden-Rayner 2020).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

LATE_LABEL = ("late addition (M6e), planned in methodology §12/§13 but not computed before; "
              "computed after all other results were known")


def _w2d(weights: np.ndarray | None, n: int) -> np.ndarray:
    w = np.ones((1, n)) if weights is None else np.asarray(weights, dtype=float)
    if w.ndim == 1:
        w = w[None, :]
    assert w.shape[1] == n, "one weight per query"
    return w


def selective_answer_mask(scores: np.ndarray, coverage: float, weights: np.ndarray | None = None) -> np.ndarray:
    """(B, n) answered fraction in [0, 1] at exactly the given coverage (methodology §12: "refuse the 20% lowest-scoring
    queries"). Queries are answered from the highest score down; every query of the group of TIED scores at the cut is
    answered with the same fraction, chosen so that the answered weight is exactly coverage x total weight. This is the
    expected count under a random order within the tie (M6e review: r₃ takes few values, and any fixed order, e.g. the
    file's patient-ID order, would pick diagnoses systematically)."""
    s = np.asarray(scores, dtype=float)
    w = _w2d(weights, s.size)
    order = np.argsort(-s, kind="mergesort")
    ss, ws = s[order], w[:, order]
    starts = np.flatnonzero(np.r_[True, ss[1:] != ss[:-1]])           # first position of each tie group
    size = np.diff(np.r_[starts, ss.size])
    g = np.add.reduceat(ws, starts, axis=1)                             # (B, groups) weight per tie group
    before = np.cumsum(g, axis=1) - g
    target = coverage * ws.sum(axis=1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        frac = np.where(g > 0, np.clip((target - before) / g, 0.0, 1.0), 0.0)
    mask = np.zeros_like(ws, dtype=float)
    mask[:, order] = np.repeat(frac, size, axis=1)
    return mask


def macro_f1_true_weighted(y_true: np.ndarray, y_pred: np.ndarray, weights: np.ndarray | None = None) -> np.ndarray:
    """(B,) true-label macro-F1 (metrics.macro_f1(labels="true")) with per-query weights: mean over the diagnoses with
    positive weight in y_true of 2 TP / (n_true + n_pred); NaN when no query has weight."""
    t, p = np.asarray(y_true), np.asarray(y_pred)
    w = _w2d(weights, t.size)
    f1 = []
    for c in np.unique(t):
        it, ip = (t == c).astype(float), (p == c).astype(float)
        tp, nt, npred = w @ (it * ip), w @ it, w @ ip
        with np.errstate(invalid="ignore", divide="ignore"):
            f1.append(np.where(nt > 0, 2 * tp / (nt + npred), np.nan))
    if not f1:
        return np.full(w.shape[0], np.nan)
    arr = np.vstack(f1)
    present = ~np.isnan(arr)
    with np.errstate(invalid="ignore"):
        return np.where(present.any(axis=0), np.nansum(arr, axis=0) / np.maximum(present.sum(axis=0), 1), np.nan)


def selective_macro_f1(scores, is_nomatch, y_true, y_pred, coverage: float = 0.8,
                       weights: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """(no-refusal macro-F1 on all match queries, macro-F1 on the match queries answered at `coverage`), each (B,).
    The coverage cut counts every test query (match and no-match), as a refusal threshold would."""
    nm = np.asarray(is_nomatch, dtype=bool)
    w = _w2d(weights, nm.size)
    ans = selective_answer_mask(scores, coverage, w)
    match = ~nm
    t, p = np.asarray(y_true)[match], np.asarray(y_pred)[match]
    full = macro_f1_true_weighted(t, p, w[:, match])
    sel = macro_f1_true_weighted(t, p, (w * ans)[:, match])
    return full, sel


def operating_point(is_nomatch, answered, vote_correct, weights: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """(FPIR, FNIR), each (B,): FPIR = answered no-match / no-match; FNIR = (refused match + answered match with a
    wrong vote) / match (§12)."""
    nm = np.asarray(is_nomatch, dtype=bool)
    a = np.asarray(answered, dtype=bool)
    ok = np.asarray(vote_correct, dtype=bool)
    w = _w2d(weights, nm.size)
    with np.errstate(invalid="ignore", divide="ignore"):
        fpir = (w @ (nm & a)) / (w @ nm)
        fnir = (w @ (~nm & ~(a & ok))) / (w @ ~nm)
    return fpir, fnir


def percentile_rank(scores: np.ndarray) -> np.ndarray:
    """Score rank within the test set, in (0, 1]: average rank of ties / n (low = among the most refused)."""
    s = pd.Series(np.asarray(scores, dtype=float))
    return s.rank(method="average", pct=True).to_numpy()


def rarity_terciles(patients_per_diagnosis: pd.Series) -> pd.Series:
    """Diagnosis -> 'rare' / 'middle' / 'common': terciles of the patient count (ties broken by diagnosis name, so the
    groups have equal size up to one)."""
    s = patients_per_diagnosis.sort_index().sort_values(kind="mergesort")
    pos = np.arange(len(s))
    group = np.array(["rare", "middle", "common"])[np.minimum(pos * 3 // len(s), 2)]
    return pd.Series(group, index=s.index).reindex(patients_per_diagnosis.index)


def summarise_seeds(point: np.ndarray, reps: np.ndarray) -> tuple[float, float, float]:
    """Mean over seeds of the point estimates, and the 95% percentile interval of the replicate means over seeds.
    `point` (n_seeds,), `reps` (n_seeds, B). A replicate whose every seed is NaN is dropped."""
    m = float(np.nanmean(point)) if np.isfinite(point).any() else np.nan
    with np.errstate(invalid="ignore"), np.testing.suppress_warnings() as sup:
        sup.filter(RuntimeWarning)
        rm = np.nanmean(reps, axis=0)
    rm = rm[np.isfinite(rm)]
    if rm.size == 0:
        return m, np.nan, np.nan
    lo, hi = np.percentile(rm, [2.5, 97.5])
    return m, float(lo), float(hi)
