"""RQ1 decision rule per track, encoder and level (methodology v2.4 §13), in two parts.

Signal (Level 1): does r₂ or r₃ beat the r₁ baseline? From results/<track>/wilcoxon.csv (paired over seeds) and
differences.csv (patient-bootstrap CI of the mean difference). A cell is "better" / "worse" only if Wilcoxon
p < 0.05 AND the 95% CI excludes 0 in that direction; otherwise "n.s.". Met = better on >= 1 metric, worse on none.

Rule (Level 2): per score and α, the share of seeds (among those where the rule answers) whose test risk exceeds
α, risk-controlled vs hand-set (both from the same scan, §6). Met = the risk-controlled rule certifies in >= 1
seed, keeps test risk <= α in at least 1 − δ of its certified seeds, and does so in a larger share of seeds than
the hand-set rule; "holds, no advantage over HS" = both rules keep risk <= α in the same share of seeds (a tie).
"not certifiable" = risk-controlled certified in no seed. Coverage of both rules is reported.

Outputs figures/out/rq1_decision.{csv,md,tex,json} (signal) and rq1_rule.{csv,md,tex,json} (rule).

    python figures/table_rq1.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import (ENCODER_NAMES, LEVEL_ORDER, SCORE_NAMES, TRACK_NAMES, available_tracks, read_summary,  # noqa: E402
                    save_table)

METRICS = [("auroc", "AUROC"), ("fnir_at_fpir_0.05", "FNIR@FPIR 5%"), ("aurc", "AURC")]
MAIN_SCORES = ["r1", "r2", "r3"]
P_MAX = 0.05


def verdict(r) -> str:
    if r.p_value < P_MAX and r.ci_excludes_0:
        return "better" if r.a_better else "worse"
    return "n.s."


def _order(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    df = df.copy()
    df["_t"] = df.Track.map(list(TRACK_NAMES.values()).index)
    df["_l"] = df.Level.map(LEVEL_ORDER.index)
    return df.sort_values(["_t", "Encoder", "_l", *cols], kind="mergesort").drop(columns=["_t", "_l"])


def signal_part(tracks: dict[str, Path]) -> tuple[pd.DataFrame, list[Path]]:
    rows, inputs = [], []
    for track, d in tracks.items():
        inputs += [d / "wilcoxon.csv", d / "differences.csv"]
        w = pd.read_csv(d / "wilcoxon.csv")
        w = w[w.comparison.isin(["r2 vs r1", "r3 vs r1"])]
        for (enc, level, comp), g in w.groupby(["encoder", "level", "comparison"]):
            gi = g.set_index("metric")
            score = comp.split()[0]
            row = {"Track": TRACK_NAMES[track], "Encoder": ENCODER_NAMES[enc], "Level": level,
                   "Score vs r₁": SCORE_NAMES[score],
                   **{name: verdict(gi.loc[m]) for m, name in METRICS}}
            row["Signal met (better on ≥1, worse on none)"] = (
                "yes" if any(row[n] == "better" for _, n in METRICS) and not any(row[n] == "worse" for _, n in METRICS)
                else "no")
            rows.append(row)
    return _order(pd.DataFrame(rows), ["Score vs r₁"]), inputs


def _seed_counts(sm: pd.DataFrame, thr: pd.DataFrame, level: str, score: str, rule: str, alpha: float):
    """(seeds where the rule answers, seeds among them with test risk > alpha)."""
    t = thr[(thr.level == level) & (thr.score == score) & (thr.rule == rule) & (thr.alpha.round(6) == round(alpha, 6))]
    cert = set(t.loc[t.certified, "split"])
    r = sm[(sm.level == level) & (sm.metric == "risk") & (sm.score == score) & (sm.rule == rule)
           & (sm.alpha.astype(float).round(6) == round(alpha, 6)) & sm.split.isin(cert) & sm.value.notna()]
    return len(r), int((r.value > alpha).sum())


def rule_verdict(ok_rc: float, ok_hs: float, n_hs: int, delta: float) -> str:
    """§13 v2.4 rule part. ok_* = share of answering seeds with test risk <= alpha. A tie with the hand-set rule
    (both hold in the same share of seeds) is labelled separately: the guarantee holds, but with no advantage."""
    if ok_rc < 1 - delta:
        return "no"
    if n_hs == 0 or ok_rc > ok_hs:
        return "yes"
    return "holds, no advantage over HS" if ok_rc == ok_hs else "no"


def rule_part(tracks: dict[str, Path]) -> tuple[pd.DataFrame, list[Path]]:
    rows, inputs = [], []
    for track, d in tracks.items():
        s = read_summary(d)
        delta = yaml.safe_load((d / "summary_config.yaml").read_text(encoding="utf-8"))["config"]["thresholds"]["delta"]
        inputs += [d / "summary.csv", d / "summary_config.yaml"]
        for enc_dir in sorted(e for e in d.iterdir() if (e / "split_metrics.csv").is_file()):
            sm = pd.read_csv(enc_dir / "split_metrics.csv", dtype={"score": str, "rule": str, "alpha": str})
            thr = pd.read_csv(enc_dir / "thresholds.csv")
            inputs += [enc_dir / "split_metrics.csv", enc_dir / "thresholds.csv"]
            enc = enc_dir.name
            for level in [lv for lv in LEVEL_ORDER if lv in set(thr.level)]:
                for sc in MAIN_SCORES:
                    for a in sorted(thr.alpha.unique()):
                        n_rc, k_rc = _seed_counts(sm, thr, level, sc, "risk_controlled", a)
                        n_hs, k_hs = _seed_counts(sm, thr, level, sc, "handset", a)

                        def cov(rule):
                            r = s[(s.encoder == enc) & (s.level == level) & (s.metric == "coverage") & (s.score == sc)
                                  & (s.rule == rule) & (s.alpha == f"{a:g}")]
                            return f"{100 * r['mean'].iloc[0]:.1f}"
                        if n_rc == 0:
                            met = "not certifiable"
                        else:
                            ok_rc = 1 - k_rc / n_rc
                            ok_hs = 1 - k_hs / n_hs if n_hs else float("nan")
                            met = rule_verdict(ok_rc, ok_hs, n_hs, delta)
                        rows.append({"Track": TRACK_NAMES[track], "Encoder": ENCODER_NAMES[enc], "Level": level,
                                     "Score": SCORE_NAMES[sc], "α": f"{a:g}",
                                     "RC: seeds answering": n_rc, "RC: risk > α": k_rc, "RC coverage (%)": cov("risk_controlled"),
                                     "HS: seeds answering": n_hs, "HS: risk > α": k_hs, "HS coverage (%)": cov("handset"),
                                     "Rule met": met})
    return _order(pd.DataFrame(rows), ["Score", "α"]), inputs


def main() -> int:
    tracks = available_tracks(stage1_only=True)
    sig, inputs = signal_part(tracks)
    save_table(sig, "rq1_decision", __file__, inputs,
               "RQ1 signal part (§13 v2.4): r₂ / r₃ vs the r₁ baseline on Level-1 metrics. 'better' / 'worse' = "
               "Wilcoxon p < 0.05 across the 10 seeds and the 95% patient-bootstrap CI of the mean difference "
               "excludes 0; else 'n.s.'.")
    rule, inputs = rule_part(tracks)
    save_table(rule, "rq1_rule", __file__, inputs,
               "RQ1 rule part (§13 v2.4): risk-controlled (RC) vs hand-set (HS) thresholds, same scan. Seeds "
               "answering = seeds where the rule found a threshold; risk > α = of those, seeds whose seen-site test "
               "risk exceeds α. Met = RC answers in ≥ 1 seed, keeps risk ≤ α in ≥ 1 − δ of them, and more often "
               "than HS. Coverage = mean over all 10 seeds.")
    print("RQ1 tables")
    return 0


if __name__ == "__main__":
    sys.exit(main())
