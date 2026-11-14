"""Patient-level mosaic retrieval (methodology v2.3 §3a, §3b), its Stage 1 run, and the v2.3 split levels."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from refusal.retrieval import l2_normalise, refusal_scores
from refusal.retrieval_patient import patient_mean_embeddings, patient_similarity, search_patients
from refusal.splits import check_split, level_ok, make_split, patient_table


# --- §3b worked example: best matches 0.91 / 0.83 / 0.88 -> median 0.88 ------------------------------
def test_mosaic_score_worked_example_3b():
    e = np.eye(4)
    q = e[:3]                                                    # query patient: 3 orthogonal tiles
    best = [0.91, 0.83, 0.88]
    a = np.stack([b * e[i] + np.sqrt(1 - b ** 2) * e[3] for i, b in enumerate(best)])   # archive patient
    x = np.vstack([q, a]).astype(np.float32)
    codes = np.array([0, 0, 0, 1, 1, 1])
    s = patient_similarity(x, codes)
    assert s[0, 1] == pytest.approx(0.88, abs=1e-6)
    # not symmetric: archive tiles' best matches are again 0.91 / 0.83 / 0.88 here, but in general differ
    assert s[0, 0] == pytest.approx(1.0) and s[1, 1] == pytest.approx(1.0)


def test_patient_similarity_matches_brute_force():
    rng = np.random.default_rng(0)
    n_tiles = [3, 5, 4, 6, 2, 3, 4]                              # unequal tile counts, codes not contiguous
    codes = np.repeat(np.arange(len(n_tiles)), n_tiles)
    perm = rng.permutation(len(codes))
    codes = codes[perm]
    x = l2_normalise(rng.normal(size=(len(codes), 8)))
    s = patient_similarity(x, codes, block_patients=3)
    P = len(n_tiles)
    for i in range(P):
        for j in range(P):
            c = x[codes == i] @ x[codes == j].T
            assert s[i, j] == pytest.approx(np.median(c.max(axis=1)), abs=1e-6)
    m = patient_mean_embeddings(x, codes)
    np.testing.assert_allclose(m[2], x[codes == 2].mean(axis=0), atol=1e-6)


# --- concepts §17 r-score values on patient scores ---------------------------------------------------
D, L, T = 0, 1, 2
EXAMPLE = {
    "M1": ([0.88, 0.86, 0.85, 0.80, 0.79], [D, D, D, L, D], (0.88, 0.08, 0.8)),
    "M2": ([0.81, 0.79, 0.74, 0.73, 0.70], [L, L, D, L, L], (0.81, 0.07, 0.8)),
    "N1": ([0.84, 0.83, 0.82, 0.81, 0.80], [D, L, D, T, L], (0.84, 0.01, 0.4)),
    "N2": ([0.76, 0.75, 0.74, 0.72, 0.70], [L, D, L, D, T], (0.76, 0.01, 0.4)),
}


@pytest.mark.parametrize("name", list(EXAMPLE))
def test_patient_scores_concepts_17(name):
    sims, labels, (r1, r2, r3) = EXAMPLE[name]
    # the 5 archive patients of the example, plus two lower-scoring ones that do not change the scores
    arch_sims = np.array([sims + [0.10, 0.05]], dtype=np.float32)
    arch_labels = np.array(labels + [T, D])
    order = np.random.default_rng(1).permutation(7)               # archive column order must not matter
    res = search_patients(arch_sims[:, order], arch_labels[order], n_labels=3)
    sc = refusal_scores(res.top_sims, arch_labels[order][res.top_idx], res.label_max)
    assert sc["r1"][0] == pytest.approx(r1)
    assert sc["r2"][0] == pytest.approx(r2, abs=1e-6)
    assert sc["r3"][0] == pytest.approx(r3)


def test_patient_never_retrieves_itself():
    rng = np.random.default_rng(2)
    codes = np.repeat(np.arange(12), 5)
    x = l2_normalise(rng.normal(size=(60, 8)))
    s = patient_similarity(x, codes)
    labels = np.repeat(np.arange(3), 4)
    res = search_patients(s, labels, n_labels=3, exclude=np.arange(12))      # archive LOPO
    assert not np.any(res.top_idx == np.arange(12)[:, None])
    assert np.all(res.label_max[np.arange(12), labels] < 0.999)            # own score (1.0) never counted
    res_self = search_patients(s, labels, n_labels=3)                         # without exclusion: itself first
    assert np.all(res_self.top_idx[:, 0] == np.arange(12))


# --- v2.3 splits ------------------------------------------------------------------------------------
DX = {"lungA": ("lung", "adeno"), "lungB": ("lung", "squamous"), "kidA": ("kidney", "rcc"),
      "kidB": ("kidney", "rcc"), "breast": ("breast", None), "skin": ("skin", "melanoma"),
      "colon": ("colon", "adeno"), "hn": ("head_and_neck", "squamous"), "liver": ("liver", "hcc")}


def _toy_meta_v23():
    rows, pid = [], 0
    hospitals = ["H1", "H2", "H3", "H4", "H5", "BROKER"]
    for h in hospitals:
        for d in DX:
            for _ in range(12):
                for t in range(3):
                    rows.append({"tile_id": f"t{pid}_{t}", "patient_id": f"P{pid:04d}", "centre": h, "label": d})
                pid += 1
    meta = pd.DataFrame(rows)
    hosp = {h: {"hospital": h, "broker": h == "BROKER"} for h in hospitals}
    diag = {d: {"organ": o, "histotype": t} for d, (o, t) in DX.items()}
    sib = {"lung": ["lungA", "lungB"], "kidney": ["kidA", "kidB"]}
    cfg = {"difficulty": "v2.3", "b_patient_share": 0.15, "min_a_patients_per_diagnosis": 10,
           "min_group_b_nomatch_patients": 12, "nomatch_patient_share": [0.15, 0.4],
           "match_shares": {"archive": 0.6, "calibration": 0.2, "test_seen": 0.2},
           "nomatch_shares": {"calibration": 0.5, "test_seen": 0.5}}
    return meta, patient_table(meta, hosp, diag), cfg, sib


def test_level_ok_far_and_near():
    labels = pd.DataFrame([(d, o, t) for d, (o, t) in DX.items()], columns=["label", "organ", "histotype"]
                          ).set_index("label")
    assert level_ok(["skin"], labels, "far")
    assert level_ok(["kidA", "kidB"], labels, "far")
    assert not level_ok(["kidA"], labels, "far")                   # sibling stays: organ present
    assert not level_ok(["colon"], labels, "far")                  # lungA (adeno) stays
    assert level_ok(["colon"], labels, "near")
    assert level_ok(["lungA", "lungB"], labels, "near")            # colon (adeno) and hn (squamous) stay
    assert not level_ok(["lungA", "lungB", "colon"], labels, "near")   # no adenocarcinoma left
    assert not level_ok(["breast"], labels, "far") and not level_ok(["breast"], labels, "near")  # no group
    assert not level_ok(["skin"], labels, "near")


@pytest.mark.parametrize("level", ["far", "near", "very_near"])
def test_make_split_v23_levels(level):
    meta, p, cfg, sib = _toy_meta_v23()
    for seed in range(4):
        s = make_split(meta, p, seed, level, cfg, sib, max_attempts=200)
        q = s.patients
        arch = q[q.role == "archive"]
        held = q[q.is_nomatch].drop_duplicates("label")
        assert "breast" not in s.held_out or level == "very_near"
        if level in ("far", "near"):
            assert not set(held.organ) & set(arch.organ)
            shared = set(held.histotype) & set(arch.histotype.dropna())
            assert (not shared) if level == "far" else set(held.histotype) <= set(arch.histotype.dropna())
        assert (q.is_nomatch & (q.role == "test_unseen")).sum() >= cfg["min_group_b_nomatch_patients"]


def test_check_split_v23_catches_shared_histotype():
    meta, p, cfg, sib = _toy_meta_v23()
    s = make_split(meta, p, 0, "far", cfg, sib, max_attempts=200)
    s.level = "near"                                               # a far split is not a near split
    with pytest.raises(AssertionError):
        check_split(s, meta, cfg, sib)


def test_check_split_v23_catches_too_few_group_b_nomatch():
    meta, p, cfg, sib = _toy_meta_v23()
    s = make_split(meta, p, 0, "very_near", cfg, sib, max_attempts=200)
    n = int((s.patients.is_nomatch & (s.patients.role == "test_unseen")).sum())
    with pytest.raises(AssertionError):
        check_split(s, meta, cfg | {"min_group_b_nomatch_patients": n + 1}, sib)


# --- Stage 1 at patient level on a toy split ---------------------------------------------------------
def _toy_patient_stage1():
    from refusal.stage1 import run_split_patient
    meta, p, cfg, sib = _toy_meta_v23()
    s = make_split(meta, p, 0, "very_near", cfg, sib, max_attempts=200)
    rng = np.random.default_rng(0)
    centers = {d: rng.normal(size=8) for d in sorted(meta.label.unique())}
    x = l2_normalise(np.stack([centers[d] + rng.normal(scale=0.9, size=8) for d in meta.label]))
    patients = meta.drop_duplicates("patient_id")[["patient_id", "label"]].sort_values("patient_id").reset_index(drop=True)
    codes = meta.patient_id.map(pd.Series(np.arange(len(patients)), index=patients.patient_id)).to_numpy()
    sim, xmean = patient_similarity(x, codes), patient_mean_embeddings(x, codes)
    st_cfg = {"k": 5, "scores": ["r1", "r2", "r2_plain", "r3", "r3_rank", "maha"], "maha": {"archive_folds": 3},
              "thresholds": {"grid_points": 20, "alphas": [0.1, 0.2], "delta": 0.05, "min_coverage_start": 0.1,
                             "alt_coverage_start": 0.3, "main_rules": ["handset", "risk_controlled"],
                             "sensitivity_rules": ["risk_controlled_cov30", "risk_controlled_nmin", "sgr",
                                                   "handset_no_early_stop"]},
              "fpir": [0.01, 0.05], "tpr_for_fpr": 0.95}
    return run_split_patient, sim, xmean, patients, s, st_cfg


def test_patient_stage1_one_row_per_test_patient():
    run_split_patient, sim, xmean, patients, s, cfg = _toy_patient_stage1()
    r = run_split_patient(sim, xmean, patients, s.patients, cfg, sorted(patients.label.unique()))
    test = set(s.patients.loc[s.patients.role == "test_seen", "patient_id"])
    assert r.per_query.patient_id.is_unique and set(r.per_query.patient_id) == test
    arch = set(s.patients.loc[s.patients.role == "archive", "patient_id"])
    for j in range(1, 6):
        assert set(r.per_query[f"top{j}_patient"]) <= arch                      # only archive patients retrieved
    assert set(r.thresholds.rule) == {"handset", "risk_controlled", "risk_controlled_cov30",
                                      "risk_controlled_nmin", "sgr", "handset_no_early_stop"}
    assert (r.thresholds.cal_n == (s.patients.role == "calibration").sum()).all()   # one query per patient


def test_patient_scores_ignore_query_labels():
    # CLAUDE.md rule 5: permuting the labels of the test patients changes no score or threshold
    run_split_patient, sim, xmean, patients, s, cfg = _toy_patient_stage1()
    labels = sorted(patients.label.unique())
    r1 = run_split_patient(sim, xmean, patients, s.patients, cfg, labels)
    roles = s.patients.set_index("patient_id")
    p2 = patients.copy()
    rng = np.random.default_rng(1)
    for flag in (True, False):
        sel = p2.patient_id.map(roles.role).eq("test_seen") & p2.patient_id.map(roles.is_nomatch).eq(flag)
        p2.loc[sel, "label"] = rng.permutation(p2.loc[sel, "label"].to_numpy())
    r2 = run_split_patient(sim, xmean, p2, s.patients, cfg, labels)
    for sc in cfg["scores"]:
        np.testing.assert_array_equal(r1.per_query[sc].to_numpy(), r2.per_query[sc].to_numpy())
    pd.testing.assert_frame_equal(r1.thresholds, r2.thresholds)


def test_group_b_redraw_is_deterministic_and_failure_is_reported():
    from refusal.splits import NoValidHeldOut
    meta, p, cfg, sib = _toy_meta_v23()
    a = make_split(meta, p, 0, "far", cfg, sib, max_attempts=200, group_b_attempt=2)
    b = make_split(meta, p, 0, "far", cfg, sib, max_attempts=200, group_b_attempt=2)
    pd.testing.assert_frame_equal(a.patients, b.patients)
    assert a.info["group_b_attempt"] == 2
    with pytest.raises(NoValidHeldOut):          # impossible minimum -> the caller must redraw Group B
        make_split(meta, p, 0, "far", cfg | {"min_group_b_nomatch_patients": 10_000}, sib, max_attempts=5)


# --- Stage 2 (M4a): unseen-site queries with frozen thresholds ----------------------------------------
def test_stage2_unseen_queries_use_frozen_thresholds():
    run_split_patient, sim, xmean, patients, s, cfg = _toy_patient_stage1()
    labels = sorted(patients.label.unique())
    r0 = run_split_patient(sim, xmean, patients, s.patients, cfg, labels)
    r1 = run_split_patient(sim, xmean, patients, s.patients, cfg, labels, unseen=True)
    pd.testing.assert_frame_equal(r0.thresholds, r1.thresholds)           # adding Group B queries changes nothing
    pd.testing.assert_frame_equal(r0.per_query, r1.per_query)
    b = s.patients[s.patients.role == "test_unseen"]
    u = r1.per_query_unseen
    assert set(u.patient_id) == set(b.patient_id) and u.patient_id.is_unique
    assert set(u.hospital) == set(s.group_b)
    arch = set(s.patients.loc[s.patients.role == "archive", "patient_id"])
    assert set(u.top1_patient) <= arch
    # stored counts (v2.4): answered + errors for every rule and alpha
    pt = r1.point_unseen
    assert pt[("n_queries", "", "", "")] == len(u)
    for (m, sc, rule, a), v in pt.items():
        if m == "n_answered":
            assert v == pytest.approx(pt[("coverage", sc, rule, a)] * len(u))
            assert pt[("n_errors_answered", sc, rule, a)] <= v


def test_stage2_unseen_scores_ignore_query_labels():
    run_split_patient, sim, xmean, patients, s, cfg = _toy_patient_stage1()
    labels = sorted(patients.label.unique())
    r1 = run_split_patient(sim, xmean, patients, s.patients, cfg, labels, unseen=True)
    roles = s.patients.set_index("patient_id")
    p2 = patients.copy()
    rng = np.random.default_rng(3)
    for flag in (True, False):
        sel = p2.patient_id.map(roles.role).eq("test_unseen") & p2.patient_id.map(roles.is_nomatch).eq(flag)
        p2.loc[sel, "label"] = rng.permutation(p2.loc[sel, "label"].to_numpy())
    r2 = run_split_patient(sim, xmean, p2, s.patients, cfg, labels, unseen=True)
    for sc in cfg["scores"]:
        np.testing.assert_array_equal(r1.per_query_unseen[sc].to_numpy(), r2.per_query_unseen[sc].to_numpy())


def test_split_4x4_assertions():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "make_splits_4x4", Path(__file__).resolve().parents[1] / "scripts" / "make_splits_4x4.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rows = []
    for g, centres in (("A", ["A1", "A2"]), ("B", ["B1", "B2"])):
        for c in centres:
            for d in ("lungA", "lungB", "breast"):
                for i in range(6):
                    rows.append({"patient_id": f"{c}_{d}_{i}", "hospital": c, "centre": c, "broker": False,
                                 "label": d, "organ": "x", "group": g})
    p = pd.DataFrame(rows)
    cfg = {"match_shares": {"archive": 0.6, "calibration": 0.2, "test_seen": 0.2},
           "nomatch_shares": {"calibration": 0.5, "test_seen": 0.5}}
    s = mod.make_split_4x4(p, 0, "breast", 2, cfg)
    assert (s.loc[s.group == "B", "role"] == "test_unseen").all()
    assert "breast" not in set(s.loc[s.role == "archive", "label"])
    s.loc[s.index[(s.group == "A") & s.is_nomatch][0], "role"] = "archive"      # leak a held-out patient
    with pytest.raises(AssertionError):
        mod.check_split_4x4(s, "breast")
