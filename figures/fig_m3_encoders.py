"""M3: the four encoders side by side (methodology v2.6/v2.7; prompt M3 items 3-6). Written before any UNI2-h /
Virchow2 result was seen.

CI convention (v2.6): every cross-site number gets BOTH the patient bootstrap (pre-registered, primary for CONCHv1.5
and ResNet-50) and the hospital-cluster bootstrap (primary for UNI2-h and Virchow2), for all four encoders.

Inputs (committed results only):
  results/m{1,3}_extract_<enc>_tcga_full/extract_stats.json, results/m{1,3}_check_<enc>_tcga/check.json
  results/m2b_stage1/summary.csv (via figlib.read_summary) and figures/out/primary_score.json
  results/m4a_stage2/rq2/{delta_auroc,frozen_thresholds}.csv (patient bootstrap, scripts/rq2_stage2.py)
  results/m4a_stage2/rq2_posthoc/sensitivity.csv (variant cluster_bootstrap, scripts/rq2_posthoc.py)
  results/m4b_stage3/rq3/decisions{,_cluster}.csv (scripts/rq3_stage3.py)
  configs/pathorob_robustness.yaml (external: PathoROB's published robustness index, cited there)

Outputs:
  m3_extraction        table: per encoder, embedding size, input, precision, tiles, throughput, peak VRAM, 10-tile check
  m3_rq2               table: ΔAUROC per encoder x level x score, patient and cluster CIs, Stage 2 degradation declared
                       under each bootstrap (v2.5 rule: AUROC CI above 0, or risk-controlled unseen risk CI above α with
                       >= 3 certified seeds), and which one is primary for that encoder
  m3_h6                table: H6, per encoder x level x main score: seen / unseen AUROC, ΔAUROC = drop in (AUROC − 0.5)
                       with the cluster CI, share of the above-chance margin lost, PathoROB RI (TCGA 2x2)
  m3_h6_rank           table: H6, per level x score: encoders ordered by seen AUROC, by ΔAUROC, and Spearman ρ between
                       seen AUROC and ΔAUROC over the four encoders (descriptive; n = 4)
  m3_h6_pairs          table: H6 test (v2.8, POST HOC): paired encoder differences of ΔAUROC and of the share of margin
                       lost, each encoder on its primary score, hospital-cluster bootstrap with shared replicates,
                       raw and Holm-adjusted p over the 6 pairs per level x metric (results/m3_h6_pairs, scripts/h6_pairs.py)
  m3_h6                figure: ΔAUROC (cluster CI) against seen AUROC, per level, primary-score-independent (r₁, r₂, r₃)
  m3_rq3               table: RQ3 on each encoder's primary score: repaired − none (patient and cluster CIs), gap closed,
                       closed-set loss, verdict under each bootstrap

    python figures/fig_m3_encoders.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import (ENCODER_NAMES, LEVEL_ORDER, OUT, ROOT, RQ2_DIR, SCORE_NAMES, STAGE3_DIR, fmt_ci,  # noqa: E402
                    save_figure, save_table, use_style)

ENCODERS = ["conch_v15", "resnet50", "uni2_h", "virchow2"]
PRE_REGISTERED = {"conch_v15", "resnet50"}          # patient bootstrap primary (v2.6); the others: cluster
PRE_REGISTERED_BASELINE = ["resnet50"]               # the ImageNet baseline (not a foundation model)
LEVELS = ["far", "near", "very_near"]
MAIN = ["r1", "r2", "r3"]
POSTHOC = ROOT / "results" / "m4a_stage2" / "rq2_posthoc" / "sensitivity.csv"
PATHOROB = ROOT / "configs" / "pathorob_robustness.yaml"
H6_PAIRS = ROOT / "results" / "m3_h6_pairs" / "pairs.csv"
MIN_SEEDS = 3


def _primary_ci(enc: str) -> str:
    return "patient" if enc in PRE_REGISTERED else "cluster"


def _present(encs) -> list[str]:
    return [e for e in ENCODERS if e in set(encs)]


# --- extraction -----------------------------------------------------------------------------------------------
def extraction_table() -> tuple[pd.DataFrame, list[Path]]:
    rows, inputs = [], []
    for e in ENCODERS:
        cfg = yaml.safe_load((ROOT / "configs" / "encoders" / f"{e}.yaml").read_text(encoding="utf-8"))
        st = next((p for m in ("m3", "m1") for p in [ROOT / "results" / f"{m}_extract_{e}_tcga_full" / "extract_stats.json"]
                   if p.is_file()), None)
        ck = next((p for m in ("m3", "m1") for p in [ROOT / "results" / f"{m}_check_{e}_tcga" / "check.json"]
                   if p.is_file()), None)
        if st is None:
            continue
        inputs += [p for p in (st, ck) if p is not None]
        s = json.loads(st.read_text(encoding="utf-8"))
        c = json.loads(ck.read_text(encoding="utf-8")) if ck else {}
        t = s["datasets"]["tcga"]
        rows.append({"Encoder": ENCODER_NAMES[e], "Embedding": s["dim"], "Input (px)": s["input_size"],
                     "Precision": f"{s['dtype']}" + (", fp16 weights" if cfg.get("half_weights") else " autocast"),
                     "Batch": s["batch_size"], "Tiles": t["tiles"], "Tiles/s": f"{t['tiles_per_s']:.1f}",
                     "Wall time (min)": f"{t['wall_s'] / 60:.0f}",
                     "Peak VRAM allocated (MiB)": s.get("peak_vram_allocated_mib", ""),
                     "10-tile check, min cosine": f"{c['min_cosine']:.6f}" if c else "",
                     "Run": st.parent.name})
    return pd.DataFrame(rows), inputs


# --- RQ2 with both bootstraps -----------------------------------------------------------------------------------
def _declared_patient(d: pd.DataFrame, f: pd.DataFrame) -> pd.Series:
    f = f[(f.comparison == "main") & (f.rule == "risk_controlled")]
    risk = (f.assign(c=f.degradation_risk.astype(bool) & (f.seeds_certified >= MIN_SEEDS))
            .groupby(["encoder", "level", "score"]).c.any())
    d = d[d.comparison == "main"].set_index(["encoder", "level", "score"])
    return d.degradation_auroc.astype(bool) | risk.reindex(d.index, fill_value=False)


def _declared_cluster(s: pd.DataFrame) -> pd.Series:
    s = s[s.variant == "cluster_bootstrap"]
    d = s[s.metric == "delta_auroc"].set_index(["encoder", "level", "score"])
    r = s[(s.metric == "risk_unseen") & (s.rule == "risk_controlled")]
    risk = r.assign(c=(r.ci_low > r.alpha) & (r.seeds_certified >= MIN_SEEDS)).groupby(["encoder", "level", "score"]).c.any()
    return (d.ci_low > 0) | risk.reindex(d.index, fill_value=False)


def rq2_frame() -> pd.DataFrame:
    d = pd.read_csv(RQ2_DIR / "delta_auroc.csv")
    f = pd.read_csv(RQ2_DIR / "frozen_thresholds.csv")
    s = pd.read_csv(POSTHOC)
    dp = _declared_patient(d, f).rename("declared_patient")
    dc = _declared_cluster(s).rename("declared_cluster")
    c = s[(s.variant == "cluster_bootstrap") & (s.metric == "delta_auroc")].set_index(["encoder", "level", "score"])
    m = d[d.comparison == "main"].set_index(["encoder", "level", "score"])
    m = m.join(c[["ci_low", "ci_high"]].rename(columns={"ci_low": "cl_low", "ci_high": "cl_high"})).join(dp).join(dc)
    return m.reset_index()


def rq2_table(m: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for e in _present(m.encoder):
        for lv in LEVELS:
            for sc in MAIN + ["maha"]:
                r = m[(m.encoder == e) & (m.level == lv) & (m.score == sc)]
                if r.empty:
                    continue
                r = r.iloc[0]
                yn = {True: "yes", False: "no"}
                rows.append({"Encoder": ENCODER_NAMES[e], "Level": lv, "Score": SCORE_NAMES[sc],
                             "ΔAUROC": f"{r.delta_auroc:+.3f}",
                             "Patient CI": f"[{r.ci_low:+.3f}, {r.ci_high:+.3f}]",
                             "Cluster CI": f"[{r.cl_low:+.3f}, {r.cl_high:+.3f}]",
                             "Degradation, patient": yn[bool(r.declared_patient)],
                             "Degradation, cluster": yn[bool(r.declared_cluster)],
                             "Primary CI": _primary_ci(e)})
    return pd.DataFrame(rows)


# --- H6 -------------------------------------------------------------------------------------------------------------
def h6_frame(m: pd.DataFrame) -> pd.DataFrame:
    ri = yaml.safe_load(PATHOROB.read_text(encoding="utf-8"))
    tcga = ri["robustness_index"][ri["primary_dataset"]]
    h = m[m.score.isin(MAIN) & m.level.isin(LEVELS)].copy()
    h["margin_seen"] = h.auroc_seen - 0.5
    h["share_lost"] = np.where(h.margin_seen > 0, h.delta_auroc / h.margin_seen, np.nan)
    h["pathorob_ri"] = h.encoder.map(tcga)
    return h


def h6_table(h: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for e in _present(h.encoder):
        for lv in LEVELS:
            for sc in MAIN:
                r = h[(h.encoder == e) & (h.level == lv) & (h.score == sc)]
                if r.empty:
                    continue
                r = r.iloc[0]
                rows.append({"Encoder": ENCODER_NAMES[e], "Level": lv, "Score": SCORE_NAMES[sc],
                             "AUROC seen": f"{r.auroc_seen:.3f}", "AUROC unseen": f"{r.auroc_unseen:.3f}",
                             "ΔAUROC = drop in (AUROC − 0.5) [cluster CI]": fmt_ci(r.delta_auroc, r.cl_low, r.cl_high),
                             "Patient CI": f"[{r.ci_low:.3f}, {r.ci_high:.3f}]",
                             "Share of margin lost": f"{r.share_lost:.2f}" if np.isfinite(r.share_lost) else "n/a",
                             "PathoROB RI (TCGA 2x2)": f"{r.pathorob_ri:.3f}" if np.isfinite(r.pathorob_ri) else "not reported"})
    return pd.DataFrame(rows)


def h6_rank_values(h: pd.DataFrame) -> list[dict]:
    """Per level x score with >= 3 encoders: Spearman ρ (seen AUROC, ΔAUROC) and (PathoROB RI, ΔAUROC)."""
    rows = []
    for lv in LEVELS:
        for sc in MAIN:
            g = h[(h.level == lv) & (h.score == sc)].set_index("encoder")
            if len(g) < 3:
                continue
            ri = g.pathorob_ri.dropna()
            fm = g.drop(index=[e for e in PRE_REGISTERED_BASELINE if e in g.index])
            rows.append({"level": lv, "score": sc, "n_encoders": len(g),
                         "spearman_seen_auroc_vs_delta": spearmanr(g.auroc_seen, g.delta_auroc).statistic,
                         "spearman_seen_auroc_vs_delta_foundation_only": spearmanr(fm.auroc_seen, fm.delta_auroc).statistic
                         if len(fm) >= 3 else np.nan,
                         "spearman_pathorob_ri_vs_delta": spearmanr(ri, g.delta_auroc.reindex(ri.index)).statistic
                         if len(ri) >= 3 else np.nan})
    return rows


def h6_rank(h: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for lv in LEVELS:
        for sc in MAIN:
            g = h[(h.level == lv) & (h.score == sc)].set_index("encoder")
            if len(g) < 3:
                continue
            by_seen = g.auroc_seen.sort_values(ascending=False)
            by_drop = g.delta_auroc.sort_values()
            v = next(x for x in h6_rank_values(h) if x["level"] == lv and x["score"] == sc)
            rho, rho_ri = v["spearman_seen_auroc_vs_delta"], v["spearman_pathorob_ri_vs_delta"]
            rho_fm = v["spearman_seen_auroc_vs_delta_foundation_only"]
            rows.append({"Level": lv, "Score": SCORE_NAMES[sc], "Encoders": len(g),
                         "Best seen AUROC → worst": " > ".join(ENCODER_NAMES[e] for e in by_seen.index),
                         "Smallest ΔAUROC → largest": " < ".join(ENCODER_NAMES[e] for e in by_drop.index),
                         "Spearman ρ (seen AUROC, ΔAUROC)": f"{rho:+.2f}",
                         "ρ, foundation models only (3)": f"{rho_fm:+.2f}" if np.isfinite(rho_fm) else "n/a",
                         "Spearman ρ (PathoROB RI, ΔAUROC), 3 encoders": f"{rho_ri:+.2f}" if np.isfinite(rho_ri) else "n/a"})
    return pd.DataFrame(rows)


def h6_pairs_table(p: pd.DataFrame) -> pd.DataFrame:
    """v2.8 H6 test: one row per level x metric x encoder pair (A − B; positive = A loses more)."""
    names = {"delta_auroc": "ΔAUROC", "share_lost": "Share of margin lost"}
    rows = []
    for r in p.itertuples():
        rows.append({"Level": r.level, "Metric": names[r.metric],
                     "A (score)": f"{ENCODER_NAMES[r.encoder_a]} ({SCORE_NAMES[r.score_a]})",
                     "B (score)": f"{ENCODER_NAMES[r.encoder_b]} ({SCORE_NAMES[r.score_b]})",
                     "A": f"{r.value_a:+.3f}", "B": f"{r.value_b:+.3f}",
                     "A − B [cluster 95% CI]": f"{r.difference:+.3f} [{r.ci_low:+.3f}, {r.ci_high:+.3f}]",
                     "p (raw)": f"{r.p_raw:.3f}", "p (Holm, 6 pairs)": f"{r.p_holm:.3f}"})
    return pd.DataFrame(rows)


def h6_figure(h: pd.DataFrame, inputs) -> None:
    import matplotlib.pyplot as plt
    encs = _present(h.encoder)
    colours = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    markers = {"r1": "o", "r2": "s", "r3": "^"}
    fig, axes = plt.subplots(1, len(LEVELS), figsize=(7.2, 2.9), sharey=True)
    for ax, lv in zip(axes, LEVELS):
        for i, e in enumerate(encs):
            for sc in MAIN:
                r = h[(h.encoder == e) & (h.level == lv) & (h.score == sc)]
                if r.empty:
                    continue
                r = r.iloc[0]
                ax.errorbar(r.auroc_seen, r.delta_auroc, yerr=[[r.delta_auroc - r.cl_low], [r.cl_high - r.delta_auroc]],
                            fmt=markers[sc], ms=4, lw=0.8, color=colours[i % len(colours)],
                            label=f"{ENCODER_NAMES[e]}" if (sc == "r1" and lv == LEVELS[0]) else None)
        ax.axhline(0, color="black", lw=0.7)
        ax.set_title(lv)
        ax.set_xlabel("Seen-site AUROC (Stage 1)")
    axes[0].set_ylabel("ΔAUROC seen − unseen\n(hospital-cluster 95% CI)")
    for sc, mk in markers.items():
        axes[-1].plot([], [], mk, color="grey", ms=4, label=SCORE_NAMES[sc])
    handles, labels = [], []
    for ax in axes:
        hh, ll = ax.get_legend_handles_labels()
        handles += hh
        labels += ll
    fig.tight_layout()
    fig.legend(handles, labels, loc="upper center", ncol=len(encs) + 3, bbox_to_anchor=(0.5, 0.0), fontsize=7)
    save_figure(fig, "m3_h6", __file__, inputs)
    plt.close(fig)


# --- RQ3 ------------------------------------------------------------------------------------------------------------
def rq3_table(primary: dict) -> pd.DataFrame:
    p = pd.read_csv(STAGE3_DIR / "rq3" / "decisions.csv", dtype={"rule": str})
    c = pd.read_csv(STAGE3_DIR / "rq3" / "decisions_cluster.csv", dtype={"rule": str})
    k = ["encoder", "level", "repair", "score", "metric", "rule", "alpha"]
    for d in (p, c):
        d["rule"] = d.rule.fillna("")
    m = p.merge(c[k + ["verdict", "stage2_declared", "diff_ci_low", "diff_ci_high"]], on=k, suffixes=("", "_cl"))
    rows = []
    order = ["reinhard", "centring", "combat", "znorm", "recal30", "recal50", "recal30_pooled"]
    for e in _present(m.encoder):
        g = m[(m.encoder == e) & (m.score == primary.get(e))]
        for lv in LEVELS:
            for rep in order:
                for _, r in g[(g.level == lv) & (g.repair == rep)].iterrows():
                    target = "AUROC" if r.metric == "auroc" else f"std. risk, α = {r.alpha:g}"
                    rows.append({"Encoder": ENCODER_NAMES[e], "Level": lv, "Repair": rep,
                                 "Score": SCORE_NAMES[r.score], "Target": target,
                                 "None → repaired": f"{r.none:.3f} → {r.repaired:.3f}"
                                 if np.isfinite(r.none) and np.isfinite(r.repaired) else "–",
                                 "Change, patient CI": fmt_ci(r["diff"], r.diff_ci_low, r.diff_ci_high),
                                 "Change, cluster CI": fmt_ci(r["diff"], r.diff_ci_low_cl, r.diff_ci_high_cl),
                                 "Gap closed": f"{r.gap_closed:.0%}" if np.isfinite(r.gap_closed) else "n/a",
                                 "Std. coverage change (pts)": f"{100 * r.coverage_std_change:+.1f}"
                                 if np.isfinite(r.coverage_std_change) else "",
                                 "Top-5 acc. loss (pts)": f"{100 * r.closed_set_loss_top5_accuracy:.1f}"
                                 if r.metric == "auroc" else "",
                                 "Verdict, patient": r.verdict, "Verdict, cluster": r.verdict_cl,
                                 "Primary CI": _primary_ci(e)})
    return pd.DataFrame(rows)


def main() -> int:
    ext, ext_in = extraction_table()
    if len(ext):
        save_table(ext, "m3_extraction", __file__, ext_in,
                   "Feature extraction of all PathoROB-TCGA tiles on the laptop GPU (RTX 3050 Ti, 4 GB). "
                   "'fp16 weights' = the whole network in float16 (half_weights, a deviation to fit 4 GB); "
                   "'autocast' = float16 autocast with float32 weights. Check: 10 random tiles re-extracted vs stored.")
    if not POSTHOC.is_file():
        print("no RQ2 results; skipped")
        return 0
    m = rq2_frame()
    rq2_in = [RQ2_DIR / "delta_auroc.csv", RQ2_DIR / "frozen_thresholds.csv", POSTHOC]
    save_table(rq2_table(m), "m3_rq2", __file__, rq2_in,
               "RQ2 for the four encoders, v2.3 splits (Group B queries vs seen-site queries, frozen thresholds). Both CI "
               "types for every encoder (v2.6): patient bootstrap (pre-registered, primary for CONCHv1.5 and ResNet-50) "
               "and hospital-cluster bootstrap (primary for UNI2-h and Virchow2). Degradation (v2.5 rule): ΔAUROC CI "
               "above 0, or risk-controlled unseen risk CI above α with ≥ 3 certified seeds.")
    h = h6_frame(m)
    h_in = rq2_in + [PATHOROB]
    save_table(h6_table(h), "m3_h6", __file__, h_in,
               "H6 (§13 v2.5), four encoders, v2.3 splits. ΔAUROC = seen − unseen = the drop in (AUROC − 0.5); 95% "
               "hospital-cluster bootstrap CI (v2.6, primary for H6) and patient bootstrap CI. Share of margin lost = ΔAUROC / (AUROC_seen − 0.5). PathoROB RI = "
               "the published robustness index on TCGA 2x2 (Kömen et al., arXiv preprint v1, Table 8; ResNet-50 not "
               "reported; external input, configs/pathorob_robustness.yaml).")
    save_table(h6_rank(h), "m3_h6_rank", __file__, h_in,
               "H6, descriptive (post hoc summary; §13 gives no H6 decision rule): encoder order by seen-site AUROC and "
               "by ΔAUROC per level and score. A negative Spearman ρ (seen AUROC, ΔAUROC) means better seen-site "
               "encoders drop less; with 4 (or 3) encoders ρ has no inferential weight. No paired between-encoder "
               "comparison of ΔAUROC is made here.")
    assert H6_PAIRS.is_file(), f"missing {H6_PAIRS} (make h6-pairs)"
    if True:
        pairs = pd.read_csv(H6_PAIRS)
        save_table(h6_pairs_table(pairs), "m3_h6_pairs", __file__, [H6_PAIRS],
                   "H6 test (POST HOC, v2.8 §13; the descriptive ρ summaries were seen first): paired differences between "
                   "encoders, each on its primary score (§5), of the cross-site drop ΔAUROC (= drop in AUROC − 0.5) and of "
                   "the share of the seen above-chance margin lost. Hospital-cluster bootstrap with replicates shared by "
                   f"all encoders ({int(pairs.n_boot.iloc[0])} replicates), percentile 95% CI (not multiplicity-adjusted), "
                   "two-sided bootstrap p, Holm-adjusted over the 6 pairs per level × metric. Positive = A loses more.")
    use_style()
    h6_figure(h, h_in)
    pfile = OUT / "primary_score.json"
    primary = json.loads(pfile.read_text(encoding="utf-8"))["primary_score"]
    if (STAGE3_DIR / "rq3" / "decisions_cluster.csv").is_file():
        save_table(rq3_table(primary), "m3_rq3", __file__,
                   [STAGE3_DIR / "rq3" / f for f in ("decisions.csv", "decisions_cluster.csv")] + [pfile],
                   "RQ3 on each encoder's primary score (§5), four encoders, both CI types (v2.6). Verdicts per "
                   "bootstrap use the Stage 2 cells declared under that bootstrap; the RQ3 rule itself uses point "
                   "estimates (gap closed ≥ 50%, ≤ 2 points closed-set loss).")
    print("M3 four-encoder tables and figure")
    return 0


if __name__ == "__main__":
    sys.exit(main())
