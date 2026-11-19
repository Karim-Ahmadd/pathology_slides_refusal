"""M7 candidate refusal scores, patient track (methodology v2.10 §15b). Exploratory; r1-r3 are never changed.

Definitions (query patient Q, its top-5 archive patients by patient similarity S (§3a), voted diagnosis d̂ = the
ordinary top-5 majority vote of ``refusal.retrieval.majority_vote``):
- TC  tile consensus: share of Q's tiles whose single nearest archive tile (cosine, over the whole archive) carries d̂.
      The nearest archive tile of a tile t belongs to argmax_p best(t, p), best(t, p) = max cosine of t to any tile of
      archive patient p, so it is read from the (tile × patient) best-match matrix of §3b.
- r4  site-diverse agreement: archive patients ranked by S(Q, ·); only the best-ranked patient of each archive
      hospital is kept; r4 = share of the top 5 such patients (5 distinct hospitals) with diagnosis d̂. d̂ is unchanged.
- CN  class-normalised closeness: percentile of Q's S1 (= r1) among the archive leave-one-patient-out S1 values of
      archive patients with diagnosis d̂, as the weak empirical CDF #{v <= S1} / #{v} (0 below every value, 1 at or
      above the largest).
All three use only archive similarities, archive diagnoses, archive hospitals and d̂, never the query's label
(CLAUDE.md rule 5). For archive patients scored leave-one-patient-out (the label-free threshold grid, §6 step 2) the
patient itself is excluded everywhere: its tiles' nearest tiles, the hospital ranking, and the CN reference set (so
its own diagnosis cannot enter its own score). Ties: lowest archive column first (as ``search_patients``).
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from refusal.retrieval import K
from refusal.retrieval_patient import _groups

CANDIDATES = ("tc", "r4", "cn")


def tile_patient_best(x: np.ndarray, codes: np.ndarray, block_patients: int = 64) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(B, starts, ends): B[t, p] = best cosine of tile t to any tile of patient p (§3b), tiles sorted by patient code;
    tiles of patient p are rows starts[p]:ends[p]. Same blocks as ``patient_similarity``, whose matrix is the median of
    B over each patient's rows. ``x`` L2-normalised (n_tiles, d); ``codes`` patient code 0..P-1 per tile."""
    order, starts, ends = _groups(np.asarray(codes))
    xs = np.ascontiguousarray(x[order], dtype=np.float32)
    n_pat = len(starts)
    out = np.empty((len(xs), n_pat), dtype=np.float32)
    for q0 in range(0, n_pat, block_patients):
        q1 = min(q0 + block_patients, n_pat)
        rows = slice(starts[q0], ends[q1 - 1])
        out[rows] = np.maximum.reduceat(xs[rows] @ xs.T, starts, axis=1)
    return out, starts, ends


def _exclude(exclude: np.ndarray | None, i: int) -> int:
    return -1 if exclude is None else int(exclude[i])


def tile_consensus(tile_best: np.ndarray, starts: np.ndarray, ends: np.ndarray, queries: np.ndarray,
                   arch: np.ndarray, arch_labels: np.ndarray, vote: np.ndarray,
                   exclude: np.ndarray | None = None) -> np.ndarray:
    """TC per query patient. ``queries`` / ``arch``: patient codes (rows of the patient table); ``vote``: d̂ per query;
    ``exclude``: per query the archive column (position in ``arch``) of the query itself (LOPO) or -1."""
    out = np.empty(len(queries))
    for i, q in enumerate(queries):
        b = tile_best[starts[q]:ends[q]][:, arch]               # (tiles of Q, archive patients)
        j = _exclude(exclude, i)
        if j >= 0:
            b[:, j] = -np.inf
        nearest = np.argmax(b, axis=1)                           # first maximum = lowest archive column
        out[i] = np.mean(arch_labels[nearest] == vote[i])
    return out


def site_diverse_agreement(sim_qa: np.ndarray, arch_hospitals: np.ndarray, arch_labels: np.ndarray,
                           vote: np.ndarray, k: int = K, exclude: np.ndarray | None = None) -> np.ndarray:
    """r4 per query. ``sim_qa``: (n_queries, n_archive) patient similarity; ``arch_hospitals`` per archive column."""
    h = np.unique(np.asarray(arch_hospitals), return_inverse=True)[1]
    out = np.empty(len(sim_qa))
    for i in range(len(sim_qa)):
        order = np.argsort(-np.asarray(sim_qa[i]), kind="stable")
        j = _exclude(exclude, i)
        if j >= 0:
            order = order[order != j]
        _, first = np.unique(h[order], return_index=True)      # best-ranked patient of each hospital
        if len(first) < k:
            raise ValueError(f"fewer than {k} archive hospitals available for a query")
        top = order[np.sort(first)[:k]]
        out[i] = np.mean(arch_labels[top] == vote[i])
    return out


def class_normalised_closeness(s1: np.ndarray, vote: np.ndarray, s1_archive: np.ndarray, arch_labels: np.ndarray,
                               exclude: np.ndarray | None = None) -> np.ndarray:
    """CN per query: #{v <= S1(Q)} / #{v}, v = archive LOPO S1 of archive patients with diagnosis d̂ (minus Q itself)."""
    s1_archive = np.asarray(s1_archive, dtype=float)
    out = np.empty(len(s1))
    for i in range(len(s1)):
        ref = arch_labels == vote[i]
        j = _exclude(exclude, i)
        if j >= 0:
            ref[j] = False
        v = s1_archive[ref]
        if v.size == 0:
            raise ValueError("no archive reference value for the voted diagnosis")
        out[i] = np.mean(v <= s1[i])
    return out


@dataclass
class M7Inputs:
    """Split-independent inputs of the candidates for one encoder (rows / columns = rows of the patient table)."""
    tile_best: np.ndarray
    starts: np.ndarray
    ends: np.ndarray


def candidate_scores(m7: M7Inputs, sim: np.ndarray, queries: np.ndarray, arch: np.ndarray, arch_labels: np.ndarray,
                     arch_hospitals: np.ndarray, vote: np.ndarray, s1: np.ndarray, s1_archive: np.ndarray,
                     k: int = K, lopo: bool = False) -> tuple[dict[str, np.ndarray], dict[str, float]]:
    """({tc, r4, cn}, seconds per score) for ``queries`` against the archive ``arch``. ``lopo``: queries == arch,
    each patient scored leave-one-patient-out (threshold grid)."""
    if lopo:
        assert np.array_equal(queries, arch)
    excl = np.arange(len(arch)) if lopo else None
    sc, sec = {}, {}
    t = time.perf_counter()
    sc["tc"] = tile_consensus(m7.tile_best, m7.starts, m7.ends, queries, arch, arch_labels, vote, excl)
    sec["tc"] = time.perf_counter() - t
    t = time.perf_counter()
    sc["r4"] = site_diverse_agreement(sim[np.ix_(queries, arch)], arch_hospitals, arch_labels, vote, k, excl)
    sec["r4"] = time.perf_counter() - t
    t = time.perf_counter()
    sc["cn"] = class_normalised_closeness(s1, vote, s1_archive, arch_labels, excl)
    sec["cn"] = time.perf_counter() - t
    return sc, sec
