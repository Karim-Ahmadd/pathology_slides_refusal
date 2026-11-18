"""H6, paired between-encoder differences (methodology v2.8 §13; POST HOC: the descriptive ρ summaries were seen first).

Per level and each encoder's primary score (§5), the cross-site drop of each encoder is
    ΔAUROC     = mean over seeds of (seen AUROC − unseen AUROC)  [= drop in (AUROC − 0.5)]
    share_lost = ΔAUROC / (mean seen AUROC − 0.5)                [share of the seen above-chance margin lost]
and for every pair of encoders (A − B; positive = A loses more) the difference is bootstrapped with the
hospital-cluster bootstrap of scripts/rq2_posthoc.py (Poisson(1) per Group B hospital × Poisson(1) per patient;
seen-site queries keep the patient counts). The replicates are SHARED by all encoders (same patient and hospital
counts), so the differences are paired. 95% percentile CI, two-sided bootstrap p (refusal.metrics.
bootstrap_p_two_sided), Holm-adjusted over the 6 pairs per level × metric.

Check: each encoder's own ΔAUROC point estimate and cluster CI must equal results/m4a_stage2/rq2_posthoc/
sensitivity.csv (variant cluster_bootstrap), i.e. the replicates are the committed ones.
Labels enter only through the evaluation (no-match flag), never a score. No threshold is involved.

Writes <out_dir>/encoder_drops.csv (per encoder × level × metric) and pairs.csv (per pair × level × metric).

    python scripts/h6_pairs.py --config configs/m3_h6_pairs.yaml
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.metrics import auroc_weighted, bootstrap_p_two_sided, holm_adjust
from refusal.runinfo import start_run
from refusal.stage1 import poisson_patient_counts


def _auroc(q: pd.DataFrame, s: str, w: np.ndarray) -> float:
    nm = q.is_nomatch.to_numpy(bool)
    v = q[s].to_numpy(float)
    return auroc_weighted(v[~nm], v[nm], w[~nm], w[nm])


def drop_values(data, score: str, cb: pd.Series, hb: pd.Series) -> tuple[float, float, float, float]:
    """(ΔAUROC, mean seen AUROC, share_lost, seeds left out) for one replicate (cb: patient counts, hb: hospital counts)."""
    seen, delta = [], []
    for qs, qu in data:
        a_s = _auroc(qs, score, cb.reindex(qs.patient_id).to_numpy(float))
        a_u = _auroc(qu, score, cb.reindex(qu.patient_id).to_numpy(float) * hb.reindex(qu.hospital).to_numpy(float))
        seen.append(a_s)
        delta.append(a_s - a_u)
    # as scripts/rq2_posthoc.py: a seed whose unseen AUROC is undefined in a replicate (its Group B hospitals all drew
    # count 0, or no match / no-match query left) is left out of that replicate's mean; the count is recorded
    d, s = float(np.nanmean(delta)), float(np.nanmean(seen))
    return d, s, (d / (s - 0.5) if s > 0.5 else np.nan), float(np.sum(~np.isfinite(delta)))


def _worker(job):
    enc, level, score, seen_dir, unseen_dir, pcounts, hcounts = job
    warnings.simplefilter("ignore", RuntimeWarning)
    thr_u = pd.read_csv(Path(unseen_dir) / enc / "thresholds.csv")
    splits = sorted(thr_u.loc[thr_u.level == level, "split"].unique(), key=lambda n: int(n.rsplit("_seed", 1)[1]))
    data = [(pd.read_csv(Path(seen_dir) / enc / "per_query" / f"{n}.csv.gz"),
             pd.read_csv(Path(unseen_dir) / enc / "per_query" / f"{n}.csv.gz")) for n in splits]
    point = drop_values(data, score, pd.Series(1.0, index=pcounts.columns), pd.Series(1.0, index=hcounts.columns))
    boot = np.array([drop_values(data, score, pcounts.iloc[b], hcounts.iloc[b]) for b in range(len(pcounts))])
    return point, boot, len(splits)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m3_h6_pairs.yaml")
    ap.add_argument("--n-boot", type=int, help="override n_boot (quick checks; skips the CI identity check)")
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    ph = yaml.safe_load(Path(cfg["posthoc_config"]).read_text(encoding="utf-8"))
    primary = yaml.safe_load(Path(cfg["primary_score_config"]).read_text(encoding="utf-8"))["primary_score"]
    committed = json.loads(Path("figures/out/primary_score.json").read_text(encoding="utf-8"))["primary_score"]
    assert {e: primary[e] for e in cfg["encoders"]} == {e: committed[e] for e in cfg["encoders"]}, \
        "primary scores in the config differ from figures/out/primary_score.json (§5)"
    b = ph["bootstrap"]
    n_boot = args.n_boot or b["n_boot"]
    out = Path(cfg["out_dir"])
    start_run(out.relative_to("results").as_posix(), {"h6_pairs": cfg, "rq2_posthoc": ph}, results_root="results")
    seen, unseen = Path(ph["seen"]), Path(ph["unseen"])
    # the replicates of scripts/rq2_posthoc.py: same encoder set, patient set, hospital set and seeds
    encoders_all = sorted(e.name for e in unseen.iterdir() if (e / "thresholds.csv").is_file())
    assert set(cfg["encoders"]) <= set(encoders_all)
    files = [p for base in (seen, unseen) for e in encoders_all for p in sorted((base / e / "per_query").glob("*.csv.gz"))]
    pids = pd.concat([pd.read_csv(p, usecols=["patient_id"]).patient_id for p in files]).unique()
    pcounts = poisson_patient_counts(pids, n_boot, b["patient_seed"])
    hosp = np.sort(pd.concat([pd.read_csv(p, usecols=["hospital"]).hospital for e in encoders_all
                              for p in sorted((unseen / e / "per_query").glob("*.csv.gz"))]).unique())
    hcounts = pd.DataFrame(np.random.default_rng(b["hospital_seed"]).poisson(1.0, size=(n_boot, len(hosp))), columns=hosp)

    jobs = [(e, lv, primary[e], str(seen), str(unseen), pcounts, hcounts) for e in cfg["encoders"] for lv in cfg["levels"]]
    res = {}
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for r, (e, lv, *_) in zip(ex.map(_worker, jobs), jobs):
            res[(e, lv)] = r
            print(f"  {e} {lv}: {n_boot} replicates", flush=True)

    a = (1 - cfg["ci_level"]) / 2
    col = {"delta_auroc": 0, "share_lost": 2}
    drops, pairs = [], []
    for lv in cfg["levels"]:
        for m in cfg["metrics"]:
            j = col[m]
            for e in cfg["encoders"]:
                point, boot, n = res[(e, lv)]
                n_bad = int((~np.isfinite(boot[:, j])).sum())
                assert n_bad == 0, f"{e} {lv} {m}: {n_bad} non-finite replicates (would be dropped)"
                lo, hi = np.nanpercentile(boot[:, j], [100 * a, 100 * (1 - a)])
                drops.append({"encoder": e, "level": lv, "score": primary[e], "metric": m, "value": point[j],
                              "auroc_seen": point[1], "ci_low": lo, "ci_high": hi, "n_seeds": n, "n_boot": n_boot,
                              "n_nonfinite_replicates": n_bad,
                              "replicates_with_seed_left_out": int((boot[:, 3] > 0).sum()),
                              "max_seeds_left_out": int(boot[:, 3].max())})
            block = []
            for ea, eb in itertools.combinations(cfg["encoders"], 2):
                d = res[(ea, lv)][1][:, j] - res[(eb, lv)][1][:, j]       # shared replicates: paired
                lo, hi = np.nanpercentile(d, [100 * a, 100 * (1 - a)])
                block.append({"level": lv, "metric": m, "encoder_a": ea, "score_a": primary[ea], "encoder_b": eb,
                              "score_b": primary[eb], "value_a": res[(ea, lv)][0][j], "value_b": res[(eb, lv)][0][j],
                              "difference": res[(ea, lv)][0][j] - res[(eb, lv)][0][j], "ci_low": lo, "ci_high": hi,
                              "p_raw": bootstrap_p_two_sided(d), "n_boot": n_boot})
            assert len(block) == 6 and all(np.isfinite(r["p_raw"]) for r in block), "Holm family must be 6 pairs"
            for r, p in zip(block, holm_adjust([r["p_raw"] for r in block])):   # Holm over the 6 pairs (v2.8)
                r["p_holm"] = p
            pairs += block

    drops = pd.DataFrame(drops)
    if args.n_boot is None:      # replicate identity check against the committed cluster CIs
        s = pd.read_csv(cfg["posthoc_sensitivity"])
        s = s[(s.variant == "cluster_bootstrap") & (s.metric == "delta_auroc")].set_index(["encoder", "level", "score"])
        for r in drops[drops.metric == "delta_auroc"].itertuples():
            c = s.loc[(r.encoder, r.level, r.score)]
            np.testing.assert_allclose([r.value, r.ci_low, r.ci_high], [c.value, c.ci_low, c.ci_high], rtol=1e-5, atol=2e-6,
                                       err_msg=f"{r.encoder} {r.level}: replicates differ from rq2_posthoc")
        print("check: per-encoder ΔAUROC and cluster CI equal results/m4a_stage2/rq2_posthoc/sensitivity.csv")
    kw = dict(index=False, float_format="%.6g", lineterminator="\n")
    drops.to_csv(out / "encoder_drops.csv", **kw)
    pd.DataFrame(pairs).to_csv(out / "pairs.csv", **kw)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
