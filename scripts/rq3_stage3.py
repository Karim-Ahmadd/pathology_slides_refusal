"""RQ3 (repairs) from the Stage 1 / 2 / 3 per-query files (methodology v2.5 §9, §12, §13). CPU, no features needed.

For each encoder × level × repair × score: the repaired Group B queries vs the SAME queries without repair (Stage 2,
frozen thresholds) vs the seen-site queries (Stage 1), per split, then means over the seeds:
- AUROC; at the frozen thresholds (risk-controlled and hand-set, α in rq3.alphas): risk, coverage, FPIR, wrong-vote
  rate, and the prevalence-standardised risk and coverage (unseen sides reweighted to the seen-site no-match share π
  of the split: risk_std = (π·FPIR + (1−π)·A·w) / (π·FPIR + (1−π)·A), coverage_std = π·FPIR + (1−π)·A, A = share of
  match queries answered, w = their wrong-vote rate); closed-set top-5 accuracy and true-label macro-F1.
- Gap closed (§12) = (M_repair − M_none) / (M_seen − M_none) on AUROC and on the standardised risk and coverage;
  repaired − none differences with Wilcoxon over seeds.
- 95% CIs from the joint patient Poisson bootstrap of scripts/rq2_stage2.py (seed 2026, same patients), so seen,
  none and repaired values are paired per replicate.
- v2.6/v2.7 (M3): the same analysis with the HOSPITAL-CLUSTER bootstrap of scripts/rq2_posthoc.py (Poisson(1) per
  Group B hospital, seed bootstrap.hospital_seed, times the same patient counts; seen-site queries keep the patient
  counts), primary for the new encoders and reported next to the patient bootstrap for all four. Its decisions use
  the Stage 2 cells declared with the cluster bootstrap (rq2_posthoc sensitivity.csv, variant cluster_bootstrap).
Repairs: centring / combat / reinhard on r1, r2, r3 (embedding and image level); znorm on the primary score;
recal30 / recal50 / recal30_pooled on the primary score, risk-controlled rule, on the held-back patients only, with
"none" = the frozen threshold on the same patients.
RQ3 decision (§13), only where Stage 2 declared degradation (v2.5 rule: ΔAUROC CI above 0, or risk-controlled unseen
risk CI above α with >= min_seeds certified seeds): a repair works if it closes >= gap_closed_min of the gap (AUROC
for embedding / image repairs; standardised risk at the risk-controlled threshold for Z-norm and recalibration) with
<= closed_set_max_loss loss in top-5 accuracy and in true-label macro-F1 (point estimates; CIs reported).
Fixed after the M4b methodology review, before the Stage 3 results were read: gap closed only where no repair is worse
than seen in that metric ("no gap in this metric" otherwise); seen / none / repaired averaged over the SAME seeds (all
three finite; e.g. an uncertified tau_B answers nothing and drops that seed); a verdict needs >= min_seeds such seeds.
For Z-norm and recalibration the verdict uses the standardised risk; the change in standardised coverage is reported
next to it (open question to the human whether coverage must not fall).

Writes <rq3.out_dir>/{repair_metrics,decisions}.csv (patient bootstrap) and
<rq3.out_dir>/{repair_metrics,decisions}_cluster.csv (hospital-cluster bootstrap).

    python scripts/rq3_stage3.py --config configs/m4b_stage3.yaml
"""

from __future__ import annotations

import argparse
import os
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.stats import wilcoxon

from refusal.metrics import auroc_weighted, macro_f1
from refusal.runinfo import start_run
from refusal.stage1 import poisson_patient_counts

EMBEDDING = ("centring", "combat", "reinhard")
RECAL = ("recal30", "recal50", "recal30_pooled")


def _ci(x) -> tuple[float, float]:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return tuple(np.percentile(x, [2.5, 97.5])) if x.size else (np.nan, np.nan)


def _wilcoxon(d) -> float:
    d = np.asarray(d, float)
    d = d[np.isfinite(d)]
    return float(wilcoxon(d).pvalue) if d.size and np.any(d != 0) else 1.0


def _div(a, b):
    return a / b if b > 0 else np.nan


HIGHER_IS_BETTER = {"auroc", "coverage", "coverage_std", "top5_accuracy", "top5_macro_f1_true_labels"}


def gap_closed(metric: str, seen: float, none: float, repaired: float) -> float:
    """(repaired - none) / (seen - none), only where there is a gap in this metric: no repair is WORSE than seen
    (AUROC / coverage / accuracy: seen > none; risk, FPIR, wrong votes: none > seen); NaN otherwise."""
    if not (np.isfinite(seen) and np.isfinite(none) and np.isfinite(repaired)):
        return np.nan
    gap = (seen - none) if metric in HIGHER_IS_BETTER else (none - seen)
    return (repaired - none) / (seen - none) if gap > 0 else np.nan


def side_values(q: pd.DataFrame, w: np.ndarray, scores, specs, pi: float | None, closed_set: bool,
                with_auroc: bool) -> dict:
    """Metrics of one query set with weights ``w``; ``specs`` = [(score, rule, alpha, answer column)];
    ``pi`` = no-match share to standardise to (None: the set's own share, i.e. no reweighting)."""
    nm = q.is_nomatch.to_numpy(bool)
    ok = q.vote_correct.to_numpy(bool)
    m = ~nm
    out = {}
    if with_auroc:
        for s in scores:
            v = q[s].to_numpy(float)
            out[("auroc", s, "", "")] = auroc_weighted(v[m], v[nm], w[m], w[nm])
    W, Wn, Wm = w.sum(), w[nm].sum(), w[m].sum()
    for s, r, a, col in specs:
        ans = q[col].to_numpy(bool)
        wa = w * ans
        fpir = _div(wa[nm].sum(), Wn)
        A = _div(wa[m].sum(), Wm)
        wrong = _div((wa * ~ok)[m].sum(), wa[m].sum())
        out[("risk", s, r, a)] = _div((wa * (nm | ~ok)).sum(), wa.sum())
        out[("coverage", s, r, a)] = _div(wa.sum(), W)
        out[("fpir", s, r, a)] = fpir
        out[("wrong_vote_rate", s, r, a)] = wrong
        p = _div(Wn, W) if pi is None else pi
        if np.isfinite(fpir) and np.isfinite(A):
            nmp, mp = p * fpir, (1 - p) * A
            out[("risk_std", s, r, a)] = _div(nmp + mp * (wrong if np.isfinite(wrong) else 0.0), nmp + mp)
            out[("coverage_std", s, r, a)] = nmp + mp
        else:
            out[("risk_std", s, r, a)] = out[("coverage_std", s, r, a)] = np.nan
    if closed_set:
        out[("top5_accuracy", "", "", "")] = _div((w * ok)[m].sum(), Wm)
        k = np.round(w[m]).astype(int)
        t = np.repeat(q.true_label.to_numpy()[m], k)
        out[("top5_macro_f1_true_labels", "", "", "")] = macro_f1(t, np.repeat(q.vote.to_numpy()[m], k), "true") \
            if t.size else np.nan
    return out


def _worker(job):
    enc, level, repair, scores, specs_rep, specs_none, cfg_paths, counts = job[:8]
    hcounts = job[8] if len(job) > 8 else None             # hospital-cluster bootstrap (None: patient bootstrap)
    warnings.simplefilter("ignore", RuntimeWarning)
    warnings.simplefilter("ignore", UserWarning)        # scipy wilcoxon: small-sample normal approximation note
    seen_dir, none_dir, root = (Path(p) for p in cfg_paths)
    rep_dir = root / repair
    files = sorted((rep_dir / enc / "per_query").glob(f"{level}_seed*.csv.gz"), key=lambda f: int(f.name.split("seed")[1].split(".")[0]))
    data = []
    for f in files:
        qr = pd.read_csv(f)
        qs = pd.read_csv(seen_dir / enc / "per_query" / f.name)
        qn = pd.read_csv(none_dir / enc / "per_query" / f.name)
        if repair in RECAL:                       # held-back patients only; "none" = frozen answers on the same patients
            qn = qr.copy()
            for s, r, a, col in specs_rep:
                qn[col] = qn[f"frozen_{col}"]
        else:
            assert (qr.patient_id.to_numpy() == qn.patient_id.to_numpy()).all(), "repair changed the query set"
        data.append((f.name, qs, qn, qr))
    with_auroc = repair not in RECAL
    closed = repair in EMBEDDING or repair.startswith("oracle_")   # v2.6 oracle check: an embedding change

    def evaluate(cb, hb=None):
        per = []
        for name, qs, qn, qr in data:
            ws = np.ones(len(qs)) if cb is None else cb.reindex(qs.patient_id).to_numpy(float)
            wn = np.ones(len(qn)) if cb is None else cb.reindex(qn.patient_id).to_numpy(float)
            wr = np.ones(len(qr)) if cb is None else cb.reindex(qr.patient_id).to_numpy(float)
            if hb is not None:                    # cluster: Group B (unseen) sides also weighted by their hospital
                wn = wn * hb.reindex(qn.hospital).to_numpy(float)
                wr = wr * hb.reindex(qr.hospital).to_numpy(float)
            assert np.isfinite(ws).all() and np.isfinite(wn).all() and np.isfinite(wr).all(), "patient without a count"
            pi = _div((ws * qs.is_nomatch.to_numpy(bool)).sum(), ws.sum())
            vs = side_values(qs, ws, scores, specs_none, None, closed, with_auroc)
            vn = side_values(qn, wn, scores, specs_rep, pi, closed, with_auroc)
            vr = side_values(qr, wr, scores, specs_rep, pi, closed, with_auroc)
            per.append((vs, vn, vr))
        res = {}
        for k in per[0][0]:
            xs = np.array([p[0][k] for p in per], float)
            xn = np.array([p[1][k] for p in per], float)
            xr = np.array([p[2][k] for p in per], float)
            ok = np.isfinite(xs) & np.isfinite(xn) & np.isfinite(xr)     # paired: the same seeds on all three sides
            ms, mn, mr = (x[ok].mean() if ok.any() else np.nan for x in (xs, xn, xr))
            res[("seen",) + k], res[("none",) + k], res[("repaired",) + k] = ms, mn, mr
            res[("diff",) + k] = mr - mn
            res[("n_paired",) + k] = float(ok.sum())
            res[("gap_closed",) + k] = gap_closed(k[0], ms, mn, mr)
        return res, per

    point, per = evaluate(None)
    keys = list(point)
    boot = np.array([[r.get(k, np.nan) for k in keys] for r in (
        evaluate(counts.iloc[b], None if hcounts is None else hcounts.iloc[b])[0] for b in range(len(counts)))])
    rows = []
    for k in dict.fromkeys(k[1:] for k in keys if k[0] != "n_paired"):
        j = {side: keys.index((side,) + k) for side in ("seen", "none", "repaired", "diff", "gap_closed")}
        n_paired = int(point[("n_paired",) + k])
        d = [p[2][k] - p[1][k] for p in per]
        row = {"encoder": enc, "level": level, "repair": repair, "metric": k[0], "score": k[1], "rule": k[2],
               "alpha": k[3] if k[2] else np.nan, "n_seeds": len(per)}
        for side, i in j.items():
            row[side] = point[(side,) + k]
            row[f"{side}_ci_low"], row[f"{side}_ci_high"] = _ci(boot[:, i])
        row["seeds_with_values"] = int(np.isfinite(d).sum())
        row["n_paired_seeds"] = n_paired
        gap = (row["seen"] - row["none"]) if k[0] in HIGHER_IS_BETTER else (row["none"] - row["seen"])
        row["gap_in_metric"] = bool(np.isfinite(gap) and gap > 0)
        row["wilcoxon_p"] = _wilcoxon(d)
        rows.append(row)
    return rows


def check_primary_scores(cfg: dict, path: str = "figures/out/primary_score.json") -> None:
    """The config's primary scores must equal the §5 rule's output (figures/primary_score.py), when that file exists."""
    import json
    f = Path(path)
    if f.is_file():
        rule = json.loads(f.read_text(encoding="utf-8"))["primary_score"]
        bad = {e: (s, rule.get(e)) for e, s in cfg["primary_score"].items() if rule.get(e) != s}
        assert not bad, f"primary_score in the config differs from {path}: {bad}"


def stage2_declared(rq2_dir: Path, min_seeds: int) -> pd.DataFrame:
    """Stage 2 cells where degradation was declared (v2.5: AUROC part, or risk part with >= min_seeds seeds)."""
    d = pd.read_csv(rq2_dir / "delta_auroc.csv")
    f = pd.read_csv(rq2_dir / "frozen_thresholds.csv")
    d, f = d[d.comparison == "main"], f[(f.comparison == "main") & (f.rule == "risk_controlled")]
    risk = (f.assign(c=f.degradation_risk.astype(bool) & (f.seeds_certified >= min_seeds))
            .groupby(["encoder", "level", "score"]).c.any())
    d = d.set_index(["encoder", "level", "score"])
    d["declared"] = d.degradation_auroc.astype(bool) | risk.reindex(d.index, fill_value=False)
    return d.reset_index()[["encoder", "level", "score", "delta_auroc", "declared"]]


def stage2_declared_cluster(posthoc_dir: Path, min_seeds: int) -> pd.DataFrame:
    """Stage 2 cells declared with the hospital-cluster bootstrap (same v2.5 rule as ``stage2_declared``)."""
    s = pd.read_csv(posthoc_dir / "sensitivity.csv")
    s = s[s.variant == "cluster_bootstrap"]
    d = s[s.metric == "delta_auroc"].set_index(["encoder", "level", "score"])
    r = s[(s.metric == "risk_unseen") & (s.rule == "risk_controlled")]
    risk = (r.assign(c=(r.ci_low > r.alpha) & (r.seeds_certified >= min_seeds))
            .groupby(["encoder", "level", "score"]).c.any())
    d = d.assign(delta_auroc=d.value, declared=(d.ci_low > 0) | risk.reindex(d.index, fill_value=False))
    return d.reset_index()[["encoder", "level", "score", "delta_auroc", "declared"]]


def decisions(m: pd.DataFrame, declared: pd.DataFrame, rq: dict) -> pd.DataFrame:
    rows = []
    dec = declared.set_index(["encoder", "level", "score"]).declared
    for (enc, level, repair, score), g in m[m.score != ""].groupby(["encoder", "level", "repair", "score"], sort=False):
        is_decl = bool(dec.get((enc, level, score), False))
        cs = m[(m.encoder == enc) & (m.level == level) & (m.repair == repair) & (m.score == "")].set_index("metric")
        loss = {mm: -cs.loc[mm, "diff"] if mm in cs.index else 0.0 for mm in ("top5_accuracy", "top5_macro_f1_true_labels")}
        loss_ok = all(v <= rq["closed_set_max_loss"] + 1e-12 for v in loss.values())
        if repair in EMBEDDING:
            targets = [("auroc", "", np.nan)]
        else:
            targets = [("risk_std", "risk_controlled", float(a)) for a in rq["alphas"]]
        for metric, rule, a in targets:
            r = g[(g.metric == metric) & (g.rule.fillna("") == rule)
                  & ((g.alpha.isna()) if rule == "" else np.isclose(g.alpha.astype(float), a))]
            if r.empty:
                continue
            r = r.iloc[0]
            gc = r.gap_closed
            cov = g[(g.metric == "coverage_std") & (g.rule.fillna("") == rule)
                    & np.isclose(g.alpha.astype(float), a)] if rule else g.iloc[:0]
            cov_change = float(cov["diff"].iloc[0]) if len(cov) else np.nan
            if not is_decl:
                verdict = "no degradation declared"
            elif r.n_paired_seeds < rq["min_seeds"]:
                verdict = "not computable (< %d seeds with values on all sides)" % rq["min_seeds"]
            elif not r.gap_in_metric:
                verdict = "no gap in this metric"
            else:
                verdict = "works" if gc >= rq["gap_closed_min"] and loss_ok else "does not work"
            rows.append({"encoder": enc, "level": level, "repair": repair, "score": score, "metric": metric,
                         "rule": rule, "alpha": a, "stage2_declared": is_decl, "seen": r.seen, "none": r.none,
                         "repaired": r.repaired, "gap_closed": gc, "gap_closed_ci_low": r.gap_closed_ci_low,
                         "gap_closed_ci_high": r.gap_closed_ci_high, "diff": r["diff"], "diff_ci_low": r.diff_ci_low,
                         "diff_ci_high": r.diff_ci_high, "wilcoxon_p": r.wilcoxon_p,
                         "closed_set_loss_top5_accuracy": loss["top5_accuracy"],
                         "closed_set_loss_top5_macro_f1": loss["top5_macro_f1_true_labels"],
                         "n_paired_seeds": int(r.n_paired_seeds), "coverage_std_change": cov_change,
                         "verdict": verdict})
    return pd.DataFrame(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m4b_stage3.yaml")
    ap.add_argument("--n-boot", type=int, help="override bootstrap.n_boot (quick checks)")
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    ap.add_argument("--bootstrap", choices=["patient", "cluster", "both"], default="both")
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    rq = cfg["rq3"]
    out = Path(rq["out_dir"])
    start_run(out.relative_to("results").as_posix(), {"rq3": cfg}, results_root="results")
    n_boot = args.n_boot or cfg["bootstrap"]["n_boot"]
    seen, none, root = Path(rq["seen_dir"]), Path(cfg["stage2_dir"]), Path(cfg["out_dir"])
    check_primary_scores(cfg)                                   # §5 rule output == config (M3 review)
    encoders = sorted(cfg["primary_score"])
    # the same patient set and seed as scripts/rq2_stage2.py (main comparison): replicates are the same patients
    pids = pd.concat([pd.read_csv(p, usecols=["patient_id"]).patient_id for base in (seen, none) for e in encoders
                      for p in sorted((base / e / "per_query").glob("*.csv.gz"))]).unique()
    counts = poisson_patient_counts(pids, n_boot, cfg["bootstrap"]["seed"])
    # hospital-cluster counts exactly as scripts/rq2_posthoc.py: sorted Group B hospitals, Poisson(1), hospital_seed
    hosp = np.sort(pd.concat([pd.read_csv(p, usecols=["hospital"]).hospital for e in encoders
                              for p in sorted((none / e / "per_query").glob("*.csv.gz"))]).unique())
    hcounts = pd.DataFrame(np.random.default_rng(cfg["bootstrap"]["hospital_seed"]).poisson(1.0, size=(n_boot, len(hosp))),
                           columns=hosp)
    rules = cfg["thresholds"]["main_rules"]
    alphas = [float(a) for a in rq["alphas"]]
    jobs = []
    for e in encoders:
        prim = cfg["primary_score"][e]
        for repair in sorted(d.name for d in root.iterdir() if (d / e / "per_query").is_dir()):
            if repair in EMBEDDING:
                scores, rr = rq["embedding_scores"], rules
            elif repair in RECAL:
                scores, rr = [prim], ["risk_controlled"]
            else:
                scores, rr = [prim], rules
            specs = [(s, r, a, f"answer_{s}_{r}_{a:g}") for s in scores for r in rr for a in alphas]
            for lv in cfg["levels"]:
                jobs.append((e, lv, repair, scores, specs, specs, (str(seen), str(none), str(root)), counts))
    out.mkdir(parents=True, exist_ok=True)
    kw = dict(index=False, float_format="%.6g", lineterminator="\n")
    kinds = ["patient", "cluster"] if args.bootstrap == "both" else [args.bootstrap]
    for kind in kinds:
        rows = []
        kjobs = [j + (hcounts,) for j in jobs] if kind == "cluster" else jobs
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            for job, r in zip(kjobs, ex.map(_worker, kjobs)):
                rows += r
                print(f"  [{kind}] {job[0]} {job[1]} {job[2]}: {n_boot} replicates", flush=True)
        m = pd.DataFrame(rows)
        suffix = "" if kind == "patient" else "_cluster"
        declared = stage2_declared(Path(rq["rq2_dir"]), rq["min_seeds"]) if kind == "patient" else \
            stage2_declared_cluster(Path(rq["rq2_posthoc_dir"]), rq["min_seeds"])
        m.to_csv(out / f"repair_metrics{suffix}.csv", **kw)
        decisions(m.assign(score=m.score.fillna("")), declared, rq).to_csv(out / f"decisions{suffix}.csv", **kw)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
