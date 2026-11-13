"""Stage 1 summary tables from the per-encoder outputs of run_stage1.py (methodology §12–§13).

Everything is recomputed from committed files (per_query/*.csv.gz + thresholds.csv), so the CIs can be
regenerated without features.

- Point estimate = mean over the seeds of a difficulty level (split_metrics.csv).
- 95% CI = percentiles over a patient-level bootstrap (v2.2 §13): in each replicate every TCGA patient
  gets one Poisson(1) count, used for that patient in every split and every encoder. Replicates are
  therefore shared across seeds (whose test sets overlap in patients) and paired across scores.
  Thresholds stay frozen (calibration is not resampled), and the choice of held-out diagnoses is not
  resampled either: ``sd_over_seeds`` reports that split-to-split spread next to the CI.
- Differences (score - r1, paired per replicate) get their own CIs; paired Wilcoxon across seeds
  (two-sided) for r2 vs r1 and r3 vs r1 on Level-1 metrics and, at Level 2, every main-rule score vs
  the global r1 hand-set baseline (coverage at the same alpha).

Writes <out_dir>/summary.csv, differences.csv, wilcoxon.csv, summary.md, plausibility.json for either track.

    python scripts/summarise_stage1.py --config configs/m2_stage1.yaml     # tile track (M2)
    python scripts/summarise_stage1.py --config configs/m2b_stage1.yaml    # patient track (M2b)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.stats import wilcoxon

from refusal.stage1 import bootstrap_rows, poisson_patient_counts, query_metrics, taus_from_thresholds

LEVEL1 = ["auroc", "fpr_at_95tpr", "fnir_at_fpir_0.01", "fnir_at_fpir_0.05", "aurc"]
LOWER_IS_BETTER = {"fpr_at_95tpr", "fnir_at_fpir_0.01", "fnir_at_fpir_0.05", "aurc", "risk",
                   "false_refusal_rate", "fpir"}
PAIRS = [("r2", "r1"), ("r3", "r1")]


def _read_split_metrics(enc_dir: Path) -> pd.DataFrame:
    sm = pd.read_csv(enc_dir / "split_metrics.csv", dtype={"alpha": str, "rule": str, "score": str})
    sm[["score", "rule", "alpha"]] = sm[["score", "rule", "alpha"]].fillna("")
    sm["key"] = sm.metric + "|" + sm.score + "|" + sm.rule + "|" + sm.alpha
    return sm


def _boot_split(args) -> tuple[str, list[str], np.ndarray]:
    """Bootstrap replicates (n_boot x n_keys) of every metric for one split."""
    path, thr, counts, cfg = args
    warnings.simplefilter("ignore", RuntimeWarning)
    q = pd.read_csv(path)
    taus = taus_from_thresholds(thr)
    keys = ["|".join(k) for k in query_metrics(q, taus, cfg)]
    c = counts[q.patient_id.to_numpy()].to_numpy()          # (n_boot, n_queries)
    arr = np.full((len(c), len(keys)), np.nan)
    for b in range(len(c)):
        idx = bootstrap_rows(c[b])
        nm = q.is_nomatch.to_numpy(bool)[idx]
        if nm.all() or not nm.any():                         # degenerate replicate (practically never)
            continue
        arr[b] = list(query_metrics(q, taus, cfg, idx).values())
    return path.name.replace(".csv.gz", ""), keys, arr


def bootstrap_encoder(enc_dir: Path, cfg: dict, counts: pd.DataFrame, workers: int) -> dict[str, pd.DataFrame]:
    """{split name: DataFrame (n_boot x metric keys)}."""
    thr = pd.read_csv(enc_dir / "thresholds.csv")
    jobs = [(p, thr[thr.split == p.name.replace(".csv.gz", "")], counts, cfg)
            for p in sorted((enc_dir / "per_query").glob("*.csv.gz"))]
    out = {}
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for name, keys, arr in ex.map(_boot_split, jobs):
            out[name] = pd.DataFrame(arr, columns=keys)
            print(f"  bootstrap {enc_dir.name} {name}", flush=True)
    return out


def _ci(x: np.ndarray) -> tuple[float, float]:
    x = x[np.isfinite(x)]
    return tuple(np.percentile(x, [2.5, 97.5])) if x.size else (np.nan, np.nan)


def summarise_encoder(enc_dir: Path, boots: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    warnings.simplefilter("ignore", RuntimeWarning)          # risk is NaN where a threshold answers nothing
    sm = _read_split_metrics(enc_dir)
    summ, diffs, wil = [], [], []
    for level, g in sm.groupby("level", sort=False):
        seeds = sorted(g.seed.unique())
        # replicate x key, mean over the seeds of this level
        keys = list(boots[f"{level}_seed{seeds[0]}"].columns)
        stack = np.stack([boots[f"{level}_seed{s}"][keys].to_numpy() for s in seeds])
        mean_boot = pd.DataFrame(np.nanmean(stack, axis=0), columns=keys)
        point = g.pivot_table(index="seed", columns="key", values="value", aggfunc="first", dropna=False)
        for key in point.columns:
            vals = point[key].to_numpy(float)
            m, sc, ru, al = key.split("|")
            lo, hi = _ci(mean_boot[key].to_numpy()) if key in mean_boot else (np.nan, np.nan)
            fin = np.isfinite(vals)
            summ.append({"level": level, "metric": m, "score": sc, "rule": ru, "alpha": al,
                         "mean": np.nanmean(vals), "ci_low": lo, "ci_high": hi,
                         "sd_over_seeds": np.nanstd(vals), "n_seeds": int(fin.sum()),
                         "min": np.nanmin(vals) if fin.any() else np.nan,
                         "max": np.nanmax(vals) if fin.any() else np.nan})

        def compare(key_a, key_b, label):
            if key_a not in point or key_b not in point:
                return
            d_seed = point[key_a].to_numpy(float) - point[key_b].to_numpy(float)
            lo, hi = _ci((mean_boot[key_a] - mean_boot[key_b]).to_numpy())
            m = key_a.split("|")[0]
            ok = np.isfinite(d_seed)
            p = wilcoxon(d_seed[ok]).pvalue if ok.sum() and np.any(d_seed[ok] != 0) else 1.0
            better = np.nanmean(d_seed) < 0 if m in LOWER_IS_BETTER else np.nanmean(d_seed) > 0
            diffs.append({"level": level, "comparison": label, "metric": m, "a": key_a, "b": key_b,
                          "mean_diff": np.nanmean(d_seed), "ci_low": lo, "ci_high": hi})
            wil.append({"level": level, "comparison": label, "metric": m, "median_diff": np.nanmedian(d_seed),
                        "n_seeds": int(ok.sum()), "p_value": p, "a_better": bool(better),
                        "ci_excludes_0": bool(np.isfinite(lo) and (lo > 0 or hi < 0))})

        for m in LEVEL1:
            for a, b in PAIRS:
                compare(f"{m}|{a}||", f"{m}|{b}||", f"{a} vs {b}")
        # Level 2: every main-rule score vs the global r1 hand-set baseline (baseline 2), same alpha
        for key in point.columns:
            m, sc, ru, al = key.split("|")
            if m == "coverage" and ru in ("handset", "risk_controlled") and (sc, ru) != ("r1", "handset"):
                compare(key, f"coverage|r1|handset|{al}", f"{sc}/{ru} vs r1/handset (alpha {al})")
    summ = pd.DataFrame(summ)

    # risk vs alpha at the frozen threshold: share of seeds with test risk > alpha; not-certifiable count
    risk = sm[(sm.metric == "risk") & (sm.alpha != "")].copy()
    risk["above"] = risk.value > risk.alpha.astype(float)
    above = risk.groupby(["level", "score", "rule", "alpha"]).above.mean().rename("share_seeds_risk_gt_alpha")
    thr = pd.read_csv(enc_dir / "thresholds.csv")
    thr["alpha"] = thr.alpha.map(lambda a: f"{a:g}")
    notcert = (~thr.certified).groupby([thr.level, thr.score, thr.rule, thr.alpha]).sum().rename("n_not_certifiable")
    summ = summ.merge(above.reset_index(), on=["level", "score", "rule", "alpha"], how="left")
    summ = summ.merge(notcert.reset_index(), on=["level", "score", "rule", "alpha"], how="left")
    return summ, pd.DataFrame(diffs), pd.DataFrame(wil)


def plausibility(summ: pd.DataFrame, enc_dirs: dict[str, Path]) -> dict:
    """Flags (prompt M2 step 9): AUROC ~ 1, identical numbers across scores, risk 0 at high coverage,
    a hospital signal that predicts no-match on its own."""
    flags = []
    s = summ
    for r in s[s.metric == "auroc"].itertuples():
        if r.mean > 0.99:
            flags.append(f"{r.encoder} {r.level} {r.score}: AUROC {r.mean:.3f} ~ 1")
    for (enc, level), g in s[(s.metric == "auroc") & s.score.isin(["r1", "r2", "r3"])].groupby(["encoder", "level"]):
        if g["mean"].round(4).nunique() < len(g):
            flags.append(f"{enc} {level}: identical AUROC across r-scores")
    for r in s[s.metric == "hospital_only_auroc"].itertuples():
        if r.mean > 0.75:
            flags.append(f"{r.encoder} {r.level}: hospital-only AUROC {r.mean:.3f} (site signal predicts no-match)")
    for enc, d in enc_dirs.items():
        sm = _read_split_metrics(d)
        idx = ["split", "score", "rule", "alpha"]
        both = pd.concat([sm[sm.metric == "risk"].set_index(idx).value.rename("risk"),
                          sm[sm.metric == "coverage"].set_index(idx).value.rename("coverage")], axis=1).dropna()
        for i, r in both[(both["risk"] == 0) & (both["coverage"] > 0.5)].iterrows():
            flags.append(f"{enc} {i}: risk exactly 0 at coverage {r['coverage']:.2f}")
    return {"flags": flags, "n_flags": len(flags)}


def _fmt(r, pct=False):
    f = (lambda v: f"{100 * v:.1f}") if pct else (lambda v: f"{v:.3f}")
    if not np.isfinite(r["mean"]):
        return "–"
    return f"{f(r['mean'])} [{f(r['ci_low'])}, {f(r['ci_high'])}]"


def to_markdown(summ: pd.DataFrame, diffs: pd.DataFrame, wil: pd.DataFrame, cfg: dict) -> str:
    lines = ["# " + cfg.get("title", "M2 Stage 1 summary (seen-site test, PathoROB-TCGA)"), "",
             "Mean over the 10 seeds of each difficulty level; 95% CI from a patient-level Poisson bootstrap "
             f"({cfg['bootstrap']['n_boot']} replicates, shared across seeds; thresholds held fixed). "
             "Generated by scripts/summarise_stage1.py.", ""]
    s = summ
    lines += ["## Level 1: score quality (all thresholds)", "",
              "| Encoder | Level | Score | AUROC | FPR@95%TPR | FNIR@FPIR 1% | FNIR@FPIR 5% | AURC |",
              "|---|---|---|---|---|---|---|---|"]
    for (enc, level, sc), g in s[s.metric.isin(LEVEL1)].groupby(["encoder", "level", "score"], sort=False):
        gi = g.set_index("metric")
        lines.append(f"| {enc} | {level} | {sc} | " + " | ".join(_fmt(gi.loc[m]) for m in LEVEL1) + " |")
    lines += ["", "## Level 2: frozen thresholds (main rules)", "",
              "Risk, coverage and false-refusal rate in %. *>α* = share of seeds whose test risk exceeds α; "
              "*n.c.* = seeds where nothing passed on calibration (refuse everything; risk undefined).", "",
              "| Encoder | Level | Score | Rule | α | Test risk | Coverage | False-refusal rate | >α | n.c. |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    lv2 = s[s.rule.isin(cfg["thresholds"]["main_rules"])]
    for (enc, level, sc, ru, al), g in lv2.groupby(["encoder", "level", "score", "rule", "alpha"], sort=False):
        gi = g.set_index("metric")
        r = gi.loc["risk"]
        lines.append(f"| {enc} | {level} | {sc} | {ru} | {al} | {_fmt(r, True)} | {_fmt(gi.loc['coverage'], True)} | "
                     f"{_fmt(gi.loc['false_refusal_rate'], True)} | {r.share_seeds_risk_gt_alpha:.1f} | "
                     f"{int(r.n_not_certifiable)} |")
    lines += ["", "## Baselines and closed-set check", "",
              "| Encoder | Level | No-refusal risk (%) | Top-1 macro-F1 | Top-5 macro-F1 | No-match share (%) | Hospital-only AUROC |",
              "|---|---|---|---|---|---|---|"]
    for (enc, level), g in s.groupby(["encoder", "level"], sort=False):
        def row(metric, score):
            return g[(g.metric == metric) & (g.score == score)].iloc[0]
        lines.append(f"| {enc} | {level} | {_fmt(row('risk', 'none'), True)} | {_fmt(row('top1_macro_f1', ''))} | "
                     f"{_fmt(row('top5_macro_f1', ''))} | {_fmt(row('nomatch_share', ''), True)} | "
                     f"{_fmt(row('hospital_only_auroc', 'hospital_share'))} |")
    lines += ["", "## Paired comparisons (mean difference over seeds, bootstrap CI, Wilcoxon across seeds)", "",
              "| Encoder | Level | Comparison | Metric | Mean diff [95% CI] | Wilcoxon p | Better? | CI excludes 0 |",
              "|---|---|---|---|---|---|---|---|"]
    w = wil.merge(diffs[["encoder", "level", "comparison", "metric", "mean_diff", "ci_low", "ci_high"]],
                  on=["encoder", "level", "comparison", "metric"], how="left")
    for r in w.itertuples():
        lines.append(f"| {r.encoder} | {r.level} | {r.comparison} | {r.metric} | {r.mean_diff:+.4f} "
                     f"[{r.ci_low:+.4f}, {r.ci_high:+.4f}] | {r.p_value:.4f} | {'yes' if r.a_better else 'no'} | "
                     f"{'yes' if r.ci_excludes_0 else 'no'} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m2_stage1.yaml")
    ap.add_argument("--out-dir", help="override out_dir")
    ap.add_argument("--n-boot", type=int, help="override bootstrap.n_boot (quick checks)")
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    if args.n_boot is not None:
        cfg["bootstrap"]["n_boot"] = args.n_boot
    out = Path(args.out_dir or cfg["out_dir"])
    enc_dirs = {d.name: d for d in sorted(out.iterdir()) if (d / "split_metrics.csv").is_file()}

    # one patient-count matrix for all encoders and splits (paired replicates)
    pids = pd.concat([pd.read_csv(p, usecols=["patient_id"]).patient_id
                      for d in enc_dirs.values() for p in sorted((d / "per_query").glob("*.csv.gz"))]).unique()
    counts = poisson_patient_counts(pids, cfg["bootstrap"]["n_boot"], cfg["bootstrap"]["seed"])

    summs, diffs, wils = [], [], []
    for enc, d in enc_dirs.items():
        boots = bootstrap_encoder(d, cfg, counts, args.workers)
        s, df, w = summarise_encoder(d, boots)
        summs.append(s.assign(encoder=enc))
        diffs.append(df.assign(encoder=enc))
        wils.append(w.assign(encoder=enc))
    summ = pd.concat(summs, ignore_index=True)
    summ = summ[["encoder"] + [c for c in summ.columns if c != "encoder"]]
    diff = pd.concat(diffs, ignore_index=True)
    wil = pd.concat(wils, ignore_index=True)
    kw = dict(index=False, float_format="%.6g", lineterminator="\n")
    summ.to_csv(out / "summary.csv", **kw)
    diff.to_csv(out / "differences.csv", **kw)
    wil.to_csv(out / "wilcoxon.csv", **kw)
    (out / "summary.md").write_text(to_markdown(summ, diff, wil, cfg), encoding="utf-8")
    flags = plausibility(summ, enc_dirs)
    (out / "plausibility.json").write_text(json.dumps(flags, indent=2) + "\n", encoding="utf-8")
    (out / "summary_config.yaml").write_text(yaml.safe_dump({"config": cfg, "encoders": list(enc_dirs)},
                                                            sort_keys=False), encoding="utf-8")
    print(f"wrote {out / 'summary.md'} ({len(summ)} rows; {flags['n_flags']} plausibility flags)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
