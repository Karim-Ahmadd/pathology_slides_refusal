"""M4b Stage 3 analysis and recalibration logic on tiny hand-computed examples (methodology v2.5 §9, §12, §13)."""

import importlib.util
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from refusal.metrics import select_threshold_risk_controlled

ROOT = Path(__file__).resolve().parents[1]


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rq3 = _load(ROOT / "scripts" / "rq3_stage3.py", "rq3_stage3")
s3 = _load(ROOT / "scripts" / "run_stage3_patient.py", "run_stage3_patient")


def _q():
    # 4 match (3 correct votes) + 2 no-match; answered: m1 (ok), m2 (wrong), n1
    return pd.DataFrame({"is_nomatch": [False, False, False, False, True, True],
                         "vote_correct": [True, False, True, True, False, False],
                         "true_label": ["a", "a", "b", "b", "c", "c"], "vote": ["a", "b", "b", "a", "a", "a"],
                         "r1": [0.9, 0.8, 0.3, 0.2, 0.85, 0.1],
                         "answer_r1_risk_controlled_0.2": [1, 1, 0, 0, 1, 0]})


def test_side_values_hand_example():
    q = _q()
    spec = [("r1", "risk_controlled", 0.2, "answer_r1_risk_controlled_0.2")]
    v = rq3.side_values(q, np.ones(6), ["r1"], spec, pi=None, closed_set=True, with_auroc=True)
    k = ("r1", "risk_controlled", 0.2)
    assert v[("risk",) + k] == pytest.approx(2 / 3)                  # m2 wrong + n1
    assert v[("coverage",) + k] == pytest.approx(3 / 6)
    assert v[("fpir",) + k] == pytest.approx(1 / 2)
    assert v[("wrong_vote_rate",) + k] == pytest.approx(1 / 2)
    assert v[("risk_std",) + k] == pytest.approx(2 / 3)              # own no-match share: unchanged
    assert v[("coverage_std",) + k] == pytest.approx(1 / 2)
    assert v[("top5_accuracy", "", "", "")] == pytest.approx(3 / 4)
    # AUROC: match [0.9, 0.8, 0.3, 0.2] vs no-match [0.85, 0.1]: pairs won 2+1+1+1 = 5 of 8
    assert v[("auroc", "r1", "", "")] == pytest.approx(5 / 8)
    # standardised to pi = 0.5: FPIR 0.5, A = 0.5, w = 0.5 -> (0.25 + 0.125) / (0.25 + 0.25) = 0.75; coverage 0.5
    v2 = rq3.side_values(q, np.ones(6), ["r1"], spec, pi=0.5, closed_set=False, with_auroc=False)
    assert v2[("risk_std",) + k] == pytest.approx(0.75)
    assert v2[("coverage_std",) + k] == pytest.approx(0.5)
    # bootstrap weights = repetition
    w = np.array([2, 0, 1, 1, 1, 3])
    v3 = rq3.side_values(q, w.astype(float), ["r1"], spec, pi=None, closed_set=True, with_auroc=True)
    qq = q.loc[q.index.repeat(w)].reset_index(drop=True)
    v4 = rq3.side_values(qq, np.ones(len(qq)), ["r1"], spec, pi=None, closed_set=True, with_auroc=True)
    for key in v4:
        assert v3[key] == pytest.approx(v4[key])


def _metrics_row(**kw):
    base = dict(encoder="conch_v15", level="near", repair="centring", score="r1", metric="auroc", rule="", alpha=np.nan,
                seen=0.87, none=0.82, repaired=0.85, diff=0.03, diff_ci_low=0.01, diff_ci_high=0.05,
                gap_closed=0.6, gap_closed_ci_low=0.2, gap_closed_ci_high=0.9, wilcoxon_p=0.01, n_seeds=10,
                n_paired_seeds=10, gap_in_metric=True)
    return base | kw


def test_rq3_decisions():
    cs = lambda rep, lv, d: [_metrics_row(repair=rep, level=lv, score="", metric=m, diff=d)  # noqa: E731
                             for m in ("top5_accuracy", "top5_macro_f1_true_labels")]
    m = pd.DataFrame([_metrics_row(), *cs("centring", "near", -0.01),                       # works
                      _metrics_row(repair="combat"), *cs("combat", "near", -0.03),           # closed-set loss 3 pts
                      _metrics_row(level="far", gap_closed=0.9), *cs("centring", "far", 0.0),  # not declared
                      _metrics_row(repair="znorm", metric="risk_std", rule="risk_controlled", alpha=0.2, gap_closed=0.4),
                      _metrics_row(repair="znorm", metric="risk_std", rule="risk_controlled", alpha=0.1,
                                   gap_closed=np.nan, gap_in_metric=False)])
    declared = pd.DataFrame([{"encoder": "conch_v15", "level": "near", "score": "r1", "delta_auroc": 0.05, "declared": True},
                             {"encoder": "conch_v15", "level": "far", "score": "r1", "delta_auroc": 0.0, "declared": False}])
    rq = {"alphas": [0.1, 0.2], "gap_closed_min": 0.5, "closed_set_max_loss": 0.02, "min_seeds": 3}
    d = rq3.decisions(m, declared, rq)
    v = {(r.level, r.repair): r.verdict for r in d[d.metric == "auroc"].itertuples()}
    assert v[("near", "centring")] == "works"
    assert v[("near", "combat")] == "does not work"
    assert v[("far", "centring")] == "no degradation declared"
    z = d[d.repair == "znorm"].set_index("alpha").verdict
    assert z[0.2] == "does not work" and z[0.1] == "no gap in this metric"
    m2 = m.copy()
    m2.loc[m2.repair == "centring", "n_paired_seeds"] = 2
    d2 = rq3.decisions(m2, declared, rq)
    assert d2[(d2.repair == "centring") & (d2.level == "near")].verdict.iloc[0].startswith("not computable")


def test_gap_closed_direction():
    g = rq3.gap_closed
    assert g("auroc", 0.87, 0.82, 0.85) == pytest.approx(0.6)
    assert np.isnan(g("auroc", 0.80, 0.82, 0.85))                # no AUROC gap: none better than seen
    assert g("risk_std", 0.08, 0.12, 0.10) == pytest.approx(0.5)
    # reviewer case: unseen standardised risk already below seen -> no gap, even if a repair moves it towards seen
    assert np.isnan(g("risk_std", 0.081, 0.049, 0.07))


def test_recalibration_excludes_recal_patients_and_eligibility():
    rng = np.random.default_rng(0)
    rows = []
    for h, n in (("H_big", 70), ("H_small", 40)):
        for i in range(n):
            rows.append({"patient_id": f"{h}_{i:03d}", "hospital": h, "is_nomatch": bool(rng.random() < 0.3),
                         "vote_correct": bool(rng.random() < 0.8), "r1": float(rng.random()),
                         "answer_r1_risk_controlled_0.2": 0})
    base = pd.DataFrame(rows)
    rule = partial(select_threshold_risk_controlled, delta=0.05, min_coverage_start=0.1)
    grid = np.r_[np.linspace(0.99, 0.0, 50), -np.inf]
    v = {"n_recal": 30, "min_patients": 60, "pooled": False}
    test, recs = s3.recalibrate(base, "r1", grid, rule, [0.2], {0.2: 0.5}, v, 300, 0)
    assert set(test.hospital) == {"H_big"} and len(test) == 40                        # 70 - 30
    order = s3.recal_order(base.patient_id[base.hospital == "H_big"].to_numpy(), 300, 0, "H_big")
    assert not set(order[:30]) & set(test.patient_id)                                 # recal patients never tested
    rec = pd.DataFrame(recs).set_index("hospital")
    assert not rec.loc["H_small", "eligible"] and rec.loc["H_big", "eligible"]
    assert (test["frozen_answer_r1_risk_controlled_0.2"] == 0).all()
    tau = rec.loc["H_big", "tau_b"]
    assert ((test.r1 >= tau).astype(int) == test["answer_r1_risk_controlled_0.2"]).all()
    # the same patients recalibrate at every level of a seed (rng does not depend on the level)
    t2, _ = s3.recalibrate(base, "r1", grid, rule, [0.2], {0.2: 0.5}, v, 300, 0)
    assert list(t2.patient_id) == list(test.patient_id)
