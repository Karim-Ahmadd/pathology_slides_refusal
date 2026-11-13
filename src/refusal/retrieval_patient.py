"""Patient-level mosaic retrieval on PathoROB-TCGA (methodology v2.3 §3a, §3b, §5).

A patient = all of its PathoROB tiles (30 per slide) used as a mosaic.
- Patient-to-patient similarity S(Q, P): for every tile of query patient Q its best cosine to any tile of
  archive patient P, then the **median** over Q's tiles (§3b). Exact: dense matrix products on
  L2-normalised features, no approximate index. S is not symmetric.
- S depends only on the two patients' tiles, not on the split, so it is computed once per encoder
  (``patient_similarity``) and every split indexes into it.
- Search: top-5 archive patients by S; per-diagnosis best patient score for r2. The query patient is never
  among its own candidates (archive leave-one-patient-out for the threshold grid, §6 step 2).
- Scores and vote: ``refusal.retrieval.refusal_scores`` on patient scores (r1 / r2 / r2_plain / r3 / r3_rank),
  using only archive patients' scores and diagnoses, never the query's label (CLAUDE.md rule 5).
"""

from __future__ import annotations

import numpy as np

from refusal.retrieval import K, SearchResult


def _groups(codes: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(order, starts, ends): tiles sorted by patient code; codes must be 0..P-1, every code present."""
    order = np.argsort(codes, kind="stable")
    sc = codes[order]
    n_pat = int(sc[-1]) + 1
    starts = np.searchsorted(sc, np.arange(n_pat), side="left")
    ends = np.searchsorted(sc, np.arange(n_pat), side="right")
    if np.any(ends <= starts):
        raise ValueError("patient codes must be 0..P-1 with every patient present")
    return order, starts, ends


def patient_similarity(x: np.ndarray, codes: np.ndarray, block_patients: int = 64) -> np.ndarray:
    """(P, P) matrix S[q, p] = median over q's tiles of the best cosine to any tile of p (§3b).

    ``x``: L2-normalised tile features (n_tiles, d); ``codes``: patient code 0..P-1 per tile.
    The diagonal (a patient against itself) is computed like any other entry; callers exclude it.
    """
    order, starts, ends = _groups(np.asarray(codes))
    xs = np.ascontiguousarray(x[order], dtype=np.float32)
    n_pat = len(starts)
    out = np.empty((n_pat, n_pat), dtype=np.float32)
    for q0 in range(0, n_pat, block_patients):
        q1 = min(q0 + block_patients, n_pat)
        rows = slice(starts[q0], ends[q1 - 1])
        best = np.maximum.reduceat(xs[rows] @ xs.T, starts, axis=1)       # (tiles of q0..q1, P): best match per patient
        off = starts[q0]
        for q in range(q0, q1):
            out[q] = np.median(best[starts[q] - off:ends[q] - off], axis=0)
    return out


def patient_mean_embeddings(x: np.ndarray, codes: np.ndarray) -> np.ndarray:
    """(P, d) mean of the (L2-normalised) tile features of each patient (input to the Mahalanobis gate)."""
    order, starts, ends = _groups(np.asarray(codes))
    sums = np.add.reduceat(np.asarray(x, dtype=np.float64)[order], starts, axis=0)
    return sums / (ends - starts)[:, None]


def search_patients(sim: np.ndarray, archive_labels: np.ndarray, n_labels: int, k: int = K,
                    exclude: np.ndarray | None = None) -> SearchResult:
    """Top-k archive patients and the best score per archive diagnosis.

    ``sim``: (n_queries, n_archive) patient scores. ``exclude``: for each query, the archive column of the
    query itself (archive leave-one-patient-out) or -1; that column is never retrieved.
    Ties are broken by archive column order (stable sort).
    """
    s = np.array(sim, dtype=np.float32, copy=True)
    if exclude is not None:
        rows = np.flatnonzero(exclude >= 0)
        s[rows, exclude[rows]] = -np.inf
    if s.shape[1] - (exclude is not None) < k:
        raise ValueError("fewer than k archive patients available")
    idx = np.argsort(-s, axis=1, kind="stable")[:, :k]
    top = np.take_along_axis(s, idx, 1)
    if not np.all(np.isfinite(top)):
        raise ValueError("fewer than k archive patients available for a query")
    order = np.argsort(archive_labels, kind="stable")
    lab_sorted = archive_labels[order]
    present = np.unique(lab_sorted)
    label_max = np.full((len(s), n_labels), -np.inf, dtype=np.float32)
    label_max[:, present] = np.maximum.reduceat(s[:, order], np.searchsorted(lab_sorted, present), axis=1)
    return SearchResult(top, idx, label_max)
