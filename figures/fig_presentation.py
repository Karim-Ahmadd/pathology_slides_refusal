"""Simplified result figures for the recorded presentation (one message per figure, large labels).

Every number is read from committed result files under results/ (and the primary-score choices from configs/ and
results/m5/eval/titan_primary.json); nothing is typed by hand. The same quantities appear, with full detail, in the
paper figures and tables (fig_risk_coverage, table_rq1_guarantee, fig_m3_encoders, tables_stage3, table_vault,
table_m5); these versions only select and simplify.

Outputs figures/out/<name>.{pdf,png,json}:
- pres_rq1_curve        CONCHv1.5 primary score (r1), seen sites: share wrong among answered vs share answered,
                        per difficulty level, with "answer everything" and the risk-controlled threshold at alpha = 10%
- pres_rq1_guarantee    pooled test risk of certified runs, risk-controlled vs hand-set, per encoder, alpha = 10% / 20%
                        (patient-cluster bootstrap 95% CI; table_rq1_guarantee's computation)
- pres_rq2              AUROC seen minus unseen for each encoder's primary score, per level, hospital-cluster 95% CI
- pres_rq3              per repair and encoder: how many tested cases the repair fixed (RQ3 rule), primary score
- pres_vault            certified coverage at alpha = 10% (share of test queries answered under the guarantee),
                        primary score vs r1+r3 vs r1+r3+layers, seen and unseen sites, mean over levels (vault)
- pres_m5               the same for M5 (new patients), with TITAN

    python figures/fig_presentation.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, ROOT, SCORE_NAMES, TRACKS, save_figure, use_style  # noqa: E402

ENCODERS = ["conch_v15", "uni2_h", "virchow2", "resnet50"]
NAMES = {**ENCODER_NAMES, "titan": "TITAN"}
LEVELS = ["far", "near", "very_near"]
LEVEL_NAMES = {"far": "Far", "near": "Near", "very_near": "Very near"}
LEVEL_COL = {"far": "#0072B2", "near": "#E69F00", "very_near": "#D55E00"}
INK, SOFT, GREY = "#14213D", "#4A5568", "#9A9A9A"
PRIMARY_CFG = ROOT / "configs" / "vault_scores.yaml"
TITAN_PRIMARY = ROOT / "results" / "m5" / "eval" / "titan_primary.json"
SUMMARY = TRACKS["patient"] / "summary.csv"
SENS = ROOT / "results" / "m4a_stage2" / "rq2_posthoc" / "sensitivity.csv"
RQ3 = ROOT / "results" / "m4b_stage3" / "rq3"
VAULT = ROOT / "results" / "vault" / "eval" / "decision" / "scores.csv"
M5_M = ROOT / "results" / "m5" / "eval" / "main" / "track_m" / "decision" / "scores.csv"
M5_T = ROOT / "results" / "m5" / "eval" / "main" / "track_t" / "decision" / "scores.csv"
M5_TL = ROOT / "results" / "m5" / "eval" / "main" / "track_tl" / "decision" / "scores.csv"   # TITAN layer extension
PRE_REGISTERED = {"conch_v15", "resnet50"}      # patient bootstrap primary for RQ3 (v2.6); others: hospital cluster


def primary_scores() -> dict[str, str]:
    p = dict(yaml.safe_load(PRIMARY_CFG.read_text(encoding="utf-8"))["primary_scores"])
    if TITAN_PRIMARY.is_file():
        p["titan"] = json.loads(TITAN_PRIMARY.read_text(encoding="utf-8"))["primary_score"]
    return p


def _style(ax):
    ax.tick_params(labelsize=10)
    ax.xaxis.label.set_size(11)
    ax.yaxis.label.set_size(11)


def fig_rq1_curve() -> None:
    import matplotlib.pyplot as plt
    from fig_risk_coverage import GRID, curve
    enc, sc = "conch_v15", primary_scores()["conch_v15"]
    s = pd.read_csv(SUMMARY, dtype={"alpha": str, "rule": str, "score": str})
    fig, ax = plt.subplots(figsize=(7.0, 3.9))
    inputs = [SUMMARY, PRIMARY_CFG]
    for lvl in LEVELS:
        files = sorted((TRACKS["patient"] / enc / "per_query").glob(f"{lvl}_seed*.csv.gz"))
        inputs += files
        mean = np.mean([curve(pd.read_csv(f), sc) for f in files], axis=0)
        ax.plot(GRID, mean, color=LEVEL_COL[lvl], lw=2.2, label=f"{LEVEL_NAMES[lvl]} ({len(files)} splits)")
        g = s[(s.encoder == enc) & (s.level == lvl) & (s.score == sc) & (s.rule == "risk_controlled")
              & (s.alpha == "0.1")]
        cov = g[g.metric == "coverage"]["mean"].iloc[0]
        risk = g[g.metric == "risk"]["mean"].iloc[0]
        if np.isfinite(risk) and cov > 0:
            ax.scatter([cov], [risk], s=90, color=LEVEL_COL[lvl], edgecolor=INK, zorder=4, marker="D")
    nr = s[(s.encoder == enc) & (s.rule == "no_refusal") & (s.metric == "risk")]
    full = nr.groupby("level")["mean"].first().reindex(LEVELS).mean()
    ax.annotate(f"answer everything:\n{100 * full:.0f}% of answers wrong", xy=(1.0, full), xytext=(0.66, 0.70),
                fontsize=10, color=INK, arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.2))
    ax.axhline(0.10, color=GREY, ls="--", lw=1.2)
    ax.text(0.01, 0.115, "target α = 10%", fontsize=9.5, color=SOFT)
    ax.scatter([], [], s=70, color="white", edgecolor=INK, marker="D", label="threshold with guarantee (α = 10%)")
    ax.set_xlim(0, 1.02)
    ax.set_ylim(0, 0.8)
    ax.set_xlabel("Share of queries answered (coverage)")
    ax.set_ylabel("Share of answers that are wrong (risk)")
    ax.set_title(f"{NAMES[enc]}, refusal score {SCORE_NAMES[sc]}, seen hospitals: answering fewer → fewer wrong answers",
                 loc="left", fontsize=10.5)
    ax.legend(loc="upper left", fontsize=9)
    _style(ax)
    save_figure(fig, "pres_rq1_curve", __file__, inputs)
    plt.close(fig)


def fig_rq1_guarantee() -> None:
    import matplotlib.pyplot as plt
    from table_rq1_guarantee import guarantee_frame
    g, inputs = guarantee_frame()
    g = g[g.track == "patient"]
    alphas = [0.1, 0.2]
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.6), sharey=True)
    x = np.arange(len(ENCODERS))
    for ax, a in zip(axes, alphas):
        for k, (rule, lab, col) in enumerate((("risk_controlled", "with guarantee (risk-controlled)", "#0072B2"),
                                             ("handset", "hand-set (no guarantee)", "#D55E00"))):
            for i, enc in enumerate(ENCODERS):
                r = g[(g.encoder == enc) & (g.rule == rule) & np.isclose(g.alpha, a)]
                xi = x[i] + (k - 0.5) * 0.36
                if r.empty or not r.runs.iloc[0]:
                    ax.text(xi, 0.012, "none\ncertified", ha="center", va="bottom", fontsize=7, color=SOFT)
                    continue
                v, lo, hi = r.pooled_risk.iloc[0], r.boot_lo.iloc[0], r.boot_hi.iloc[0]
                ax.bar(xi, v, width=0.34, color=col, label=lab if i == 0 else None)
                ax.errorbar(xi, v, yerr=[[v - lo], [hi - v]], fmt="none", ecolor=INK, capsize=3, lw=1)
        ax.axhline(a, color=INK, ls="--", lw=1.3)
        ax.text(len(ENCODERS) - 0.45, a + 0.006, f"target α = {100 * a:.0f}%", ha="right", va="bottom",
                fontsize=9, color=INK)
        ax.set_xticks(x, [NAMES[e] for e in ENCODERS], fontsize=8.5)
        ax.set_title(f"α = {100 * a:.0f}%", loc="left", fontsize=11)
        ax.grid(axis="x", visible=False)
        _style(ax)
    axes[0].set_ylabel("Share of answers wrong (pooled)")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=2, fontsize=9.5, bbox_to_anchor=(0.5, -0.04))
    fig.subplots_adjust(bottom=0.22)
    save_figure(fig, "pres_rq1_guarantee", __file__, inputs)
    plt.close(fig)


def fig_rq2() -> None:
    import matplotlib.pyplot as plt
    prim = primary_scores()
    s = pd.read_csv(SENS, dtype={"score": str})
    s = s[(s.variant == "cluster_bootstrap") & (s.metric == "delta_auroc")]
    fig, ax = plt.subplots(figsize=(7.0, 3.6))
    for i, enc in enumerate(ENCODERS):
        for k, lvl in enumerate(LEVELS):
            r = s[(s.encoder == enc) & (s.level == lvl) & (s.score == prim[enc])]
            if r.empty:
                continue
            v, lo, hi = r.value.iloc[0], r.ci_low.iloc[0], r.ci_high.iloc[0]
            xi = i + (k - 1) * 0.22
            ax.errorbar(xi, v, yerr=[[v - lo], [hi - v]], fmt="o", color=LEVEL_COL[lvl], ms=8, capsize=3, lw=1.6,
                        label=LEVEL_NAMES[lvl] if i == 0 else None)
    ax.axhline(0, color=INK, lw=1.2)
    ax.text(3.55, 0.004, "no change", ha="right", va="bottom", fontsize=9, color=SOFT)
    ax.set_xticks(range(len(ENCODERS)), [f"{NAMES[e]}\n(score {SCORE_NAMES[prim[e]]})" for e in ENCODERS],
                  fontsize=9.5)
    ax.set_xlim(-0.5, len(ENCODERS) - 0.5)
    ax.set_ylabel("Drop in AUROC at new hospitals\n(seen − unseen; above 0 = worse)")
    ax.set_title("Refusal quality at hospitals the archive never saw (hospital-cluster 95% CI)", loc="left",
                 fontsize=10.5)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="lower right", fontsize=9, ncol=3)
    _style(ax)
    save_figure(fig, "pres_rq2", __file__, [SENS, PRIMARY_CFG])
    plt.close(fig)


REPAIRS = [("reinhard", "Stain normalisation\n(image)"), ("centring", "Centring\n(features)"),
           ("combat", "ComBat\n(features)"), ("znorm", "Z-normalisation\n(score)"),
           ("recal30", "Local recalibration\n(threshold, 30 cases)")]


def fig_rq3() -> None:
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    prim = primary_scores()
    d = {f: pd.read_csv(RQ3 / f, dtype={"score": str}) for f in ("decisions.csv", "decisions_cluster.csv")}
    fig, ax = plt.subplots(figsize=(7.0, 3.4))
    for j, enc in enumerate(ENCODERS):
        t = d["decisions.csv" if enc in PRE_REGISTERED else "decisions_cluster.csv"]
        for i, (rep, _) in enumerate(REPAIRS):
            r = t[(t.encoder == enc) & (t.repair == rep) & (t.score == prim[enc])]
            tested = r.verdict.isin(["works", "does not work"])
            n, w = int(tested.sum()), int((r.verdict == "works").sum())
            fc = "#EFEFEC" if n == 0 else ("#CDEBDD" if w else "#FBE0CF")
            untestable = r.verdict.str.startswith("not computable").any()
            ax.add_patch(Rectangle((j, len(REPAIRS) - 1 - i), 0.96, 0.92, fc=fc, ec="white"))
            txt = (("too few cases\nto test" if untestable else "no drop\nto fix") if n == 0 else f"fixed {w}\nof {n}")
            ax.text(j + 0.48, len(REPAIRS) - 1 - i + 0.46, txt, ha="center", va="center", fontsize=9,
                    color=SOFT if n == 0 else INK, weight="normal" if n == 0 else "bold")
    ax.set_xlim(0, len(ENCODERS))
    ax.set_ylim(0, len(REPAIRS))
    ax.set_xticks(np.arange(len(ENCODERS)) + 0.48, [NAMES[e] for e in ENCODERS], fontsize=10)
    ax.set_yticks(np.arange(len(REPAIRS)) + 0.46, [lab for _, lab in REPAIRS[::-1]], fontsize=9)
    ax.xaxis.tick_top()
    ax.tick_params(length=0)
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title("Cases where Stage 2 found a drop, and how many each repair fixed (rule: ≥ 50% of the gap closed, "
                 "≤ 2 points accuracy lost)", loc="left", fontsize=8.5, pad=26)
    save_figure(fig, "pres_rq3", __file__, [RQ3 / "decisions.csv", RQ3 / "decisions_cluster.csv", PRIMARY_CFG])
    plt.close(fig)


CANDS = [("primary", "best single score", "#9A9A9A"), ("ctrl_r1r3", "r₁ + r₃", "#0072B2"),
         ("c_r1r3_lcs", "r₁ + r₃ + layers", "#009E73")]


def _coverage_fig(frames: list[pd.DataFrame], encoders: list[str], name: str, title: str, inputs: list[Path],
                  note: str = "") -> None:
    import matplotlib.pyplot as plt
    prim = primary_scores()
    sc = pd.concat(frames)
    fig, axes = plt.subplots(1, 2, figsize=(8.8, 3.8), sharey=True)
    x = np.arange(len(encoders))
    for ax, site in zip(axes, ["seen", "unseen"]):
        for k, (cand, lab, col) in enumerate(CANDS):
            vals = []
            for enc in encoders:
                score = prim[enc] if cand == "primary" else cand
                r = sc[(sc.encoder == enc) & (sc.site == site) & (sc.score == score)]
                vals.append(r["coverage_0.1"].mean() if not r.empty else np.nan)
            xs = x + (k - 1) * 0.27
            ax.bar(xs, vals, width=0.25, color=col, label=lab)
            for xi, v in zip(xs, vals):
                if np.isfinite(v):
                    ax.text(xi, v + 0.004, f"{100 * v:.0f}", ha="center", va="bottom", fontsize=7, color=INK)
                else:
                    ax.text(xi, 0.004, "–", ha="center", va="bottom", fontsize=7, color=SOFT)
        ax.set_xticks(x, [NAMES[e] for e in encoders], fontsize=8, rotation=20)
        ax.set_title("seen hospitals" if site == "seen" else "unseen hospitals", loc="left", fontsize=11)
        ax.grid(axis="x", visible=False)
        _style(ax)
    axes[0].set_ylabel("Share answered with\nthe guarantee (α = 10%)")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=3, fontsize=9.5, bbox_to_anchor=(0.5, -0.04))
    fig.suptitle(title + "\nmean over far / near / very near; bar labels in %" + (f"; {note}" if note else ""),
                 x=0.01, ha="left", fontsize=10)
    fig.subplots_adjust(bottom=0.24, top=0.80)
    save_figure(fig, name, __file__, inputs)
    plt.close(fig)


def fig_vault() -> None:
    _coverage_fig([pd.read_csv(VAULT)], ENCODERS, "pres_vault",
                  "Vault (fresh splits, opened once): combined scores answer more queries under the same guarantee",
                  [VAULT, PRIMARY_CFG])


def fig_m5() -> None:
    tl = pd.read_csv(M5_TL)
    frames = [pd.read_csv(M5_M), pd.read_csv(M5_T), tl[tl.score == "c_r1r3_lcs"]]
    _coverage_fig(frames, ENCODERS + ["titan"], "pres_m5",
                  "M5 (new patients, whole slides): the same comparison on independent data",
                  [M5_M, M5_T, M5_TL, PRIMARY_CFG, TITAN_PRIMARY],
                  note="TITAN r₁ + r₃ + layers: pre-specified extension, not a confirmation")


def main() -> int:
    use_style()
    fig_rq1_curve()
    fig_rq1_guarantee()
    fig_rq2()
    fig_rq3()
    fig_vault()
    fig_m5()
    print("presentation figures written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
