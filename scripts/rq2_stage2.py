"""RQ2 (cross-site degradation) and H6 (encoder robustness) from the Stage 1 / Stage 2 per-query files
(methodology v2.4 §12, §13). CPU, no features needed.

For each comparison (seen-site folder vs unseen-site folder, configs/m4a_stage2.yaml ``rq2``), encoder, level
and score:
- ΔAUROC = AUROC(seen) − AUROC(unseen), mean over the seeds; 95% CI from a patient-level Poisson bootstrap
  (one count per patient and replicate, shared by seen and unseen queries, all seeds and both encoders, so
  differences are paired); Wilcoxon signed-rank over the seeds. Degradation (AUROC) is declared if the CI
  lies above 0 (§13).
- Frozen thresholds (risk-controlled and hand-set, every α): seeds certified; share of certified seeds whose
  unseen-site test risk > α with a Clopper–Pearson 95% CI; mean unseen test risk over seeds that answer with a
  bootstrap CI. Degradation (risk) is declared if that CI lies above α (§13). Coverage and false-refusal rate,
  seen and unseen, with bootstrap CIs.
- Operating point at the frozen thresholds (§12 Level 2), prevalence-free: FPIR (share of no-match queries
  answered) and wrong-vote rate (errors among answered match queries); plus the unseen risk standardised to the
  seen-site no-match share of the same split, risk_std = (π·FPIR + (1−π)·A·w) / (π·FPIR + (1−π)·A), with π the
  seen no-match share, A the share of unseen match queries answered and w their wrong-vote rate. The plain
  seen-vs-unseen risk comparison is confounded by the different no-match shares; this removes that part.
- FNIR@FPIR 1% and 5% pooled over the seeds of a level (v2.3 §8), seen and unseen, with bootstrap CIs.
- H6: ΔAUROC(CONCHv1.5) − ΔAUROC(ResNet-50) and the difference in coverage drop at the frozen thresholds,
  paired per replicate; Wilcoxon over seeds.
Thresholds are never refitted; the bootstrap keeps them fixed (as in Stage 1).

Writes <out_dir>/{delta_auroc,frozen_thresholds,pooled_fnir,h6}.csv.

    python scripts/rq2_stage2.py --config configs/m4a_stage2.yaml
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
from scipy.stats import beta, wilcoxon

from refusal.metrics import auroc, fnir_at_fpir
from refusal.runinfo import start_run
from refusal.stage1 import bootstrap_rows, poisson_patient_counts, taus_from_thresholds


def _ci(x) -> tuple[float, float]:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return tuple(np.percentile(x, [2.5, 97.5])) if x.size else (np.nan, np.nan)


def clopper_pearson(k: int, n: int, level: float = 0.95) -> tuple[float, float]:
    if n == 0:
        return np.nan, np.nan
    a = (1 - level) / 2
    lo = beta.ppf(a, k, n - k + 1) if k > 0 else 0.0
    hi = beta.ppf(1 - a, k + 1, n - k) if k < n else 1.0
    return float(lo), float(hi)


def _wilcoxon(d: np.ndarray) -> float:
    d = d[np.isfinite(d)]
    return float(wilcoxon(d).pvalue) if d.size and np.any(d != 0) else 1.0


def standardised_risk(pi: float, fpir: float, answered_match: float, wrong_vote: float) -> float:
    """Risk among answered if the no-match share were ``pi`` (same FPIR, match answer rate and wrong-vote rate)."""
    nm_part = pi * fpir
    m_part = (1 - pi) * answered_match
    if nm_part + m_part == 0:
        return np.nan
    w = 0.0 if m_part == 0 else wrong_vote
    return (nm_part + m_part * w) / (nm_part + m_part)


def split_values(q: pd.DataFrame, idx: np.ndarray, taus: dict, scores, rules, alphas, fpirs,
                 pi_ref: float | None = None) -> dict:
    """Metrics of one query set (seen or unseen) of one split on the rows ``idx``; ``pi_ref`` = no-match share
    to standardise the risk to (the seen-site share of the same split)."""
    nm = q.is_nomatch.to_numpy(bool)[idx]
    ok = q.vote_correct.to_numpy(bool)[idx]
    er = nm | ~ok
    out = {("nomatch_share", "", "", ""): nm.mean() if len(nm) else np.nan}
    for s in scores:
        v = q[s].to_numpy(float)[idx]
        out[("auroc", s, "", "")] = auroc(v[~nm], v[nm]) if nm.any() and (~nm).any() else np.nan
        for r in rules:
            for a in alphas:
                ans = v >= taus[(s, r, float(a))]
                out[("risk", s, r, a)] = er[ans].mean() if ans.any() else np.nan
                out[("coverage", s, r, a)] = ans.mean()
                out[("false_refusal_rate", s, r, a)] = (~ans[~nm]).mean() if (~nm).any() else np.nan
                fpir = ans[nm].mean() if nm.any() else np.nan
                am = ans[~nm]
                wrong = (~ok[~nm][am]).mean() if am.any() else np.nan
                out[("fpir", s, r, a)] = fpir
                out[("wrong_vote_rate", s, r, a)] = wrong
                if pi_ref is not None and np.isfinite(fpir):
                    out[("risk_std", s, r, a)] = standardised_risk(pi_ref, fpir, am.mean() if am.size else 0.0,
                                                                   wrong if np.isfinite(wrong) else 0.0)
    return out


def pooled_values(qs: list[pd.DataFrame], idxs: list[np.ndarray], scores, fpirs) -> dict:
    """FNIR@FPIR pooled over the seeds (oracle threshold on the pooled no-match scores; §12, §8)."""
    out = {}
    nm = np.concatenate([q.is_nomatch.to_numpy(bool)[i] for q, i in zip(qs, idxs)])
    ok = np.concatenate([q.vote_correct.to_numpy(bool)[i] for q, i in zip(qs, idxs)])
    for s in scores:
        v = np.concatenate([q[s].to_numpy(float)[i] for q, i in zip(qs, idxs)])
        for f in fpirs:
            out[(f"fnir_at_fpir_{f:g}_pooled", s, "", "")] = fnir_at_fpir(v[~nm], ok[~nm], v[nm], f)[0]
    return out


def _worker(job):
    """All replicates for one (comparison, encoder, level): returns (key list, point dict, array n_boot x keys)."""
    comp, enc, level, seen_dir, unseen_dir, counts, opts = job
    warnings.simplefilter("ignore", RuntimeWarning)
    scores, rules, alphas, fpirs = opts["scores"], opts["rules"], opts["alphas"], opts["fpir"]
    thr = pd.read_csv(Path(seen_dir) / enc / "thresholds.csv")
    thr_u = pd.read_csv(Path(unseen_dir) / enc / "thresholds.csv")
    splits = sorted(thr_u.loc[thr_u.level == level, "split"].unique(), key=lambda n: int(n.rsplit("_seed", 1)[1]))
    for name in splits:                         # the unseen queries used the frozen seen-site thresholds
        pd.testing.assert_frame_equal(thr[thr.split == name].reset_index(drop=True),
                                      thr_u[thr_u.split == name].reset_index(drop=True), check_dtype=False)
    data = []
    for name in splits:
        taus = taus_from_thresholds(thr[thr.split == name])
        qs = pd.read_csv(Path(seen_dir) / enc / "per_query" / f"{name}.csv.gz")
        qu = pd.read_csv(Path(unseen_dir) / enc / "per_query" / f"{name}.csv.gz")
        data.append((name, taus, qs, qu))

    def evaluate(idx_fn):
        res = {}
        per_seed = []
        for name, taus, qs, qu in data:
            vs = split_values(qs, idx_fn(qs), taus, scores, rules, alphas, fpirs)
            vu = split_values(qu, idx_fn(qu), taus, scores, rules, alphas, fpirs,
                              pi_ref=vs[("nomatch_share", "", "", "")])
            per_seed.append((vs, vu))
        for side, j in (("seen", 0), ("unseen", 1)):
            for k in dict.fromkeys(k for p in per_seed for k in p[j]):
                vals = np.array([p[j].get(k, np.nan) for p in per_seed], float)
                res[(side,) + k] = np.nanmean(vals) if np.isfinite(vals).any() else np.nan
        for s in scores:
            d = np.array([p[0][("auroc", s, "", "")] - p[1][("auroc", s, "", "")] for p in per_seed])
            res[("delta",) + ("auroc", s, "", "")] = np.nanmean(d)
            for r in rules:
                for a in alphas:
                    d = np.array([p[0][("coverage", s, r, a)] - p[1][("coverage", s, r, a)] for p in per_seed])
                    res[("delta",) + ("coverage", s, r, a)] = np.nanmean(d)
        for side, col in (("seen", 2), ("unseen", 3)):
            qsets = [x[col] for x in data]
            for k, v in pooled_values(qsets, [idx_fn(q) for q in qsets], scores, fpirs).items():
                res[(side,) + k] = v
        return res, per_seed

    point, per_seed = evaluate(lambda q: np.arange(len(q)))
    keys = list(point)
    c = counts
    arr = np.full((len(c), len(keys)), np.nan)
    for b in range(len(c)):
        cb = c.iloc[b]
        res, _ = evaluate(lambda q: bootstrap_rows(cb.reindex(q.patient_id).to_numpy()))
        arr[b] = [res.get(k, np.nan) for k in keys]
    # per-seed values for Wilcoxon and the frozen-threshold counts
    seed_rows = []
    for (name, taus, qs, qu), (vs, vu) in zip(data, per_seed):
        t = thr[thr.split == name]
        cert = {(r.score, r.rule, float(r.alpha)): bool(r.certified) for r in t.itertuples()}
        for k in vs:
            if k not in vu:
                continue
            seed_rows.append({"split": name, "metric": k[0], "score": k[1], "rule": k[2], "alpha": k[3],
                              "seen": vs[k], "unseen": vu[k],
                              "certified": cert.get((k[1], k[2], float(k[3]))) if k[2] else None})
    return comp, enc, level, keys, point, arr, pd.DataFrame(seed_rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m4a_stage2.yaml")
    ap.add_argument("--n-boot", type=int, help="override bootstrap.n_boot (quick checks)")
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    rq = cfg["rq2"]
    n_boot = args.n_boot or cfg["bootstrap"]["n_boot"]
    out = Path(rq["out_dir"])
    start_run(out.relative_to("results").as_posix(), {"rq2": cfg}, results_root="results")
    opts = {"scores": rq["scores"], "rules": cfg["thresholds"]["main_rules"],
            "alphas": [float(a) for a in cfg["thresholds"]["alphas"]], "fpir": cfg["fpir"]}
    delta_rows, frozen_rows, pooled_rows, h6_rows = [], [], [], []
    for comp, d in rq["comparisons"].items():
        seen, unseen = Path(d["seen"]), Path(d["unseen"])
        encoders = sorted(e.name for e in unseen.iterdir() if (e / "thresholds.csv").is_file())
        pids = pd.concat([pd.read_csv(p, usecols=["patient_id"]).patient_id
                          for base in (seen, unseen) for e in encoders
                          for p in sorted((base / e / "per_query").glob("*.csv.gz"))]).unique()
        counts = poisson_patient_counts(pids, n_boot, cfg["bootstrap"]["seed"])
        levels = list(dict.fromkeys(pd.read_csv(unseen / encoders[0] / "thresholds.csv").level))
        jobs = [(comp, e, lv, str(seen), str(unseen), counts, opts) for e in encoders for lv in levels]
        res = {}
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            for c, e, lv, keys, point, arr, seeds in ex.map(_worker, jobs):
                res[(e, lv)] = (keys, point, pd.DataFrame(arr, columns=pd.MultiIndex.from_tuples(keys)), seeds)
                print(f"  {comp} {e} {lv}: {len(arr)} replicates", flush=True)
        for (e, lv), (keys, point, boot, seeds) in res.items():
            for s in opts["scores"]:
                k = ("delta", "auroc", s, "", "")
                lo, hi = _ci(boot[k])
                sd = seeds[(seeds.metric == "auroc") & (seeds.score == s)]
                dd = (sd.seen - sd.unseen).to_numpy(float)
                delta_rows.append({
                    "comparison": comp, "encoder": e, "level": lv, "score": s,
                    "auroc_seen": point[("seen", "auroc", s, "", "")], "auroc_unseen": point[("unseen", "auroc", s, "", "")],
                    "delta_auroc": point[k], "ci_low": lo, "ci_high": hi, "sd_over_seeds": np.nanstd(dd),
                    "n_seeds": int(np.isfinite(dd).sum()), "wilcoxon_p": _wilcoxon(dd),
                    "degradation_auroc": bool(np.isfinite(lo) and lo > 0)})
                for f in opts["fpir"]:
                    m = f"fnir_at_fpir_{f:g}_pooled"
                    row = {"comparison": comp, "encoder": e, "level": lv, "score": s, "fpir": f}
                    for side in ("seen", "unseen"):
                        kk = (side, m, s, "", "")
                        row[f"fnir_{side}"] = point[kk]
                        row[f"ci_low_{side}"], row[f"ci_high_{side}"] = _ci(boot[kk])
                    pooled_rows.append(row)
                for r in opts["rules"]:
                    for a in opts["alphas"]:
                        sd = seeds[(seeds.metric == "risk") & (seeds.score == s) & (seeds.rule == r) & (seeds.alpha == a)]
                        cert = sd[sd.certified == True]  # noqa: E712
                        ans = cert[cert.unseen.notna()]
                        k_gt = int((ans.unseen > a).sum())
                        cp = clopper_pearson(k_gt, len(ans))
                        row = {"comparison": comp, "encoder": e, "level": lv, "score": s, "rule": r, "alpha": a,
                               "n_seeds": len(sd), "seeds_certified": len(cert), "seeds_answering_unseen": len(ans),
                               "seeds_unseen_risk_gt_alpha": k_gt,
                               "share_gt_alpha": k_gt / len(ans) if len(ans) else np.nan,
                               "share_cp_low": cp[0], "share_cp_high": cp[1],
                               "seeds_seen_risk_gt_alpha": int((cert.seen > a).sum())}
                        for side in ("seen", "unseen"):
                            for m in ("risk", "coverage", "false_refusal_rate", "fpir", "wrong_vote_rate"):
                                kk = (side, m, s, r, a)
                                row[f"{m}_{side}"] = point.get(kk, np.nan)
                                row[f"{m}_{side}_ci_low"], row[f"{m}_{side}_ci_high"] = \
                                    _ci(boot[kk]) if kk in boot else (np.nan, np.nan)
                        kk = ("unseen", "risk_std", s, r, a)
                        row["risk_std_unseen"] = point.get(kk, np.nan)
                        row["risk_std_unseen_ci_low"], row["risk_std_unseen_ci_high"] = \
                            _ci(boot[kk]) if kk in boot else (np.nan, np.nan)
                        row["degradation_risk"] = bool(np.isfinite(row["risk_unseen_ci_low"]) and row["risk_unseen_ci_low"] > a)
                        frozen_rows.append(row)
        # H6: CONCHv1.5 vs ResNet-50, paired per replicate (same patient counts)
        if {"conch_v15", "resnet50"} <= set(encoders):
            for lv in levels:
                (kc, pc, bc, sc), (kr, pr, br, sr) = res[("conch_v15", lv)], res[("resnet50", lv)]
                for s in opts["scores"]:
                    items = [("delta_auroc", ("delta", "auroc", s, "", ""), None, None)]
                    items += [(f"coverage_drop", ("delta", "coverage", s, r, a), r, a)
                              for r in opts["rules"] for a in opts["alphas"]]
                    for name, k, r, a in items:
                        diff = bc[k].to_numpy() - br[k].to_numpy()
                        lo, hi = _ci(diff)
                        if name == "delta_auroc":
                            dsc = sc[(sc.metric == "auroc") & (sc.score == s)]
                            dsr = sr[(sr.metric == "auroc") & (sr.score == s)]
                            p = _wilcoxon((dsc.seen - dsc.unseen).to_numpy(float) - (dsr.seen - dsr.unseen).to_numpy(float))
                        else:
                            p = np.nan
                        h6_rows.append({"comparison": comp, "level": lv, "score": s, "quantity": name, "rule": r or "",
                                        "alpha": a if a is not None else "", "conch_v15": pc[k], "resnet50": pr[k],
                                        "conch_minus_resnet": pc[k] - pr[k], "ci_low": lo, "ci_high": hi,
                                        "wilcoxon_p": p})
    kw = dict(index=False, float_format="%.6g", lineterminator="\n")
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(delta_rows).to_csv(out / "delta_auroc.csv", **kw)
    pd.DataFrame(frozen_rows).to_csv(out / "frozen_thresholds.csv", **kw)
    pd.DataFrame(pooled_rows).to_csv(out / "pooled_fnir.csv", **kw)
    pd.DataFrame(h6_rows).to_csv(out / "h6.csv", **kw)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
