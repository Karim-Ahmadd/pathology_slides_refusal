"""Vault candidates (methodology v2.14 §15c) on hand-computed examples; seed, split and layer guards."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from refusal.layer_features import LAYERS, check_layer_spec, layer_names, tile_ids_sha256
from refusal.vault_scores import (
    EncoderData,
    add_candidates,
    archive_cdf,
    assert_new_seeds,
    c_r1r3_lcs,
    cmc,
    cmc_soft4,
    ctrl_r1r3,
    lcs_soft,
    score_role,
    split_roles,
    top_share,
)

A, B, C = 0, 1, 2


# --- pure functions ---------------------------------------------------------------------------------------------
def test_archive_cdf_is_the_weak_empirical_cdf():
    arch = np.array([0.5, 0.2, 0.9, 0.5])
    # #{v <= x} / 4: below every value 0, ties counted, at or above the largest 1
    assert archive_cdf([0.1, 0.2, 0.5, 0.6, 0.9, 1.0], arch).tolist() == [0.0, 0.25, 0.75, 0.75, 1.0, 1.0]


def test_top_share_and_lcs_soft():
    assert top_share(np.array([[A, A, B, A, C]]), np.array([A]))[0] == pytest.approx(0.6)
    # three layers' shares 0.4, 0.6, 1.0 and r3 = 0.8 -> (0.4 + 0.6 + 1.0 + 0.8) / 4
    v = lcs_soft([np.array([0.4]), np.array([0.6]), np.array([1.0])], np.array([0.8]))
    assert v[0] == pytest.approx(0.7)


def test_rank_averages():
    assert ctrl_r1r3(np.array([0.2]), np.array([0.6]))[0] == pytest.approx(0.4)
    assert c_r1r3_lcs(np.array([0.3]), np.array([0.6]), np.array([0.9]))[0] == pytest.approx(0.6)
    assert cmc(np.array([1.0]), np.array([0.5]))[0] == pytest.approx(0.75)


def test_cmc_soft4_uses_the_base_vote_for_every_encoder():
    vote = np.array([A])
    tops = [np.array([[A] * 5]), np.array([[A, A, A, B, B]]), np.array([[B, A, B, B, C]]), np.array([[B] * 5])]
    # shares of A: 1.0, 0.6, 0.2, 0.0 -> mean 0.45
    assert cmc_soft4(tops, vote)[0] == pytest.approx(0.45)


# --- per-split scoring on a tiny example (k = 3, one tile per patient) -----------------------------------------------
def _tiny():
    """Archive patients 0-5 with diagnoses A A A B B B; patient 6 = a query. Study similarity of the query to the
    archive: 0.9 0.8 0.1 0.7 0.2 0.3 -> top-3 = 0 (A), 1 (A), 3 (B): vote A, r1 0.9, r3 2/3.
    Layer similarity of the query: 0.1 0.2 0.3 0.9 0.8 0.7 -> top-3 = 3, 4, 5 (all B): share of A = 0."""
    rng = np.random.default_rng(0)
    sim = rng.uniform(0, 0.5, size=(7, 7))
    sim[6, :6] = [0.9, 0.8, 0.1, 0.7, 0.2, 0.3]
    lay = rng.uniform(0, 0.5, size=(7, 7))
    lay[6, :6] = [0.1, 0.2, 0.3, 0.9, 0.8, 0.7]
    np.fill_diagonal(sim, 1.0)                                  # an archive patient is most similar to itself
    np.fill_diagonal(lay, 1.0)
    e = EncoderData("enc", sim, tile_best=sim.astype(np.float32), starts=np.arange(7), ends=np.arange(1, 8),
                    layer_sims={"block1": lay})
    return e, np.arange(6), np.array([A, A, A, B, B, B])


def test_score_role_hand_example():
    e, arch, la = _tiny()
    s = score_role(e, np.array([6]), arch, la, n_labels=3, lopo=False, k=3)
    assert s["vote"][0] == A and s["r1"][0] == pytest.approx(0.9) and s["r3"][0] == pytest.approx(2 / 3)
    assert s["tc"][0] == 1.0                                    # the single tile's nearest archive tile is patient 0 (A)
    assert s["lcs_share_block1"][0] == 0.0
    assert lcs_soft([s["lcs_share_block1"]], s["r3"])[0] == pytest.approx(1 / 3)


def test_archive_rows_are_leave_one_patient_out():
    e, arch, la = _tiny()
    s = score_role(e, arch, arch, la, n_labels=3, lopo=True, k=3)
    assert not np.any(s["top_idx"] == arch[:, None]), "an archive patient retrieved itself (study embedding)"
    assert (s["r1"] < 1.0).all() and (s["tc"] <= 1.0).all()
    # the layer retrieval excludes the patient too: with the diagonal at 1 its own diagnosis would always count
    with_self = score_role(e, arch, arch, la, n_labels=3, lopo=False, k=3)
    assert (with_self["r1"] == 1.0).all()
    # layer retrieval: LOPO shares differ from the with-self shares (where the patient itself was the top match)
    lay_top_self = np.argmax(e.layer_sims["block1"][np.ix_(arch, arch)], axis=1)
    assert (lay_top_self == np.arange(6)).all()
    assert not np.array_equal(s["lcs_share_block1"], with_self["lcs_share_block1"])


def test_add_candidates_cdf_over_the_same_encoders_archive():
    def roles(r1, r3, share, top, vote):
        n = len(r1)
        return {"r1": np.array(r1), "r2": np.zeros(n), "r3": np.array(r3), "vote": np.array(vote),
                "top_labels": np.array(top), "lcs_share_x": np.array(share)}
    base = {"e1": {"archive": roles([0.1, 0.5, 0.9], [0.2, 0.6, 1.0], [0.0, 0.5, 1.0],
                                    [[A, A], [A, B], [B, B]], [A, A, B]),
                   "calibration": roles([0.5], [0.6], [0.5], [[A, B]], [A])},
            "e2": {"archive": roles([0.3, 0.4, 0.8], [0.0, 0.5, 1.0], [0.0, 0.5, 1.0],
                                    [[A, A], [B, B], [B, B]], [A, B, B]),
                   "calibration": roles([0.9], [1.0], [1.0], [[A, A]], [A])}}
    add_candidates(base, {"e1": "r1", "e2": "r3"}, {"e1": ["x"], "e2": ["x"]}, ["e1", "e2"])
    c = base["e1"]["calibration"]
    # e1 calibration: F(r1 = 0.5) = 2/3, F(r3 = 0.6) = 2/3 -> ctrl = 2/3
    assert c["ctrl_r1r3"][0] == pytest.approx(2 / 3)
    # lcs_soft = (0.5 + 0.6) / 2 = 0.55; archive lcs_soft = 0.1, 0.55, 1.0 -> F = 2/3; c_r1r3_lcs = 2/3
    assert c["lcs_soft"][0] == pytest.approx(0.55) and c["c_r1r3_lcs"][0] == pytest.approx(2 / 3)
    # cmc_soft4 = mean(share of A in e1's [A, B] = 0.5, in e2's [A, A] = 1.0) = 0.75
    # e1 archive cmc_soft4 (votes A, A, B): row 0 mean(1, 1) = 1; row 1 mean(0.5, 0) = 0.25; row 2 mean(1, 1) = 1
    # F(0.75) = 1/3; F(primary r1 = 0.5) = 2/3 -> cmc = 0.5
    assert c["cmc_soft4"][0] == pytest.approx(0.75) and c["cmc"][0] == pytest.approx(0.5)


def test_scores_never_read_query_labels():
    """Permuting the diagnoses of the query patients (not the archive's) leaves every score unchanged."""
    from refusal.vault_scores import score_split, SplitRoles
    e, arch, la = _tiny()
    names = ["A", "B", "C"]
    patients = pd.DataFrame({"patient_id": [f"p{i}" for i in range(7)], "label": [names[x] for x in la] + ["A"]})
    sr = SplitRoles({"archive": arch, "calibration": np.array([], int), "test_seen": np.array([6]),
                     "test_unseen": np.array([], int)}, np.array(["H"] * 7), np.zeros(7, bool))
    s1 = score_split({"enc": e}, patients, names, sr, k=3)["enc"]["test_seen"]
    s2 = score_split({"enc": e}, patients.assign(label=patients.label.where(patients.index < 6, "C")), names, sr,
                     k=3)["enc"]["test_seen"]
    for k in ("vote", "r1", "r3", "tc", "lcs_share_block1", "top_labels"):
        assert np.array_equal(s1[k], s2[k])


# --- guards -----------------------------------------------------------------------------------------------------
def test_vault_seeds_must_be_new_and_exactly_400_409():
    earlier = list(range(10)) + list(range(100, 110)) + list(range(200, 210)) + list(range(300, 310))
    assert_new_seeds(range(400, 410), earlier)
    with pytest.raises(AssertionError):
        assert_new_seeds([300] + list(range(401, 410)), earlier)
    with pytest.raises(AssertionError):
        assert_new_seeds(range(400, 410), earlier + [405])
    with pytest.raises(AssertionError):
        assert_new_seeds(range(400, 409), earlier)
    from refusal.vault_scores import EARLIER_SEEDS                           # hard-coded, not only the config's list
    assert set(EARLIER_SEEDS) == set(earlier)


def _split(roles, hospitals, nomatch):
    return pd.DataFrame({"patient_id": [f"p{i}" for i in range(len(roles))], "role": roles,
                         "hospital": hospitals, "is_nomatch": nomatch})


def test_split_roles_rejects_leakage():
    patients = pd.DataFrame({"patient_id": [f"p{i}" for i in range(6)], "label": ["a", "a", "b", "b", "a", "c"]})
    ok = _split(["archive", "archive", "archive", "calibration", "test_seen", "test_unseen"],
                ["H1", "H1", "H2", "H3", "H1", "H9"], [False, False, False, False, False, True])
    sr = split_roles(patients, ok, ["a", "b", "c"])
    assert sr.idx["test_unseen"].tolist() == [5]
    bad_hosp = ok.assign(hospital=["H1", "H1", "H2", "H3", "H1", "H2"])        # Group B hospital in the archive
    with pytest.raises(AssertionError):
        split_roles(patients, bad_hosp, ["a", "b", "c"])
    bad_cal = ok.assign(hospital=["H1", "H1", "H2", "H9", "H1", "H9"])         # Group B hospital in calibration
    with pytest.raises(AssertionError):
        split_roles(patients, bad_cal, ["a", "b", "c"])
    bad_flag = ok.assign(is_nomatch=[False] * 6)                                # c is not in the archive
    with pytest.raises(AssertionError):
        split_roles(patients, bad_flag, ["a", "b", "c"])


def test_layer_spec_and_names():
    check_layer_spec({k: list(v) for k, v in LAYERS.items()})
    with pytest.raises(AssertionError):
        check_layer_spec({**LAYERS, "uni2_h": [8, 12, 18]})
    assert layer_names("conch_v15") == ["block8", "block12", "block18"]
    assert layer_names("resnet50") == ["layer1", "layer2", "layer4"]
    assert tile_ids_sha256(["a", "b"]) != tile_ids_sha256(["b", "a"])          # the order is part of the fingerprint
