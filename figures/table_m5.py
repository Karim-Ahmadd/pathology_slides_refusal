"""M5 tables (methodology §17; prompts/next.md Phase 4 items 5-6): "M5 (TCGA whole slides, independent patients)".

Inputs: results/m5/ only (scripts/m5_collect.py, m5_splits.py, m5_split_feasibility.py, run_m5.py, m5_stats.py,
m5_decide.py, m5_compute_record.py) and configs/m5.yaml / configs/m5_run.yaml (reference values, primary scores).
Outputs figures/out/m5_<name>.{csv,md,tex,json}:
  m5_cohort            per diagnosis: selected, Track M / Track T features, main analysis set, own-extraction slides,
                       share of metastatic (sample type 06) slides (v2.17 reporting)
  m5_exclusions        the patients outside the main set (diagnosis, hospital, reason)
  m5_group_b           Group B pool before / after the v2.17 network rule; v2.18 split feasibility per level; v2.19
  m5_hospitals         per M5 hospital: main-set patients, broker / network flags, new vs PathoROB-TCGA
  m5_splits            per split: archive, calibration, seen-site test, Group B, Group B no-match, left out (v2.19)
  m5_stage1_{m,t}      Stage 1 (seen sites): AUROC, FNIR@FPIR 5%, AURC, coverage at α = 10% / 20%
  m5_rq1_signal        RQ1 signal part: r₂ / r₃ vs r₁ on AUROC, FNIR@FPIR 5%, AURC (Wilcoxon and bootstrap CI)
  m5_rq1_rule          RQ1 rule part: share of certified seeds with test risk > α, risk-controlled vs hand-set
  m5_guarantee         RQ1 pooled check (v2.8; patient-cluster CI decides), r₁ / r₂ / r₃, seen sites
  m5_rq2               RQ2 ΔAUROC seen − unseen, hospital-cluster bootstrap (primary, v2.6) and patient bootstrap
  m5_rq2_risk          unseen-site risk at the frozen risk-controlled thresholds (cluster bootstrap; ≥ 3 seeds)
  m5_scores            per encoder × level × site × score: AUROC, AURC, certified seeds, coverage, risk
  m5_confirmatory      the confirmatory family (Track M: TC, ctrl_r1r3, c_r1r3_lcs; Track T: ctrl_r1r3) vs primary
  m5_secondary         CMC vs the primary score and vs c_r1r3_lcs (Track M)
  m5_decisions         decision per family × encoder × level × candidate
  m5_closed_set        closed-set top-1 / top-5 macro-F1 (no refusal) next to Lei 2026 / Alfasly 2025 (reported values)
  m5_titan_agreement   TITAN slide embeddings vs the official TCGA_TITAN_features.pkl (v2.18, descriptive)
  m5_titan_low         slides below configs/m5_run.yaml `titan_low_agreement`, with their patch counts
  m5_sensitivity       main set vs the sensitivity sets (all Track M patients; all Track T patients; Track T release
                       features only); each set has its own splits (same generator and seeds)
  m5_left_out          v2.19 left-out patients per level: share of the Group A no-match patients, diagnoses, hospitals
  m5_left_out_rq2      v2.20 supplement: RQ2 ΔAUROC raw vs diagnosis-standardised, unseen risk raw vs prevalence-
                       standardised, with the verdicts (scripts/m5_left_out_sensitivity.py)
  m5_left_out_rq1      v2.20 supplement: RQ1 rule part with the seen-site risk standardised to the pre-rule no-match share
  m5_titan_lcs         v2.20 TITAN layer-consensus extension (pre-specified, not a confirmation): c_r1r3_lcs vs the
                       TITAN primary score, the confirmatory statistics, per level × site
  m5_compute           compute record (instances, GPU, hours, cost)

    python figures/table_m5.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import table_rq1_guarantee as g1  # noqa: E402
from figlib import ENCODER_NAMES, ROOT, SCORE_NAMES, fmt_ci, save_table  # noqa: E402

from refusal.stage1 import poisson_patient_counts  # noqa: E402

M5 = ROOT / "results" / "m5"
EVAL = M5 / "eval"
RUN_CFG = ROOT / "configs" / "m5_run.yaml"
PREREG = ROOT / "configs" / "m5.yaml"
LEVELS = ["far", "near", "very_near"]
SITES = ["seen", "unseen"]
TRACKS = {"m": "Track M (mosaics)", "t": "Track T (TITAN)"}
LABEL = "M5 (TCGA whole slides, independent patients)"
NAMES = {**SCORE_NAMES, "tc": "TC", "ctrl_r1r3": "ctrl r₁+r₃", "c_r1r3_lcs": "r₁+r₃+LCS", "cmc": "CMC (multi-model)"}
ENC = {**ENCODER_NAMES, "titan": "TITAN"}
FAMILY = {"confirmatory": "confirmatory", "b_cmc_vs_primary": "CMC vs primary", "c_cmc_vs_lcs": "CMC vs r₁+r₃+LCS",
          "titan_lcs_extension": "TITAN layer consensus (pre-specified extension, not a confirmation)"}
EXTENSION = {"tl": "Track T (TITAN), layer-consensus extension"}       # v2.20, results/m5/eval/main/track_tl
YN = {True: "yes", False: "no"}


def _set_labels() -> dict[str, str]:
    """Set name -> label with its patient count read from results/m5/analysis/collect.json (never typed in)."""
    names = {"main": "main, both tracks", "track_m_all": "Track M all", "track_t_all": "Track T all",
             "track_t_release": "Track T release only"}
    f = M5 / "analysis" / "collect.json"
    n = json.loads(f.read_text(encoding="utf-8"))["sets"] if f.is_file() else {}
    return {k: f"{v} ({n[k]:,} patients)" if k in n else v for k, v in names.items()}


SETS = _set_labels()


def cfgs() -> tuple[dict, dict]:
    return (yaml.safe_load(RUN_CFG.read_text(encoding="utf-8")), yaml.safe_load(PREREG.read_text(encoding="utf-8")))


def run_dir(set_name: str, track: str) -> Path:
    return EVAL / set_name / f"track_{track}"


def primary(track: str) -> dict:
    run, pre = cfgs()
    if track == "m":
        return dict(pre["analyses"]["primary_scores"])
    return {"titan": json.loads((ROOT / run["track_t"]["primary_score_file"]).read_text(encoding="utf-8"))["primary_score"]}


def read_summary(d: Path) -> pd.DataFrame:
    s = pd.read_csv(d / "summary.csv", dtype={"alpha": str, "rule": str, "score": str})
    s[["score", "rule", "alpha"]] = s[["score", "rule", "alpha"]].fillna("")
    return s


# --- cohort ----------------------------------------------------------------------------------------------------------
def cohort() -> tuple[pd.DataFrame, list[Path]]:
    f = M5 / "analysis" / "patients.csv"
    p = pd.read_csv(f, dtype={"sample_type": str})
    diag = yaml.safe_load((ROOT / "configs" / "diagnoses_tcga.yaml").read_text(encoding="utf-8"))["diagnoses"]
    rows = []
    for lab, g in list(p.groupby("label")) + [("All", p)]:
        m = g[g.in_main]
        rows.append({"Diagnosis": diag[lab]["abbr"] if lab in diag else lab, "Selected": len(g),
                     "Track M": int(g.track_m_ok.sum()), "Track T": int(g.track_t_ok.sum()), "Main set": len(m),
                     "Own TRIDENT (main)": int((m.feature_source == "own").sum()),
                     "Metastatic (06), main": f"{int((m.sample_type == '06').sum())} "
                                               f"({100 * (m.sample_type == '06').mean():.0f}%)",
                     "Hospitals (main)": int(m.hospital.nunique())})
    return pd.DataFrame(rows), [f]


def exclusions() -> tuple[pd.DataFrame, list[Path]]:
    f = M5 / "analysis" / "exclusions.csv"
    e = pd.read_csv(f)
    return pd.DataFrame({"Patient": e.patient_id, "Diagnosis": e.label, "Hospital": e.hospital,
                         "Broker": e.broker.map(YN), "Track M": e.track_m_ok.map(YN), "Track T": e.track_t_ok.map(YN),
                         "Reason": e.reason}), [f]


def group_b() -> tuple[pd.DataFrame, list[Path]]:
    gb_f = M5 / "splits" / "main" / "group_b.json"
    fe_f, ch_f = M5 / "analysis" / "split_feasibility.csv", M5 / "analysis" / "split_feasibility_v2.19.json"
    gb = json.loads(gb_f.read_text(encoding="utf-8"))
    fe = pd.read_csv(fe_f).groupby("level")[["draws", "valid", "sites", "b<60", "sites+b<60"]].sum()
    ch = json.loads(ch_f.read_text(encoding="utf-8"))
    rows = [{"Item": "Group B pool before the network rule (hospitals / patients)",
             "Value": f"{gb['eligible_before_network_rule']['hospitals']} / {gb['eligible_before_network_rule']['patients']}"},
            {"Item": "Removed by the v2.17 network rule (hospitals / patients)",
             "Value": f"{gb['removed_by_network_rule']['hospitals']} / {gb['removed_by_network_rule']['patients']}"},
            {"Item": "Group B pool after the network rule (hospitals / patients)",
             "Value": f"{gb['eligible_after_network_rule']['hospitals']} / {gb['eligible_after_network_rule']['patients']}"}]
    for lv, r in fe.iterrows():
        rows.append({"Item": f"v2.18 rules, {lv}: valid draws (failing: site rule only / B no-match < 60 only / both)",
                     "Value": f"{r.valid} of {r.draws} ({r.sites} / {r['b<60']} / {r['sites+b<60']})"})
    rows.append({"Item": "v2.19 Group B share (first of " + ", ".join(f"{s:g}" for s in ch["order"]) +
                 " drawing all 30 splits)", "Value": f"{ch['chosen']:g} (tried: " +
                 ", ".join(f"{s:g}" for s in ch["tried"]) + ")"})
    return pd.DataFrame(rows), [gb_f, fe_f, ch_f]


def hospitals() -> tuple[pd.DataFrame, list[Path]]:
    """M5 hospitals (canonical, configs/hospitals_tcga.yaml extended in Phase 1): patients in the main set, broker and
    network flags, and whether PathoROB-TCGA has the hospital (committed v2.3 study split = every PathoROB patient)."""
    f, s = M5 / "analysis" / "patients.csv", ROOT / "results" / "splits_v23" / "far_seed0.csv"
    p = pd.read_csv(f)
    study = set(pd.read_csv(s, usecols=["hospital"]).hospital)
    rows = []
    for h, g in p.groupby("hospital"):
        m = g[g.in_main]
        rows.append({"Hospital": h, "Main-set patients": len(m), "Diagnoses": int(m.label.nunique()),
                     "Broker": YN[bool(g.broker.any())], "Network-routed (v2.17)": YN[bool(g.network_routed.any())],
                     "Source sites": "; ".join(sorted(set(g.source_site))),
                     "In PathoROB-TCGA": YN[h in study]})
    t = pd.DataFrame(rows).sort_values(["In PathoROB-TCGA", "Main-set patients"], ascending=[True, False])
    return t, [f, s]


def left_out() -> tuple[pd.DataFrame, list[Path]]:
    """v2.19 rule (1) per level over the seeds: left-out patients (Group A patients whose hospital has no archive
    patient in the split), their share of the Group A no-match patients, their diagnoses and hospitals."""
    files = sorted((M5 / "splits" / "main").glob("*_seed*.csv"))
    diag = yaml.safe_load((ROOT / "configs" / "diagnoses_tcga.yaml").read_text(encoding="utf-8"))["diagnoses"]
    rows = []
    for lv in LEVELS:
        per, dx, hosp, nm_only = [], {}, set(), True
        for f in [f for f in files if f.name.startswith(f"{lv}_seed")]:
            s = pd.read_csv(f)
            a_nm = s[(s.group == "A") & s.is_nomatch]
            lo = s[s.role == "left_out"]
            nm_only &= bool(lo.is_nomatch.all())
            per.append((len(lo), len(lo) / len(a_nm) if len(a_nm) else np.nan))
            for d, n in lo.label.value_counts().items():
                dx[d] = dx.get(d, 0) + int(n)
            hosp |= set(lo.hospital)
        n, sh = np.array([p[0] for p in per]), np.array([p[1] for p in per])
        rows.append({"Level": lv, "Splits": len(per), "Left out per split (min–max)": f"{n.min()}–{n.max()}",
                     "Share of Group A no-match (min–max)": f"{100 * np.nanmin(sh):.0f}–{100 * np.nanmax(sh):.0f}%",
                     "All left-out patients are no-match": YN[nm_only], "Hospitals (any seed)": len(hosp),
                     "Diagnoses (patients summed over seeds)": "; ".join(
                         f"{diag[d]['abbr']} {c}" for d, c in sorted(dx.items(), key=lambda x: -x[1]))})
    return pd.DataFrame(rows), files


def splits_table() -> tuple[pd.DataFrame, list[Path]]:
    f = M5 / "splits" / "main" / "summary.csv"
    s = pd.read_csv(f)
    return pd.DataFrame({"Split": s.split, "Held out": s.held_out, "Group B hospitals": s.n_group_b_hospitals,
                         "Archive": s.archive_patients, "Calibration": s.calibration_patients,
                         "Seen-site test": s.test_seen_patients, "Group B": s.test_unseen_patients,
                         "Group B no-match": s.test_unseen_nomatch_patients, "Left out (v2.19)": s.left_out_patients,
                         "Left-out hospitals": s.left_out_hospitals}), [f]


# --- Stage 1 / RQ1 ---------------------------------------------------------------------------------------------------
def stage1(track: str) -> tuple[pd.DataFrame, list[Path]]:
    d = run_dir("main", track) / "seen"
    s = read_summary(d)
    run, _ = cfgs()
    prim = primary(track)
    rows = []
    for (enc, lv, sc), g in s.groupby(["encoder", "level", "score"], sort=False):
        if sc not in run[f"track_{track}"]["scores"]:
            continue
        k = g.set_index(["metric", "rule", "alpha"])

        def v(m, r="", a="", pct=False):
            x = k.loc[(m, r, a)] if (m, r, a) in k.index else None
            return "–" if x is None else fmt_ci(x["mean"], x.ci_low, x.ci_high, pct=pct)
        rows.append({"Encoder": ENC[enc], "Level": lv, "Score": NAMES[sc] + (" (primary)" if prim[enc] == sc else ""),
                     "AUROC": v("auroc"), "FNIR@FPIR 5%": v("fnir_at_fpir_0.05"), "AURC": v("aurc"),
                     "Coverage α=10% (RC)": v("coverage", "risk_controlled", "0.1", True),
                     "Coverage α=20% (RC)": v("coverage", "risk_controlled", "0.2", True)})
    return pd.DataFrame(rows), [d / "summary.csv"]


LOWER = {"fnir_at_fpir_0.05", "aurc"}


def rq1_signal() -> tuple[pd.DataFrame, list[Path]]:
    rows, inputs = [], []
    for track in TRACKS:
        d = run_dir("main", track) / "seen"
        inputs += [d / "differences.csv", d / "wilcoxon.csv"]
        df, w = pd.read_csv(d / "differences.csv"), pd.read_csv(d / "wilcoxon.csv")
        for (enc, lv), g in df[df.comparison.isin(["r2 vs r1", "r3 vs r1"])].groupby(["encoder", "level"], sort=False):
            out = {"Track": TRACKS[track], "Encoder": ENC[enc], "Level": lv}
            signal = False
            for comp in ("r2 vs r1", "r3 vs r1"):
                better = worse = 0
                cells = []
                for m in ("auroc", "fnir_at_fpir_0.05", "aurc"):
                    x = g[(g.comparison == comp) & (g.metric == m)].iloc[0]
                    wp = w[(w.encoder == enc) & (w.level == lv) & (w.comparison == comp) & (w.metric == m)].p_value
                    p = float(wp.iloc[0]) if len(wp) else np.nan
                    excl = (x.ci_low > 0) or (x.ci_high < 0)
                    sig = excl and p < 0.05
                    good = (x.mean_diff < 0) if m in LOWER else (x.mean_diff > 0)
                    better += int(sig and good)
                    worse += int(sig and not good)
                    cells.append(f"{x.mean_diff:+.3f}{'*' if sig else ''}")
                out[f"{comp}: ΔAUROC / ΔFNIR5 / ΔAURC"] = " / ".join(cells)
                ok = better >= 1 and worse == 0
                out[f"{comp} signal"] = YN[ok]
                signal |= ok
            out["RQ1 signal (r₂ or r₃)"] = YN[signal]
            rows.append(out)
    return pd.DataFrame(rows), inputs


def rq1_rule() -> tuple[pd.DataFrame, list[Path]]:
    """§13 v2.4 rule part with the study's own counting and verdict (figures/table_rq1.py: seeds where the rule's
    threshold is certified and answers, those with test risk > α; ties with HS = not met, v2.5)."""
    import table_rq1 as r1
    run, _ = cfgs()
    delta = run["thresholds"]["delta"]
    rows, inputs = [], []
    for track in TRACKS:
        d = run_dir("main", track) / "seen"
        for enc in run[f"track_{track}"]["encoders"]:
            sm = pd.read_csv(d / enc / "split_metrics.csv", dtype={"score": str, "rule": str, "alpha": str})
            thr = pd.read_csv(d / enc / "thresholds.csv")
            inputs += [d / enc / "split_metrics.csv", d / enc / "thresholds.csv"]
            for lv in LEVELS:
                for sc in ("r1", "r2", "r3"):
                    for a in run["thresholds"]["alphas"]:
                        n_rc, k_rc = r1._seed_counts(sm, thr, lv, sc, "risk_controlled", float(a))
                        n_hs, k_hs = r1._seed_counts(sm, thr, lv, sc, "handset", float(a))
                        met = ("not certifiable" if n_rc == 0 else
                               r1.rule_verdict(1 - k_rc / n_rc, 1 - k_hs / n_hs if n_hs else float("nan"), n_hs, delta))
                        rows.append({"Track": TRACKS[track], "Encoder": ENC[enc], "Level": lv, "Score": NAMES[sc],
                                     "α": f"{a:g}", "RC: seeds answering": n_rc, "RC: risk > α": k_rc,
                                     "HS: seeds answering": n_hs, "HS: risk > α": k_hs, "Rule met": met})
    return pd.DataFrame(rows), inputs


def guarantee() -> tuple[pd.DataFrame, list[Path], pd.DataFrame]:
    run, _ = cfgs()
    b = run["bootstrap"]
    rows, inputs = [], []
    for track in TRACKS:
        d = run_dir("main", track) / "seen"
        for enc in run[f"track_{track}"]["encoders"]:
            runs, pp, inp = g1.run_counts(d, enc, scores=["r1", "r2", "r3"], levels=LEVELS)
            inputs += inp
            counts = poisson_patient_counts(pp.patient_id.unique(), b["n_boot"], b["patient_seed"])
            for a in run["thresholds"]["alphas"]:
                for rule in g1.RULES:
                    s = g1.summarise(runs[(runs.alpha == a) & (runs.rule == rule)], a,
                                     pp[(pp.alpha == a) & (pp.rule == rule)], counts)
                    rows.append({"track": TRACKS[track], "encoder": enc, "alpha": a, "rule": rule, **s})
    g = pd.DataFrame(rows)
    # the study's formatter knows the tile encoders only; Track and Encoder are overwritten with the M5 names below
    t = g1.guarantee_table(g.assign(track="patient", encoder="conch_v15"))
    t["Track"] = g.track.to_numpy()
    t["Encoder"] = g.encoder.map(ENC).to_numpy()
    return t, list(dict.fromkeys(inputs)), g


# --- RQ2 ------------------------------------------------------------------------------------------------------------
def rq2(set_name: str = "main") -> tuple[pd.DataFrame, list[Path]]:
    rows, inputs = [], []
    for track in TRACKS:
        d = run_dir(set_name, track)
        fc, fp = d / "rq2_posthoc" / "sensitivity.csv", d / "rq2" / "delta_auroc.csv"
        if not fc.is_file():
            continue
        inputs += [fc, fp]
        c, p = pd.read_csv(fc), pd.read_csv(fp)
        c = c[(c.variant == "cluster_bootstrap") & (c.metric == "delta_auroc")]
        prim = primary(track)
        for r in c.itertuples():
            q = p[(p.encoder == r.encoder) & (p.level == r.level) & (p.score == r.score)].iloc[0]
            rows.append({"Set": SETS[set_name], "Track": TRACKS[track], "Encoder": ENC[r.encoder], "Level": r.level,
                         "Score": NAMES[r.score] + (" (primary)" if prim[r.encoder] == r.score else ""),
                         "AUROC seen": f"{r.auroc_seen:.3f}", "AUROC unseen": f"{r.auroc_unseen:.3f}",
                         "ΔAUROC [hospital-cluster CI]": fmt_ci(r.value, r.ci_low, r.ci_high),
                         "[patient CI]": f"[{q.ci_low:.3f}, {q.ci_high:.3f}]", "Wilcoxon p": f"{r.wilcoxon_p:.3f}",
                         "Degradation (cluster CI > 0)": YN[bool(r.ci_low > 0)]})
    return pd.DataFrame(rows), inputs


def rq2_risk() -> tuple[pd.DataFrame, list[Path]]:
    run, _ = cfgs()
    rows, inputs = [], []
    for track in TRACKS:
        f = run_dir("main", track) / "rq2_posthoc" / "sensitivity.csv"
        inputs.append(f)
        c = pd.read_csv(f)
        c = c[(c.variant == "cluster_bootstrap") & (c.metric == "risk_unseen")]
        for r in c.itertuples():
            few = r.seeds_certified < run["rq2_min_seeds"]
            rows.append({"Track": TRACKS[track], "Encoder": ENC[r.encoder], "Level": r.level, "Score": NAMES[r.score],
                         "α": f"{r.alpha:g}", "Certified seeds": int(r.seeds_certified),
                         "Seeds answering Group B": int(r.seeds_answering_unseen),
                         "Unseen risk [cluster CI]": fmt_ci(r.value, r.ci_low, r.ci_high),
                         "Risk degradation (CI > α)": "few seeds" if few else YN[bool(r.ci_low > r.alpha)]})
    return pd.DataFrame(rows), inputs


# --- confirmatory ----------------------------------------------------------------------------------------------------
def decision_files(set_name: str = "main", extension: bool = False) -> dict[str, dict[str, Path]]:
    tracks = list(TRACKS) + (list(EXTENSION) if extension and set_name == "main" else [])
    return {t: {k: run_dir(set_name, t) / "decision" / f"{k}.csv" for k in ("scores", "comparisons", "decisions")}
            for t in tracks}


def track_label(t: str) -> str:
    return TRACKS.get(t) or EXTENSION[t]


def _p(p: float, holm: float, n: int) -> str:
    return f"{p:.3f}" + (f" / {holm:.3f}" if n > 1 else "") + (" *" if holm < 0.05 else "")


def scores_table() -> tuple[pd.DataFrame, list[Path]]:
    run, _ = cfgs()
    rows, inputs = [], []
    for t, fs in decision_files().items():
        inputs.append(fs["scores"])
        prim = primary(t)
        for r in pd.read_csv(fs["scores"]).to_dict("records"):
            rows.append({"Track": TRACKS[t], "Encoder": ENC[r["encoder"]], "Level": r["level"], "Site": r["site"],
                         "Score": NAMES[r["score"]] + (" (primary)" if prim[r["encoder"]] == r["score"] else ""),
                         "AUROC [CI]": fmt_ci(r["auroc"], r["auroc_ci_low"], r["auroc_ci_high"]),
                         "AURC [CI]": fmt_ci(r["aurc"], r["aurc_ci_low"], r["aurc_ci_high"]),
                         **{f"Certified α={a:g}": f"{int(r[f'certified_{a:g}'])}/{int(r['n_seeds'])}"
                            for a in run["thresholds"]["alphas"]},
                         "Coverage α=0.1": f"{r['coverage_0.1']:.3f}", "Coverage α=0.2": f"{r['coverage_0.2']:.3f}",
                         "Risk α=0.1": "–" if pd.isna(r["risk_0.1"]) else f"{r['risk_0.1']:.3f}"})
    return pd.DataFrame(rows), inputs


def comparisons(role: str) -> tuple[pd.DataFrame, list[Path]]:
    rows, inputs = [], []
    for t, fs in decision_files(extension=True).items():
        c = pd.read_csv(fs["comparisons"])
        c = c[c.role == role]
        if len(c):
            inputs.append(fs["comparisons"])
        sizes = c.groupby(["family", "encoder", "site", "level"]).candidate.transform("size")
        for r, n in zip(c.itertuples(), sizes):
            rows.append({"Track": track_label(t), "Family": FAMILY[r.family], "Encoder": ENC[r.encoder], "Level": r.level,
                         "Site": r.site, "Candidate − reference": f"{NAMES[r.candidate]} − {NAMES[r.reference]}",
                         "ΔAURC [CI]": fmt_ci(r.delta_aurc, r.ci_low, r.ci_high),
                         "Seeds lower": f"{r.seeds_candidate_lower}/{r.n_seeds}",
                         "Wilcoxon p (raw / Holm)": _p(r.p_wilcoxon, r.p_wilcoxon_holm, n),
                         "Bootstrap p (raw / Holm)": _p(r.p_bootstrap, r.p_bootstrap_holm, n),
                         "Certified α=0.1 cand. / ref.": f"{r.certified_candidate} / {r.certified_primary}",
                         "AURC part": YN[bool(r.aurc_part)], "Certified part": YN[bool(r.certified_part)],
                         "Better at site": YN[bool(r.better_at_site)]})
    return pd.DataFrame(rows), inputs


def decisions(set_name: str = "main") -> tuple[pd.DataFrame, list[Path]]:
    rows, inputs = [], []
    for t, fs in decision_files(set_name, extension=True).items():
        if not fs["decisions"].is_file():
            continue
        inputs.append(fs["decisions"])
        for r in pd.read_csv(fs["decisions"]).itertuples():
            rows.append({"Set": SETS[set_name], "Track": track_label(t), "Family": FAMILY[r.family],
                         "Encoder": ENC[r.encoder], "Level": r.level,
                         "Candidate vs reference": f"{NAMES[r.candidate]} vs {NAMES[r.reference]}",
                         "Better at seen sites": YN[bool(r.better_seen)],
                         "Better at unseen sites": YN[bool(r.better_unseen)], "Better (both)": YN[bool(r.better)]})
    return pd.DataFrame(rows), inputs


# --- closed set, TITAN agreement, sensitivity, compute ---------------------------------------------------------------
def closed_set() -> tuple[pd.DataFrame, list[Path]]:
    run, pre = cfgs()
    rows, inputs = [], []
    for t in TRACKS:
        d = run_dir("main", t) / "seen"
        inputs.append(d / "summary.csv")
        s = read_summary(d)
        for enc, g in s[s.metric.isin(["top1_macro_f1", "top5_macro_f1"]) & (s.score == "")].groupby("encoder"):
            m = g.groupby("metric")["mean"].mean()
            rows.append({"Method": f"M5 {TRACKS[t]}: {ENC[enc]}", "Top-1 macro-F1": f"{m['top1_macro_f1']:.3f}",
                         "Top-5 macro-F1": f"{m['top5_macro_f1']:.3f}",
                         "Setting": "M5 seen-site test, match queries (diagnoses in the archive); top-1 = nearest "
                                    "patient's diagnosis, top-5 = majority vote of the 5 nearest; mean over "
                                    "levels and seeds"})
    ref = pre["analyses"]["closed_set_sanity"]
    for k, v in ref["lei_2026"].items():
        if isinstance(v, float):
            rows.append({"Method": f"Lei 2026 (reported): {k}", "Top-1 macro-F1": f"{v:.3f}", "Top-5 macro-F1": "",
                         "Setting": f"reported value, different setting ({ref['lei_2026']['n_diagnoses']} diagnoses)"})
    a = run["closed_set_reference"]["alfasly_2025"]
    rows.append({"Method": f"Alfasly 2025 (reported): {a['method']}", "Top-1 macro-F1": f"{a['value_fraction']:.2f}",
                 "Top-5 macro-F1": "", "Setting": f"reported value, {a['setting']} (different setting)"})
    return pd.DataFrame(rows), inputs + [PREREG, RUN_CFG]


def titan_agreement() -> tuple[pd.DataFrame, pd.DataFrame, list[Path]]:
    f = M5 / "remote" / "63685005" / "track_t" / "titan_slides.csv"
    t = pd.read_csv(f)
    lim = cfgs()[0]["titan_low_agreement"]
    t = t[(t.status == "ok") & t.official_cosine.notna()]
    rows = []
    for src, g in list(t.groupby("source")) + [("all", t)]:
        c = g.official_cosine
        rows.append({"Feature source": src, "Slides in both": len(g), "Median cosine": f"{c.median():.3f}",
                     "Range": f"{c.min():.3f}–{c.max():.3f}", f"Below {lim:g}": int((c < lim).sum()),
                     "Median patches": f"{g.n_patches.median():.0f}"})
    low = t[t.official_cosine < lim].sort_values("official_cosine")
    low_t = pd.DataFrame({"Slide": low.stem.str[:23], "Diagnosis": low.label, "Feature source": low.source,
                          "Patches": low.n_patches.astype(int), "Cosine to official": low.official_cosine.round(3)})
    return pd.DataFrame(rows), low_t, [f]


def sensitivity() -> tuple[pd.DataFrame, list[Path]]:
    """Main set vs each sensitivity set: primary-score AUROC (seen), ΔAUROC cluster CI (degradation) and the
    confirmatory decisions; 'changes' = a yes/no conclusion differs from the main set."""
    pairs = {"m": ["track_m_all"], "t": ["track_t_all", "track_t_release"]}
    rows, inputs = [], []
    for t, sets in pairs.items():
        prim = primary(t)
        m_rq2, i1 = rq2("main")
        m_dec, i2 = decisions("main")
        inputs += i1 + i2
        for s in sets:
            s_rq2, i3 = rq2(s)
            s_dec, i4 = decisions(s)
            inputs += i3 + i4
            for enc in prim:
                for lv in LEVELS:
                    key = (ENC[enc], lv, NAMES[prim[enc]] + " (primary)")

                    def deg(df, set_label):
                        x = df[(df.Set == set_label) & (df.Track == TRACKS[t]) & (df.Encoder == key[0])
                               & (df.Level == lv) & (df.Score == key[2])]
                        return x["Degradation (cluster CI > 0)"].iloc[0], x["ΔAUROC [hospital-cluster CI]"].iloc[0]

                    def dec(df, set_label):
                        x = df[(df.Set == set_label) & (df.Track == TRACKS[t]) & (df.Encoder == key[0])
                               & (df.Level == lv) & (df.Family == "confirmatory")]
                        return "; ".join(f"{c.split(' vs ')[0]}: {b}" for c, b in
                                         zip(x["Candidate vs reference"], x["Better (both)"]))
                    dm, ds = deg(m_rq2, SETS["main"]), deg(s_rq2, SETS[s])
                    cm, cs = dec(m_dec, SETS["main"]), dec(s_dec, SETS[s])
                    rows.append({"Track": TRACKS[t], "Sensitivity set": SETS[s], "Encoder": key[0], "Level": lv,
                                 "ΔAUROC primary, main": dm[1], "ΔAUROC primary, sensitivity": ds[1],
                                 "Confirmatory better, main": cm, "Confirmatory better, sensitivity": cs,
                                 "Conclusion changes": YN[bool(dm[0] != ds[0] or cm != cs)]})
    return pd.DataFrame(rows), list(dict.fromkeys(inputs))


LOS = EVAL / "main" / "left_out_sensitivity"          # scripts/m5_left_out_sensitivity.py (v2.20)


def left_out_rq2() -> tuple[pd.DataFrame, list[Path]]:
    """v2.20 supplement, RQ2: the primary analysis next to the study's standardised versions (r₁-r₃)."""
    f = LOS / "stage2.csv"
    s = pd.read_csv(f)
    rows = []
    for r in s.itertuples():
        prim = primary(r.track)[r.encoder] == r.score
        part = "ΔAUROC" if r.part == "auroc" else f"unseen risk, RC α={r.alpha:g}"

        def v(x):
            return "few seeds" if x is None or (isinstance(x, float) and np.isnan(x)) else YN[bool(x)]
        rows.append({"Track": TRACKS[r.track], "Encoder": ENC[r.encoder], "Level": r.level,
                     "Score": NAMES[r.score] + (" (primary)" if prim else ""), "Quantity": part,
                     "Primary analysis [hospital-cluster CI]": fmt_ci(r.raw, r.raw_ci_low, r.raw_ci_high),
                     "[patient CI]": ("–" if pd.isna(r.raw_patient_ci_low) else
                                      f"[{r.raw_patient_ci_low:.3f}, {r.raw_patient_ci_high:.3f}]"),
                     "Standardised [patient CI]": fmt_ci(r.standardised, r.std_ci_low, r.std_ci_high),
                     "Degradation: cluster / patient / standardised": " / ".join(
                         v(x) for x in (r.verdict_raw, r.verdict_raw_patient, r.verdict_standardised)),
                     "Changes vs primary": "–" if pd.isna(r.verdict_raw) else
                     YN[bool(r.verdict_raw != r.verdict_standardised)],
                     "Changes vs patient CI": "–" if pd.isna(r.verdict_raw) else
                     YN[bool(r.verdict_raw_patient != r.verdict_standardised)]})
    return pd.DataFrame(rows), [f]


def left_out_rq1() -> tuple[pd.DataFrame, list[Path]]:
    f = LOS / "stage1_rq1_rule.csv"
    s = pd.read_csv(f)
    rows = [{"Track": TRACKS[r.track], "Encoder": ENC[r.encoder], "Level": r.level, "Score": NAMES[r.score],
             "α": f"{r.alpha:g}", "RC seeds": r.rc_seeds,
             "RC risk > α (raw / std.)": f"{r.rc_risk_gt_alpha} / {r.rc_risk_std_gt_alpha}", "HS seeds": r.hs_seeds,
             "HS risk > α (raw / std.)": f"{r.hs_risk_gt_alpha} / {r.hs_risk_std_gt_alpha}",
             "Rule met, raw": r.verdict_raw, "Rule met, standardised": r.verdict_standardised,
             "Changes": YN[r.verdict_raw != r.verdict_standardised]} for r in s.itertuples()]
    return pd.DataFrame(rows), [f]


def compute() -> tuple[pd.DataFrame, list[Path]]:
    f = M5 / "compute" / "compute_record.json"
    r = json.loads(f.read_text(encoding="utf-8"))
    rows = []
    for i in r["instances"]:
        mach = r["machines"].get(str(i["offer_id"]), {})
        run = r["runs"].get(str(i["instance_id"]), {})
        gpu = run.get("gpu_reported", {})
        rows.append({"Phase": i["phase"], "Instance": str(i["instance_id"]),
                     "GPU": gpu.get("name", mach.get("gpu_name", "not recorded")),
                     "GPU memory": gpu.get("memory", f"{mach['gpu_ram']:g} GB" if "gpu_ram" in mach else "–"),
                     "Driver": gpu.get("driver", "–"),
                     "CPU cores / RAM / disk": (f"{mach['cpu_cores_effective']:g} / {mach['cpu_ram']:.0f} GB / "
                                                f"{mach['disk_space']:.0f} GB") if mach else "not recorded",
                     "Billed hours": f"{i['billed_hours']:.2f}", "Cost (USD)": f"{i['spent_usd']:.2f}",
                     "Track M encode h": run.get("track_m", {}).get("encode_hours_4_encoders_with_layers", "–"),
                     "Own TRIDENT h": run.get("trident_own_extraction", {}).get("hours", "–"),
                     "TITAN h": run.get("track_t_titan_hours", "–")})
    rows.append({"Phase": "Total", "Billed hours": f"{r['totals']['billed_hours']:.2f}",
                 "Cost (USD)": f"{r['totals']['spent_usd']:.2f}"})
    return pd.DataFrame(rows), [f]


def main() -> int:
    if not (run_dir("main", "m") / "decision" / "decisions.csv").is_file():
        print("M5 tables skipped: no results/m5/eval/main/track_m/decision/ (make m5)")
        return 0
    run, pre = cfgs()
    pm, pt = primary("m"), primary("t")
    note = (f"{LABEL}. Seeds {min(pre['splits']['seeds'])}-{max(pre['splits']['seeds'])}; main analysis set = patients "
            "with features in both tracks. Primary score per encoder (§5): " + ", ".join(
                f"{ENC[e]} {NAMES[s]}" for e, s in {**pm, **pt}.items()) + ". ")
    t, i = cohort()
    save_table(t, "m5_cohort", __file__, i, note + "Selection per diagnosis (up to 60 new patients); metastatic = TCGA "
               "sample type 06 among the main set (v2.17 reporting); own TRIDENT = slides absent from the public "
               "CONCHv1.5 release, extracted by us (v2.17).")
    t, i = exclusions()
    save_table(t, "m5_exclusions", __file__, i, note + "Selected patients outside the main set; not replaced "
               "(pre-registered selection).")
    t, i = group_b()
    save_table(t, "m5_group_b", __file__, i, note + "Group B feasibility (§8, v2.17 network rule; v2.18 diagnostic; "
               "v2.19 rules).")
    t, i = hospitals()
    save_table(t, "m5_hospitals", __file__, i, note + "M5 hospitals (TSS code -> canonical hospital, the §2/§8 alias "
               "and broker rules; configs/hospitals_tcga.yaml extended in Phase 1). 'In PathoROB-TCGA' = the hospital "
               "also contributes PathoROB-TCGA patients (different patients).")
    t, i = left_out()
    save_table(t, "m5_left_out", __file__, i, note + "v2.19 rule (1): Group A patients whose hospital keeps no archive "
               "patient in the split are left out of calibration and seen-site test (neither seen- nor unseen-site "
               "queries). They come from hospitals contributing only held-out diagnoses, so they shift the seen-site "
               "no-match mix.")
    t, i = splits_table()
    save_table(t, "m5_splits", __file__, i, note + "Patients per role and split (v2.19: left out = Group A patients "
               "whose hospital has no archive patient in the split; neither seen- nor unseen-site queries).")
    for tr in TRACKS:
        t, i = stage1(tr)
        save_table(t, f"m5_stage1_{tr}", __file__, i, note + f"{TRACKS[tr]}, Stage 1 (seen-site test). Means over "
                   "the 10 seeds; 95% CIs from the patient bootstrap. RC = risk-controlled rule; its coverage is 0 "
                   "where nothing is certified, which can happen at a high AUROC because the errors that count include "
                   "wrong votes among confident matches and the fixed-sequence scan stops at the first failure (§6). "
                   "FNIR@FPIR 5% = 1 for r₃ is a tie artefact: r₃ takes few values and r₃ = 1 for more than 5% of "
                   "no-match queries, so the oracle threshold must refuse every query with r₃ = 1.")
    t, i = rq1_signal()
    save_table(t, "m5_rq1_signal", __file__, i, note + "RQ1 signal part (§13): mean differences vs r₁ (* = Wilcoxon "
               "p < 0.05 and bootstrap CI excluding 0); signal = better on ≥ 1 of AUROC, FNIR@FPIR 5%, AURC and worse "
               "on none.")
    t, i = rq1_rule()
    save_table(t, "m5_rq1_rule", __file__, i, note + f"RQ1 rule part (§13 v2.4; counting and verdict of figures/table_rq1.py): seeds whose threshold is certified and "
               f"answers ≥ 1 seen-site test patient, and those with test risk > α; met when the risk-controlled rule keeps "
               f"risk ≤ α in ≥ 1 − δ (δ = {run['thresholds']['delta']:g}) of its seeds and in a larger share than the hand-set rule (ties = not met).")
    t, i, _ = guarantee()
    save_table(t, "m5_guarantee", __file__, i, note + "RQ1 pooled check (v2.8; the v2.9 patient-cluster bootstrap CI "
               "decides): certified (seed × level × r₁/r₂/r₃) runs answering ≥ 1 seen-site test patient.")
    t, i = rq2()
    save_table(t, "m5_rq2", __file__, i, note + "RQ2: ΔAUROC = seen − unseen, mean over seeds; hospital-cluster "
               "bootstrap 95% CI (primary, v2.6) and patient-bootstrap CI; degradation if the cluster CI lies above 0.")
    t, i = rq2_risk()
    save_table(t, "m5_rq2_risk", __file__, i, note + f"Unseen-site (Group B) test risk at the frozen risk-controlled "
               f"thresholds, hospital-cluster CI; cells with < {run['rq2_min_seeds']} certified seeds are 'few seeds'.")
    t, i = scores_table()
    save_table(t, "m5_scores", __file__, i, note + "Per score: means over seeds with patient (seen) or "
               "hospital-cluster (unseen) bootstrap CIs; certified = risk-controlled rule on Group A calibration.")
    cap = (note + "ΔAURC = candidate − reference (negative = candidate better); * = (Holm-adjusted) p < 0.05. AURC part: "
           "ΔAURC < 0 with Wilcoxon and bootstrap p < 0.05 (Holm over the family's candidates); certified part: "
           "candidate counted in strictly more seeds at α = 10% (C1); better at site = both.")
    t, i = comparisons("primary")
    save_table(t, "m5_confirmatory", __file__, i, cap + " Confirmatory family (§17, v2.15): Track M TC, ctrl_r1r3, "
               "c_r1r3_lcs vs the primary score, Holm over the three; Track T ctrl_r1r3 vs the primary score.")
    t, i = comparisons("secondary")
    save_table(t, "m5_secondary", __file__, i, cap + " Secondary (Track M, each a single comparison): CMC vs the "
               "primary score; CMC vs c_r1r3_lcs. CMC is multi-model (four encoders per query).")
    t, i = decisions()
    save_table(t, "m5_decisions", __file__, i, note + "Decision rule (§15c with C1): better = better at seen AND unseen "
               "sites. The TITAN layer-consensus rows are a pre-specified extension, not a confirmation (v2.20).")
    t, i = comparisons("extension")
    tl = run["track_tl"]
    save_table(t, "m5_titan_lcs", __file__, i + [RUN_CFG], cap + " TITAN layer consensus (methodology §17 v2.20): "
               "pre-specified extension, not a confirmation. c_r1r3_lcs with TITAN blocks "
               + ", ".join(str(b) for b in tl["blocks"]) + " (0-based) of its slide encoder, each through the final "
               "norm, then concat(CLS, mean of the tissue tokens), vs TITAN's primary score; same statistics as the "
               "confirmatory family (a single comparison, no Holm partner).")
    t, i = left_out_rq2()
    save_table(t, "m5_left_out_rq2", __file__, i, note + "Supplement (v2.20), left-out patients: RQ2 primary analysis "
               "(hospital-cluster CI) next to the study's standardised versions: ΔAUROC with the unseen queries "
               "reweighted to the seen-site diagnosis mix (v2.5) and the unseen risk at the frozen risk-controlled "
               "thresholds standardised to the seen-site no-match share (rq2_stage2). Both standardised CIs are patient "
               "bootstraps, so they are compared with the unweighted patient-bootstrap CI too ('changes vs patient CI' "
               "= due to the standardisation; 'changes vs primary' may also reflect the narrower bootstrap). Risk "
               f"cells with < {run['rq2_min_seeds']} certified seeds are 'few seeds' and omitted from the verdicts.")
    t, i = left_out_rq1()
    save_table(t, "m5_left_out_rq1", __file__, i, note + "Supplement (v2.20), left-out patients: RQ1 rule part (§13 v2.4, "
               "counting and verdict of figures/table_rq1.py) with each certified seed's seen-site test risk raw and "
               "prevalence-standardised (same FPIR, match answer rate and wrong-vote rate) to the no-match share the "
               "seen-site test would have had without the v2.19 rule (left-out no-match patients shared between "
               "calibration and test with the design's no-match shares).")
    t, i = closed_set()
    save_table(t, "m5_closed_set", __file__, i, note + "Closed-set sanity check (§17, rough): top-1 / top-5 macro-F1 "
               "without refusal on match queries; reported values of other studies are from a different setting.")
    a, low, i = titan_agreement()
    save_table(a, "m5_titan_agreement", __file__, i, note + "TITAN final slide embedding (our code) vs the official "
               "TCGA_TITAN_features.pkl, every slide in both; descriptive (v2.18): the official embeddings come from a "
               "different patch extraction (CLAM contour grid vs TRIDENT), so agreement is not a pass/fail criterion.")
    save_table(low, "m5_titan_low", __file__, i + [RUN_CFG], note + "Slides below configs/m5_run.yaml "
               "titan_low_agreement (PI decision after Phase 3); no exclusion based on agreement.")
    t, i = sensitivity()
    save_table(t, "m5_sensitivity", __file__, i, note + "Supplementary sensitivity analyses (PI decision after Phase "
               "3; v2.17 release-only): the same splits generator and seeds on each set.")
    t, i = compute()
    save_table(t, "m5_compute", __file__, i, note + "Compute record: billed hours and cost from the guard log; GPU "
               "from nvidia-smi on the machine; CPU / RAM / disk from the saved offer listing.")
    print("M5 tables")
    return 0


if __name__ == "__main__":
    sys.exit(main())
