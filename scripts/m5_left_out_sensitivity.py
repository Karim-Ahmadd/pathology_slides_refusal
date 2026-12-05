"""M5 left-out sensitivity (methodology §17, amendment v2.20). CPU, committed result files only; no new method.

The v2.19 seen-site rule leaves out Group A patients whose hospital has no archive patient in the split (all no-match
patients in M5), which lowers the no-match share of the seen-site queries. This supplement analysis asks whether that
case-mix shift drives any RQ2 or Stage 1 conclusion, with the study's existing standardisations only:

Stage 1 (seen sites), per track × encoder × level × score × α, hand-set and risk-controlled rules (§6), and the RQ1
rule part (§13 v2.4, figures/table_rq1.py counting and verdict) with the standardised risk in place of the raw one:
  the seen-site test risk at the frozen thresholds, raw and prevalence-standardised (``rq2_stage2.standardised_risk``,
  v2.5: same FPIR, match answer rate and wrong-vote rate) to the no-match share the seen-site test would have had
  without the v2.19 rule (the left-out patients the generator had allocated to the test, reproduced exactly with its
  own allocation, refusal.splits._stratified_roles). Calibration thresholds stay as committed: this is the committed
  test shifted to the pre-rule case mix, not a rerun of the design without the rule. Counts over the certified seeds:
  seeds with test risk > α, raw and standardised.
Stage 2 (RQ2), per track × encoder × level × score (r1-r3), read from the committed outputs of scripts/rq2_posthoc.py
  and scripts/rq2_stage2.py (nothing recomputed):
  ΔAUROC with the hospital-cluster CI (primary, v2.6) and the diagnosis-standardised ΔAUROC (v2.5; unseen queries
  reweighted to the seen-site diagnosis mix of the same split); the unseen risk at the frozen risk-controlled thresholds,
  raw (hospital-cluster CI) and standardised to the seen-site no-match share (rq2_stage2), with the verdicts (CI above
  0 / above α; risk part only with >= rq2_min_seeds certified seeds). Both standardisations target the observed
  (post-rule) seen-site mix, so this part is the existing v2.5 sensitivity, not a pre-rule one. Both standardised CIs are patient bootstraps, so
  they are also compared with the unweighted patient-bootstrap verdict (verdict_raw_patient): a change against that
  one is due to the standardisation, a change against the cluster verdict may also be the narrower bootstrap.
Writes <eval_dir>/main/left_out_sensitivity/{stage1_risk_per_split.csv.gz, stage1_risk.csv, stage1_rq1_rule.csv,
stage2.csv, summary.json}.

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
from refusal.splits import LEFT_OUT, _stratified_roles
from refusal.stage1 import taus_from_thresholds

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rq2_stage2 import split_values, standardised_risk  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "figures"))
import table_rq1 as rq1  # noqa: E402  (the study's RQ1 rule-part counting and verdict)

TRACKS = ("m", "t")
LEVELS = ("far", "near", "very_near")
RULE = "risk_controlled"
RULES = ("handset", "risk_controlled")


def pre_rule_test_count(left_out: pd.DataFrame, nomatch_shares: dict) -> int:
    """How many left-out patients the generator had put in the seen-site test: refusal.splits._stratified_roles on the
    left-out patients with the design's no-match shares. The v2.19 rule leaves out whole (hospital, label) strata and the
    allocation counts are deterministic (largest remainder, ties to the first role, calibration; the RNG only permutes
    who), so this reproduces the generator's counts exactly."""
    if left_out.empty:
        return 0
    roles = _stratified_roles(left_out, dict(nomatch_shares), np.random.default_rng(0))
    return int((roles == "test_seen").sum())


def pre_rule_nomatch_share(split: pd.DataFrame, nomatch_shares: dict) -> float:
    """No-match share the seen-site test would have had without the v2.19 rule: observed test + the left-out patients
    (all no-match in M5, asserted) the generator had allocated to the test."""
    t = split[split.role == "test_seen"]
    lo = split[split.role == LEFT_OUT]
    assert lo.is_nomatch.all(), "left-out patients are no-match patients in M5"
    kept = split[split.role.isin(["calibration", "test_seen"])]
    assert not set(lo.hospital) & set(kept.hospital), "left-out hospitals must be left out whole (whole strata)"
    k = pre_rule_test_count(lo, nomatch_shares)
    return float((t.is_nomatch.sum() + k) / (len(t) + k))


def stage1_rows(run: dict, track: str, splits: dict[str, pd.DataFrame], nomatch_shares: dict) -> list[dict]:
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
            pi_now, pi_pre = float(q.is_nomatch.mean()), pre_rule_nomatch_share(split, nomatch_shares)
            v = split_values(q, np.arange(len(q)), taus, scores, list(RULES), alphas, [])
            nm = q.is_nomatch.to_numpy(bool)
            for s in scores:
                x = q[s].to_numpy(float)
                for rule in RULES:
                    for a in alphas:
                        ans = x >= taus[(s, rule, float(a))]
                        am = ans[~nm]
                        wrong = v[("wrong_vote_rate", s, rule, a)]
                        fpir = v[("fpir", s, rule, a)]
                        rows.append({"track": track, "encoder": enc, "split": name,
                                     "level": name.rsplit("_seed", 1)[0], "score": s, "rule": rule, "alpha": a,
                                     "certified": cert[(s, rule, float(a))],
                                     "nomatch_share_seen": pi_now, "nomatch_share_pre_rule": pi_pre,
                                     "answered": int(ans.sum()), "risk": v[("risk", s, rule, a)],
                                     "risk_std_pre_rule": standardised_risk(
                                         pi_pre, fpir, am.mean() if am.size else 0.0,
                                         wrong if np.isfinite(wrong) else 0.0)})
    return rows


KEYS = ["track", "encoder", "level", "score", "rule", "alpha"]


def stage1_summary(per_split: pd.DataFrame) -> pd.DataFrame:
    """Per cell, over the seeds whose threshold is certified and answers (figures/table_rq1.py ``_seed_counts``)."""
    c = per_split[per_split.certified & (per_split.answered > 0)]
    g = c.groupby(KEYS, sort=False)
    out = g.agg(certified_answering_seeds=("split", "size"), risk_mean=("risk", "mean"),
                risk_std_pre_rule_mean=("risk_std_pre_rule", "mean"),
                nomatch_share_seen=("nomatch_share_seen", "mean"),
                nomatch_share_pre_rule=("nomatch_share_pre_rule", "mean")).reset_index()
    over = c.assign(raw=c.risk > c.alpha, std=c.risk_std_pre_rule > c.alpha).groupby(
        KEYS, sort=False)[["raw", "std"]].sum().reset_index()
    out = out.merge(over.rename(columns={"raw": "seeds_risk_gt_alpha", "std": "seeds_risk_std_gt_alpha"}))
    return out


def rq1_rule(run: dict, s1: pd.DataFrame) -> pd.DataFrame:
    """RQ1 rule part (§13 v2.4, ``table_rq1.rule_verdict``) per track × encoder × level × r1-r3 × α, with the seen-site
    test risk raw and standardised to the pre-rule no-match share. The raw counts are asserted equal to the study's
    counting on the committed split_metrics / thresholds (``table_rq1._seed_counts``)."""
    delta = run["thresholds"]["delta"]
    rows = []
    for track in TRACKS:
        d = Path(run["eval_dir"]) / "main" / f"track_{track}" / "seen"
        for enc in run[f"track_{track}"]["encoders"]:
            sm = pd.read_csv(d / enc / "split_metrics.csv", dtype={"score": str, "rule": str, "alpha": str})
            thr = pd.read_csv(d / enc / "thresholds.csv")
            for lv in LEVELS:
                for sc in ("r1", "r2", "r3"):
                    for a in run["thresholds"]["alphas"]:
                        cnt = {}
                        for rule in RULES:
                            x = s1[(s1.track == track) & (s1.encoder == enc) & (s1.level == lv) & (s1.score == sc)
                                   & (s1.rule == rule) & np.isclose(s1.alpha, a)]
                            n = int(x.certified_answering_seeds.sum())
                            k, k_std = int(x.seeds_risk_gt_alpha.sum()), int(x.seeds_risk_std_gt_alpha.sum())
                            assert (n, k) == rq1._seed_counts(sm, thr, lv, sc, rule, float(a)), (track, enc, lv, sc, a)
                            cnt[rule] = (n, k, k_std)
                        (n_rc, k_rc, ks_rc), (n_hs, k_hs, ks_hs) = cnt["risk_controlled"], cnt["handset"]

                        def verdict(k_r, k_h):
                            if n_rc == 0:
                                return "not certifiable"
                            return rq1.rule_verdict(1 - k_r / n_rc, 1 - k_h / n_hs if n_hs else float("nan"), n_hs,
                                                    delta)
                        rows.append({"track": track, "encoder": enc, "level": lv, "score": sc, "alpha": a,
                                     "rc_seeds": n_rc, "rc_risk_gt_alpha": k_rc, "rc_risk_std_gt_alpha": ks_rc,
                                     "hs_seeds": n_hs, "hs_risk_gt_alpha": k_hs, "hs_risk_std_gt_alpha": ks_hs,
                                     "verdict_raw": verdict(k_rc, k_hs), "verdict_standardised": verdict(ks_rc, ks_hs)})
    return pd.DataFrame(rows)


def stage2_rows(run: dict, track: str) -> list[dict]:
    d = Path(run["eval_dir"]) / "main" / f"track_{track}"
    s = pd.read_csv(d / "rq2_posthoc" / "sensitivity.csv")
    f = pd.read_csv(d / "rq2" / "frozen_thresholds.csv")
    p = pd.read_csv(d / "rq2" / "delta_auroc.csv")
    rows = []
    da = s[s.metric == "delta_auroc"]
    for (enc, lv, sc), g in da.groupby(["encoder", "level", "score"], sort=False):
        c = g[g.variant == "cluster_bootstrap"].iloc[0]
        z = g[g.variant == "diagnosis_standardised"].iloc[0]
        u = p[(p.encoder == enc) & (p.level == lv) & (p.score == sc)].iloc[0]
        # the diagnosis-standardised CI is a patient bootstrap (rq2_posthoc): compared like for like with the
        # unweighted patient-bootstrap CI of rq2_stage2 (verdict_raw_patient); verdict_raw = hospital-cluster (primary)
        rows.append({"track": track, "encoder": enc, "level": lv, "score": sc, "part": "auroc", "alpha": np.nan,
                     "raw": c.value, "raw_ci_low": c.ci_low, "raw_ci_high": c.ci_high,
                     "raw_patient_ci_low": u.ci_low, "raw_patient_ci_high": u.ci_high,
                     "standardised": z.value, "std_ci_low": z.ci_low, "std_ci_high": z.ci_high,
                     "seeds_certified": np.nan, "verdict_raw": bool(c.ci_low > 0),
                     "verdict_raw_patient": bool(u.ci_low > 0), "verdict_standardised": bool(z.ci_low > 0)})
    rk = s[(s.variant == "cluster_bootstrap") & (s.metric == "risk_unseen")]
    for r in rk.itertuples():
        q = f[(f.encoder == r.encoder) & (f.level == r.level) & (f.score == r.score) & (f.rule == RULE)
              & np.isclose(f.alpha, r.alpha)]
        assert len(q) == 1, (r.encoder, r.level, r.score, r.alpha)
        q = q.iloc[0]
        few = r.seeds_certified < run["rq2_min_seeds"]
        rows.append({"track": track, "encoder": r.encoder, "level": r.level, "score": r.score, "part": "risk",
                     "alpha": r.alpha, "raw": r.value, "raw_ci_low": r.ci_low, "raw_ci_high": r.ci_high,
                     "raw_patient_ci_low": q.risk_unseen_ci_low, "raw_patient_ci_high": q.risk_unseen_ci_high,
                     "standardised": q.risk_std_unseen, "std_ci_low": q.risk_std_unseen_ci_low,
                     "std_ci_high": q.risk_std_unseen_ci_high, "seeds_certified": r.seeds_certified,
                     "verdict_raw": None if few else bool(r.ci_low > r.alpha),
                     "verdict_raw_patient": None if few else bool(q.risk_unseen_ci_low > r.alpha),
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
    nomatch_shares = pre["splits"]["nomatch_shares"]
    per = pd.DataFrame([r for t in TRACKS for r in stage1_rows(run, t, splits, nomatch_shares)])
    s1 = stage1_summary(per)
    s2 = pd.DataFrame([r for t in TRACKS for r in stage2_rows(run, t)])
    kw = dict(index=False, lineterminator="\n")
    per.to_csv(out / "stage1_risk_per_split.csv.gz", **kw)
    s1.to_csv(out / "stage1_risk.csv", **kw)
    rr = rq1_rule(run, s1)
    rr.to_csv(out / "stage1_rq1_rule.csv", **kw)
    s2.to_csv(out / "stage2.csv", **kw)
    chg = s2[s2.verdict_raw.notna() & (s2.verdict_raw != s2.verdict_standardised)]
    chg_p = s2[s2.verdict_raw.notna() & (s2.verdict_raw_patient != s2.verdict_standardised)]
    rchg = rr[rr.verdict_raw != rr.verdict_standardised]
    write_json(out / "summary.json", {
        "commit": commit,
        "stage2_verdict_changes": chg[["track", "encoder", "level", "score", "part", "alpha", "verdict_raw",
                                       "verdict_standardised"]].to_dict("records"),
        "stage2_verdict_changes_vs_patient_ci": chg_p[["track", "encoder", "level", "score", "part", "alpha",
                                                       "verdict_raw_patient", "verdict_standardised"]].to_dict("records"),
        "rq1_rule_verdict_changes": rchg[["track", "encoder", "level", "score", "alpha", "verdict_raw",
                                          "verdict_standardised"]].to_dict("records"),
        "rq1_rule_met_raw": int(rr.verdict_raw.eq("yes").sum()),
        "rq1_rule_met_standardised": int(rr.verdict_standardised.eq("yes").sum()),
        "nomatch_share_seen_mean": round(float(per.drop_duplicates(["track", "split"]).nomatch_share_seen.mean()), 4),
        "nomatch_share_pre_rule_mean": round(float(per.drop_duplicates(["track", "split"])
                                                   .nomatch_share_pre_rule.mean()), 4)})
    print(f"stage 2 verdict changes: {len(chg)}; RQ1 rule-part verdict changes: {len(rchg)} "
          f"(met {int(rr.verdict_raw.eq('yes').sum())} raw, {int(rr.verdict_standardised.eq('yes').sum())} std)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
