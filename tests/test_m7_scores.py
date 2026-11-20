"""M7 candidate scores (methodology v2.10 §15b) on hand-computed examples, and the label-free property."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from refusal.m7_scores import (
    M7Inputs,
    class_normalised_closeness,
    site_diverse_agreement,
    tile_consensus,
    tile_patient_best,
)
from refusal.retrieval import l2_normalise
from refusal.retrieval_patient import patient_similarity

A, B = 0, 1          # diagnosis codes


# --- tile consensus -------------------------------------------------------------------------------------------
def _tc_example():
    """Query patient 0 (5 tiles); archive patients 1 (A), 2 (B), 3 (A). best[t, p] for the query's tiles:
    tile 0 -> nearest patient 1 (A), tile 1 -> 2 (B), tile 2 -> 3 (A), tile 3 -> 2 (B), tile 4 -> 1 (A)."""
    q = np.array([[1.0, 0.9, 0.2, 0.3],
                  [1.0, 0.1, 0.8, 0.4],
                  [1.0, 0.2, 0.3, 0.7],
                  [1.0, 0.5, 0.6, 0.1],
                  [1.0, 0.6, 0.4, 0.5]], dtype=np.float32)
    best = np.vstack([q, np.zeros((3, 4), np.float32)])          # archive patients' own rows unused here
    starts, ends = np.array([0, 5, 6, 7]), np.array([5, 6, 7, 8])
    return best, starts, ends, np.array([1, 2, 3]), np.array([A, B, A])


def test_tc_tiles_split_between_two_diagnoses():
    best, starts, ends, arch, la = _tc_example()
    # 3 of 5 tiles have an A nearest tile, 2 of 5 a B one
    assert tile_consensus(best, starts, ends, np.array([0]), arch, la, np.array([A]))[0] == pytest.approx(3 / 5)
    assert tile_consensus(best, starts, ends, np.array([0]), arch, la, np.array([B]))[0] == pytest.approx(2 / 5)


def test_tc_excludes_the_query_itself_and_ties_go_to_the_first_column():
    best, starts, ends, arch, la = _tc_example()
    # excluding archive column 1 (patient 2, B): tile 1 -> patient 3 (0.4, A), tile 3 -> patient 1 (0.5, A) -> 5/5 A
    tc = tile_consensus(best, starts, ends, np.array([0]), arch, la, np.array([A]), exclude=np.array([1]))
    assert tc[0] == pytest.approx(1.0)
    tie = np.array([[0.5, 0.5, 0.5]], np.float32)               # one tile, equal to patients B and A
    assert tile_consensus(tie, np.array([0, 1, 1]), np.array([1, 1, 1]), np.array([0]), np.array([1, 2]),
                          np.array([B, A]), np.array([B]))[0] == 1.0


def test_tile_best_matches_patient_similarity_and_brute_force():
    rng = np.random.default_rng(0)
    codes = np.array([2, 0, 1, 0, 2, 1, 1, 0, 2, 2])
    x = l2_normalise(rng.normal(size=(len(codes), 6)))
    best, starts, ends = tile_patient_best(x, codes, block_patients=2)
    order = np.argsort(codes, kind="stable")
    for r, t in enumerate(order):                                  # brute force best cosine per patient
        for p in range(3):
            assert best[r, p] == pytest.approx(max(float(x[t] @ x[u]) for u in np.flatnonzero(codes == p)), abs=1e-6)
    sim = patient_similarity(x, codes, block_patients=2)
    for p in range(3):
        np.testing.assert_allclose(np.median(best[starts[p]:ends[p]], axis=0), sim[p], atol=1e-6)


# --- r4 site-diverse agreement --------------------------------------------------------------------------------
def test_r4_when_the_top_patients_share_one_hospital():
    # archive ranked by similarity: hospitals H1 H1 H1 H2 H3 H4 H5, diagnoses A A A B B A B
    sim = np.array([[0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3]])
    hosp = np.array(["H1", "H1", "H1", "H2", "H3", "H4", "H5"])
    la = np.array([A, A, A, B, B, A, B])
    # ordinary top-5 = A A A B B -> vote A, r3 = 3/5; site-diverse top-5 = patients 0, 3, 4, 5, 6 = A B B A B -> 2/5
    assert site_diverse_agreement(sim, hosp, la, np.array([A]))[0] == pytest.approx(2 / 5)
    # the order of archive columns does not matter
    perm = np.array([6, 2, 4, 0, 5, 1, 3])
    assert site_diverse_agreement(sim[:, perm], hosp[perm], la[perm], np.array([A]))[0] == pytest.approx(2 / 5)


def test_r4_excludes_the_query_and_needs_five_hospitals():
    sim = np.array([[0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3]])
    hosp = np.array(["H1", "H1", "H2", "H3", "H4", "H5", "H6"])
    la = np.array([B, A, A, A, B, A, B])
    # excluding column 0: H1 -> patient 1 (A), then 2, 3, 4, 5 -> A A A B A = 4/5
    assert site_diverse_agreement(sim, hosp, la, np.array([A]), exclude=np.array([0]))[0] == pytest.approx(4 / 5)
    with pytest.raises(ValueError):
        site_diverse_agreement(sim[:, :5], np.array(["H1", "H1", "H2", "H3", "H4"]), la[:5], np.array([A]))


# --- class-normalised closeness -------------------------------------------------------------------------------
def test_cn_at_the_percentile_edges():
    s1_arch = np.array([0.5, 0.6, 0.7, 0.8, 0.95])
    la = np.array([A, A, A, A, B])                                # reference for A: 0.5 0.6 0.7 0.8
    s1 = np.array([0.4, 0.5, 0.6, 0.8, 0.9, 0.6])
    vote = np.array([A, A, A, A, A, B])
    cn = class_normalised_closeness(s1, vote, s1_arch, la)
    np.testing.assert_allclose(cn, [0.0, 0.25, 0.5, 1.0, 1.0, 0.0])
    # leave-one-patient-out: archive patient 3 (0.8, A) scored without its own value -> 3/3; patient 0 -> 0/3
    # (patient 4, diagnosis B, voted A: its own value is not in the A reference anyway -> 4/4)
    lopo = class_normalised_closeness(s1_arch, np.array([A, A, A, A, A]), s1_arch, la, exclude=np.arange(5))
    np.testing.assert_allclose(lopo[[0, 3, 4]], [0.0, 1.0, 1.0])
    with pytest.raises(ValueError):                              # B has only patient 4: no reference without it
        class_normalised_closeness(s1_arch[4:], np.array([B]), s1_arch, la, exclude=np.array([4]))


# --- in the Stage 1 / 2 pipeline: label-free, LOPO, frozen thresholds -----------------------------------------
def _toy():
    from test_retrieval_patient import _toy_meta_v23
    from refusal.retrieval_patient import patient_mean_embeddings
    from refusal.splits import make_split
    meta, p, cfg, sib = _toy_meta_v23()
    s = make_split(meta, p, 0, "very_near", cfg, sib, max_attempts=200)
    rng = np.random.default_rng(0)
    centers = {d: rng.normal(size=8) for d in sorted(meta.label.unique())}
    x = l2_normalise(np.stack([centers[d] + rng.normal(scale=0.9, size=8) for d in meta.label]))
    patients = meta.drop_duplicates("patient_id")[["patient_id", "label"]].sort_values("patient_id").reset_index(drop=True)
    codes = meta.patient_id.map(pd.Series(np.arange(len(patients)), index=patients.patient_id)).to_numpy()
    sim, xmean = patient_similarity(x, codes), patient_mean_embeddings(x, codes)
    m7 = M7Inputs(*tile_patient_best(x, codes))
    st_cfg = {"k": 5, "scores": ["r1", "r2", "r3", "tc", "r4", "cn"], "maha": {"archive_folds": 3},
              "thresholds": {"grid_points": 20, "alphas": [0.1, 0.2], "delta": 0.05, "min_coverage_start": 0.1,
                             "main_rules": ["handset", "risk_controlled"], "sensitivity_rules": []},
              "fpir": [0.01, 0.05], "tpr_for_fpr": 0.95}
    return sim, xmean, patients, s, st_cfg, m7


def test_candidates_in_stage2_are_bounded_and_r1_unchanged():
    from refusal.stage1 import run_split_patient
    sim, xmean, patients, s, cfg, m7 = _toy()
    labels = sorted(patients.label.unique())
    if s.patients[s.patients.role == "archive"].hospital.nunique() < 5:
        pytest.skip("toy archive has fewer than 5 hospitals")
    r = run_split_patient(sim, xmean, patients, s.patients, cfg, labels, unseen=True, m7=m7)
    base = run_split_patient(sim, xmean, patients, s.patients, cfg | {"scores": ["r1", "r2", "r3"]}, labels, unseen=True)
    for q, qb in ((r.per_query, base.per_query), (r.per_query_unseen, base.per_query_unseen)):
        for sc in ("tc", "r4", "cn"):
            assert q[sc].between(0, 1).all()
        for sc in ("r1", "r2", "r3", "vote"):                     # existing scores untouched by the hook
            np.testing.assert_array_equal(q[sc].to_numpy(), qb[sc].to_numpy())
    assert set(r.thresholds.score) == set(cfg["scores"]) and r.rescore_unseen is None
    assert set(r.m7_seconds) == {"tc", "r4", "cn"}


def test_candidates_ignore_query_labels():
    # CLAUDE.md rule 5: permuting the labels of the calibration, seen-site and Group B query patients (within match /
    # no-match) changes no candidate score of any test query; thresholds change only through calibration error counts,
    # so only seen / unseen test labels are permuted for the threshold check.
    from refusal.stage1 import run_split_patient
    sim, xmean, patients, s, cfg, m7 = _toy()
    if s.patients[s.patients.role == "archive"].hospital.nunique() < 5:
        pytest.skip("toy archive has fewer than 5 hospitals")
    labels = sorted(patients.label.unique())
    r1 = run_split_patient(sim, xmean, patients, s.patients, cfg, labels, unseen=True, m7=m7)
    roles = s.patients.set_index("patient_id")
    p2 = patients.copy()
    rng = np.random.default_rng(1)
    for role in ("test_seen", "test_unseen"):
        for flag in (True, False):
            sel = p2.patient_id.map(roles.role).eq(role) & p2.patient_id.map(roles.is_nomatch).eq(flag)
            p2.loc[sel, "label"] = rng.permutation(p2.loc[sel, "label"].to_numpy())
    r2 = run_split_patient(sim, xmean, p2, s.patients, cfg, labels, unseen=True, m7=m7)
    for sc in ("tc", "r4", "cn"):
        np.testing.assert_array_equal(r1.per_query[sc].to_numpy(), r2.per_query[sc].to_numpy())
        np.testing.assert_array_equal(r1.per_query_unseen[sc].to_numpy(), r2.per_query_unseen[sc].to_numpy())
    pd.testing.assert_frame_equal(r1.thresholds, r2.thresholds)


# --- decision rule (§15b step 5, scripts/m7_decide.py) ---------------------------------------------------------
def _decide_module():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("m7_decide", Path(__file__).resolve().parents[1] / "scripts" / "m7_decide.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_decision_rule_parts_and_holm():
    mod = _decide_module()
    dcfg = {"ci_level": 0.95, "test_level": 0.05}
    seeds = np.arange(10)
    prim = 0.30 + 0.01 * seeds
    boot_p = np.tile(prim[:, None], (1, 200))
    seeds_aurc = {"r1": prim, "tc": prim - 0.05, "r4": prim - 0.05, "cn": prim + 0.01 * (seeds % 2 * 2 - 1)}
    rng = np.random.default_rng(0)
    boot = {"r1": boot_p, "tc": boot_p - 0.05 + rng.normal(0, 0.005, boot_p.shape),
            "r4": boot_p - 0.05 + rng.normal(0, 0.005, boot_p.shape), "cn": boot_p + rng.normal(0, 0.05, boot_p.shape)}
    cert = {"r1": np.array([1, 1, 0, 0, 0, 0, 0, 0, 0, 0], bool), "tc": np.array([1, 1, 1, 0, 0, 0, 0, 0, 0, 0], bool),
            "r4": np.array([1, 1, 0, 0, 0, 0, 0, 0, 0, 0], bool), "cn": np.ones(10, bool)}
    rows = {r["candidate"]: r for r in mod.compare("e", "seen", "far", "r1", ["tc", "r4", "cn"], seeds_aurc, boot, cert, dcfg)}
    # tc: lower AURC in all 10 seeds (Wilcoxon p = 2/1024, Holm x3) and more certified seeds -> better
    assert rows["tc"]["p_wilcoxon"] == pytest.approx(2 / 1024)
    assert rows["tc"]["aurc_part"] and rows["tc"]["certified_part"] and rows["tc"]["better_at_site"]
    # r4: same AURC gain but equal certified count -> not better (count must be strictly larger)
    assert rows["r4"]["aurc_part"] and not rows["r4"]["certified_part"] and not rows["r4"]["better_at_site"]
    # cn: certified everywhere but no AURC gain -> not better
    assert rows["cn"]["certified_part"] and not rows["cn"]["aurc_part"]
    # Holm over the 3 candidates: the smallest raw p is multiplied by 3
    ps = sorted(r["p_wilcoxon"] for r in rows.values())
    assert min(r["p_wilcoxon_holm"] for r in rows.values()) == pytest.approx(3 * ps[0])
    assert mod.sign_test_p(1, 0) == 1.0 and mod.sign_test_p(6, 0) == pytest.approx(2 / 64)


def test_new_split_check_rejects_reused_seeds_and_identical_roles(tmp_path):
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("run_m7", Path(__file__).resolve().parents[1] / "scripts" / "run_m7.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ref, new = tmp_path / "ref", tmp_path / "new"
    ref.mkdir(), new.mkdir()
    a = pd.DataFrame({"patient_id": ["p1", "p2", "p3"], "role": ["archive", "calibration", "test_seen"]})
    a.to_csv(ref / "far_seed0.csv", index=False)
    a.assign(role=["calibration", "archive", "test_seen"]).to_csv(new / "far_seed100.csv", index=False)
    assert mod.check_new_splits(new, ["far_seed100"], [str(ref)])["pairs_compared"] == 1
    a.to_csv(new / "far_seed101.csv", index=False)                          # same roles as a reference split
    with pytest.raises(AssertionError):
        mod.check_new_splits(new, ["far_seed101"], [str(ref)])
    a.to_csv(new / "far_seed0.csv", index=False)
    with pytest.raises(AssertionError):                                     # seed already used
        mod.check_new_splits(new, ["far_seed0"], [str(ref)])


def test_certified_part_counts_holding_seeds_at_unseen_sites():
    # decision C1: seen = certified on calibration; unseen = certified AND answers >= 1 Group B query with risk <= alpha
    mod = _decide_module()
    cert = np.array([True, True, True, True, False])
    n_ans = np.array([20, 0, 15, 30, 25])
    risk = np.array([0.05, np.nan, 0.10, 0.25, 0.0])
    assert mod.counted_certified(cert, n_ans, risk, 0.10, "seen").tolist() == [True, True, True, True, False]
    assert mod.counted_certified(cert, n_ans, risk, 0.10, "unseen").tolist() == [True, False, True, False, False]
