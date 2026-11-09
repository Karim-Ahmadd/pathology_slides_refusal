"""Refusal scores (concepts §17), archive search with leave-one-patient-out, and split assertions."""

import numpy as np
import pandas as pd
import pytest

from refusal.retrieval import l2_normalise, majority_vote, refusal_scores, search
from refusal.splits import check_split, make_split, patient_table

# --- concepts §17 worked example ---------------------------------------------
D, L, T, M = 0, 1, 2, 3   # ductal, lobular, tubular, mucinous (mucinous absent from the archive)
EXAMPLE = {
    "M1": ([0.88, 0.86, 0.85, 0.80, 0.79], [D, D, D, L, D], (0.88, 0.08, 0.8)),
    "M2": ([0.81, 0.79, 0.74, 0.73, 0.70], [L, L, D, L, L], (0.81, 0.07, 0.8)),
    "N1": ([0.84, 0.83, 0.82, 0.81, 0.80], [D, L, D, T, L], (0.84, 0.01, 0.4)),
    "N2": ([0.76, 0.75, 0.74, 0.72, 0.70], [L, D, L, D, T], (0.76, 0.01, 0.4)),
}


def _label_max(sims, labels, n_labels=4):
    lm = np.full(n_labels, -np.inf)
    for s, lab in zip(sims, labels):
        lm[lab] = max(lm[lab], s)
    return lm


@pytest.mark.parametrize("name", list(EXAMPLE))
def test_scores_concepts_17(name):
    sims, labels, (r1, r2, r3) = EXAMPLE[name]
    sc = refusal_scores(np.array([sims]), np.array([labels]), np.array([_label_max(sims, labels)]))
    assert sc["r1"][0] == pytest.approx(r1)
    assert sc["r2"][0] == pytest.approx(r2)
    assert sc["r3"][0] == pytest.approx(r3)


def test_scores_variants_and_vote():
    sims, labels, _ = EXAMPLE["N1"]
    sc = refusal_scores(np.array([sims]), np.array([labels]), np.array([_label_max(sims, labels)]))
    assert sc["vote"][0] == D                              # 2 ductal vs 2 lobular: ductal ranks first
    assert sc["r2_plain"][0] == pytest.approx(0.01)        # 0.84 - 0.83
    w = 1 / np.arange(1, 6)
    assert sc["r3_rank"][0] == pytest.approx((w[0] + w[2]) / w.sum())
    # the vote ignores the query label entirely; ties resolve by rank
    assert majority_vote(np.array([[L, D, D, L, T]]))[0] == L


def test_r2_uses_best_other_diagnosis_beyond_top5():
    # top-5 all ductal; best lobular lies outside the top-5 at 0.5
    sims, labels = [0.9, 0.89, 0.88, 0.87, 0.86], [D] * 5
    lm = np.array([[0.9, 0.5, -np.inf, -np.inf]])
    sc = refusal_scores(np.array([sims]), np.array([labels]), lm)
    assert sc["r2"][0] == pytest.approx(0.4) and sc["r3"][0] == 1.0


def test_search_leave_one_patient_out():
    rng = np.random.default_rng(0)
    x = l2_normalise(rng.normal(size=(60, 8)))
    groups = np.repeat(np.arange(12), 5)          # 12 patients x 5 tiles
    labels = np.repeat(np.arange(3), 20)
    res = search(x, labels, groups, x, groups, n_labels=3, k=5)
    assert not np.any(groups[res.top_idx] == groups[:, None])          # never its own patient
    # brute force check of top-1 and per-label maxima
    sim = x @ x.T
    sim[groups[:, None] == groups[None, :]] = -np.inf
    np.testing.assert_allclose(res.top_sims[:, 0], sim.max(1), atol=1e-5)
    for c in range(3):
        np.testing.assert_allclose(res.label_max[:, c], sim[:, labels == c].max(1), atol=1e-5)
    # without LOPO a tile finds itself first
    res2 = search(x, labels, groups, x, None, n_labels=3, k=5)
    assert np.all(res2.top_idx[:, 0] == np.arange(60))


# --- splits ---------------------------------------------------------------------
def _toy_meta():
    rows = []
    hospitals = ["H1", "H2", "H3", "H4", "BROKER"]
    dx = {"lungA": "lung", "lungB": "lung", "kidA": "kidney", "kidB": "kidney", "breast": "breast", "skin": "skin"}
    pid = 0
    for h in hospitals:
        for d in dx:
            for _ in range(12):
                for t in range(3):
                    rows.append({"tile_id": f"t{pid}_{t}", "patient_id": f"P{pid}", "centre": h, "label": d})
                pid += 1
    meta = pd.DataFrame(rows)
    hosp = {h: {"hospital": h, "broker": h == "BROKER"} for h in hospitals}
    diag = {d: {"organ": o} for d, o in dx.items()}
    sib = {"lung": ["lungA", "lungB"], "kidney": ["kidA", "kidB"]}
    cfg = {"b_patient_share": 0.15, "min_a_patients_per_diagnosis": 10, "nomatch_patient_share": [0.15, 0.4],
           "match_shares": {"archive": 0.6, "calibration": 0.2, "test_seen": 0.2},
           "nomatch_shares": {"calibration": 0.5, "test_seen": 0.5}}
    return meta, patient_table(meta, hosp, diag), cfg, sib


@pytest.mark.parametrize("level", ["far", "very_near"])
def test_make_split_passes_assertions(level):
    meta, p, cfg, sib = _toy_meta()
    s = make_split(meta, p, 0, level, cfg, sib)
    q = s.patients
    assert "BROKER" not in s.group_b and s.group_b
    assert not set(q[q.role == "archive"].label) & set(s.held_out)
    cal = q[q.role == "calibration"]
    assert cal.cal_tile_id.notna().all() and len(cal) == cal.patient_id.nunique()


def test_check_split_catches_patient_leak():
    meta, p, cfg, sib = _toy_meta()
    s = make_split(meta, p, 0, "far", cfg, sib)
    # move one Group B patient into the archive -> must fail
    i = s.patients.index[s.patients.role == "test_unseen"][0]
    s.patients.loc[i, "role"] = "archive"
    with pytest.raises(AssertionError):
        check_split(s, meta, cfg, sib)


def test_check_split_catches_held_out_in_archive():
    meta, p, cfg, sib = _toy_meta()
    s = make_split(meta, p, 1, "very_near", cfg, sib)
    i = s.patients.index[(s.patients.role == "test_seen") & s.patients.is_nomatch][0]
    s.patients.loc[i, "role"] = "archive"
    with pytest.raises(AssertionError):
        check_split(s, meta, cfg, sib)


def test_patient_table_rejects_unknown_centre():
    meta, _, _, _ = _toy_meta()
    with pytest.raises(ValueError):
        patient_table(meta, {"H1": {"hospital": "H1", "broker": False}}, {})


def test_check_split_catches_seen_site_without_archive():
    # B1: a seen-site query whose hospital has no archive patients is not "seen" (methodology §8)
    meta, p, cfg, sib = _toy_meta()
    s = make_split(meta, p, 0, "far", cfg, sib)
    q = s.patients
    h = q.loc[q.role == "test_seen", "hospital"].iloc[0]
    q.loc[(q.hospital == h) & (q.role == "archive"), "role"] = "test_seen"
    with pytest.raises(AssertionError):
        check_split(s, meta, cfg, sib)


def test_make_split_keeps_archive_patients_for_every_seen_hospital():
    # hospital H5 contributes only skin; when skin is held out it would have no archive cases -> redraw
    meta, _, cfg, sib = _toy_meta()
    extra = [{"tile_id": f"h5_{i}_{t}", "patient_id": f"Q{i}", "centre": "H5", "label": "skin"}
             for i in range(12) for t in range(3)]
    meta = pd.concat([meta, pd.DataFrame(extra)], ignore_index=True)
    hosp = {h: {"hospital": h, "broker": h == "BROKER"} for h in ["H1", "H2", "H3", "H4", "BROKER", "H5"]}
    diag = {d: {"organ": o} for d, o in {"lungA": "lung", "lungB": "lung", "kidA": "kidney", "kidB": "kidney",
                                          "breast": "breast", "skin": "skin"}.items()}
    p = patient_table(meta, hosp, diag)
    for seed in range(5):
        s = make_split(meta, p, seed, "far", cfg, sib)
        q = s.patients
        seen = set(q.loc[q.role.isin(["calibration", "test_seen"]), "hospital"])
        assert seen <= set(q.loc[q.role == "archive", "hospital"])


# --- Stage 1 on a toy split -------------------------------------------------------
def _toy_stage1():
    from refusal.stage1 import run_split
    meta, p, cfg, sib = _toy_meta()
    s = make_split(meta, p, 0, "very_near", cfg, sib)
    rng = np.random.default_rng(0)
    centers = {d: rng.normal(size=8) for d in sorted(meta.label.unique())}
    x = l2_normalise(np.stack([centers[d] + rng.normal(scale=0.8, size=8) for d in meta.label]))
    st_cfg = {"k": 5, "scores": ["r1", "r2", "r2_plain", "r3", "r3_rank", "maha"], "maha": {"archive_folds": 3},
              "thresholds": {"grid_points": 20, "alphas": [0.1, 0.2], "delta": 0.05, "min_coverage_start": 0.3,
                             "main_rules": ["handset", "risk_controlled"],
                             "sensitivity_rules": ["risk_controlled_nmin", "sgr", "handset_no_early_stop"]},
              "fpir": [0.01, 0.05], "tpr_for_fpr": 0.95}
    return run_split, meta, s, st_cfg, x


def test_scores_ignore_query_labels():
    # CLAUDE.md rule 5: permuting the labels of the test queries changes no score or threshold
    run_split, meta, s, cfg, x = _toy_stage1()
    labels = sorted(meta.label.unique())
    r1 = run_split(x, meta, s.patients, cfg, labels)
    test_pat = set(s.patients.loc[s.patients.role == "test_seen", "patient_id"])
    nm = dict(zip(s.patients.patient_id, s.patients.is_nomatch))
    meta2 = meta.copy()
    rng = np.random.default_rng(1)
    for flag in (True, False):      # permute within no-match and within match test tiles
        sel = meta2.patient_id.isin(test_pat) & meta2.patient_id.map(nm).eq(flag)
        meta2.loc[sel, "label"] = rng.permutation(meta2.loc[sel, "label"].to_numpy())
    r2 = run_split(x, meta2, s.patients, cfg, labels)
    for sc in cfg["scores"]:
        np.testing.assert_array_equal(r1.per_query[sc].to_numpy(), r2.per_query[sc].to_numpy())
    pd.testing.assert_frame_equal(r1.thresholds, r2.thresholds)


def test_bootstrap_resamples_whole_patients():
    from refusal.stage1 import bootstrap_rows, poisson_patient_counts
    pids = np.array(["a", "a", "a", "b", "b", "c"])
    counts = poisson_patient_counts(pids, n_boot=50, seed=0)
    assert list(counts.columns) == ["a", "b", "c"]
    for b in range(50):
        c = counts.loc[b, pids].to_numpy()
        idx = bootstrap_rows(c)
        got = pd.Series(pids[idx]).value_counts()
        for pid, n_tiles in {"a": 3, "b": 2, "c": 1}.items():
            assert got.get(pid, 0) == counts.loc[b, pid] * n_tiles   # all tiles of a patient, same count
