"""EXPLORATION checks (not part of `make test`; run `python -m pytest explore/tests -q`).

- the vault seeds 400-409 (and study seeds) can never be drawn by the sandbox helpers;
- the CMC and LRJ scores do not change when the query labels are permuted (CLAUDE.md rule 5);
- the yardstick picks the same thresholds as the study code for a primary score.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "ideas"))
import sandbox  # noqa: E402

HAVE_BASE = all(sandbox.base_path(e, "near_seed300").is_file() for e in sandbox.ENCODERS)


@pytest.mark.parametrize("seeds", [[400], [300, 409], [0], [105], [205], [310]])
def test_seed_guard_refuses(seeds):
    with pytest.raises(AssertionError):
        sandbox.assert_sandbox_seeds(seeds)
    with pytest.raises(AssertionError):
        sandbox.split_names(seeds=seeds)


def test_seed_guard_accepts_sandbox():
    sandbox.assert_sandbox_seeds(range(300, 310))
    assert len(sandbox.split_names()) == 30
    with pytest.raises(AssertionError):
        sandbox.seed_of("near_seed401")


def _permuted(ts):
    rng = np.random.default_rng(0)
    out = {}
    for e, t in ts.items():
        t = t.copy()
        q = t.role.isin(["calibration", "test_seen", "test_unseen"]).to_numpy()
        t.loc[q, "true_label"] = rng.permutation(t.loc[q, "true_label"].to_numpy())
        t.loc[q, "err"] = rng.permutation(t.loc[q, "err"].to_numpy())
        t.loc[q, "is_nomatch"] = rng.permutation(t.loc[q, "is_nomatch"].to_numpy())
        out[e] = t
    return out


@pytest.mark.skipif(not HAVE_BASE, reason="base tables not built (explore/base.py)")
def test_cmc_and_lrj_ignore_query_labels():
    from cmc import VARIANTS, cmc_columns
    from lrj import features, judge, models
    base = {(e, "near_seed300"): sandbox.load_base(e, "near_seed300") for e in sandbox.ENCODERS}
    ts = sandbox.aligned(base, "near_seed300")
    a, b = cmc_columns(ts), cmc_columns(_permuted(ts))
    for e in sandbox.ENCODERS:
        for v in VARIANTS:
            np.testing.assert_array_equal(a[e][v].to_numpy(), b[e][v].to_numpy())
    e = "uni2_h"
    for fset in ("basic", "own", "cross"):
        for make in models().values():
            s1 = judge(a[e], features(a, e, fset), make)
            s2 = judge(b[e], features(b, e, fset), make)
            np.testing.assert_allclose(s1, s2)


@pytest.mark.skipif(not HAVE_BASE, reason="base tables not built (explore/base.py)")
def test_yardstick_matches_study_threshold_rule():
    from refusal.stage1 import select_thresholds
    t = sandbox.load_base("conch_v15", "near_seed300")
    rows = sandbox.evaluate_split(t, "r1")
    cfg = {"scores": ["r1"], "thresholds": {"grid_points": 100, "alphas": [0.1, 0.2], "delta": 0.05,
                                            "min_coverage_start": 0.1, "main_rules": ["risk_controlled"],
                                            "sensitivity_rules": []}}
    c = t[t.role == "calibration"]
    _, taus = select_thresholds({"r1": t.r1[t.role == "archive"].to_numpy()}, {"r1": c.r1.to_numpy()},
                                c.err.to_numpy(bool), cfg)
    for a in (0.1, 0.2):
        tau = taus[("r1", "risk_controlled", a)]
        seen = t[t.role == "test_seen"]
        assert rows[0][f"certified_{round(a * 100)}"] == np.isfinite(tau)
        assert rows[0][f"coverage_{round(a * 100)}"] == pytest.approx(float(np.mean(seen.r1 >= tau)))


# --- X2 -------------------------------------------------------------------------------------------
def test_tile_split_halves_fixed_and_disjoint():
    from consensus import N_SPLITS, halves
    h1, h2 = halves(7, 31), halves(7, 31)
    assert np.array_equal(h1, h2)                                        # fixed per patient
    assert h1.shape == (2 * N_SPLITS, 15)
    for k in range(0, 2 * N_SPLITS, 2):
        assert not set(h1[k]) & set(h1[k + 1])                           # the two halves of one split are disjoint
    assert not np.array_equal(halves(8, 31), h1)


def test_consensus_signals_hand_example():
    """4 tiles x 6 archive patients; diagnoses 0 0 0 1 1 2. Median vote is 0 (top-5 = p0, p1, p2, p3, p4)."""
    from consensus import row_signals, tile_vote
    la = np.array([0, 0, 0, 1, 1, 2])
    b = np.array([[0.9, 0.8, 0.7, 0.6, 0.5, 0.1],
                  [0.9, 0.8, 0.7, 0.6, 0.5, 0.1],
                  [0.1, 0.2, 0.3, 0.6, 0.5, 0.95],
                  [0.1, 0.2, 0.3, 0.6, 0.5, 0.95]])
    hv = np.array([[0, 1], [2, 3]])                                      # halves: tiles {0, 1} and {2, 3}
    med, tsc_vote, tsc_soft, vm, vq, vt, sm, sq = row_signals(b, la, 0, hv)
    assert med == 0
    # half {0,1}: top-5 p0..p4 -> vote 0, share 3/5; half {2,3}: top-5 p5, p3, p4, p2, p1 -> 1 tie 0 (2 v 2): p3 first
    # among tied -> vote 1, share 2/5
    assert tsc_vote == 0.5 and np.isclose(tsc_soft, 0.5)
    # tile voting: nearest patients p0, p0, p5, p5 -> diagnoses 0, 0, 2, 2: tie, highest single best 0.95 -> 2
    assert tile_vote(b, la) == 2 and not vt


def test_lcs_layer_columns_reproduce_study_vote():
    """The layer retrieval code, fed the study similarity, gives the study vote and r3 (rows of a base table)."""
    if not HAVE_BASE:
        pytest.skip("base tables not built")
    from lcs import layer_columns
    meta = sandbox.load_meta()
    e = sandbox.encoder_inputs("resnet50", meta)
    t = sandbox.load_base("resnet50", "near_seed300")
    c = layer_columns(e.sim, e.patients, e.label_names, "near_seed300", t, "final")
    assert (c.lcs_vote_final == 1).all() and np.allclose(c.lcs_share_final, t.r3)
