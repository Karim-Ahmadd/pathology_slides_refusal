"""EXPLORATION idea 3 - learned refusal judge (LRJ). NOT a study result.

Within each split and base encoder, a small model predicts "this answer is wrong" from retrieval evidence. It is
trained ONLY on archive-internal simulations of that split (base table rows, explore/sandbox.base_table):
- role "archive":    each archive patient queried leave-one-patient-out (wrong-vote cases; label = wrong vote)
- role "sim_hidden": each archive diagnosis in turn removed, its archive patients queried against the rest
                     (no-match cases; label = 1)
Never on the split's calibration, seen-test or Group B queries (docs/exploration.md rule 3). Score = 1 - P(wrong).
Archive rows (threshold grid) get out-of-fold predictions (5 folds grouped by patient); calibration / test / Group B
rows get the model fitted on all simulation rows. Threshold: §6 risk-controlled rule on the calibration set (yardstick).

Feature sets:
- basic: top-1..5 similarities, r1, r2, r3 of the base encoder (study scores only; ablation)
- own:   top-1..5 similarities, r1, r2, r3, TC, r4, CN of the base encoder
- cross: own + CMC features (cmc_vote, cmc_soft, cmc_soft_fm, cmc_soft4; explore/ideas/cmc.py) + the other encoders'
         r1 / r3 / TC with respect to their own votes
Models: logistic regression (standardised, C=1) and gradient boosting (sklearn HistGradientBoosting, depth 3,
200 iterations, lr 0.05, fixed random_state).

    python explore/ideas/lrj.py      # -> explore/results/lrj/, explore/figures/lrj_yardstick.png
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import report  # noqa: E402
import sandbox  # noqa: E402
from cmc import cmc_columns  # noqa: E402

BASIC = [f"top{j + 1}_sim" for j in range(sandbox.K)] + ["r1", "r2", "r3"]
OWN = BASIC + ["tc", "r4", "cn"]
FEATURE_SETS = ("basic", "own", "cross")
CMC = ["cmc_vote", "cmc_soft", "cmc_soft_fm", "cmc_soft4"]
TRAIN_ROLES = ("archive", "sim_hidden")
SEED = 0


def models() -> dict:
    return {
        "lr": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000)),
        "gb": lambda: HistGradientBoostingClassifier(max_depth=3, max_iter=200, learning_rate=0.05, random_state=SEED),
    }


def features(ts: dict[str, pd.DataFrame], base: str, fset: str) -> pd.DataFrame:
    t = ts[base]
    f = t[BASIC if fset == "basic" else OWN].copy()
    if fset == "cross":
        for c in CMC:
            f[c] = t[c]
        for e, o in ts.items():
            if e != base:
                for c in ("r1", "r3", "tc"):
                    f[f"{e}_{c}"] = o[c].to_numpy()
    return f.astype(float)


def judge(t: pd.DataFrame, f: pd.DataFrame, make) -> np.ndarray:
    """1 - P(wrong): trained on simulation rows only; archive rows out-of-fold (grouped by patient)."""
    role = t.role.to_numpy()
    tr = np.isin(role, TRAIN_ROLES)
    x, y, g = f.to_numpy()[tr], t.err.to_numpy()[tr], t.patient_id.to_numpy()[tr]
    out = np.full(len(t), np.nan)
    m = make().fit(x, y)
    q = ~tr
    out[q] = 1.0 - m.predict_proba(f.to_numpy()[q])[:, 1]                 # calibration, seen test, Group B
    arch_rows = np.flatnonzero(tr)
    oof = np.full(tr.sum(), np.nan)
    for fit, held in GroupKFold(n_splits=5).split(x, y, groups=g):
        oof[held] = 1.0 - make().fit(x[fit], y[fit]).predict_proba(x[held])[:, 1]
    out[arch_rows] = oof                                                  # grid source: out-of-fold
    assert not np.isnan(out[role != "sim_hidden"]).any()
    return out


if __name__ == "__main__":
    t0 = time.time()
    base = report.load_tables()
    tables, auc_train = {}, []
    for n in sandbox.split_names():
        ts = cmc_columns(sandbox.aligned(base, n))
        for e, t in ts.items():
            # rule 3 checks: training rows come from this split's archive only
            arch_ids = set(t.patient_id[t.role == "archive"])
            assert set(t.patient_id[t.role == "sim_hidden"]) <= arch_ids
            c = t.copy()
            for fset in FEATURE_SETS:
                f = features(ts, e, fset)
                for mname, make in models().items():
                    col = f"lrj_{mname}_{fset}"
                    c[col] = judge(t, f, make)
            tables[(e, n)] = c
        print(f"{n} ({time.time() - t0:.0f} s)", flush=True)
    variants = [f"lrj_{m}_{s}" for s in FEATURE_SETS for m in ("lr", "gb")]
    scores = {**sandbox.yardstick_scores(), "cmc_soft4_x_primary": lambda t, e: t["cmc_soft4_x_primary"],
              **{v: (lambda v: lambda t, e: t[v])(v) for v in variants}}
    r = report.write_idea("lrj", sandbox.evaluate_scores(tables, scores),
                          {"variants": variants, "train_roles": TRAIN_ROLES, "features_own": OWN, "features_cmc": CMC})
    for v in variants + ["cmc_soft4_x_primary"]:
        print(f"--- {v} vs primary\n{report.short(r['vs_primary'], v)}")
