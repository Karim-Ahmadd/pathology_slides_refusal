"""M4a decision and statistics code: Clopper–Pearson share CI, standardised risk, per-split Stage 2 values,
the RQ2 decision table (§13) and the RQ1 rule-part verdict (§13 v2.4), on tiny hand-computed examples."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "figures"))


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rq2 = _load(ROOT / "scripts" / "rq2_stage2.py", "rq2_stage2")
tables_stage2 = _load(ROOT / "figures" / "tables_stage2.py", "tables_stage2")
table_rq1 = _load(ROOT / "figures" / "table_rq1.py", "table_rq1")


def test_clopper_pearson_two_sided():
    lo, hi = rq2.clopper_pearson(0, 10)
    assert lo == 0.0 and hi == pytest.approx(1 - 0.025 ** (1 / 10), abs=1e-6)       # 0.3085
    lo, hi = rq2.clopper_pearson(10, 10)
    assert hi == 1.0 and lo == pytest.approx(0.025 ** (1 / 10), abs=1e-6)             # 0.6915
    lo, hi = rq2.clopper_pearson(1, 2)
    assert lo == pytest.approx(0.0126, abs=1e-4) and hi == pytest.approx(0.9874, abs=1e-4)
    assert all(np.isnan(rq2.clopper_pearson(0, 0)))


def test_standardised_risk():
    # pi = 0.5, all no-match accepted with FPIR 0.2, match answered 0.6 with 10% wrong votes:
    # errors = 0.5*0.2 + 0.5*0.6*0.1 = 0.13, answered = 0.1 + 0.3 = 0.4 -> 0.325
    assert rq2.standardised_risk(0.5, 0.2, 0.6, 0.1) == pytest.approx(0.325)
    assert rq2.standardised_risk(0.0, 0.2, 0.6, 0.1) == pytest.approx(0.1)            # no no-match: wrong-vote rate
    assert np.isnan(rq2.standardised_risk(0.5, 0.0, 0.0, 0.0))                        # nothing answered


def test_split_values_counts():
    q = pd.DataFrame({"patient_id": list("abcdef"), "is_nomatch": [0, 0, 0, 1, 1, 1],
                      "vote_correct": [1, 1, 0, 0, 0, 0], "r1": [0.9, 0.8, 0.7, 0.85, 0.3, 0.2]})
    taus = {("r1", "risk_controlled", 0.1): 0.75}
    v = rq2.split_values(q, np.arange(6), taus, ["r1"], ["risk_controlled"], [0.1], [0.05], pi_ref=0.5)
    # answered: a, b (correct matches) and d (no-match) -> risk 1/3, coverage 3/6
    assert v[("risk", "r1", "risk_controlled", 0.1)] == pytest.approx(1 / 3)
    assert v[("coverage", "r1", "risk_controlled", 0.1)] == pytest.approx(0.5)
    assert v[("fpir", "r1", "risk_controlled", 0.1)] == pytest.approx(1 / 3)
    assert v[("wrong_vote_rate", "r1", "risk_controlled", 0.1)] == 0.0
    assert v[("false_refusal_rate", "r1", "risk_controlled", 0.1)] == pytest.approx(1 / 3)
    assert v[("auroc", "r1", "", "")] == pytest.approx(7 / 9)
    # standardised to pi = 0.5 (here equal to the actual share) gives the plain risk back
    assert v[("risk_std", "r1", "risk_controlled", 0.1)] == pytest.approx(1 / 3)


def _frozen_row(**kw):
    base = dict(comparison="main", encoder="conch_v15", level="far", score="r1", rule="risk_controlled", alpha=0.2,
                n_seeds=10, seeds_certified=5, seeds_answering_unseen=5, seeds_unseen_risk_gt_alpha=1,
                degradation_risk=False)
    return base | kw


def test_rq2_decision_table_cases():
    d = pd.DataFrame([dict(comparison="main", encoder="conch_v15", level=lv, score="r1", delta_auroc=dl,
                           ci_low=lo, ci_high=hi, wilcoxon_p=0.01, degradation_auroc=lo > 0)
                      for lv, dl, lo, hi in [("far", 0.05, 0.01, 0.09), ("near", 0.0, -0.02, 0.02),
                                             ("very_near", 0.0, -0.02, 0.02)]])
    f = pd.DataFrame([_frozen_row(level="far"),                                   # AUROC drop only
                      _frozen_row(level="near", degradation_risk=True),           # risk only
                      _frozen_row(level="very_near", seeds_certified=0, seeds_answering_unseen=0,
                                  seeds_unseen_risk_gt_alpha=0)])                # not certifiable
    t = tables_stage2.decision_table(d, f).set_index("Level")
    assert t.loc["far", "Degradation declared (§13)"] == "yes" and t.loc["far", "AUROC drop"] == "yes"
    assert t.loc["near", "Degradation declared (§13)"] == "yes" and t.loc["near", "AUROC drop"] == "no"
    assert "above α" in t.loc["near", "Unseen risk, risk-controlled"]
    assert t.loc["very_near", "Degradation declared (§13)"] == "no"
    assert "not certifiable" in t.loc["very_near", "Unseen risk, risk-controlled"]
    f2 = pd.DataFrame([_frozen_row(level="far", seeds_certified=2, seeds_answering_unseen=2)])
    t2 = tables_stage2.decision_table(d.iloc[:1], f2)
    assert "(few seeds, not counted)" in t2["Unseen risk, risk-controlled"].iloc[0]
    # v2.5: a risk verdict on < 3 certified seeds is not counted
    f3 = pd.DataFrame([_frozen_row(level="near", seeds_certified=2, seeds_answering_unseen=2, degradation_risk=True)])
    t3 = tables_stage2.decision_table(d.iloc[1:2], f3)
    assert t3["Degradation declared (§13)"].iloc[0] == "no"


def test_rq1_rule_verdict():
    v = table_rq1.rule_verdict
    assert v(1.0, 0.6, 10, 0.05) == "yes"                                   # RC always holds, HS fails 4/10
    assert v(0.9, 0.6, 10, 0.05) == "no"                                    # one failure in 10 > delta
    assert v(1.0, 1.0, 10, 0.05) == "no (tie with HS)"                      # tie = not met (v2.5)
    assert v(1.0, float("nan"), 0, 0.05) == "yes"                           # HS answers in no seed


def test_rq1_pooled_rule():
    rule = pd.DataFrame([
        {"Track": "t", "Encoder": "E", "α": "0.1", "RC: seeds answering": 10, "RC: risk > α": 0,
         "HS: seeds answering": 10, "HS: risk > α": 4},
        {"Track": "t", "Encoder": "E", "α": "0.1", "RC: seeds answering": 10, "RC: risk > α": 1,
         "HS: seeds answering": 10, "HS: risk > α": 6},
        {"Track": "t", "Encoder": "E", "α": "0.2", "RC: seeds answering": 0, "RC: risk > α": 0,
         "HS: seeds answering": 5, "HS: risk > α": 1}])
    t = table_rq1.pooled_rule(rule, 0.05)
    r = t.iloc[0]
    assert r["Cells pooled"] == 2
    assert r["RC: runs with risk > α [CP 95% CI]"].startswith("1/20 = 0.050 [0.001, 0.249]")
    assert r["HS: runs with risk > α [CP 95% CI]"].startswith("10/20 = 0.500")
    assert float(r["Fisher exact p (RC vs HS)"]) < 0.01                      # 1/20 vs 10/20
    assert r["RC consistent with ≤ δ = 0.05 failures"] == "yes"
    assert t.iloc[1]["RC: runs with risk > α [CP 95% CI]"] == "–"
    from refusal.metrics import clopper_pearson_interval
    lo, hi = clopper_pearson_interval(0, 10)
    assert lo == 0.0 and hi == pytest.approx(1 - 0.025 ** 0.1, abs=1e-6)
