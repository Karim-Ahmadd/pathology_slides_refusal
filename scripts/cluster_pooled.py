"""Hospital-cluster bootstrap with POOLED-over-seeds AUROC (methodology v2.9; POST HOC sensitivity). CPU only.

The committed cluster bootstrap (scripts/rq2_posthoc.py, rq3_stage3.py, h6_pairs.py) computes an AUROC per seed and
averages over seeds; a seed whose Group B hospitals all draw count 0 drops out of that replicate (M3 addendum A5).
Here every replicate uses the SAME shared weights (patient Poisson(1) count, times the Group B hospital Poisson(1)
count on the unseen sides; replicates rebuilt exactly as rq2_posthoc.py), but each AUROC is computed on the pooled
queries of all seeds of a level (seen queries pooled likewise), so no replicate loses a seed. Point estimate = the
pooled AUROC difference on the original data. 95% percentile CIs.

Analyses (configs/cluster_pooled.yaml):
- rq2.csv:   ΔAUROC = pooled seen AUROC − pooled unseen AUROC per encoder × level × score (r₁, r₂, r₃, Mahalanobis).
             AUROC part of the v2.5 rule = CI above 0; declared = AUROC part OR the committed cluster risk part
             (risk-controlled unseen risk CI above α with >= min_seeds certified seeds; thresholds untouched).
- h6_drops.csv, h6_pairs.csv: v2.8 H6 test on the pooled drops (each encoder's primary score): ΔAUROC and share of
             margin lost = ΔAUROC / (pooled seen AUROC − 0.5); paired differences, two-sided bootstrap p, Holm over
             the 6 pairs per level × metric.
- rq3.csv:   embedding / image repairs (Reinhard, centring, ComBat), r₁/r₂/r₃: pooled seen / none / repaired AUROC
             over the seeds that have a repaired file, repaired − none and gap closed (§12) with CIs; verdict with the
             frozen RQ3 rule (§13: Stage 2 declared [here: the pooled-variant declaration], >= min_seeds seeds, gap in
             the metric, gap closed >= gap_closed_min and closed-set loss <= closed_set_max_loss; the closed-set loss
             is the committed cluster value, it does not involve the AUROC).
Labels enter only through the evaluation (no-match flag), never a score. No threshold is refitted.

    python scripts/cluster_pooled.py --config configs/cluster_pooled.yaml
"""

from __future__ import annotations

import argparse
import itertools
import os
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.metrics import auroc_weighted_many, bootstrap_p_two_sided, holm_adjust
from refusal.runinfo import start_run
from refusal.stage1 import poisson_patient_counts

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rq3_stage3 import gap_closed  # noqa: E402  (same §12 definition)


def _seed(name: str) -> int:
    return int(name.split("seed")[1].split(".")[0])


def pooled_auroc(frames: list[pd.DataFrame], score: str, P: np.ndarray, pcol: dict, H: np.ndarray | None,
                 hcol: dict | None) -> tuple[float, np.ndarray]:
    """(point, replicates) of the AUROC of ``score`` on the pooled rows of ``frames``.

    Replicate weights: P[:, patient] (x H[:, hospital] if H is given), shared by every seed and every analysis."""
    q = pd.concat(frames, ignore_index=True)
    nm = q.is_nomatch.to_numpy(bool)
    v = q[score].to_numpy(float)
    W = P[:, q.patient_id.map(pcol).to_numpy()]
    if H is not None:
        W = W * H[:, q.hospital.map(hcol).to_numpy()]
    one = np.ones((1, len(q)))
    point = float(auroc_weighted_many(v[~nm], v[nm], one[:, ~nm], one[:, nm])[0])
    return point, auroc_weighted_many(v[~nm], v[nm], W[:, ~nm], W[:, nm])


def _worker(job):
    """One encoder × level: pooled seen / unseen AUROC per score (RQ2, H6) and seen / none / repaired per repair (RQ3)."""
    enc, level, seen_dir, unseen_dir, s3_root, rq2_scores, rq3_repairs, rq3_scores, P, pcol, H, hcol = job
    warnings.simplefilter("ignore", RuntimeWarning)
    thr_u = pd.read_csv(Path(unseen_dir) / enc / "thresholds.csv")
    splits = sorted(thr_u.loc[thr_u.level == level, "split"].unique(), key=_seed)
    seen = {n: pd.read_csv(Path(seen_dir) / enc / "per_query" / f"{n}.csv.gz") for n in splits}
    unseen = {n: pd.read_csv(Path(unseen_dir) / enc / "per_query" / f"{n}.csv.gz") for n in splits}
    out = {"rq2": {}, "rq3": {}, "n_seeds": len(splits)}
    for s in rq2_scores:
        out["rq2"][s] = (pooled_auroc(list(seen.values()), s, P, pcol, None, None),
                         pooled_auroc(list(unseen.values()), s, P, pcol, H, hcol))
    for rep in rq3_repairs:
        d = Path(s3_root) / rep / enc / "per_query"
        files = sorted(d.glob(f"{level}_seed*.csv.gz"), key=lambda f: _seed(f.name)) if d.is_dir() else []
        names = [f.name.replace(".csv.gz", "") for f in files]
        if not files:
            continue
        rep_frames = [pd.read_csv(f) for f in files]
        for n, qr in zip(names, rep_frames):
            assert (qr.patient_id.to_numpy() == unseen[n].patient_id.to_numpy()).all(), "repair changed the query set"
        for s in rq3_scores:
            out["rq3"][(rep, s)] = (len(files),
                                    pooled_auroc([seen[n] for n in names], s, P, pcol, None, None),
                                    pooled_auroc([unseen[n] for n in names], s, P, pcol, H, hcol),
                                    pooled_auroc(rep_frames, s, P, pcol, H, hcol))
    return out


def _ci(x: np.ndarray, level: float) -> tuple[float, float]:
    x = x[np.isfinite(x)]
    a = (1 - level) / 2
    return tuple(np.quantile(x, [a, 1 - a])) if x.size else (np.nan, np.nan)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/cluster_pooled.yaml")
    ap.add_argument("--n-boot", type=int, help="override n_boot (quick checks)")
    ap.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    ph = yaml.safe_load(Path(cfg["posthoc_config"]).read_text(encoding="utf-8"))
    s3 = yaml.safe_load(Path(cfg["stage3_config"]).read_text(encoding="utf-8"))
    h6 = yaml.safe_load(Path(cfg["h6_config"]).read_text(encoding="utf-8"))
    rq = s3["rq3"]
    primary = s3["primary_score"]
    from rq3_stage3 import check_primary_scores
    check_primary_scores(s3)
    assert Path(rq["seen_dir"]) == Path(ph["seen"]) and Path(s3["stage2_dir"]) == Path(ph["unseen"]), \
        "RQ3 and RQ2 must use the same seen / unseen per-query files"
    b = ph["bootstrap"]
    n_boot = args.n_boot or b["n_boot"]
    lvl = cfg["ci_level"]
    out = Path(cfg["out_dir"])
    start_run(out.relative_to("results").as_posix(),     # every config read, plus the effective n_boot
              {"cluster_pooled": {**cfg, "n_boot_effective": n_boot}, "rq2_posthoc": ph, "stage3": s3, "h6_pairs": h6},
              results_root="results")

    # the shared replicates of scripts/rq2_posthoc.py (same encoder, patient and hospital sets, same seeds)
    seen, unseen = Path(ph["seen"]), Path(ph["unseen"])
    encoders_all = sorted(e.name for e in unseen.iterdir() if (e / "thresholds.csv").is_file())
    files = [p for base in (seen, unseen) for e in encoders_all for p in sorted((base / e / "per_query").glob("*.csv.gz"))]
    pids = pd.concat([pd.read_csv(p, usecols=["patient_id"]).patient_id for p in files]).unique()
    pcounts = poisson_patient_counts(pids, n_boot, b["patient_seed"])
    hosp = np.sort(pd.concat([pd.read_csv(p, usecols=["hospital"]).hospital for e in encoders_all
                              for p in sorted((unseen / e / "per_query").glob("*.csv.gz"))]).unique())
    hcounts = np.random.default_rng(b["hospital_seed"]).poisson(1.0, size=(n_boot, len(hosp))).astype(float)
    P = pcounts.to_numpy(float)
    pcol = {p: i for i, p in enumerate(pcounts.columns)}
    hcol = {h: i for i, h in enumerate(hosp)}

    encoders, levels = h6["encoders"], h6["levels"]
    jobs = [(e, lv, str(seen), str(unseen), s3["out_dir"], cfg["rq2_scores"], cfg["rq3_repairs"], cfg["rq3_scores"],
             P, pcol, hcounts, hcol) for e in encoders for lv in levels]
    res = {}
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for job, r in zip(jobs, ex.map(_worker, jobs)):
            res[(job[0], job[1])] = r
            print(f"  {job[0]} {job[1]}: {n_boot} replicates", flush=True)

    # --- RQ2 -------------------------------------------------------------------------------------------------------
    com = pd.read_csv(cfg["committed"]["rq2"])
    com = com[com.variant == "cluster_bootstrap"]
    cd = com[com.metric == "delta_auroc"].set_index(["encoder", "level", "score"])
    cr = com[(com.metric == "risk_unseen") & (com.rule == "risk_controlled")]
    risk_part = (cr.assign(c=(cr.ci_low > cr.alpha) & (cr.seeds_certified >= ph["min_seeds"]))
                 .groupby(["encoder", "level", "score"]).c.any())
    rq2_rows, drops = [], {}
    for (e, lv), r in res.items():
        for s, ((ps, bs), (pu, bu)) in r["rq2"].items():
            d = bs - bu
            lo, hi = _ci(d, lvl)
            c = cd.loc[(e, lv, s)]
            rp = bool(risk_part.get((e, lv, s), False))
            rq2_rows.append({"encoder": e, "level": lv, "score": s, "auroc_seen_pooled": ps, "auroc_unseen_pooled": pu,
                             "delta_pooled": ps - pu, "ci_low_pooled": lo, "ci_high_pooled": hi,
                             "n_nonfinite_replicates": int((~np.isfinite(d)).sum()),
                             "delta_committed": c.value, "ci_low_committed": c.ci_low, "ci_high_committed": c.ci_high,
                             "auroc_part_committed": bool(c.ci_low > 0), "auroc_part_pooled": bool(lo > 0),
                             "risk_part_committed": rp, "declared_committed": bool(c.ci_low > 0) or rp,
                             "declared_pooled": bool(lo > 0) or rp, "n_seeds": r["n_seeds"]})
            drops[(e, lv, s)] = (ps - pu, ps, d, bs)
    rq2 = pd.DataFrame(rq2_rows)

    # --- H6 (v2.8 test on the pooled drops) ---------------------------------------------------------------------
    h6_rows, pair_rows = [], []
    for lv in levels:
        vals = {}
        for e in encoders:
            dp, sp, dboot, sboot = drops[(e, lv, primary[e])]
            vals[e] = {"delta_auroc": (dp, dboot),
                       "share_lost": (dp / (sp - 0.5) if sp > 0.5 else np.nan,
                                      np.where(sboot > 0.5, dboot / (sboot - 0.5), np.nan))}
        for m in h6["metrics"]:
            for e in encoders:
                pt, bt = vals[e][m]
                lo, hi = _ci(bt, lvl)
                h6_rows.append({"encoder": e, "level": lv, "score": primary[e], "metric": m, "value": pt, "ci_low": lo,
                                "ci_high": hi, "n_nonfinite_replicates": int((~np.isfinite(bt)).sum())})
            block = []
            for ea, eb in itertools.combinations(encoders, 2):
                d = vals[ea][m][1] - vals[eb][m][1]
                lo, hi = _ci(d, lvl)
                block.append({"level": lv, "metric": m, "encoder_a": ea, "score_a": primary[ea], "encoder_b": eb,
                              "score_b": primary[eb], "value_a": vals[ea][m][0], "value_b": vals[eb][m][0],
                              "difference": vals[ea][m][0] - vals[eb][m][0], "ci_low": lo, "ci_high": hi,
                              "p_raw": bootstrap_p_two_sided(d), "n_nonfinite_replicates": int((~np.isfinite(d)).sum())})
            assert len(block) == 6 and all(np.isfinite(x["p_raw"]) for x in block), "Holm family must be 6 pairs"
            for x, p in zip(block, holm_adjust([x["p_raw"] for x in block])):    # Holm over the 6 pairs (v2.8/v2.9)
                x["p_holm"] = p
            pair_rows += block
    pairs = pd.DataFrame(pair_rows)
    hc = pd.read_csv(cfg["committed"]["h6_pairs"]).set_index(["level", "metric", "encoder_a", "encoder_b"])
    pairs = pairs.join(hc[["difference", "ci_low", "ci_high", "p_raw", "p_holm"]].add_suffix("_committed"),
                       on=["level", "metric", "encoder_a", "encoder_b"])
    pairs["significant_committed"] = pairs.p_holm_committed < 0.05
    pairs["significant_pooled"] = pairs.p_holm < 0.05

    # --- RQ3 (embedding / image repairs, AUROC) -------------------------------------------------------------------
    dec = pd.read_csv(cfg["committed"]["rq3"], dtype={"rule": str})
    dec = dec[(dec.metric == "auroc") & dec.repair.isin(cfg["rq3_repairs"])].set_index(["encoder", "level", "repair", "score"])
    decl_pooled = rq2.set_index(["encoder", "level", "score"]).declared_pooled
    rq3_rows = []
    for (e, lv), r in res.items():
        for (rep, s), (n_seeds, (ps, bs), (pn, bn), (pr, br)) in r["rq3"].items():
            gc_boot = np.array([gap_closed("auroc", a, n, x) for a, n, x in zip(bs, bn, br)])
            gc = gap_closed("auroc", ps, pn, pr)
            glo, ghi = _ci(gc_boot, lvl)
            dlo, dhi = _ci(br - bn, lvl)
            c = dec.loc[(e, lv, rep, s)]
            loss_ok = all(v <= rq["closed_set_max_loss"] + 1e-12            # as rq3_stage3.decisions(): NaN fails
                          for v in (c.closed_set_loss_top5_accuracy, c.closed_set_loss_top5_macro_f1))
            declared = bool(decl_pooled.get((e, lv, s), False))
            if not declared:
                verdict = "no degradation declared"
            elif n_seeds < rq["min_seeds"]:
                verdict = "not computable (< %d seeds with values on all sides)" % rq["min_seeds"]
            elif not ps > pn:
                verdict = "no gap in this metric"
            else:
                verdict = "works" if gc >= rq["gap_closed_min"] and loss_ok else "does not work"
            rq3_rows.append({"encoder": e, "level": lv, "repair": rep, "score": s, "n_seeds": n_seeds,
                             "seen_pooled": ps, "none_pooled": pn, "repaired_pooled": pr, "diff_pooled": pr - pn,
                             "diff_ci_low_pooled": dlo, "diff_ci_high_pooled": dhi, "gap_closed_pooled": gc,
                             "gap_closed_ci_low_pooled": glo, "gap_closed_ci_high_pooled": ghi,
                             "stage2_declared_pooled": declared, "verdict_pooled": verdict,
                             "diff_committed": c["diff"], "diff_ci_low_committed": c.diff_ci_low,
                             "diff_ci_high_committed": c.diff_ci_high, "gap_closed_committed": c.gap_closed,
                             "stage2_declared_committed": bool(c.stage2_declared), "verdict_committed": c.verdict,
                             "closed_set_loss_top5_accuracy": c.closed_set_loss_top5_accuracy,
                             "closed_set_loss_top5_macro_f1": c.closed_set_loss_top5_macro_f1})
    rq3 = pd.DataFrame(rq3_rows)

    kw = dict(index=False, float_format="%.6g", lineterminator="\n")
    out.mkdir(parents=True, exist_ok=True)
    rq2.to_csv(out / "rq2.csv", **kw)
    pd.DataFrame(h6_rows).to_csv(out / "h6_drops.csv", **kw)
    pairs.to_csv(out / "h6_pairs.csv", **kw)
    rq3.to_csv(out / "rq3.csv", **kw)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
