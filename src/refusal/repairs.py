"""Stage 3 repairs (RQ3), methodology v2.5 §9: one per pipeline level, each switched on alone.

The archive (Group A) is the reference and is never modified (CLAUDE.md rule 4). Every repair acts on Group B
(unseen-hospital) queries only; its statistics come from each Group B hospital's UNLABELLED query tiles in the
split (no labels), and from the split's archive tiles (embedding / image) or the Group A calibration queries'
scores (Z-norm). Local recalibration (scripts/run_stage3_patient.py) is the only repair that uses Group B labels,
and only for its recalibration patients.

- ``centring``: x̃ = x − μ_B + μ_A per embedding dimension (μ over tiles), then L2-normalised (§3a cosine).
- ``combat_reference``: ComBat (Johnson 2007) with the archive as reference batch (Zhang 2018), batches = archive +
  one per Group B hospital, no covariates, parametric empirical Bayes; package neuroCombat (version recorded by the
  caller). Centring is the special case with the scale fixed to 1 (mean_only) and no shrinkage (eb=False).
- ``znorm``: S̃ = (S − m_B) / σ_B × σ_A + m_A (Auckenthaler 2000).
- Reinhard (Reinhard 2001): lαβ colour statistics over tissue pixels; ``reinhard_normalise`` maps one tile.
- ``query_patient_similarity``: the §3b patient score for query patients against archive patients, from (possibly
  repaired) query tile features; equals the rows of ``retrieval_patient.patient_similarity`` for unrepaired tiles.
"""

from __future__ import annotations

import contextlib
import io

import numpy as np
import pandas as pd

from refusal.retrieval import l2_normalise
from refusal.retrieval_patient import _groups


# --- patient similarity for query patients only (§3b) ---------------------------------------------------------
def query_patient_similarity(xq: np.ndarray, qcodes: np.ndarray, xa: np.ndarray, acodes: np.ndarray,
                             block_patients: int = 32) -> np.ndarray:
    """(Q, A) matrix S[q, p] = median over q's tiles of the best cosine to any tile of archive patient p.

    ``xq`` / ``xa``: L2-normalised tile features; ``qcodes`` 0..Q-1 and ``acodes`` 0..A-1 per tile."""
    qo, qs, qe = _groups(np.asarray(qcodes))
    ao, as_, _ = _groups(np.asarray(acodes))
    xq = np.ascontiguousarray(xq[qo], dtype=np.float32)
    xa = np.ascontiguousarray(xa[ao], dtype=np.float32)
    out = np.empty((len(qs), len(as_)), dtype=np.float32)
    for q0 in range(0, len(qs), block_patients):
        q1 = min(q0 + block_patients, len(qs))
        rows = slice(qs[q0], qe[q1 - 1])
        best = np.maximum.reduceat(xq[rows] @ xa.T, as_, axis=1)
        off = qs[q0]
        for q in range(q0, q1):
            out[q] = np.median(best[qs[q] - off:qe[q] - off], axis=0)
    return out


# --- embedding repairs ----------------------------------------------------------------------------------------
def centring(xb: np.ndarray, hospitals: np.ndarray, mu_archive: np.ndarray) -> np.ndarray:
    """x − μ_B(hospital) + μ_A for every Group B tile (unlabelled hospital means), then L2-normalised."""
    out = np.empty_like(xb, dtype=np.float64)
    for h in np.unique(hospitals):
        m = hospitals == h
        out[m] = xb[m] - xb[m].mean(axis=0) + mu_archive
    return l2_normalise(out.astype(np.float32))


def centring_dx_balanced_oracle(xb: np.ndarray, hospitals: np.ndarray, labels: np.ndarray,
                                mu_archive: np.ndarray) -> np.ndarray:
    """ORACLE (v2.6 §9, supplement only; uses Group B labels, not a deployable repair): centring with
    μ_B = mean of the hospital's per-diagnosis mean tile embeddings, so the hospital's diagnosis mix does not enter
    μ_B. x − μ_B + μ_A, then L2-normalised; μ_A as in ``centring`` (archive tile mean)."""
    out = np.empty_like(xb, dtype=np.float64)
    for h in np.unique(hospitals):
        m = hospitals == h
        mu_b = np.mean([xb[m & (labels == d)].mean(axis=0) for d in np.unique(labels[m])], axis=0)
        out[m] = xb[m] - mu_b + mu_archive
    return l2_normalise(out.astype(np.float32))


def _np_int_shim():
    """neuroCombat 0.2.12 calls ``np.int`` on its reference-batch path, removed in numpy >= 1.24; alias it to int."""
    if not hasattr(np, "int"):
        np.int = int  # type: ignore[attr-defined]


def combat_reference(xa: np.ndarray, xb: np.ndarray, hospitals: np.ndarray, eb: bool = True,
                     mean_only: bool = False) -> tuple[np.ndarray, dict]:
    """ComBat with the archive as reference batch; returns (adjusted Group B tiles, L2-normalised; info).

    The archive rows that neuroCombat returns are checked to equal the input (reference batch untouched)."""
    from neuroCombat import neuroCombat
    _np_int_shim()
    dat = np.concatenate([xa, xb]).astype(np.float64).T                 # features x samples
    batch = np.concatenate([np.full(len(xa), "__archive__", dtype=object), hospitals.astype(object)])
    # neuroCombat's EB loop divides by the reference batch's (zero) gamma before overwriting it: silence that warning
    with contextlib.redirect_stdout(io.StringIO()), np.errstate(divide="ignore", invalid="ignore"):
        res = neuroCombat(dat=dat, covars=pd.DataFrame({"batch": batch}), batch_col="batch", eb=eb,
                          parametric=True, mean_only=mean_only, ref_batch="__archive__")
    adj = np.asarray(res["data"]).T
    if not np.array_equal(adj[:len(xa)], dat.T[:len(xa)]):
        raise AssertionError("ComBat changed the reference (archive) batch")
    est = res["estimates"]
    names = np.unique(batch)                                            # neuroCombat codes batches in this order
    info = {"batches": [str(names[int(b)]) for b in res["info"]["batch_levels"]], "eb": eb, "mean_only": mean_only,
            "mean_abs_gamma_star": float(np.abs(est["gamma.star"]).mean()),
            "mean_delta_star": float(np.asarray(est["delta.star"], float).mean())}
    return l2_normalise(adj[len(xa):].astype(np.float32)), info


# --- score repair ---------------------------------------------------------------------------------------------
def znorm(s: np.ndarray, m_b: float, sd_b: float, m_a: float, sd_a: float) -> np.ndarray:
    """(S − m_B) / σ_B × σ_A + m_A; σ_B = 0 leaves the scores unchanged (nothing to rescale)."""
    s = np.asarray(s, dtype=float)
    if sd_b == 0 or not np.isfinite(sd_b):
        return s.copy()
    return (s - m_b) / sd_b * sd_a + m_a


# --- Reinhard colour normalisation (image level) --------------------------------------------------------------
_RGB2LMS = np.array([[0.3811, 0.5783, 0.0402], [0.1967, 0.7244, 0.0782], [0.0241, 0.1288, 0.8444]])
_LMS2LAB = np.diag([1 / np.sqrt(3), 1 / np.sqrt(6), 1 / np.sqrt(2)]) @ np.array([[1, 1, 1], [1, 1, -2], [1, -1, 0]])
_LAB2LMS = np.linalg.inv(_LMS2LAB)
_LMS2RGB = np.linalg.inv(_RGB2LMS)
TISSUE_MAX_LUMINANCE = 220      # tissue = luminance (0.299 R + 0.587 G + 0.114 B, 0..255) below this; else background


def rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """uint8 RGB (..., 3) -> lαβ (Reinhard 2001; log10 LMS, RGB clipped at 1/255 to avoid log 0)."""
    x = np.maximum(np.asarray(rgb, dtype=np.float64) / 255.0, 1 / 255.0)
    return np.log10(x @ _RGB2LMS.T) @ _LMS2LAB.T


def lab_to_rgb(lab: np.ndarray) -> np.ndarray:
    """lαβ -> float RGB in 0..255 (not clipped)."""
    return (10 ** (np.asarray(lab) @ _LAB2LMS.T)) @ _LMS2RGB.T * 255.0


def tissue_mask(rgb: np.ndarray) -> np.ndarray:
    lum = np.asarray(rgb, dtype=np.float64) @ np.array([0.299, 0.587, 0.114])
    return lum < TISSUE_MAX_LUMINANCE


def tile_lab_stats(rgb: np.ndarray) -> np.ndarray:
    """Sufficient statistics of one tile's tissue pixels: [n, sum l, sum α, sum β, sum l², sum α², sum β²]."""
    m = tissue_mask(rgb)
    lab = rgb_to_lab(rgb)[m]
    return np.r_[m.sum(), lab.sum(axis=0), (lab ** 2).sum(axis=0)]


def pooled_lab_stats(stats: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(mean, sd) per lαβ channel over all tissue pixels of a group of tiles (rows from ``tile_lab_stats``)."""
    s = np.asarray(stats, dtype=np.float64).sum(axis=0)
    n = s[0]
    if n == 0:
        raise ValueError("no tissue pixels")
    mean = s[1:4] / n
    return mean, np.sqrt(np.maximum(s[4:7] / n - mean ** 2, 0.0))


def reinhard_normalise(rgb: np.ndarray, src_mean, src_sd, tgt_mean, tgt_sd) -> np.ndarray:
    """Map the tile's tissue pixels from source (hospital) to target (archive) lαβ statistics; background kept."""
    rgb = np.asarray(rgb, dtype=np.uint8)
    m = tissue_mask(rgb)
    out = rgb.copy()
    if m.any():
        lab = rgb_to_lab(rgb[m])
        lab = (lab - np.asarray(src_mean)) / np.asarray(src_sd) * np.asarray(tgt_sd) + np.asarray(tgt_mean)
        out[m] = np.clip(np.rint(lab_to_rgb(lab)), 0, 255).astype(np.uint8)
    return out
