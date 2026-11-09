"""Archive search and refusal scores (methodology §3 steps 3–5, §5).

- Search: FAISS inner product on L2-normalised features (= cosine similarity), top-5 archive tiles.
- Archive leave-one-patient-out (LOPO): an archive tile used as a query never retrieves tiles of its own
  patient (used for the label-free threshold grid, §6 step 2).
- Scores use only the archive cases' similarities and diagnoses, never the query's label (CLAUDE.md rule 5):
  r1        S1, similarity of the closest archive tile
  r2        S1 - S2', S2' = best similarity among archive tiles whose diagnosis differs from the top-1 tile's
  r2_plain  S1 - S2 (second-best tile, any diagnosis)
  r3        share of the top-5 with the vote diagnosis (vote = majority of the top-5; ties -> the tied
            diagnosis with the best-ranked tile)
  r3_rank   rank-weighted share of the vote diagnosis, weights 1/rank (1, 1/2, ..., 1/5)
- Diagnosis suggestion = the top-5 majority vote (§3 step 5).
"""

from __future__ import annotations

from dataclasses import dataclass

import faiss
import numpy as np

K = 5
SCORES = ("r1", "r2", "r2_plain", "r3", "r3_rank")


def l2_normalise(x: np.ndarray) -> np.ndarray:
    x = np.ascontiguousarray(x, dtype=np.float32)
    n = np.linalg.norm(x, axis=1, keepdims=True)
    if np.any(n == 0):
        raise ValueError("zero feature vector")
    return x / n


@dataclass
class SearchResult:
    top_sims: np.ndarray     # (n, K) similarities, best first
    top_idx: np.ndarray      # (n, K) archive row indices
    label_max: np.ndarray    # (n, L) best similarity per archive diagnosis code (-inf if none)


def search(archive: np.ndarray, archive_labels: np.ndarray, archive_groups: np.ndarray,
           queries: np.ndarray, query_groups: np.ndarray | None, n_labels: int,
           k: int = K, block: int = 2048) -> SearchResult:
    """Top-k (FAISS, exact inner product) plus the per-diagnosis best similarity (numpy, exact).

    Inputs must be L2-normalised. ``archive_groups`` / ``query_groups`` are patient codes: when
    ``query_groups`` is given, archive tiles of the query's own patient are excluded (LOPO).
    """
    index = faiss.IndexFlatIP(archive.shape[1])
    index.add(archive)
    max_group = int(np.bincount(archive_groups).max()) if query_groups is not None else 0
    sims, idx = index.search(queries, k + max_group)
    if query_groups is not None:
        own = archive_groups[np.clip(idx, 0, None)] == query_groups[:, None]
        sims = np.where(own, -np.inf, sims)
        order = np.argsort(-sims, axis=1, kind="stable")
        sims, idx = np.take_along_axis(sims, order, 1), np.take_along_axis(idx, order, 1)
    top_sims, top_idx = sims[:, :k], idx[:, :k]
    if np.any(top_idx < 0) or not np.all(np.isfinite(top_sims)):
        raise ValueError("fewer than k archive tiles available for a query")

    # best similarity per diagnosis: columns sorted by label, max over each label's block
    order = np.argsort(archive_labels, kind="stable")
    a_sorted, lab_sorted = archive[order], archive_labels[order]
    present = np.unique(lab_sorted)
    starts = np.searchsorted(lab_sorted, present)
    label_max = np.full((len(queries), n_labels), -np.inf, dtype=np.float32)
    g_sorted = archive_groups[order]
    for s in range(0, len(queries), block):
        sim = queries[s:s + block] @ a_sorted.T
        if query_groups is not None:
            sim[g_sorted[None, :] == query_groups[s:s + block, None]] = -np.inf
        label_max[s:s + block, present] = np.maximum.reduceat(sim, starts, axis=1)
    return SearchResult(top_sims, top_idx, label_max)


def majority_vote(top_labels: np.ndarray) -> np.ndarray:
    """Top-k majority diagnosis; ties go to the tied diagnosis with the best-ranked tile."""
    n, k = top_labels.shape
    vote = np.empty(n, dtype=top_labels.dtype)
    for i in range(n):
        row = top_labels[i]
        counts = {lab: int((row == lab).sum()) for lab in row}
        best = max(counts.values())
        vote[i] = next(lab for lab in row if counts[lab] == best)   # first in rank order
    return vote


def refusal_scores(top_sims: np.ndarray, top_labels: np.ndarray, label_max: np.ndarray) -> dict[str, np.ndarray]:
    """r1, r2, r2_plain, r3, r3_rank and the vote (methodology §5). Higher = more confident."""
    top_sims = np.asarray(top_sims, dtype=np.float64)
    top_labels = np.asarray(top_labels)
    label_max = np.asarray(label_max, dtype=np.float64)
    n, k = top_sims.shape
    rows = np.arange(n)
    s1 = top_sims[:, 0]
    if not np.allclose(label_max[rows, top_labels[:, 0]], s1, atol=1e-4):
        raise ValueError("top-1 similarity disagrees with the per-diagnosis maximum")
    other = label_max.copy()
    other[rows, top_labels[:, 0]] = -np.inf
    s2_other = other.max(axis=1)        # -inf if the archive holds a single diagnosis
    vote = majority_vote(top_labels)
    agree = top_labels == vote[:, None]
    w = 1.0 / np.arange(1, k + 1)
    return {
        "r1": s1,
        "r2": s1 - s2_other,
        "r2_plain": s1 - top_sims[:, 1],
        "r3": agree.mean(axis=1),
        "r3_rank": (agree * w).sum(axis=1) / w.sum(),
        "vote": vote,
    }
