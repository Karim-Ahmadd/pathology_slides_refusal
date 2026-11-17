"""Stage 3 repairs (methodology v2.5 §9): small hand-checkable cases and the leakage / no-change checks."""

import numpy as np
import pandas as pd
import pytest

from refusal.repairs import (centring, centring_dx_balanced_oracle, combat_reference, lab_to_rgb, pooled_lab_stats, query_patient_similarity,
                             reinhard_normalise, rgb_to_lab, tile_lab_stats, tissue_mask, znorm)
from refusal.retrieval import l2_normalise
from refusal.retrieval_patient import patient_mean_embeddings, patient_similarity
from refusal.splits import make_split
from test_retrieval_patient import _toy_meta_v23


def _toy_batches(seed=0):
    rng = np.random.default_rng(seed)
    xa = rng.normal(size=(60, 6))
    xb = np.concatenate([rng.normal(loc=0.8, scale=1.5, size=(20, 6)), rng.normal(loc=-0.5, size=(15, 6))])
    hosp = np.array(["B1"] * 20 + ["B2"] * 15)
    return xa, xb, hosp


def test_centring_formula():
    xa, xb, hosp = _toy_batches()
    got = centring(xb, hosp, xa.mean(axis=0))
    exp = xb.copy()
    for h in ("B1", "B2"):
        m = hosp == h
        exp[m] = xb[m] - xb[m].mean(axis=0) + xa.mean(axis=0)
    np.testing.assert_allclose(got, l2_normalise(exp.astype(np.float32)), atol=1e-6)


def test_centring_is_combat_with_scale_one_and_no_shrinkage():
    # ComBat, archive as reference batch, mean_only (delta = 1) and eb=False (no shrinkage of gamma) = centring
    xa, xb, hosp = _toy_batches()
    c = centring(xb, hosp, xa.mean(axis=0))
    cb, info = combat_reference(xa, xb, hosp, eb=False, mean_only=True)
    np.testing.assert_allclose(cb, c, atol=1e-5)
    assert info["mean_only"] and not info["eb"]


def test_combat_eb_differs_from_centring_and_keeps_archive():
    xa, xb, hosp = _toy_batches()
    cb, info = combat_reference(xa, xb, hosp, eb=True, mean_only=False)   # asserts the archive batch is unchanged
    assert cb.shape == xb.shape
    np.testing.assert_allclose(np.linalg.norm(cb, axis=1), 1.0, atol=1e-5)
    assert not np.allclose(cb, centring(xb, hosp, xa.mean(axis=0)), atol=1e-3)   # the scale is adjusted too
    assert sorted(info["batches"]) == ["B1", "B2", "__archive__"]


def test_query_patient_similarity_matches_full_matrix():
    rng = np.random.default_rng(1)
    x = l2_normalise(rng.normal(size=(40, 5)).astype(np.float32))
    codes = np.repeat(np.arange(10), 4)
    full = patient_similarity(x, codes)
    q, a = np.array([1, 4, 7]), np.array([0, 2, 3, 5, 8, 9])
    pos_q = np.full(10, -1); pos_q[q] = np.arange(len(q))
    pos_a = np.full(10, -1); pos_a[a] = np.arange(len(a))
    qr, ar = np.flatnonzero(pos_q[codes] >= 0), np.flatnonzero(pos_a[codes] >= 0)
    got = query_patient_similarity(x[qr], pos_q[codes[qr]], x[ar], pos_a[codes[ar]], block_patients=2)
    np.testing.assert_allclose(got, full[np.ix_(q, a)], atol=1e-6)


def test_znorm_hand_example():
    np.testing.assert_allclose(znorm(np.array([1.0, 2.0, 3.0]), 2.0, 1.0, 0.5, 0.1), [0.4, 0.5, 0.6])
    np.testing.assert_array_equal(znorm(np.array([0.2, 0.2]), 0.2, 0.0, 0.5, 0.1), [0.2, 0.2])   # sd_B = 0: unchanged


def test_lab_round_trip_and_reinhard_identity():
    rng = np.random.default_rng(2)
    rgb = rng.integers(30, 215, size=(16, 16, 3), dtype=np.uint8)
    np.testing.assert_allclose(lab_to_rgb(rgb_to_lab(rgb)), rgb, atol=1e-6)
    st = pooled_lab_stats(tile_lab_stats(rgb)[None])
    out = reinhard_normalise(rgb, st[0], st[1], st[0], st[1])
    assert np.abs(out.astype(int) - rgb.astype(int)).max() <= 1


def test_reinhard_matches_target_stats_and_keeps_background():
    rng = np.random.default_rng(3)
    rgb = rng.integers(60, 200, size=(32, 32, 3), dtype=np.uint8)
    rgb[:4] = 250                                                            # background rows
    assert not tissue_mask(rgb)[:4].any() and tissue_mask(rgb)[4:].all()
    src = pooled_lab_stats(tile_lab_stats(rgb)[None])
    tgt = (src[0] + np.array([0.05, 0.01, -0.01]), src[1] * 0.9)
    out = reinhard_normalise(rgb, src[0], src[1], tgt[0], tgt[1])
    np.testing.assert_array_equal(out[:4], rgb[:4])
    lab = rgb_to_lab(out[4:].reshape(-1, 3))
    np.testing.assert_allclose(lab.mean(axis=0), tgt[0], atol=0.01)
    np.testing.assert_allclose(lab.std(axis=0), tgt[1], rtol=0.05)


def test_pooled_lab_stats_equals_concatenation():
    rng = np.random.default_rng(4)
    a = rng.integers(40, 200, size=(8, 8, 3), dtype=np.uint8)
    b = rng.integers(40, 200, size=(8, 8, 3), dtype=np.uint8)
    m, s = pooled_lab_stats(np.stack([tile_lab_stats(a), tile_lab_stats(b)]))
    lab = rgb_to_lab(np.concatenate([a.reshape(-1, 3), b.reshape(-1, 3)]))
    np.testing.assert_allclose(m, lab.mean(axis=0), atol=1e-12)
    np.testing.assert_allclose(s, lab.std(axis=0), atol=1e-9)


# --- Stage 3 on a toy split: repairs never see Group B labels; rescoring with unrepaired tiles = Stage 2 --------
def _toy_stage3():
    from refusal.stage1 import run_split_patient
    meta, p, cfg, sib = _toy_meta_v23()
    s = make_split(meta, p, 0, "very_near", cfg, sib, max_attempts=200)
    rng = np.random.default_rng(0)
    centers = {d: rng.normal(size=8) for d in sorted(meta.label.unique())}
    x = l2_normalise(np.stack([centers[d] + rng.normal(scale=0.9, size=8) for d in meta.label]))
    patients = meta.drop_duplicates("patient_id")[["patient_id", "label"]].sort_values("patient_id").reset_index(drop=True)
    codes = meta.patient_id.map(pd.Series(np.arange(len(patients)), index=patients.patient_id)).to_numpy()
    st_cfg = {"k": 5, "scores": ["r1", "r2", "r2_plain", "r3", "r3_rank", "maha"], "maha": {"archive_folds": 3},
              "thresholds": {"grid_points": 20, "alphas": [0.1, 0.2], "delta": 0.05, "min_coverage_start": 0.1,
                             "alt_coverage_start": 0.3, "main_rules": ["handset", "risk_controlled"],
                             "sensitivity_rules": ["risk_controlled_cov30", "risk_controlled_nmin", "sgr",
                                                   "handset_no_early_stop"]},
              "fpir": [0.01, 0.05], "tpr_for_fpr": 0.95}
    return run_split_patient, x, codes, meta, patients, s.patients, st_cfg


def _repair_scores(run_split_patient, x, codes, patients, split, cfg, repair):
    labels = sorted(patients.label.unique())
    r = run_split_patient(patient_similarity(x, codes), patient_mean_embeddings(x, codes), patients, split, cfg,
                          labels, unseen=True)
    role = patients.patient_id.map(split.set_index("patient_id").role).to_numpy()
    arch, uns = np.flatnonzero(role == "archive"), np.flatnonzero(role == "test_unseen")
    pa = np.full(len(patients), -1); pa[arch] = np.arange(len(arch))
    pu = np.full(len(patients), -1); pu[uns] = np.arange(len(uns))
    ar, br = np.flatnonzero(pa[codes] >= 0), np.flatnonzero(pu[codes] >= 0)
    hosp = patients.patient_id.iloc[uns].map(split.set_index("patient_id").hospital).to_numpy()[pu[codes[br]]]
    a_before = x[ar].copy()
    xb = {"none": x[br], "centring": centring(x[br], hosp, x[ar].mean(axis=0)),
          "combat": combat_reference(x[ar], x[br], hosp)[0]}[repair]
    np.testing.assert_array_equal(x[ar], a_before)                                  # archive never modified
    sim_ua = query_patient_similarity(xb, pu[codes[br]], x[ar], pa[codes[ar]])
    return r, r.rescore_unseen(sim_ua, patient_mean_embeddings(xb, pu[codes[br]]))


def test_rescore_with_unrepaired_tiles_equals_stage2():
    run_split_patient, x, codes, meta, patients, split, cfg = _toy_stage3()
    r, per = _repair_scores(run_split_patient, x, codes, patients, split, cfg, "none")
    pd.testing.assert_frame_equal(per, r.per_query_unseen, check_exact=False, atol=1e-6)


@pytest.mark.parametrize("repair", ["centring", "combat"])
def test_label_free_repairs_ignore_group_b_labels(repair):
    run_split_patient, x, codes, meta, patients, split, cfg = _toy_stage3()
    _, p1 = _repair_scores(run_split_patient, x, codes, patients, split, cfg, repair)
    roles = split.set_index("patient_id")
    p2 = patients.copy()
    rng = np.random.default_rng(5)
    for flag in (True, False):            # permute Group B labels within match / no-match (split stays valid)
        sel = p2.patient_id.map(roles.role).eq("test_unseen") & p2.patient_id.map(roles.is_nomatch).eq(flag)
        p2.loc[sel, "label"] = rng.permutation(p2.loc[sel, "label"].to_numpy())
    _, p2r = _repair_scores(run_split_patient, x, codes, p2, split, cfg, repair)
    for sc in cfg["scores"]:
        np.testing.assert_array_equal(p1[sc].to_numpy(), p2r[sc].to_numpy())


def test_oracle_centring_balances_diagnoses():
    # hospital B1: 3 tiles of diagnosis a at (1,0), 1 tile of b at (0,1); plain mean (0.75, 0.25), balanced (0.5, 0.5)
    xb = np.array([[1.0, 0.0], [1.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    hosp = np.array(["B1"] * 4)
    lab = np.array(["a", "a", "a", "b"])
    mu_a = np.array([0.2, 0.2])
    got = centring_dx_balanced_oracle(xb, hosp, lab, mu_a)
    exp = xb - np.array([0.5, 0.5]) + mu_a
    np.testing.assert_allclose(got, l2_normalise(exp.astype(np.float32)), atol=1e-6)
    # with one diagnosis per hospital it equals plain centring
    np.testing.assert_allclose(centring_dx_balanced_oracle(xb[:3], hosp[:3], lab[:3], mu_a),
                               centring(xb[:3], hosp[:3], mu_a), atol=1e-6)
