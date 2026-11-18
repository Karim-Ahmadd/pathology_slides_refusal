"""Stage 2 (RQ2, H6) tables from results/m4a_stage2/rq2/*.csv (scripts/rq2_stage2.py).

Per comparison (main = v2.3 splits; tcga4x4 = PathoROB 4x4 design as published; tcga4x4_gpcc_jhu = its non-broker
unseen centres only) the outputs are:
  stage2_<comp>_delta_auroc    AUROC seen vs unseen, ΔAUROC [95% CI], Wilcoxon p, degradation (CI above 0)
  stage2_<comp>_frozen         frozen thresholds (risk-controlled, hand-set): seeds certified, unseen test risk [CI],
                               seeds with unseen risk > α (Clopper–Pearson CI), coverage / false-refusal seen → unseen
  stage2_<comp>_rq2_decision   RQ2 per encoder × level × score (§13): AUROC drop and/or risk above α
  stage2_<comp>_pooled_fnir    FNIR@FPIR 1% / 5% pooled over seeds, seen and unseen
  stage2_<comp>_closed_set     closed-set top-1 / top-5 macro-F1 (true-label set) and top-5 accuracy, seen vs unseen
  stage2_h6                    CONCHv1.5 vs ResNet-50: ΔAUROC difference and coverage-drop difference
  stage2_h6_margin             H6, descriptive (v2.5): share of the above-chance AUROC margin lost per encoder
MIN_SEEDS (v2.5): risk verdicts resting on fewer certified seeds are marked "(few seeds, not counted)" and do
not count towards the decision.
v2.6 (M3): for the main comparison the tables also give the HOSPITAL-CLUSTER bootstrap (results/m4a_stage2/rq2_posthoc/
sensitivity.csv, variant cluster_bootstrap) next to the patient bootstrap, for every encoder, and name the primary CI
per encoder (patient: CONCHv1.5, ResNet-50, pre-registered; cluster: UNI2-h, Virchow2). The TCGA 4x4 checks (4 fixed
Group B centres) and pooled FNIR stay patient-bootstrap only.

    python figures/tables_stage2.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, LEVEL_ORDER, RQ2_DIR, SCORE_NAMES, TRACKS, fmt_ci, read_summary, save_table  # noqa: E402

MAIN_SCORES = ["r1", "r2", "r3", "maha"]
POSTHOC = RQ2_DIR.parent / "rq2_posthoc" / "sensitivity.csv"
PRE_REGISTERED = {"conch_v15", "resnet50"}      # patient bootstrap primary (v2.6); other encoders: cluster
CI_NOTE = (" CIs: patient bootstrap (primary for CONCHv1.5 and ResNet-50, pre-registered) and, for the main comparison, "
           "hospital-cluster bootstrap (primary for UNI2-h and Virchow2, v2.6) for every encoder.")


def primary_ci(enc: str) -> str:
    return "patient" if enc in PRE_REGISTERED else "cluster"


def cluster_frame() -> pd.DataFrame | None:
    """Cluster-bootstrap rows (main comparison): delta_auroc and risk_unseen (risk-controlled) per encoder x level x score."""
    if not POSTHOC.is_file():
        return None
    s = pd.read_csv(POSTHOC)
    return s[s.variant == "cluster_bootstrap"]


def cluster_declared(c: pd.DataFrame, enc: str, level: str, score: str) -> bool:
    g = c[(c.encoder == enc) & (c.level == level) & (c.score == score)]
    d = g[g.metric == "delta_auroc"]
    r = g[(g.metric == "risk_unseen") & (g.rule == "risk_controlled")]
    return bool((d.ci_low > 0).any() or ((r.ci_low > r.alpha) & (r.seeds_certified >= MIN_SEEDS)).any())
RULE_NAMES = {"risk_controlled": "risk-controlled", "handset": "hand-set"}
MIN_SEEDS = 3
CLOSED_SET = [("top1_macro_f1_true_labels", "Top-1 macro-F1"), ("top5_macro_f1_true_labels", "Top-5 macro-F1"),
              ("top5_accuracy", "Top-5 accuracy")]
COMP_TRACKS = {"main": ("patient", "unseen"), "tcga4x4": ("tcga4x4_seen", "tcga4x4_unseen"),
               "tcga4x4_gpcc_jhu": ("tcga4x4_seen", "tcga4x4_unseen_gpcc_jhu")}
COMP_NAMES = {"main": "v2.3 splits", "tcga4x4": "TCGA 4x4 design (as published)",
              "tcga4x4_gpcc_jhu": "TCGA 4x4 design, unseen = GPCC + JHU only"}


def _sort(df: pd.DataFrame, extra=()) -> pd.DataFrame:
    df = df.assign(_e=df.encoder, _l=df.level.map(LEVEL_ORDER.index), _s=df.score.map(MAIN_SCORES.index))
    return df.sort_values(["_e", "_l", "_s", *extra], kind="mergesort").drop(columns=["_e", "_l", "_s"])


def _p(p) -> str:
    return "–" if pd.isna(p) else f"{p:.4f}"


def delta_table(d: pd.DataFrame, c: pd.DataFrame | None = None) -> pd.DataFrame:
    d = _sort(d)
    t = pd.DataFrame({
        "Encoder": d.encoder.map(ENCODER_NAMES), "Level": d.level, "Score": d.score.map(SCORE_NAMES),
        "AUROC seen": d.auroc_seen.map(lambda v: f"{v:.3f}"), "AUROC unseen": d.auroc_unseen.map(lambda v: f"{v:.3f}"),
        "ΔAUROC (seen − unseen) [95% CI]": [fmt_ci(m, lo, hi) for m, lo, hi in zip(d.delta_auroc, d.ci_low, d.ci_high)],
        "SD over seeds": d.sd_over_seeds.map(lambda v: f"{v:.3f}"), "Wilcoxon p": d.wilcoxon_p.map(_p),
        "Degradation (CI > 0)": d.degradation_auroc.map({True: "yes", False: "no"})})
    if c is not None:
        cd = c[c.metric == "delta_auroc"].set_index(["encoder", "level", "score"])
        idx = list(zip(d.encoder, d.level, d.score))
        t["Cluster CI"] = [f"[{cd.loc[k, 'ci_low']:.3f}, {cd.loc[k, 'ci_high']:.3f}]" if k in cd.index else "–" for k in idx]
        t["Degradation, cluster (CI > 0)"] = ["yes" if k in cd.index and cd.loc[k, "ci_low"] > 0 else "no" for k in idx]
        t["Primary CI"] = d.encoder.map(primary_ci).to_numpy()
    return t


def _arrow(a, b) -> str:
    f = (lambda v: "–" if pd.isna(v) else f"{100 * v:.1f}")
    return f"{f(a)} → {f(b)}"


def frozen_table(f: pd.DataFrame, scores=("r1", "r2", "r3"), c: pd.DataFrame | None = None) -> pd.DataFrame:
    f = _sort(f[f.score.isin(scores)], extra=("rule", "alpha"))
    cr = None if c is None else c[(c.metric == "risk_unseen")].set_index(["encoder", "level", "score", "rule", "alpha"])
    rows = []
    for r in f.itertuples():
        k = (r.encoder, r.level, r.score, r.rule, r.alpha)
        cl = "–" if cr is None or k not in cr.index or pd.isna(cr.loc[k, "ci_low"]) else \
            f"[{100 * cr.loc[k, 'ci_low']:.1f}, {100 * cr.loc[k, 'ci_high']:.1f}]"
        rows.append({
            "Encoder": ENCODER_NAMES[r.encoder], "Level": r.level, "Score": SCORE_NAMES[r.score],
            "Rule": RULE_NAMES[r.rule], "α": f"{r.alpha:g}", "Seeds certified": f"{r.seeds_certified}/{r.n_seeds}",
            "Unseen test risk (%)": fmt_ci(r.risk_unseen, r.risk_unseen_ci_low, r.risk_unseen_ci_high, pct=True),
            **({} if c is None else {"Unseen test risk, cluster CI (%)": cl}),
            "Seen test risk (%)": fmt_ci(r.risk_seen, r.risk_seen_ci_low, r.risk_seen_ci_high, pct=True),
            "Seeds unseen risk > α [CP 95% CI]": (f"{r.seeds_unseen_risk_gt_alpha}/{r.seeds_answering_unseen} "
                                                  f"[{r.share_cp_low:.2f}, {r.share_cp_high:.2f}]")
            if r.seeds_answering_unseen else "–",
            "Unseen risk at seen no-match share (%)": fmt_ci(r.risk_std_unseen, r.risk_std_unseen_ci_low,
                                                              r.risk_std_unseen_ci_high, pct=True),
            "Coverage seen → unseen (%)": f"{100 * r.coverage_seen:.1f} → {100 * r.coverage_unseen:.1f}",
            "False-refusal seen → unseen (%)": f"{100 * r.false_refusal_rate_seen:.1f} → {100 * r.false_refusal_rate_unseen:.1f}",
            "FPIR seen → unseen (%)": _arrow(r.fpir_seen, r.fpir_unseen),
            "Wrong votes among answered matches, seen → unseen (%)": _arrow(r.wrong_vote_rate_seen, r.wrong_vote_rate_unseen),
            "Risk degradation (CI > α)": "yes" if r.degradation_risk else "no",
            **({} if c is None else {"Primary CI": primary_ci(r.encoder)})})
    return pd.DataFrame(rows)


def risk_counted(g: pd.DataFrame) -> bool:
    """RQ2 risk part (v2.5 §13): risk-controlled rule, CI above α at any α, counted only with >= MIN_SEEDS certified
    seeds ("few seeds" cells are shown but not counted)."""
    return bool((g.degradation_risk.astype(bool) & (g.seeds_certified >= MIN_SEEDS)).any())


def decision_table(d: pd.DataFrame, f: pd.DataFrame, c: pd.DataFrame | None = None) -> pd.DataFrame:
    """RQ2 per encoder × level × score: AUROC drop (CI > 0) or unseen risk CI above α (risk-controlled rule, >= 3
    certified seeds)."""
    rows = []
    rc = f[f.rule == "risk_controlled"]
    for r in _sort(d).itertuples():
        g = rc[(rc.encoder == r.encoder) & (rc.level == r.level) & (rc.score == r.score)]
        risk = []
        for a in g.itertuples():
            if a.seeds_certified == 0:
                risk.append(f"α={a.alpha:g}: not certifiable")
            elif a.seeds_answering_unseen == 0:
                risk.append(f"α={a.alpha:g}: no unseen query answered")
            else:
                few = " (few seeds, not counted)" if a.seeds_certified < MIN_SEEDS else ""
                risk.append(f"α={a.alpha:g}: {'above α' if a.degradation_risk else 'not above α'} "
                            f"[{a.seeds_unseen_risk_gt_alpha}/{a.seeds_answering_unseen} seeds > α]{few}")
        declared = r.degradation_auroc or risk_counted(g)
        row = {"Encoder": ENCODER_NAMES[r.encoder], "Level": r.level, "Score": SCORE_NAMES[r.score],
               "ΔAUROC [95% CI]": fmt_ci(r.delta_auroc, r.ci_low, r.ci_high),
               "Wilcoxon p": _p(r.wilcoxon_p),
               "AUROC drop": "yes" if r.degradation_auroc else "no",
               "Unseen risk, risk-controlled": "; ".join(risk),
               "Degradation declared (§13)": "yes" if declared else "no"}
        if c is not None:
            cd = c[(c.metric == "delta_auroc") & (c.encoder == r.encoder) & (c.level == r.level) & (c.score == r.score)]
            row["ΔAUROC cluster CI"] = f"[{cd.ci_low.iloc[0]:.3f}, {cd.ci_high.iloc[0]:.3f}]" if len(cd) else "–"
            row["Degradation declared (§13), cluster"] = "yes" if cluster_declared(c, r.encoder, r.level, r.score) else "no"
            row["Primary CI"] = primary_ci(r.encoder)
        rows.append(row)
    return pd.DataFrame(rows)


def pooled_table(p: pd.DataFrame) -> pd.DataFrame:
    p = _sort(p, extra=("fpir",))
    return pd.DataFrame({
        "Encoder": p.encoder.map(ENCODER_NAMES), "Level": p.level, "Score": p.score.map(SCORE_NAMES),
        "FPIR": p.fpir.map(lambda v: f"{100 * v:g}%"),
        "FNIR seen [95% CI]": [fmt_ci(m, lo, hi) for m, lo, hi in zip(p.fnir_seen, p.ci_low_seen, p.ci_high_seen)],
        "FNIR unseen [95% CI]": [fmt_ci(m, lo, hi) for m, lo, hi in zip(p.fnir_unseen, p.ci_low_unseen, p.ci_high_unseen)]})


def h6_table(h: pd.DataFrame, f: pd.DataFrame) -> pd.DataFrame:
    h = h.assign(alpha=h.alpha.map(lambda a: "" if pd.isna(a) else f"{float(a):g}"), rule=h.rule.fillna(""))
    cert = f.assign(alpha=f.alpha.map(lambda a: f"{float(a):g}")).set_index(
        ["comparison", "encoder", "level", "score", "rule", "alpha"]).seeds_certified

    def note(r) -> str:
        if r.quantity != "coverage_drop":
            return ""
        none = [ENCODER_NAMES[e] for e in ("conch_v15", "resnet50")
                if cert.get((r.comparison, e, r.level, r.score, r.rule, r.alpha), 0) == 0]
        return f"{' and '.join(none)} certifies no seed: not comparable" if none else ""
    h = h[(h.quantity == "delta_auroc") | ((h.rule == "risk_controlled") & (h.alpha != "0.05"))]
    h = _sort(h.assign(encoder=h.comparison.map(list(COMP_NAMES).index)), extra=("quantity", "alpha"))
    names = {"delta_auroc": "ΔAUROC", "coverage_drop": "coverage drop, risk-controlled"}
    return pd.DataFrame({
        "Comparison": h.comparison.map(COMP_NAMES), "Level": h.level, "Score": h.score.map(SCORE_NAMES),
        "Quantity": [names[q] + (f", α={a}" if a else "") for q, a in zip(h.quantity, h.alpha)],
        "CONCHv1.5": h.conch_v15.map(lambda v: f"{v:+.3f}"), "ResNet-50": h.resnet50.map(lambda v: f"{v:+.3f}"),
        "CONCHv1.5 − ResNet-50 [95% CI]": [fmt_ci(m, lo, hi) for m, lo, hi in zip(h.conch_minus_resnet, h.ci_low, h.ci_high)],
        "Wilcoxon p": h.wilcoxon_p.map(_p), "Note": [note(r) for r in h.itertuples()]})


def h6_margin_table(d: pd.DataFrame) -> pd.DataFrame:
    """H6, descriptive (v2.5): the drop in (AUROC − 0.5) equals ΔAUROC; the share of the above-chance margin that is
    lost, ΔAUROC / (AUROC_seen − 0.5), puts encoders that start at different distances from chance side by side."""
    rows = []
    for (lv, sc), g in _sort(d.assign(encoder="")).groupby(["level", "score"], sort=False):
        row = {"Level": lv, "Score": SCORE_NAMES[sc]}
        for enc in ("conch_v15", "resnet50"):
            r = g[g.encoder_orig == enc].iloc[0]
            margin = r.auroc_seen - 0.5
            row[f"{ENCODER_NAMES[enc]}: AUROC seen − 0.5"] = f"{margin:+.3f}"
            row[f"{ENCODER_NAMES[enc]}: ΔAUROC"] = f"{r.delta_auroc:+.3f}"
            row[f"{ENCODER_NAMES[enc]}: share of margin lost"] = f"{r.delta_auroc / margin:+.2f}" if margin > 0 else "– (at or below chance)"
        rows.append(row)
    return pd.DataFrame(rows)


def closed_set_table(seen: pd.DataFrame, unseen: pd.DataFrame) -> pd.DataFrame:
    rows = []
    keys = seen[["encoder", "level"]].drop_duplicates()
    for r in _sort(keys.assign(score="r1")).itertuples():
        row = {"Encoder": ENCODER_NAMES[r.encoder], "Level": r.level}
        for m, name in CLOSED_SET:
            for side, s in (("seen", seen), ("unseen", unseen)):
                x = s[(s.encoder == r.encoder) & (s.level == r.level) & (s.metric == m)]
                row[f"{name}, {side}"] = fmt_ci(*x[["mean", "ci_low", "ci_high"]].iloc[0]) if len(x) else "–"
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> int:
    files = {n: RQ2_DIR / f"{n}.csv" for n in ("delta_auroc", "frozen_thresholds", "pooled_fnir", "h6")}
    if not all(f.is_file() for f in files.values()):
        print("no Stage 2 results yet; skipped")
        return 0
    d, f, p, h = (pd.read_csv(files[n]) for n in ("delta_auroc", "frozen_thresholds", "pooled_fnir", "h6"))
    clus = cluster_frame()
    for comp, cname in COMP_NAMES.items():
        dc, fc, pc = d[d.comparison == comp], f[f.comparison == comp], p[p.comparison == comp]
        if dc.empty:
            continue
        c = clus if comp == "main" else None
        cin = [POSTHOC] if c is not None else []
        note = CI_NOTE if c is not None else " CIs: patient bootstrap only (supportive check, 4 fixed unseen centres)."
        save_table(delta_table(dc, c), f"stage2_{comp}_delta_auroc", __file__, [files["delta_auroc"]] + cin,
                   f"Stage 2, {cname}: AUROC at seen vs unseen sites, ΔAUROC = seen − unseen (mean over seeds, 95% "
                   "patient-bootstrap CI, Wilcoxon over seeds). Degradation = CI above 0." + note)
        save_table(frozen_table(fc, c=c), f"stage2_{comp}_frozen", __file__, [files["frozen_thresholds"]] + cin,
                   f"Stage 2, {cname}: thresholds frozen on the seen-site calibration set, applied to unseen-site "
                   "queries. Test risk over the seeds that answer on that side (seen and unseen means may use "
                   "different seeds); seeds with risk > α with a Clopper–Pearson 95% CI. 'At seen no-match share' "
                   "= unseen risk reweighted to the seen-site no-match share of the same split (removes the "
                   "case-mix part of the risk difference). FPIR and wrong-vote rate do not depend on the no-match "
                   "share. Coverage and rates are means over all seeds." + note)
        save_table(decision_table(dc, fc, c), f"stage2_{comp}_rq2_decision", __file__,
                   [files["delta_auroc"], files["frozen_thresholds"]] + cin,
                   f"RQ2 decision (§13), {cname}: degradation declared if the ΔAUROC CI lies above 0 or the CI of the "
                   "unseen-site test risk at the frozen risk-controlled threshold lies above α at any α; the risk "
                   f"part counts only with ≥ {MIN_SEEDS} certified seeds (v2.5). The decision under each encoder's "
                   "primary CI is the one that counts." + note)
        save_table(pooled_table(pc), f"stage2_{comp}_pooled_fnir", __file__, [files["pooled_fnir"]],
                   f"Stage 2, {cname}: FNIR@FPIR pooled over the seeds of a level (oracle threshold on the pooled "
                   "no-match scores), seen vs unseen sites, 95% patient-bootstrap CI. No hospital-cluster version "
                   "(not primary for UNI2-h / Virchow2; see stage2_main_rq2_decision and m3_rq2).")
        ts, tu = (TRACKS[t] for t in COMP_TRACKS[comp])
        if (ts / "summary.csv").is_file() and (tu / "summary.csv").is_file():
            save_table(closed_set_table(read_summary(ts), read_summary(tu)), f"stage2_{comp}_closed_set", __file__,
                       [ts / "summary.csv", tu / "summary.csv"],
                       f"Stage 2, {cname}: closed-set check on match queries (no refusal), seen vs unseen sites. "
                       "Macro-F1 over the diagnoses present among the match queries (label set = true labels, so "
                       "query sets with different diagnosis mixes are comparable); mean over seeds [95% CI].")
    save_table(h6_table(h, f), "stage2_h6", __file__, [files["h6"], files["frozen_thresholds"]],
               "H6: CONCHv1.5 vs ResNet-50. ΔAUROC = seen − unseen; coverage drop = seen − unseen coverage at the "
               "frozen risk-controlled threshold (negative = more answered at unseen sites, where the no-match "
               "share is lower). Differences paired per bootstrap replicate (same patients).")
    dm = d[d.comparison == "main"]
    save_table(h6_margin_table(dm.assign(encoder_orig=dm.encoder)), "stage2_h6_margin", __file__, [files["delta_auroc"]],
               "H6, descriptive only (v2.5: decided after M3 with four encoders), v2.3 splits: the drop in (AUROC − 0.5) "
               "equals ΔAUROC; 'share of margin lost' = ΔAUROC / (AUROC_seen − 0.5), comparable between encoders that "
               "start at different distances from chance (values above 1: unseen AUROC below chance).")
    print("Stage 2 tables")
    return 0


if __name__ == "__main__":
    sys.exit(main())
