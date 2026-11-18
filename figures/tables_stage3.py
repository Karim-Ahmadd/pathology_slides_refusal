"""Stage 3 (RQ3, repairs) tables from results/m4b_stage3/ (scripts/run_stage3_patient.py, scripts/rq3_stage3.py).

Outputs:
  stage3_rq3_decision   RQ3 per encoder × level × repair × score (§13): gap closed [95% CI] on AUROC (embedding / image
                        repairs) or on the standardised risk at the risk-controlled threshold (Z-norm, recalibration),
                        closed-set loss, verdict; only cells where Stage 2 declared degradation get a verdict
  stage3_primary        primary score per encoder: AUROC and, at the frozen risk-controlled threshold, standardised
                        risk / coverage, FPIR and wrong-vote rate, seen vs no repair vs each repair
  stage3_closed_set     closed-set top-5 accuracy and true-label macro-F1, no repair vs each embedding / image repair
  stage3_recalibration  what local recalibration costs: eligible hospitals, labelled patients, certified τ̂_B
  stage3_hospitals      per Group B hospital (primary score, all levels pooled): no repair vs each repair, at the
                        risk-controlled threshold α = 10% / 20%: answered share and risk among answered

v2.6 (M3): stage3_rq3_decision and stage3_closed_set also give the HOSPITAL-CLUSTER bootstrap (rq3/*_cluster.csv)
for every encoder, with the cluster verdict (Stage 2 cells declared under the cluster bootstrap) and the primary CI per
encoder (patient: CONCHv1.5, ResNet-50; cluster: UNI2-h, Virchow2). stage3_primary shows point estimates only.

    python figures/tables_stage3.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, LEVEL_ORDER, OUT, SCORE_NAMES, STAGE3_DIR, TRACKS, fmt_ci, save_table  # noqa: E402

REPAIR_NAMES = {"centring": "centring", "combat": "ComBat", "reinhard": "Reinhard", "znorm": "Z-norm",
                "recal30": "local recalibration (30)", "recal50": "local recalibration (50)",
                "recal30_pooled": "recalibration, pooled τ̂_B (30)"}
LABEL_FREE = ["centring", "combat", "reinhard", "znorm"]
RECAL = ["recal30", "recal50", "recal30_pooled"]
PRE_REGISTERED = {"conch_v15", "resnet50"}
KEY = ["encoder", "level", "repair", "score", "metric", "rule", "alpha"]
CI_NOTE = (" CIs: patient bootstrap (primary for CONCHv1.5 and ResNet-50, pre-registered) and hospital-cluster bootstrap "
           "(primary for UNI2-h and Virchow2, v2.6), for every encoder.")


def primary_ci(enc: str) -> str:
    return "patient" if enc in PRE_REGISTERED else "cluster"


def _with_cluster(d: pd.DataFrame, c: pd.DataFrame | None, cols: list[str]) -> pd.DataFrame:
    """Left-join the cluster file's ``cols`` (suffix _cl) on the RQ3 key."""
    if c is None:
        return d
    a, b = d.copy(), c.copy()
    for x in (a, b):
        x["rule"] = x.rule.fillna("") if "rule" in x else ""
        x["score"] = x.score.fillna("") if "score" in x else ""
        x["alpha"] = x.alpha.astype(float).round(6)
    return a.merge(b[KEY + cols].rename(columns={k: f"{k}_cl" for k in cols}), on=KEY, how="left")


def _order(df: pd.DataFrame, extra=()) -> pd.DataFrame:
    df = df.assign(_l=df.level.map(LEVEL_ORDER.index), _r=df.repair.map(list(REPAIR_NAMES).index),
                   _s=df.score.map({s: i for i, s in enumerate(SCORE_NAMES)}).fillna(-1))
    return df.sort_values(["encoder", "_l", "_r", "_s", *extra], kind="mergesort").drop(columns=["_l", "_r", "_s"])


def _pts(v) -> str:
    return "–" if pd.isna(v) else f"{100 * v:+.1f}"


def decision_table(d: pd.DataFrame, c: pd.DataFrame | None = None) -> pd.DataFrame:
    d = _order(_with_cluster(d, c, ["diff_ci_low", "diff_ci_high", "stage2_declared", "verdict"]), extra=("alpha",))
    rows = []
    for r in d.itertuples():
        what = "AUROC" if r.metric == "auroc" else f"standardised risk, RC α={r.alpha:g}"
        pct = r.metric != "auroc"
        rows.append({
            "Encoder": ENCODER_NAMES[r.encoder], "Level": r.level, "Repair": REPAIR_NAMES[r.repair],
            "Score": SCORE_NAMES[r.score], "Gap measured on": what,
            "Stage 2 degradation": "yes" if r.stage2_declared else "no",
            "Seen → no repair → repaired": (f"{100 * r.seen:.1f} → {100 * r.none:.1f} → {100 * r.repaired:.1f}" if pct
                                            else f"{r.seen:.3f} → {r.none:.3f} → {r.repaired:.3f}")
            if np.isfinite(r.none) and np.isfinite(r.repaired) else "–",
            "Repaired − none [95% CI]": fmt_ci(r.diff, r.diff_ci_low, r.diff_ci_high, pct=pct),
            "Wilcoxon p": f"{r.wilcoxon_p:.4f}",
            "Gap closed [95% CI]": fmt_ci(r.gap_closed, r.gap_closed_ci_low, r.gap_closed_ci_high, digits=2)
            if r.stage2_declared else "–",
            "Closed-set loss, top-5 acc. / macro-F1 (points)":
                f"{100 * r.closed_set_loss_top5_accuracy:.1f} / {100 * r.closed_set_loss_top5_macro_f1:.1f}",
            "Seeds (all sides)": r.n_paired_seeds,
            "Std. coverage change (points)": "–" if pd.isna(r.coverage_std_change) else f"{100 * r.coverage_std_change:+.1f}",
            "RQ3 verdict, patient": r.verdict,
            **({} if c is None else {
                "Repaired − none, cluster CI": "–" if pd.isna(r.diff_ci_low_cl) else
                fmt_ci(r.diff, r.diff_ci_low_cl, r.diff_ci_high_cl, pct=pct).split(" ", 1)[-1],
                "Stage 2 degradation, cluster": "yes" if r.stage2_declared_cl is True else "no",
                "RQ3 verdict, cluster": r.verdict_cl, "Primary CI": primary_ci(r.encoder)})})
    return pd.DataFrame(rows)


def primary_table(m: pd.DataFrame, primary: dict) -> pd.DataFrame:
    rows = []
    for enc, sc in primary.items():
        g = m[(m.encoder == enc) & (m.score == sc)]
        for (level, repair), x in _order(g).groupby(["level", "repair"], sort=False):
            row = {"Encoder": ENCODER_NAMES[enc], "Score": SCORE_NAMES[sc], "Level": level, "Repair": REPAIR_NAMES[repair]}
            a = x[x.metric == "auroc"]
            row["AUROC seen / none / repaired"] = (f"{a.seen.iloc[0]:.3f} / {a.none.iloc[0]:.3f} / "
                                                   f"{a.repaired.iloc[0]:.3f}") if len(a) else "– (unchanged)"
            for alpha in (0.1, 0.2):
                rc = x[(x.rule == "risk_controlled") & np.isclose(x.alpha.astype(float), alpha)].set_index("metric")
                if rc.empty:
                    continue
                f = (lambda k, side: "–" if pd.isna(rc.loc[k, side]) else f"{100 * rc.loc[k, side]:.1f}")
                row[f"Std. risk %, α={alpha:g}: seen → none → repaired"] = \
                    f"{f('risk_std', 'seen')} → {f('risk_std', 'none')} → {f('risk_std', 'repaired')}"
                row[f"Std. coverage %, α={alpha:g}: seen → none → repaired"] = \
                    f"{f('coverage_std', 'seen')} → {f('coverage_std', 'none')} → {f('coverage_std', 'repaired')}"
                row[f"FPIR % / wrong votes %, α={alpha:g}: none → repaired"] = \
                    f"{f('fpir', 'none')} / {f('wrong_vote_rate', 'none')} → {f('fpir', 'repaired')} / {f('wrong_vote_rate', 'repaired')}"
            rows.append(row)
    return pd.DataFrame(rows)


def closed_set_table(m: pd.DataFrame, c: pd.DataFrame | None = None) -> pd.DataFrame:
    rows = []
    m = _with_cluster(m, c, ["diff_ci_low", "diff_ci_high"])
    g = _order(m[m.metric.isin(["top5_accuracy", "top5_macro_f1_true_labels"])].assign(score=""))
    for (enc, level, repair), x in g.groupby(["encoder", "level", "repair"], sort=False):
        x = x.set_index("metric")
        row = {"Encoder": ENCODER_NAMES[enc], "Level": level, "Repair": REPAIR_NAMES[repair]}
        for k, name in (("top5_accuracy", "Top-5 accuracy"), ("top5_macro_f1_true_labels", "Top-5 macro-F1")):
            r = x.loc[k]
            row[f"{name}: seen / none / repaired"] = f"{r.seen:.3f} / {r.none:.3f} / {r.repaired:.3f}"
            row[f"{name}: change, points [95% CI]"] = fmt_ci(r["diff"], r.diff_ci_low, r.diff_ci_high, pct=True)
            if c is not None:
                row[f"{name}: cluster CI"] = "–" if pd.isna(r.diff_ci_low_cl) else \
                    f"[{100 * r.diff_ci_low_cl:.1f}, {100 * r.diff_ci_high_cl:.1f}]"
        if c is not None:
            row["Primary CI"] = primary_ci(enc)
        rows.append(row)
    return pd.DataFrame(rows)


def recal_table(rc: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (enc, variant), g in rc.groupby(["encoder", "variant"], sort=False):
        n_splits = g.split.nunique()
        hosp = g.drop_duplicates(["split", "hospital"])
        el = hosp[hosp.eligible.astype(bool)]
        per_split = el.groupby("split").size().reindex(sorted(g.split.unique()), fill_value=0)
        for a, x in g[g.eligible.astype(bool)].groupby("alpha"):
            pooled = variant.endswith("pooled")
            labelled = x.drop_duplicates(["split", "n_recal"] if pooled else ["split", "hospital"])
            cert = x.drop_duplicates("split") if pooled else x                 # one pooled tau_B per split
            rows.append({
                "Encoder": ENCODER_NAMES[enc], "Variant": REPAIR_NAMES[variant], "α": f"{a:g}",
                "Splits": n_splits,
                "Eligible hospitals per split, mean [min, max]": f"{per_split.mean():.1f} [{per_split.min()}, {per_split.max()}]",
                "Group B hospitals eligible (%)": f"{100 * len(el) / len(hosp):.0f}",
                "Group B patients in eligible hospitals (%)": f"{100 * el.n_patients.sum() / hosp.n_patients.sum():.0f}",
                "Labelled patients per split, mean": f"{labelled.n_recal.sum() / n_splits:.1f}",
                "τ̂_B certified (hospital × split; pooled: per split)": f"{int(cert.certified.astype(bool).sum())}/{len(cert)}",
                "Test patients per split, mean": f"{x.drop_duplicates(['split', 'hospital']).n_test.sum() / n_splits:.1f}"})
    return pd.DataFrame(rows)


def hospital_table(primary: dict, repairs: list[str]) -> tuple[pd.DataFrame, list[Path]]:
    rows, inputs = [], []
    for enc, sc in primary.items():
        none_files = sorted((TRACKS["unseen"] / enc / "per_query").glob("*.csv.gz"))
        inputs += none_files
        sets = {"none": pd.concat([pd.read_csv(f) for f in none_files], ignore_index=True)}
        for rp in repairs:
            fs = sorted((STAGE3_DIR / rp / enc / "per_query").glob("*.csv.gz"))
            if fs:
                inputs += fs
                sets[rp] = pd.concat([pd.read_csv(f) for f in fs], ignore_index=True)
        for h in sorted(sets["none"].hospital.unique()):
            row = {"Encoder": ENCODER_NAMES[enc], "Score": SCORE_NAMES[sc], "Group B hospital": h,
                   "Query patients (pooled)": int((sets["none"].hospital == h).sum())}
            for name, q in sets.items():
                g = q[q.hospital == h]
                er = g.is_nomatch.to_numpy(bool) | ~g.vote_correct.to_numpy(bool)
                for a in ("0.1", "0.2"):
                    ans = g[f"answer_{sc}_risk_controlled_{a}"].to_numpy(bool)
                    lab = "no repair" if name == "none" else REPAIR_NAMES[name]
                    row[f"{lab}, α={a}: answered % / risk %"] = \
                        f"{100 * ans.mean():.1f} / {100 * er[ans].mean():.1f}" if ans.any() else \
                        (f"{100 * ans.mean():.1f} / –" if len(g) else "–")
            rows.append(row)
    return pd.DataFrame(rows), inputs


def main() -> int:
    rq3 = STAGE3_DIR / "rq3"
    files = {"m": rq3 / "repair_metrics.csv", "d": rq3 / "decisions.csv"}
    if not all(f.is_file() for f in files.values()):
        print("no Stage 3 results yet; skipped")
        return 0
    m = pd.read_csv(files["m"], dtype={"score": str, "rule": str})
    m[["score", "rule"]] = m[["score", "rule"]].fillna("")
    d = pd.read_csv(files["d"], dtype={"rule": str})
    cfiles = {"m": rq3 / "repair_metrics_cluster.csv", "d": rq3 / "decisions_cluster.csv"}
    have_c = all(f.is_file() for f in cfiles.values())
    mc = pd.read_csv(cfiles["m"], dtype={"score": str, "rule": str}) if have_c else None
    dc = pd.read_csv(cfiles["d"], dtype={"rule": str}) if have_c else None
    if have_c:
        mc[["score", "rule"]] = mc[["score", "rule"]].fillna("")
    note = CI_NOTE if have_c else ""
    pfile = OUT / "primary_score.json"
    primary = json.loads(pfile.read_text(encoding="utf-8"))["primary_score"]
    save_table(decision_table(d, dc), "stage3_rq3_decision", __file__, [files["d"]] + ([cfiles["d"]] if have_c else []),
               "RQ3 decision (§13 v2.5), Group B queries, v2.3 splits, means over seeds. Gap closed = (repaired − none) / "
               "(seen − none) on AUROC (embedding / image repairs) or on the risk at the frozen risk-controlled (RC) "
               "threshold standardised to the seen-site no-match share (Z-norm, recalibration; risk in %). A repair "
               "works if it closes ≥ 50% of the gap with ≤ 2 points loss in closed-set top-5 accuracy and true-label "
               "macro-F1 (point estimates); verdicts only where Stage 2 declared degradation (v2.5 rule). Recalibration: "
               "held-back patients of eligible hospitals only, 'none' = the frozen threshold on the same patients. "
               "95% CIs from the joint patient bootstrap; Wilcoxon over seeds on repaired − none. Cluster verdicts use "
               "the Stage 2 cells declared under the cluster bootstrap; the verdict under each encoder's primary CI is "
               "the one that counts." + note)
    save_table(primary_table(m, primary), "stage3_primary", __file__, [files["m"], pfile],
               "Stage 3, primary score per encoder (§5): seen-site vs Group B without repair vs with each repair, means "
               "over seeds. Standardised = unseen sides reweighted to the seen-site no-match share of the split. "
               "Recalibration rows: held-back patients only. Point estimates (identical under both bootstraps); "
               "CIs in stage3_rq3_decision and m3_rq3.")
    save_table(closed_set_table(m, mc), "stage3_closed_set", __file__, [files["m"]] + ([cfiles["m"]] if have_c else []),
               "Stage 3, closed-set check on Group B match queries (no refusal): top-5 accuracy and macro-F1 over the "
               "true diagnoses, no repair vs embedding / image repair (change in points, 95% CI). Z-norm and "
               "recalibration do not change retrieval (no closed-set change)." + note)
    rfiles = sorted((STAGE3_DIR / "recalibration").glob("*.csv"))
    rc = pd.concat([pd.read_csv(f).assign(encoder=f.stem) for f in rfiles], ignore_index=True)
    save_table(recal_table(rc), "stage3_recalibration", __file__, rfiles,
               "Stage 3, cost of local recalibration (§9 v2.5): Group B hospitals with ≥ 60 (30 cases) or ≥ 100 (50 "
               "cases) patients in the split are eligible; labelled patients = recalibration patients used per split "
               "(30 or 50 per eligible hospital); certified = τ̂_B found by the §6 risk-controlled rule.")
    hosp, hin = hospital_table(primary, LABEL_FREE)
    save_table(hosp, "stage3_hospitals", __file__, hin + [pfile],
               "Stage 3 per Group B hospital (primary score, all levels pooled; patients appear once per split in which "
               "their hospital is in Group B): share answered and risk among answered at the frozen risk-controlled "
               "threshold, no repair vs each label-free repair.")
    print("Stage 3 tables")
    return 0


if __name__ == "__main__":
    sys.exit(main())
