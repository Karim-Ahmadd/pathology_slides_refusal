"""RQ2 sensitivity checks, POST HOC (methodology v2.5 §13), main comparison (v2.3 splits), next to the primary rule.

Inputs: results/m4a_stage2/rq2/{delta_auroc,frozen_thresholds}.csv (primary, scripts/rq2_stage2.py) and
results/m4a_stage2/rq2_posthoc/{sensitivity,loho}.csv (scripts/rq2_posthoc.py).

Outputs:
  stage2_main_rq2_sensitivity  per encoder × level × score: primary decision (v2.4 rule; risk part with >= 3 certified
                               seeds), with Wilcoxon p < 0.05 also required for the AUROC part, hospital-cluster
                               bootstrap, without Barretos Cancer Hospital, diagnosis-standardised ΔAUROC
  stage2_main_loho             leave-one-Group-B-hospital-out ΔAUROC: smallest and largest value and their hospital

    python figures/table_rq2_sensitivity.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, RQ2_DIR, ROOT, SCORE_NAMES, fmt_ci, save_table  # noqa: E402
from tables_stage2 import MIN_SEEDS, _sort, risk_counted  # noqa: E402

POSTHOC_DIR = ROOT / "results" / "m4a_stage2" / "rq2_posthoc"
P_MAX = 0.05


def variant_decision(delta: pd.Series, risk: pd.DataFrame) -> str:
    """'yes' if the variant's ΔAUROC CI lies above 0 or (risk rows given) the unseen risk CI lies above α at any α
    with >= MIN_SEEDS certified seeds."""
    auroc = bool(delta.ci_low > 0)
    rk = bool(((risk.ci_low > risk.alpha) & (risk.seeds_certified >= MIN_SEEDS)).any()) if len(risk) else False
    return "yes" if auroc or rk else "no"


def sensitivity_table(d: pd.DataFrame, f: pd.DataFrame, s: pd.DataFrame) -> pd.DataFrame:
    leave = [v for v in s.variant.unique() if v.startswith("without_")]
    rows = []
    for r in _sort(d).itertuples():
        key = (s.encoder == r.encoder) & (s.level == r.level) & (s.score == r.score)
        g = f[(f.encoder == r.encoder) & (f.level == r.level) & (f.score == r.score) & (f.rule == "risk_controlled")]
        primary = r.degradation_auroc or risk_counted(g)
        with_w = (r.degradation_auroc and r.wilcoxon_p < P_MAX) or risk_counted(g)
        row = {"Encoder": ENCODER_NAMES[r.encoder], "Level": r.level, "Score": SCORE_NAMES[r.score],
               "Primary (v2.4 rule, ≥ 3 seeds)": "yes" if primary else "no",
               "+ Wilcoxon p < 0.05": "yes" if with_w else "no"}
        for v, name in [("cluster_bootstrap", "Hospital-cluster bootstrap"), *[(x, x.replace("without_", "Without "))
                                                                           for x in leave]]:
            dv = s[key & (s.variant == v) & (s.metric == "delta_auroc")].iloc[0]
            rv = s[key & (s.variant == v) & (s.metric == "risk_unseen")]
            row[f"{name}: ΔAUROC [95% CI]"] = fmt_ci(dv.value, dv.ci_low, dv.ci_high)
            row[f"{name}: degradation"] = variant_decision(dv, rv)
        ds = s[key & (s.variant == "diagnosis_standardised") & (s.metric == "delta_auroc")].iloc[0]
        row["Diagnosis-standardised ΔAUROC [95% CI]"] = fmt_ci(ds.value, ds.ci_low, ds.ci_high)
        row["Diagnosis-standardised: CI > 0"] = "yes" if ds.ci_low > 0 else "no"
        rows.append(row)
    return pd.DataFrame(rows)


def loho_table(lo: pd.DataFrame, d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in _sort(d).itertuples():
        g = lo[(lo.encoder == r.encoder) & (lo.level == r.level) & (lo.score == r.score)]
        mn, mx = g.loc[g.delta_auroc.idxmin()], g.loc[g.delta_auroc.idxmax()]
        rows.append({"Encoder": ENCODER_NAMES[r.encoder], "Level": r.level, "Score": SCORE_NAMES[r.score],
                     "ΔAUROC, all Group B": f"{r.delta_auroc:.3f}", "Group B hospitals": len(g),
                     "Smallest ΔAUROC (hospital left out)": f"{mn.delta_auroc:.3f} ({mn.left_out_hospital})",
                     "Largest ΔAUROC (hospital left out)": f"{mx.delta_auroc:.3f} ({mx.left_out_hospital})",
                     "Sign kept when any one hospital is left out": "yes" if ((g.delta_auroc > 0) == (r.delta_auroc > 0)).all()
                     else "no"})
    return pd.DataFrame(rows)


def main() -> int:
    files = {"delta": RQ2_DIR / "delta_auroc.csv", "frozen": RQ2_DIR / "frozen_thresholds.csv",
             "sens": POSTHOC_DIR / "sensitivity.csv", "loho": POSTHOC_DIR / "loho.csv"}
    if not all(p.is_file() for p in files.values()):
        print("no RQ2 post hoc results yet; skipped")
        return 0
    d = pd.read_csv(files["delta"])
    f = pd.read_csv(files["frozen"])
    d, f = d[d.comparison == "main"], f[f.comparison == "main"]
    s = pd.read_csv(files["sens"])
    save_table(sensitivity_table(d, f, s), "stage2_main_rq2_sensitivity", __file__,
               [files["delta"], files["frozen"], files["sens"]],
               "RQ2 sensitivity checks (POST HOC, v2.5 §13), v2.3 splits. Primary = the pre-registered rule (ΔAUROC CI "
               f"above 0, or unseen risk CI above α at the frozen risk-controlled threshold with ≥ {MIN_SEEDS} certified "
               "seeds). '+ Wilcoxon' also requires p < 0.05 over seeds for the AUROC part. Hospital-cluster bootstrap: "
               "Poisson counts per Group B hospital × per patient. 'Without' = patient bootstrap with that hospital's "
               "queries removed. Diagnosis-standardised: unseen queries reweighted to the seen-site diagnosis mix within "
               "match and no-match queries.")
    lo = pd.read_csv(files["loho"])
    save_table(loho_table(lo, d), "stage2_main_loho", __file__, [files["delta"], files["loho"]],
               "Leave-one-Group-B-hospital-out (POST HOC, v2.5 §13), v2.3 splits: ΔAUROC (mean over seeds) with each "
               "Group B hospital's queries removed in turn (point estimates).")
    print("RQ2 sensitivity tables")
    return 0


if __name__ == "__main__":
    sys.exit(main())
