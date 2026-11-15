"""RQ2 sensitivity checks, POST HOC (methodology v2.5 §13 "post hoc additions"). CPU, no features needed.

The v2.4 rule (scripts/rq2_stage2.py) stays the primary RQ2 decision. This script adds, from the same committed
per-query files and frozen thresholds (configs/m4a_posthoc.yaml), for every encoder × level × score:
- cluster:   hospital-cluster bootstrap. Each replicate draws a Poisson(1) count per Group B hospital (shared by all
             splits and encoders) and multiplies it with the patient's Poisson(1) count (the same patient counts as
             rq2_stage2.py); seen-site queries keep the patient counts. ΔAUROC and the unseen risk at the frozen
             risk-controlled thresholds, with 95% CIs.
- without_<hospital>: the patient bootstrap of rq2_stage2.py with one Group B hospital's queries removed
             (Barretos Cancer Hospital, M4a per-hospital view).
- diagnosis_standardised: ΔAUROC with the unseen queries reweighted to the seen-site diagnosis mix of the same split,
             separately within match and no-match queries, on the diagnoses present on both sides (common support);
             the seen side is restricted to the same diagnoses. Weights w = p_seen(d | class) / p_unseen(d | class)
             from the observed mixes, multiplied by the patient bootstrap counts.
- leave-one-Group-B-hospital-out (point estimates only): ΔAUROC with each Group B hospital removed in turn.
Labels enter only through the evaluation (no-match flag, diagnosis mix of the evaluated query sets), never a score.

Writes <out_dir>/sensitivity.csv (one row per variant × encoder × level × score [× rule × α]) and loho.csv.

    python scripts/rq2_posthoc.py --config configs/m4a_posthoc.yaml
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

from refusal.metrics import auroc_weighted
from refusal.runinfo import start_run
from refusal.stage1 import poisson_patient_counts, taus_from_thresholds


def _ci(x) -> tuple[float, float]:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return tuple(np.percentile(x, [2.5, 97.5])) if x.size else (np.nan, np.nan)


def _wilcoxon(d) -> float:
    d = np.asarray(d, float)
    d = d[np.isfinite(d)]
    return float(wilcoxon(d).pvalue) if d.size and np.any(d != 0) else 1.0


def diagnosis_weights(qs: pd.DataFrame, qu: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """(seen weights, unseen weights) that give the unseen queries the seen-site diagnosis mix, per class.

    Within each class (match / no-match) only diagnoses present on both sides keep weight: seen queries 1, unseen
    queries p_seen(d | class) / p_unseen(d | class), both shares computed on the common diagnoses."""
    ws, wu = np.zeros(len(qs)), np.zeros(len(qu))
    for c in (False, True):
        ms, mu = qs.is_nomatch.to_numpy(bool) == c, qu.is_nomatch.to_numpy(bool) == c
        common = set(qs.true_label[ms]) & set(qu.true_label[mu])
        ks, ku = ms & qs.true_label.isin(common).to_numpy(), mu & qu.true_label.isin(common).to_numpy()
        if not ks.any() or not ku.any():
            continue
        ps = qs.true_label[ks].value_counts(normalize=True)
        pu = qu.true_label[ku].value_counts(normalize=True)
        ws[ks] = 1.0
        wu[ku] = (qu.true_label[ku].map(ps) / qu.true_label[ku].map(pu)).to_numpy(float)
    return ws, wu


def _auroc(q: pd.DataFrame, s: str, w: np.ndarray) -> float:
    nm = q.is_nomatch.to_numpy(bool)
    v = q[s].to_numpy(float)
    return auroc_weighted(v[~nm], v[nm], w[~nm], w[nm])


def _risk(q: pd.DataFrame, s: str, tau: float, w: np.ndarray) -> float:
    er = q.is_nomatch.to_numpy(bool) | ~q.vote_correct.to_numpy(bool)
    ans = (q[s].to_numpy(float) >= tau) & (w > 0)
    wa = w[ans].sum()
    return float((w[ans] * er[ans]).sum() / wa) if wa > 0 else np.nan


def seed_values(data, weights, opts, with_risk: bool) -> list[dict]:
    """Per split: {(metric, score, rule, alpha): value} for the given (seen, unseen) weights per split."""
    out = []
    for (name, taus, qs, qu), (ws, wu) in zip(data, weights):
        v = {}
        for s in opts["scores"]:
            v[("auroc_seen", s, "", "")] = _auroc(qs, s, ws)
            v[("auroc_unseen", s, "", "")] = _auroc(qu, s, wu)
            if with_risk:
                for r in opts["rules"]:
                    for a in opts["alphas"]:
                        v[("risk_unseen", s, r, a)] = _risk(qu, s, taus[(s, r, a)], wu)
        out.append(v)
    return out


def aggregate(per_seed: list[dict], opts, with_risk: bool) -> dict:
    """Means over the seeds: ΔAUROC per score and the unseen risk over seeds that answer."""
    res = {}
    for s in opts["scores"]:
        d = [p[("auroc_seen", s, "", "")] - p[("auroc_unseen", s, "", "")] for p in per_seed]
        res[("delta_auroc", s, "", "")] = np.nanmean(d) if np.isfinite(d).any() else np.nan
        if with_risk:
            for r in opts["rules"]:
                for a in opts["alphas"]:
                    x = np.array([p[("risk_unseen", s, r, a)] for p in per_seed], float)
                    res[("risk_unseen", s, r, a)] = np.nanmean(x) if np.isfinite(x).any() else np.nan
    return res


def _worker(job):
    enc, level, seen_dir, unseen_dir, pcounts, hcounts, opts = job
    warnings.simplefilter("ignore", RuntimeWarning)
    thr = pd.read_csv(Path(seen_dir) / enc / "thresholds.csv")
    thr_u = pd.read_csv(Path(unseen_dir) / enc / "thresholds.csv")
    splits = sorted(thr_u.loc[thr_u.level == level, "split"].unique(), key=lambda n: int(n.rsplit("_seed", 1)[1]))
    data, cert = [], {}
    for name in splits:
        t = thr[thr.split == name]
        pd.testing.assert_frame_equal(t.reset_index(drop=True), thr_u[thr_u.split == name].reset_index(drop=True),
                                      check_dtype=False)         # frozen thresholds (CLAUDE.md rule 2)
        data.append((name, taus_from_thresholds(t), pd.read_csv(Path(seen_dir) / enc / "per_query" / f"{name}.csv.gz"),
                     pd.read_csv(Path(unseen_dir) / enc / "per_query" / f"{name}.csv.gz")))
        for r in t.itertuples():
            cert.setdefault((r.score, r.rule, float(r.alpha)), []).append(bool(r.certified))
    leave = opts["leave_out_hospital"]
    dw = [diagnosis_weights(qs, qu) for _, _, qs, qu in data]
    support = [float((wu > 0).mean()) for _, wu in dw]

    def pc(q, cb):
        return cb.reindex(q.patient_id).to_numpy(float)

    def hc(q, hb):
        return hb.reindex(q.hospital).to_numpy(float)

    variants = {   # name -> (weights(cb, hb) per split, with_risk)
        "cluster_bootstrap": (lambda cb, hb: [(pc(qs, cb), pc(qu, cb) * hc(qu, hb)) for _, _, qs, qu in data], True),
        f"without_{leave}": (lambda cb, hb: [(pc(qs, cb), pc(qu, cb) * (qu.hospital != leave).to_numpy(float))
                                             for _, _, qs, qu in data], True),
        "diagnosis_standardised": (lambda cb, hb: [(pc(qs, cb) * ws, pc(qu, cb) * wu)
                                                   for (_, _, qs, qu), (ws, wu) in zip(data, dw)], False),
    }
    ones_p = pd.Series(1.0, index=pcounts.columns)
    ones_h = pd.Series(1.0, index=hcounts.columns)
    rows = []
    for vname, (wfn, with_risk) in variants.items():
        per_seed = seed_values(data, wfn(ones_p, ones_h), opts, with_risk)
        point = aggregate(per_seed, opts, with_risk)
        keys = list(point)
        boot = np.array([[aggregate(seed_values(data, wfn(pcounts.iloc[b], hcounts.iloc[b]), opts, with_risk),
                                    opts, with_risk)[k] for k in keys] for b in range(len(pcounts))])
        n_aff = sum(int((qu.hospital == leave).any()) for _, _, _, qu in data) if vname.startswith("without_") else None
        for j, k in enumerate(keys):
            m, s, r, a = k
            lo, hi = _ci(boot[:, j])
            row = {"variant": vname, "encoder": enc, "level": level, "metric": m, "score": s, "rule": r,
                   "alpha": a if r else np.nan, "value": point[k], "ci_low": lo, "ci_high": hi, "n_seeds": len(data)}
            if m == "delta_auroc":
                d = [p[("auroc_seen", s, "", "")] - p[("auroc_unseen", s, "", "")] for p in per_seed]
                row["wilcoxon_p"] = _wilcoxon(d)
                row["auroc_seen"] = np.nanmean([p[("auroc_seen", s, "", "")] for p in per_seed])
                row["auroc_unseen"] = np.nanmean([p[("auroc_unseen", s, "", "")] for p in per_seed])
            else:
                c = cert[(s, r, float(a))]
                x = np.array([p[k] for p in per_seed], float)
                row["seeds_certified"] = int(sum(c))
                row["seeds_answering_unseen"] = int(np.isfinite(x).sum())
            if vname == "diagnosis_standardised":
                row["unseen_support_share"] = float(np.mean(support))
            if n_aff is not None:
                row["splits_with_left_out_hospital"] = n_aff
            rows.append(row)
    # leave-one-Group-B-hospital-out, point estimates
    loho = []
    hospitals = sorted(set().union(*[set(qu.hospital) for _, _, _, qu in data]))
    for h in hospitals:
        w = [(np.ones(len(qs)), (qu.hospital != h).to_numpy(float)) for _, _, qs, qu in data]
        per_seed = seed_values(data, w, opts, False)
        agg = aggregate(per_seed, opts, False)
        for s in opts["scores"]:
            loho.append({"encoder": enc, "level": level, "score": s, "left_out_hospital": h,
                         "splits_with_hospital": sum(int((qu.hospital == h).any()) for _, _, _, qu in data),
                         "delta_auroc": agg[("delta_auroc", s, "", "")]})
    return rows, loho


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m4a_posthoc.yaml")
    ap.add_argument("--n-boot", type=int, help="override bootstrap.n_boot (quick checks)")
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    b = cfg["bootstrap"]
    n_boot = args.n_boot or b["n_boot"]
    out = Path(cfg["out_dir"])
    start_run(out.relative_to("results").as_posix(), {"rq2_posthoc": cfg}, results_root="results")
    seen, unseen = Path(cfg["seen"]), Path(cfg["unseen"])
    encoders = sorted(e.name for e in unseen.iterdir() if (e / "thresholds.csv").is_file())
    files = [p for base in (seen, unseen) for e in encoders for p in sorted((base / e / "per_query").glob("*.csv.gz"))]
    # same patient set and seed as scripts/rq2_stage2.py (main comparison), so replicates are the same patients
    pids = pd.concat([pd.read_csv(p, usecols=["patient_id"]).patient_id for p in files]).unique()
    pcounts = poisson_patient_counts(pids, n_boot, b["patient_seed"])
    hosp = np.sort(pd.concat([pd.read_csv(p, usecols=["hospital"]).hospital
                              for e in encoders for p in sorted((unseen / e / "per_query").glob("*.csv.gz"))]).unique())
    hcounts = pd.DataFrame(np.random.default_rng(b["hospital_seed"]).poisson(1.0, size=(n_boot, len(hosp))), columns=hosp)
    opts = {"scores": cfg["scores"], "rules": cfg["rules"], "alphas": [float(a) for a in cfg["alphas"]],
            "leave_out_hospital": cfg["leave_out_hospital"]}
    levels = list(dict.fromkeys(pd.read_csv(unseen / encoders[0] / "thresholds.csv").level))
    jobs = [(e, lv, str(seen), str(unseen), pcounts, hcounts, opts) for e in encoders for lv in levels]
    rows, loho = [], []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for (r, l), (e, lv, *_) in zip(ex.map(_worker, jobs), jobs):
            rows += r
            loho += l
            print(f"  {e} {lv}: {n_boot} replicates", flush=True)
    kw = dict(index=False, float_format="%.6g", lineterminator="\n")
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / "sensitivity.csv", **kw)
    pd.DataFrame(loho).to_csv(out / "loho.csv", **kw)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
