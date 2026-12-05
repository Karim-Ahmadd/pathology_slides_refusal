"""M5 left-out sensitivity (methodology §17, amendment v2.20). CPU, committed result files only; no new method.

The v2.19 seen-site rule leaves out Group A patients whose hospital has no archive patient in the split (all no-match
patients in M5), which lowers the no-match share of the seen-site queries. This supplement analysis asks whether that
case-mix shift drives any RQ2 or Stage 1 conclusion, with the study's existing standardisations only:

Stage 1 (seen sites), per track × encoder × level × score × α, risk-controlled rule (§6):
  the seen-site test risk at the frozen thresholds, raw and prevalence-standardised (``rq2_stage2.standardised_risk``,
  v2.5: same FPIR, match answer rate and wrong-vote rate) to the no-match share the seen-site test would have had
  without the v2.19 rule (the left-out no-match patients shared between calibration and test with the design's no-match
  shares, configs/m5.yaml). Counts over the certified seeds: seeds with test risk > α, raw and standardised.
Stage 2 (RQ2), per track × encoder × level × score (r1-r3), read from the committed outputs of scripts/rq2_posthoc.py
  and scripts/rq2_stage2.py (nothing recomputed):
  ΔAUROC with the hospital-cluster CI (primary, v2.6) and the diagnosis-standardised ΔAUROC (v2.5; unseen queries
  reweighted to the seen-site diagnosis mix of the same split); the unseen risk at the frozen risk-controlled thresholds,
  raw (hospital-cluster CI) and standardised to the seen-site no-match share (patient-bootstrap CI, rq2_stage2), with
  the verdicts (CI above 0 / above α; risk part only with >= rq2_min_seeds certified seeds).
Writes <eval_dir>/main/left_out_sensitivity/{stage1_risk.csv, stage2.csv, summary.json}.

    python scripts/m5_left_out_sensitivity.py
"""

from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.runinfo import git_commit, start_run, write_json
from refusal.splits import LEFT_OUT
from refusal.stage1 import taus_from_thresholds

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rq2_stage2 import split_values, standardised_risk  # noqa: E402

TRACKS = ("m", "t")
RULE = "risk_controlled"


def pre_rule_nomatch_share(split: pd.DataFrame, test_share: float) -> float:
    """Expected no-match share of the seen-site test without the v2.19 rule: the left-out patients (all no-match in M5,
    asserted) would have gone to the seen-site test with the design's no-match share ``test_share`` (configs/m5.yaml
    splits.nomatch_shares.test_seen; the rest to calibration), so test = observed test + test_share × left out."""
    t = split[split.role == "test_seen"]
    lo = split[split.role == LEFT_OUT]
    assert lo.is_nomatch.all(), "left-out patients are no-match patients in M5"
    return float((t.is_nomatch.sum() + test_share * len(lo)) / (len(t) + test_share * len(lo)))


def stage1_rows(run: dict, track: str, splits: dict[str, pd.DataFrame], test_share: float) -> list[dict]:
    d = Path(run["eval_dir"]) / "main" / f"track_{track}" / "seen"
    scores, alphas = run[f"track_{track}"]["scores"], run["thresholds"]["alphas"]
    rows = []
    for enc in run[f"track_{track}"]["encoders"]:
        thr = pd.read_csv(d / enc / "thresholds.csv")
        for name, split in splits.items():
            q = pd.read_csv(d / enc / "per_query" / f"{name}.csv.gz")
            t = thr[thr.split == name]
            taus = taus_from_thresholds(t)
            cert = {(r.score, r.rule, float(r.alpha)): bool(r.certified) for r in t.itertuples()}
            pi_now, pi_pre = float(q.is_nomatch.mean()), pre_rule_nomatch_share(split, test_share)
            v = split_values(q, np.arange(len(q)), taus, scores, [RULE], alphas, [])
            nm = q.is_nomatch.to_numpy(bool)
            for s in scores:
                x = q[s].to_numpy(float)
                for a in alphas:
                    ans = x >= taus[(s, RULE, float(a))]
                    am = ans[~nm]
                    wrong = v[("wrong_vote_rate", s, RULE, a)]
                    fpir = v[("fpir", s, RULE, a)]
                    rows.append({"track": track, "encoder": enc, "split": name, "level": name.rsplit("_seed", 1)[0],
                                 "score": s, "alpha": a, "certified": cert[(s, RULE, float(a))],
                                 "nomatch_share_seen": pi_now, "nomatch_share_pre_rule": pi_pre,
                                 "answered": int(ans.sum()), "risk": v[("risk", s, RULE, a)],
                                 "risk_std_pre_rule": standardised_risk(pi_pre, fpir, am.mean() if am.size else 0.0,
                                                                        wrong if np.isfinite(wrong) else 0.0)})
    return rows


def stage1_summary(per_split: pd.DataFrame) -> pd.DataFrame:
    c = per_split[per_split.certified & (per_split.answered > 0)]
    g = c.groupby(["track", "encoder", "level", "score", "alpha"], sort=False)
    out = g.agg(certified_answering_seeds=("split", "size"), risk_mean=("risk", "mean"),
                risk_std_pre_rule_mean=("risk_std_pre_rule", "mean"),
                nomatch_share_seen=("nomatch_share_seen", "mean"),
                nomatch_share_pre_rule=("nomatch_share_pre_rule", "mean")).reset_index()
    over = c.assign(raw=c.risk > c.alpha, std=c.risk_std_pre_rule > c.alpha).groupby(
        ["track", "encoder", "level", "score", "alpha"], sort=False)[["raw", "std"]].sum().reset_index()
    out = out.merge(over.rename(columns={"raw": "seeds_risk_gt_alpha", "std": "seeds_risk_std_gt_alpha"}))
    return out


def stage2_rows(run: dict, track: str) -> list[dict]:
    d = Path(run["eval_dir"]) / "main" / f"track_{track}"
    s = pd.read_csv(d / "rq2_posthoc" / "sensitivity.csv")
    f = pd.read_csv(d / "rq2" / "frozen_thresholds.csv")
    rows = []
    da = s[s.metric == "delta_auroc"]
    for (enc, lv, sc), g in da.groupby(["encoder", "level", "score"], sort=False):
        c = g[g.variant == "cluster_bootstrap"].iloc[0]
        z = g[g.variant == "diagnosis_standardised"].iloc[0]
        rows.append({"track": track, "encoder": enc, "level": lv, "score": sc, "part": "auroc", "alpha": np.nan,
                     "raw": c.value, "raw_ci_low": c.ci_low, "raw_ci_high": c.ci_high,
                     "standardised": z.value, "std_ci_low": z.ci_low, "std_ci_high": z.ci_high,
                     "seeds_certified": np.nan,
                     "verdict_raw": bool(c.ci_low > 0), "verdict_standardised": bool(z.ci_low > 0)})
    rk = s[(s.variant == "cluster_bootstrap") & (s.metric == "risk_unseen")]
    for r in rk.itertuples():
        q = f[(f.encoder == r.encoder) & (f.level == r.level) & (f.score == r.score) & (f.rule == RULE)
              & np.isclose(f.alpha, r.alpha)]
        assert len(q) == 1, (r.encoder, r.level, r.score, r.alpha)
        q = q.iloc[0]
        few = r.seeds_certified < run["rq2_min_seeds"]
        rows.append({"track": track, "encoder": r.encoder, "level": r.level, "score": r.score, "part": "risk",
                     "alpha": r.alpha, "raw": r.value, "raw_ci_low": r.ci_low, "raw_ci_high": r.ci_high,
                     "standardised": q.risk_std_unseen, "std_ci_low": q.risk_std_unseen_ci_low,
                     "std_ci_high": q.risk_std_unseen_ci_high, "seeds_certified": r.seeds_certified,
                     "verdict_raw": None if few else bool(r.ci_low > r.alpha),
                     "verdict_standardised": None if few else bool(q.risk_std_unseen_ci_low > r.alpha)})
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m5_run.yaml")
    args = ap.parse_args(argv)
    warnings.simplefilter("ignore", RuntimeWarning)
    run = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    commit, dirty = git_commit()
    assert commit and dirty is False, "M5 sensitivity runs from a clean committed tree"
    sdir = Path(run["splits_dir"]) / "main"
    splits = {f.stem: pd.read_csv(f) for f in sorted(sdir.glob("*_seed*.csv"))}
    out = Path(run["eval_dir"]) / "main" / "left_out_sensitivity"
    start_run(out.relative_to(Path(run["eval_dir"]).parent).as_posix(), {"m5_left_out_sensitivity": {
        "rule": RULE, "alphas": run["thresholds"]["alphas"], "rq2_min_seeds": run["rq2_min_seeds"]}},
        results_root=Path(run["eval_dir"]).parent)
    pre = yaml.safe_load(Path(run["prereg"]).read_text(encoding="utf-8"))
    test_share = float(pre["splits"]["nomatch_shares"]["test_seen"])
    per = pd.DataFrame([r for t in TRACKS for r in stage1_rows(run, t, splits, test_share)])
    s1 = stage1_summary(per)
    s2 = pd.DataFrame([r for t in TRACKS for r in stage2_rows(run, t)])
    kw = dict(index=False, lineterminator="\n")
    per.to_csv(out / "stage1_risk_per_split.csv.gz", **kw)
    s1.to_csv(out / "stage1_risk.csv", **kw)
    s2.to_csv(out / "stage2.csv", **kw)
    chg = s2[s2.verdict_raw.notna() & (s2.verdict_raw != s2.verdict_standardised)]
    s1_chg = s1[(s1.seeds_risk_gt_alpha > 0) != (s1.seeds_risk_std_gt_alpha > 0)]
    write_json(out / "summary.json", {
        "commit": commit,
        "stage2_verdict_changes": chg[["track", "encoder", "level", "score", "part", "alpha", "verdict_raw",
                                       "verdict_standardised"]].to_dict("records"),
        "stage1_cells_where_any_certified_seed_exceeds_alpha_changes": int(len(s1_chg)),
        "nomatch_share_seen_mean": round(float(per.drop_duplicates(["track", "split"]).nomatch_share_seen.mean()), 4),
        "nomatch_share_pre_rule_mean": round(float(per.drop_duplicates(["track", "split"])
                                                   .nomatch_share_pre_rule.mean()), 4)})
    print(f"stage 2 verdict changes: {len(chg)}; stage 1 cells changing: {len(s1_chg)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
