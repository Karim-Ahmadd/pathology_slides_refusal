"""M7 decision rule (methodology v2.10 §15b step 5), applied once to the evaluation run. CPU, per-query files only.

Reads the pre-registered config (configs/m7_scores.yaml: `decision`, `bootstrap`, `primary_scores`, `candidates`) and
the M7 run under <out_dir>/{seen,unseen}/<encoder>/ (scripts/run_m7.py). For every encoder × level × site:

- scores table: for the primary score and every candidate, AURC and AUROC (mean over seeds; 95% bootstrap CI),
  certified seeds per α (risk-controlled), test coverage / risk at the frozen risk-controlled threshold (mean over seeds);
- comparisons: each candidate vs the encoder's primary score on the same queries,
    ΔAURC = AURC(candidate) − AURC(primary) per seed (negative = candidate better); Wilcoxon signed-rank (two-sided,
    scipy defaults; p = 1 when every difference is 0) over the seeds; two-sided bootstrap p of the mean ΔAURC
    (refusal.metrics.bootstrap_p_two_sided; this p decides) and its 95% percentile CI (descriptive);
    Holm over the candidates within encoder × level × site, separately for the Wilcoxon and the bootstrap p;
    counted certified seeds at α_cert (risk-controlled) for candidate and primary: at seen sites, seeds certified on the
    Group A calibration set; at unseen sites, certified seeds whose frozen threshold answers >= 1 Group B query with
    test risk <= α_cert (decision C1); an exact sign test p is reported descriptively;
  site verdict = AURC part (mean ΔAURC < 0, Holm Wilcoxon p < level, Holm bootstrap p < level) AND certified part
  (candidate counted in strictly more seeds); overall "better" = better at seen AND unseen sites.
Bootstrap (v2.6): seen sites, patient Poisson(1) counts (one per patient, shared by all splits, scores and encoders);
unseen sites, hospital-cluster: patient count × Group B hospital Poisson(1) count, per-seed AURC averaged over the
seeds that keep weight (the committed v2.6 convention; replicates where a seed drops out are counted).
Labels enter only as evaluation errors (§4), never a score.

Writes <out_dir>/decision/: scores.csv, comparisons.csv, decisions.csv.

    python scripts/m7_decide.py --config configs/m7_scores.yaml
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
from scipy.stats import binomtest, wilcoxon

from refusal.metrics import aurc_weighted_many, auroc_weighted_many, bootstrap_p_two_sided, holm_adjust
from refusal.runinfo import start_run
from refusal.stage1 import poisson_patient_counts

SITES = ("seen", "unseen")
STAGE3_CONFIG = Path("configs/m4b_stage3.yaml")      # primary score per encoder (§5 v2.4 rule, fixed in M3)
# keyword arguments of the per-query read; {} = the M7 setting (unchanged). The vault (scripts/vault_decide.py) sets
# float_precision="round_trip" in every worker, so rank-averaged scores keep their exact values (and ties).
PER_QUERY_READ: dict = {}


def set_per_query_read(kw: dict) -> None:
    PER_QUERY_READ.clear()
    PER_QUERY_READ.update(kw)


def _ci(x: np.ndarray, level: float) -> tuple[float, float]:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    t = (1 - level) / 2
    return tuple(np.quantile(x, [t, 1 - t])) if x.size else (np.nan, np.nan)


def _wilcoxon(d: np.ndarray) -> float:
    d = np.asarray(d, float)
    d = d[np.isfinite(d)]
    return float(wilcoxon(d).pvalue) if d.size and np.any(d != 0) else 1.0


def sign_test_p(n_a_only: int, n_b_only: int) -> float:
    """Exact two-sided sign test on seeds certified for one score but not the other (descriptive)."""
    n = n_a_only + n_b_only
    return float(binomtest(n_a_only, n, 0.5).pvalue) if n else 1.0


def seed_matrices(q: pd.DataFrame, scores: list[str], weights: np.ndarray) -> dict[str, tuple[float, np.ndarray, float, np.ndarray]]:
    """Per score: (AURC, AURC replicates, AUROC, AUROC replicates) for one split; ``weights`` (B, n_queries)."""
    err = q.is_nomatch.to_numpy(bool) | ~q.vote_correct.to_numpy(bool)                  # §4 error
    nm = q.is_nomatch.to_numpy(bool)
    ones = np.ones((1, len(q)))
    out = {}
    for s in scores:
        v = q[s].to_numpy(float)
        out[s] = (float(aurc_weighted_many(v, err, ones)[0]), aurc_weighted_many(v, err, weights),
                  float(auroc_weighted_many(v[~nm], v[nm], ones[:, ~nm], ones[:, nm])[0]),
                  auroc_weighted_many(v[~nm], v[nm], weights[:, ~nm], weights[:, nm]))
    return out


def _worker(job):
    enc, site, level, run_dir, scores, pcounts, hcounts, dcfg, alphas = job
    warnings.simplefilter("ignore", RuntimeWarning)
    d = Path(run_dir) / site / enc
    thr = pd.read_csv(d / "thresholds.csv")
    sm = pd.read_csv(d / "split_metrics.csv", dtype={"score": str, "rule": str, "alpha": str})
    splits = sorted(thr.loc[thr.level == level, "split"].unique(), key=lambda n: int(n.rsplit("_seed", 1)[1]))
    point = {s: {"aurc": [], "auroc": []} for s in scores}
    boot = {s: {"aurc": [], "auroc": []} for s in scores}
    dropped = np.zeros(len(pcounts), int)
    for name in splits:
        q = pd.read_csv(d / "per_query" / f"{name}.csv.gz", **PER_QUERY_READ)
        w = pcounts.reindex(columns=q.patient_id.to_numpy()).to_numpy(float)
        if site == "unseen":                                                            # hospital-cluster (v2.6)
            w = w * hcounts.reindex(columns=q.hospital.to_numpy()).to_numpy(float)
        assert np.isfinite(w).all(), f"{name}: patient or hospital without a bootstrap count"
        dropped += (w.sum(axis=1) == 0)
        for s, (a, ab, u, ub) in seed_matrices(q, scores, w).items():
            chk = sm[(sm.split == name) & (sm.metric == "aurc") & (sm.score == s)].value
            assert len(chk) == 1 and np.isclose(chk.iloc[0], a, atol=1e-9), f"{enc} {site} {name} {s}: AURC differs"
            point[s]["aurc"].append(a); point[s]["auroc"].append(u)
            boot[s]["aurc"].append(ab); boot[s]["auroc"].append(ub)
    level_ci = dcfg["ci_level"]
    rows = []
    for s in scores:
        r = {"encoder": enc, "site": site, "level": level, "score": s, "n_seeds": len(splits),
             "replicates_with_seed_left_out": int((dropped > 0).sum())}
        for m in ("aurc", "auroc"):
            r[m] = float(np.mean(point[s][m]))
            r[f"{m}_ci_low"], r[f"{m}_ci_high"] = _ci(np.nanmean(np.stack(boot[s][m]), axis=0), level_ci)
        t = thr[(thr.level == level) & (thr.score == s) & (thr.rule == "risk_controlled")]
        for a in alphas:
            ta = t[np.isclose(t.alpha, a)]
            assert len(ta) == len(splits)
            r[f"certified_{a:g}"] = int(ta.certified.astype(bool).sum())
            for metric in ("coverage", "risk"):
                v = sm[(sm.level == level) & (sm.metric == metric) & (sm.score == s) & (sm.rule == "risk_controlled")
                       & (sm.alpha == f"{a:g}")].value.to_numpy(float)
                r[f"{metric}_{a:g}"] = float(np.nanmean(v)) if np.isfinite(v).any() else np.nan
        rows.append(r)
    seeds_aurc = {s: np.array(point[s]["aurc"]) for s in scores}
    boot_aurc = {s: np.stack(boot[s]["aurc"]) for s in scores}                          # (n_seeds, B)
    ca, rule = dcfg["certified_alpha"], dcfg["certified_rule"]
    cert = {}
    for s in scores:
        t = thr[(thr.level == level) & (thr.score == s) & (thr.rule == rule) & np.isclose(thr.alpha, ca)].sort_values("seed")
        test = {m: sm[(sm.level == level) & (sm.metric == m) & (sm.score == s) & (sm.rule == rule)
                      & (sm.alpha == f"{ca:g}")].set_index("seed").value.reindex(t.seed).to_numpy(float)
                for m in ("n_answered", "risk")}
        cert[s] = counted_certified(t.certified.astype(bool).to_numpy(), test["n_answered"], test["risk"], ca, site)
    return rows, seeds_aurc, boot_aurc, cert, [int(n.rsplit("_seed", 1)[1]) for n in splits]


def counted_certified(certified: np.ndarray, n_answered: np.ndarray, risk: np.ndarray, alpha: float,
                      site: str) -> np.ndarray:
    """Seeds counted in the certified part (decision C1, configs/m7_scores.yaml): at seen sites every seed whose
    threshold is certified on the Group A calibration set; at unseen sites only certified seeds whose frozen threshold
    answers >= 1 Group B query with test risk <= alpha (certified AND the guarantee level holds at Group B)."""
    certified = np.asarray(certified, bool)
    if site == "seen":
        return certified
    n, r = np.asarray(n_answered, float), np.asarray(risk, float)
    return certified & (n > 0) & np.isfinite(r) & (r <= alpha)


def compare(enc, site, level, primary, cands, seeds_aurc, boot_aurc, cert, dcfg) -> list[dict]:
    rows = []
    for c in cands:
        d_seed = seeds_aurc[c] - seeds_aurc[primary]
        d_boot = np.nanmean(boot_aurc[c] - boot_aurc[primary], axis=0)
        lo, hi = _ci(d_boot, dcfg["ci_level"])
        a_only, p_only = int((cert[c] & ~cert[primary]).sum()), int((cert[primary] & ~cert[c]).sum())
        rows.append({"encoder": enc, "site": site, "level": level, "candidate": c, "primary": primary,
                     "delta_aurc": float(np.mean(d_seed)), "ci_low": lo, "ci_high": hi,
                     "seeds_candidate_lower": int((d_seed < 0).sum()), "n_seeds": len(d_seed),
                     "p_wilcoxon": _wilcoxon(d_seed), "p_bootstrap": bootstrap_p_two_sided(d_boot),
                     "certified_candidate": int(cert[c].sum()), "certified_primary": int(cert[primary].sum()),
                     "certified_only_candidate": a_only, "certified_only_primary": p_only,
                     "p_sign_certified": sign_test_p(a_only, p_only)})
    for key in ("p_wilcoxon", "p_bootstrap"):                                          # Holm over the candidates
        adj = holm_adjust([r[key] for r in rows])
        for r, v in zip(rows, adj):
            r[f"{key}_holm"] = float(v)
    lv = dcfg["test_level"]
    for r in rows:
        r["aurc_part"] = bool(r["delta_aurc"] < 0 and r["p_wilcoxon_holm"] < lv and r["p_bootstrap_holm"] < lv)
        r["certified_part"] = bool(r["certified_candidate"] > r["certified_primary"])
        r["better_at_site"] = r["aurc_part"] and r["certified_part"]
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m7_scores.yaml")
    ap.add_argument("--out-dir", help="override out_dir (code checks on the development run)")
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    if args.out_dir:
        cfg["out_dir"] = args.out_dir
    run = Path(cfg["out_dir"])
    dcfg, bcfg = cfg["decision"], cfg["bootstrap"]
    cands, prim = cfg["candidates"], cfg["primary_scores"]
    assert prim == yaml.safe_load(STAGE3_CONFIG.read_text(encoding="utf-8"))["primary_score"],         f"primary_scores differ from {STAGE3_CONFIG}"
    if cfg.get("phase") == "eval":                       # run once, from committed code and pre-registration
        from refusal.runinfo import git_commit
        commit, dirty = git_commit()
        assert commit and dirty is False, f"phase eval needs a clean committed tree (commit {commit}, dirty {dirty})"
    out = run / "decision"
    start_run(out.relative_to(run.parent).as_posix(), {"m7": cfg}, results_root=run.parent)

    # shared bootstrap counts: every patient and every Group B hospital of the run
    pids, hosps = set(), set()
    for enc in cfg["encoders"]:
        for site in SITES:
            for f in sorted((run / site / enc / "per_query").glob("*.csv.gz")):
                q = pd.read_csv(f, usecols=["patient_id", "hospital"])
                pids |= set(q.patient_id)
                if site == "unseen":
                    hosps |= set(q.hospital)
    pcounts = poisson_patient_counts(np.array(sorted(pids)), bcfg["n_boot"], bcfg["patient_seed"])
    rng = np.random.default_rng(bcfg["hospital_seed"])
    hl = sorted(hosps)
    hcounts = pd.DataFrame(rng.poisson(1.0, size=(bcfg["n_boot"], len(hl))), columns=hl)

    alphas = cfg["thresholds"]["alphas"]
    jobs = [(enc, site, level, str(run), [prim[enc]] + cands, pcounts, hcounts, dcfg, alphas)
            for enc in cfg["encoders"] for site in SITES for level in cfg["levels"]]
    score_rows, comp_rows = [], []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for job, (rows, seeds_aurc, boot_aurc, cert, seeds) in zip(jobs, ex.map(_worker, jobs)):
            enc, site, level = job[:3]
            assert seeds == sorted(cfg["seeds"]), f"{enc} {site} {level}: seeds {seeds}"
            score_rows += rows
            comp_rows += compare(enc, site, level, prim[enc], cands, seeds_aurc, boot_aurc, cert, dcfg)
            print(f"{enc} {site} {level}", flush=True)
    comp = pd.DataFrame(comp_rows)
    piv = comp.pivot_table(index=["encoder", "level", "candidate"], columns="site", values="better_at_site",
                           aggfunc="first").reset_index()
    piv["better"] = piv["seen"].astype(bool) & piv["unseen"].astype(bool)
    piv = piv.rename(columns={"seen": "better_seen", "unseen": "better_unseen"})
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(score_rows).to_csv(out / "scores.csv", index=False, lineterminator="\n")
    comp.to_csv(out / "comparisons.csv", index=False, lineterminator="\n")
    piv.to_csv(out / "decisions.csv", index=False, lineterminator="\n")
    print(f"decisions: {int(piv.better.sum())} of {len(piv)} encoder × level × candidate cells 'better'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
