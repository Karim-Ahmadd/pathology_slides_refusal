"""ORACLE check, supplement only (methodology v2.6 §9): diagnosis-balanced centring vs plain centring vs no repair.

Inputs: results/m4b_stage3_oracle/oracle_metrics.csv (scripts/oracle_centring.py) and
results/m4b_stage3/rq3/repair_metrics.csv (plain centring). Labelled everywhere "oracle — uses Group B labels, not a
deployable repair".

Outputs:
  oracle_centring          table: per encoder × level × score, AUROC no repair / centring / oracle, and the closed-set
                           change (points, 95% CI) of centring and of the oracle
  oracle_centring_closed   figure: closed-set top-5 accuracy change, centring vs oracle, per encoder and level
  oracle_norm_diagnostic   table: ‖μ_B,oracle − μ_B,plain‖ / ‖μ_B,plain − μ_A‖ per encoder x level
                           (results/m4b_stage3_oracle/norm_diagnostic.csv, scripts/oracle_centring.py --norm-diagnostic)

    python figures/fig_oracle_centring.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, LEVEL_ORDER, ROOT, SCORE_NAMES, STAGE3_DIR, fmt_ci, save_figure, save_table, use_style  # noqa: E402

ORACLE = ROOT / "results" / "m4b_stage3_oracle" / "oracle_metrics.csv"
NORM = ROOT / "results" / "m4b_stage3_oracle" / "norm_diagnostic.csv"
LABEL = "oracle — uses Group B labels, not a deployable repair"
CLOSED = [("top5_accuracy", "Top-5 accuracy"), ("top5_macro_f1_true_labels", "Top-5 macro-F1")]


def _load() -> pd.DataFrame:
    o = pd.read_csv(ORACLE, dtype={"score": str, "rule": str})
    c = pd.read_csv(STAGE3_DIR / "rq3" / "repair_metrics.csv", dtype={"score": str, "rule": str})
    c = c[c.repair == "centring"]
    m = pd.concat([o, c], ignore_index=True)
    m[["score", "rule"]] = m[["score", "rule"]].fillna("")
    return m


def table(m: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for enc in sorted(m.encoder.unique()):
        for lv in [x for x in LEVEL_ORDER if x in set(m.level)]:
            g = m[(m.encoder == enc) & (m.level == lv)]

            def get(rep, metric, score=""):
                r = g[(g.repair == rep) & (g.metric == metric) & (g.score == score)]
                return r.iloc[0] if len(r) else None
            for sc in ("r1", "r2", "r3"):
                c, o = get("centring", "auroc", sc), get("oracle_centring_dx", "auroc", sc)
                row = {"Encoder": ENCODER_NAMES[enc], "Level": lv, "Score": SCORE_NAMES[sc],
                       "AUROC: no repair / centring / oracle": f"{c.none:.3f} / {c.repaired:.3f} / {o.repaired:.3f}"}
                for k, name in CLOSED:
                    for rep, lab in (("centring", "centring"), ("oracle_centring_dx", "oracle")):
                        r = get(rep, k)
                        row[f"{name} change, {lab} (points)"] = fmt_ci(r["diff"], r.diff_ci_low, r.diff_ci_high, pct=True)
                rows.append(row)
    return pd.DataFrame(rows)


def figure(m: pd.DataFrame, inputs) -> None:
    import matplotlib.pyplot as plt
    encs = sorted(m.encoder.unique())
    fig, axes = plt.subplots(1, len(encs), figsize=(7.0, 2.8), sharey=True)
    colours = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    levels = [x for x in LEVEL_ORDER if x in set(m.level)]
    for ax, enc in zip(axes, encs):
        for k, (rep, lab) in enumerate((("centring", "centring"), ("oracle_centring_dx", "oracle (uses labels)"))):
            g = m[(m.encoder == enc) & (m.repair == rep) & (m.metric == "top5_accuracy")]
            for li, lv in enumerate(levels):
                r = g[g.level == lv].iloc[0]
                ax.errorbar(li + (k - 0.5) * 0.36, 100 * r["diff"],
                            yerr=[[100 * (r["diff"] - r.diff_ci_low)], [100 * (r.diff_ci_high - r["diff"])]],
                            fmt="o", ms=4, color=colours[k], lw=0.9, label=lab if li == 0 else None)
        ax.axhline(0, color="black", lw=0.7)
        ax.axhline(-2, color="black", lw=0.7, ls="--")
        ax.set_xticks(range(len(levels)), levels)
        ax.set_title(ENCODER_NAMES[enc])
    axes[0].set_ylabel("Top-5 accuracy change (points)")
    axes[-1].text(len(levels) - 0.5, -2, "RQ3 limit (−2 points)", ha="right", va="bottom", fontsize=7)
    fig.suptitle("Supplement: oracle check, uses Group B labels, not a deployable repair", fontsize=9)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.tight_layout()
    fig.legend(handles, labels, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 0.0))
    save_figure(fig, "oracle_centring_closed", __file__, inputs)
    plt.close(fig)


def norm_table(d: pd.DataFrame) -> pd.DataFrame:
    """Per encoder x level: how far the oracle μ_B moves from the plain μ_B, relative to the plain centring shift."""
    rows = []
    for (enc, lv), g in d.groupby(["encoder", "level"], sort=False):
        rows.append({"Encoder": ENCODER_NAMES[enc], "Level": lv, "Hospital-splits": len(g),
                     "Oracle μ_B = plain μ_B (equal tiles per diagnosis)": f"{(g.ratio < 1e-6).mean():.0%}",
                     "Ratio median (IQR)": f"{g.ratio.median():.2f} ({g.ratio.quantile(.25):.2f}–{g.ratio.quantile(.75):.2f})",
                     "Ratio max": f"{g.ratio.max():.2f}",
                     "‖μ_B,plain − μ_A‖ median": f"{g.norm_plain_shift.median():.3f}",
                     "‖μ_B,oracle − μ_B,plain‖ median": f"{g.norm_oracle_move.median():.3f}"})
    t = pd.DataFrame(rows)
    t["_l"] = t.Level.map({lv: i for i, lv in enumerate(LEVEL_ORDER)})
    return t.sort_values(["Encoder", "_l"], kind="mergesort").drop(columns="_l").reset_index(drop=True)


def main() -> int:
    if not ORACLE.is_file():
        print("no oracle results yet; skipped")
        return 0
    if NORM.is_file():
        save_table(norm_table(pd.read_csv(NORM)), "oracle_norm_diagnostic", __file__, [NORM],
                   f"SUPPLEMENT, {LABEL}. Ratio = ‖μ_B,oracle − μ_B,plain‖ / ‖μ_B,plain − μ_A‖ per Group B hospital "
                   "and split (tile means of L2-normalised embeddings; μ_A = archive tile mean). 0 = the oracle is "
                   "plain centring (the hospital has the same number of tiles of every diagnosis).")
    m = _load()
    inputs = [ORACLE, STAGE3_DIR / "rq3" / "repair_metrics.csv"]
    save_table(table(m), "oracle_centring", __file__, inputs,
               f"SUPPLEMENT, {LABEL} (methodology v2.6 §9). Diagnosis-balanced centring (μ_B = mean of the hospital's "
               "per-diagnosis mean embeddings) vs plain per-site centring vs no repair, Group B queries, v2.3 splits, "
               "means over seeds; closed-set change vs no repair with 95% patient-bootstrap CIs.")
    use_style()
    figure(m, inputs)
    print("oracle centring table and figure")
    return 0


if __name__ == "__main__":
    sys.exit(main())
