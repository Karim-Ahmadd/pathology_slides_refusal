"""Stage 1 tables per track (tile = M2, patient = M2b, patient on v2.2 splits) from results/<track>/summary.csv,
wilcoxon.csv and differences.csv (written by scripts/summarise_stage1.py).

Outputs figures/out/stage1_<track>_{level1,level2,level2_sensitivity,baselines,comparisons}.{csv,md,tex,json}.

    python figures/tables_stage1.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import (ENCODER_NAMES, LEVEL_ORDER, SCORE_NAMES, TRACK_NAMES, available_tracks, fmt_ci,  # noqa: E402
                    n_seeds_per_level, read_summary, save_table)

LEVEL1 = [("auroc", "AUROC"), ("fpr_at_95tpr", "FPR@95%TPR"), ("fnir_at_fpir_0.01", "FNIR@FPIR 1%"),
          ("fnir_at_fpir_0.05", "FNIR@FPIR 5%"), ("aurc", "AURC")]
RULE_NAMES = {"handset": "hand-set", "risk_controlled": "risk-controlled",
              "risk_controlled_cov30": "risk-controlled, 30% start", "risk_controlled_nmin": "risk-controlled, n_min start",
              "sgr": "SGR", "handset_no_early_stop": "hand-set, no early stop"}


def _sorted(df: pd.DataFrame) -> pd.DataFrame:
    """Encoder, level (far, near, very_near), score (SCORE_NAMES order), rule (RULE_NAMES order)."""
    df = df.copy()
    keys = {"_l": df.level.map(LEVEL_ORDER.index)}
    if "score" in df:
        keys["_s"] = df.score.map({s: i for i, s in enumerate(SCORE_NAMES)}).fillna(-1)
    if "rule" in df:
        keys["_r"] = df.rule.map({r: i for i, r in enumerate(RULE_NAMES)}).fillna(-1)
    df = df.assign(**keys)
    return df.sort_values(["encoder", *keys], kind="mergesort").drop(columns=list(keys))


def level1(s: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (enc, level, sc), g in _sorted(s[s.metric.isin([m for m, _ in LEVEL1])]).groupby(
            ["encoder", "level", "score"], sort=False):
        gi = g.set_index("metric")
        rows.append({"Encoder": ENCODER_NAMES[enc], "Level": level, "Score": SCORE_NAMES[sc],
                     **{name: fmt_ci(*gi.loc[m, ["mean", "ci_low", "ci_high"]]) for m, name in LEVEL1}})
    return pd.DataFrame(rows)


def level2(s: pd.DataFrame, rules: list[str], n_seeds: dict[str, int], scores=None) -> pd.DataFrame:
    rows = []
    sel = s[s.rule.isin(rules) & s.metric.isin(["risk", "coverage", "false_refusal_rate"])]
    if scores:
        sel = sel[sel.score.isin(scores)]
    for (enc, level, sc, ru, al), g in _sorted(sel).groupby(["encoder", "level", "score", "rule", "alpha"], sort=False):
        gi = g.set_index("metric")
        r = gi.loc["risk"]
        n = n_seeds[level]
        rows.append({"Encoder": ENCODER_NAMES[enc], "Level": level, "Score": SCORE_NAMES[sc], "Rule": RULE_NAMES[ru],
                     "α": al, "Seeds certified": f"{n - int(r.n_not_certifiable)}/{n}",
                     "Test risk (%)": fmt_ci(r["mean"], r.ci_low, r.ci_high, pct=True),
                     "Coverage (%)": fmt_ci(*gi.loc["coverage", ["mean", "ci_low", "ci_high"]], pct=True),
                     "False-refusal rate (%)": fmt_ci(*gi.loc["false_refusal_rate", ["mean", "ci_low", "ci_high"]], pct=True),
                     "Seeds with risk > α": f"{r.share_seeds_risk_gt_alpha * r.n_seeds:.0f}/{r.n_seeds:.0f}"
                     if r.n_seeds else "–"})
    return pd.DataFrame(rows)


def baselines(s: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (enc, level), g in _sorted(s).groupby(["encoder", "level"], sort=False):
        def get(metric, score, pct=False):
            r = g[(g.metric == metric) & (g.score == score)].iloc[0]
            return fmt_ci(r["mean"], r.ci_low, r.ci_high, pct=pct)
        rows.append({"Encoder": ENCODER_NAMES[enc], "Level": level,
                     "No-refusal risk (%)": get("risk", "none", True), "Top-1 macro-F1": get("top1_macro_f1", ""),
                     "Top-5 macro-F1": get("top5_macro_f1", ""), "No-match share (%)": get("nomatch_share", "", True),
                     "Hospital-only AUROC": get("hospital_only_auroc", "hospital_share")})
    return pd.DataFrame(rows)


def comparisons(track_dir: Path) -> pd.DataFrame:
    w = pd.read_csv(track_dir / "wilcoxon.csv")
    d = pd.read_csv(track_dir / "differences.csv")
    w = w.merge(d[["encoder", "level", "comparison", "metric", "mean_diff", "ci_low", "ci_high"]],
                on=["encoder", "level", "comparison", "metric"], how="left")
    w = _sorted(w)
    return pd.DataFrame({
        "Encoder": w.encoder.map(ENCODER_NAMES), "Level": w.level, "Comparison": w.comparison, "Metric": w.metric,
        "Mean diff [95% CI]": [f"{m:+.4f} [{lo:+.4f}, {hi:+.4f}]" for m, lo, hi in zip(w.mean_diff, w.ci_low, w.ci_high)],
        "Wilcoxon p": w.p_value.map(lambda p: f"{p:.4f}"),
        "a better": w.a_better.map({True: "yes", False: "no"}),
        "CI excludes 0": w.ci_excludes_0.map({True: "yes", False: "no"}),
    })


def main() -> int:
    for track, d in available_tracks().items():
        s = read_summary(d)
        n = n_seeds_per_level(d)
        name = TRACK_NAMES[track]
        inputs = [d / "summary.csv"] + sorted(d.glob("*/thresholds.csv"))
        cfg_rules = sorted(set(s.rule) - {"", "no_refusal"})
        main_rules = [r for r in ("handset", "risk_controlled") if r in cfg_rules]
        sens = [r for r in RULE_NAMES if r in cfg_rules and r not in main_rules]
        save_table(level1(s), f"stage1_{track}_level1", __file__, inputs,
                   f"Stage 1, {name}: Level 1 score quality, mean over seeds [95% patient-bootstrap CI].")
        save_table(level2(s, main_rules, n), f"stage1_{track}_level2", __file__, inputs,
                   f"Stage 1, {name}: Level 2 frozen thresholds, main rules. Test risk over seeds where the "
                   "threshold answers something; uncertified seeds refuse everything (coverage 0).")
        save_table(level2(s, sens, n, scores=["r1", "r2", "r3"]), f"stage1_{track}_level2_sensitivity", __file__, inputs,
                   f"Stage 1, {name}: Level 2, sensitivity rules (r₁, r₂, r₃).")
        save_table(baselines(s), f"stage1_{track}_baselines", __file__, inputs,
                   f"Stage 1, {name}: baselines and closed-set check (top-k macro-F1 on match queries).")
        cin = [d / "wilcoxon.csv", d / "differences.csv"]
        save_table(comparisons(d), f"stage1_{track}_comparisons", __file__, cin,
                   f"Stage 1, {name}: paired comparisons (mean difference over seeds, bootstrap CI, Wilcoxon).")
        print(f"tables for {track}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
