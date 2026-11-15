"""RQ1 decision rule per track, encoder and level (methodology v2.4 §13), in two parts.

Signal (Level 1): does r₂ or r₃ beat the r₁ baseline? From results/<track>/wilcoxon.csv (paired over seeds) and
differences.csv (patient-bootstrap CI of the mean difference). A cell is "better" / "worse" only if Wilcoxon
p < 0.05 AND the 95% CI excludes 0 in that direction; otherwise "n.s.". Met = better on >= 1 metric, worse on none.

Rule (Level 2): per score and α, the share of seeds (among those where the rule answers) whose test risk exceeds
α, risk-controlled vs hand-set (both from the same scan, §6). Met = the risk-controlled rule certifies in >= 1
seed, keeps test risk <= α in at least 1 − δ of its certified seeds, and does so in a larger share of seeds than
the hand-set rule; a tie (both rules keep risk <= α in the same share of seeds) is NOT met (v2.5, as pre-registered)
and shown as "no (tie with HS)". "not certifiable" = risk-controlled certified in no seed. Coverage of both rules is
reported.

Pooled (POST HOC, v2.5 §13): per track, encoder and α, every (seed, level, score ∈ r₁/r₂/r₃) run where the rule
answers is pooled; the share of runs with test risk > α is given with a two-sided Clopper–Pearson 95% CI for the
risk-controlled and the hand-set rule, compared with a two-sided Fisher exact test. The guarantee allows a failure
share up to δ; "consistent with ≤ δ" = the CI's lower end is ≤ δ.

Outputs figures/out/rq1_decision.{csv,md,tex,json} (signal), rq1_rule.{csv,md,tex,json} (rule, per cell) and
rq1_rule_pooled.{csv,md,tex,json} (rule, pooled).

    python figures/table_rq1.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import yaml
from scipy.stats import fisher_exact

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import (ENCODER_NAMES, LEVEL_ORDER, SCORE_NAMES, TRACK_NAMES, available_tracks, read_summary,  # noqa: E402
                    save_table)

from refusal.metrics import clopper_pearson_interval  # noqa: E402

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
    """§13 v2.4 rule part, as pre-registered (v2.5: ties = not met). ok_* = share of answering seeds with test risk
    <= alpha. A tie with the hand-set rule is "no", with the reason shown."""
    if ok_rc < 1 - delta:
        return "no"
    if n_hs == 0 or ok_rc > ok_hs:
        return "yes"
    return "no (tie with HS)" if ok_rc == ok_hs else "no"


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


def pooled_rule(rule: pd.DataFrame, delta: float) -> pd.DataFrame:
    """Pool the per-cell counts of ``rule_part`` over levels and scores, per track × encoder × α (post hoc)."""
    rows = []
    g = rule.groupby(["Track", "Encoder", "α"], sort=False)
    for (track, enc, a), x in g:
        n_rc, k_rc = int(x["RC: seeds answering"].sum()), int(x["RC: risk > α"].sum())
        n_hs, k_hs = int(x["HS: seeds answering"].sum()), int(x["HS: risk > α"].sum())
        lo_rc, hi_rc = clopper_pearson_interval(k_rc, n_rc)
        lo_hs, hi_hs = clopper_pearson_interval(k_hs, n_hs)
        p = fisher_exact([[k_rc, n_rc - k_rc], [k_hs, n_hs - k_hs]])[1] if n_rc and n_hs else float("nan")

        def share(k, n, lo, hi):
            return f"{k}/{n} = {k / n:.3f} [{lo:.3f}, {hi:.3f}]" if n else "–"
        rows.append({"Track": track, "Encoder": enc, "α": a, "Cells pooled": len(x),
                     "RC: runs with risk > α [CP 95% CI]": share(k_rc, n_rc, lo_rc, hi_rc),
                     "HS: runs with risk > α [CP 95% CI]": share(k_hs, n_hs, lo_hs, hi_hs),
                     "Fisher exact p (RC vs HS)": "–" if p != p else f"{p:.4f}",
                     f"RC consistent with ≤ δ = {delta:g} failures": ("yes" if lo_rc <= delta else "no") if n_rc else "–"})
    return pd.DataFrame(rows)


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
               "than HS; a tie with HS is not met (v2.5). Coverage = mean over all 10 seeds.")
    deltas = {yaml.safe_load((d / "summary_config.yaml").read_text(encoding="utf-8"))["config"]["thresholds"]["delta"]
              for d in tracks.values()}
    assert len(deltas) == 1, "tracks with different delta"
    delta = deltas.pop()
    save_table(pooled_rule(rule, delta), "rq1_rule_pooled", __file__, inputs,
               "RQ1 rule part, pooled (POST HOC, v2.5 §13): per track, encoder and α, all (seed, level, score ∈ r₁/r₂/r₃) "
               "runs where the rule answers; share of runs whose test risk exceeds α with a two-sided Clopper–Pearson "
               "95% CI, risk-controlled (RC) vs hand-set (HS), Fisher exact test. The guarantee allows a failure share up "
               f"to δ = {delta:g}. The per-cell rule (rq1_rule) stays the pre-registered decision.")
    print("RQ1 tables")
    return 0


if __name__ == "__main__":
    sys.exit(main())
