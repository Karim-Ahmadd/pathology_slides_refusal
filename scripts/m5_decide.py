"""M5 confirmatory decisions (methodology §17, v2.15): the vault decision rule (§15c, scripts/vault_decide.py) applied to
the M5 runs. CPU, committed per-query files only.

Statistics (scripts/m7_decide.py, imported unchanged), per encoder × level × site (seen = Group A test, unseen =
Group B): ΔAURC = AURC(candidate) − AURC(reference) per seed; Wilcoxon over the 10 seeds; two-sided bootstrap p of the
mean ΔAURC (patient Poisson bootstrap at seen sites, hospital-cluster at unseen sites); Holm over the
candidates of a family within encoder × level × site, separately for both p-values; AURC part = mean ΔAURC < 0 AND
Holm-adjusted Wilcoxon p < 0.05 AND Holm-adjusted bootstrap p < 0.05; certified part (C1) at α = 10% (risk-controlled): candidate
strictly more counted certified seeds; better at a site = AURC part AND certified part; better = seen AND unseen.
Families (configs/m5_run.yaml `decision.families`):
  Track M  confirmatory: TC, ctrl_r1r3, c_r1r3_lcs, each vs the encoder's primary score, Holm over the three;
           secondary (each a family of one): CMC vs the primary score; CMC vs c_r1r3_lcs
  Track T  confirmatory: ctrl_r1r3 vs TITAN's primary score (results/m5/eval/titan_primary.json)
  Track TL extension (v2.20, pre-specified, not a confirmation): TITAN c_r1r3_lcs vs TITAN's primary score
Writes <eval_dir>/<set>/track_<m|t|tl>/decision/{scores,comparisons,decisions}.csv.

    python scripts/m5_decide.py --set main --track m
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.runinfo import git_commit, start_run
from refusal.stage1 import poisson_patient_counts

sys.path.insert(0, str(Path(__file__).resolve().parent))
import m7_decide  # noqa: E402

SITES = ("seen", "unseen")


def primary_scores(run: dict, pre: dict, track: str) -> dict:
    if track == "m":
        return dict(pre["analyses"]["primary_scores"])
    return {"titan": json.loads(Path(run["track_t"]["primary_score_file"]).read_text(encoding="utf-8"))["primary_score"]}


def resolve(name: str, enc: str, prim: dict) -> str:
    return prim[enc] if name == "primary" else name


def bootstrap_counts(d: Path, encoders: list[str], bcfg: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Patient Poisson counts (every query patient, sorted) and Group B hospital counts, shared by every score,
    encoder and split of the run (as scripts/vault_decide.py)."""
    pids, hosps = set(), set()
    for enc in encoders:
        for site in SITES:
            for f in sorted((d / site / enc / "per_query").glob("*.csv.gz")):
                q = pd.read_csv(f, usecols=["patient_id", "hospital"])
                pids |= set(q.patient_id)
                if site == "unseen":
                    hosps |= set(q.hospital)
    pc = poisson_patient_counts(np.array(sorted(pids)), bcfg["n_boot"], bcfg["patient_seed"])
    rng = np.random.default_rng(bcfg["hospital_seed"])
    hl = sorted(hosps)
    return pc, pd.DataFrame(rng.poisson(1.0, size=(bcfg["n_boot"], len(hl))), columns=hl)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m5_run.yaml")
    ap.add_argument("--set", default="main")
    ap.add_argument("--track", choices=["m", "t", "tl"], required=True)
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    args = ap.parse_args(argv)
    run = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    pre = yaml.safe_load(Path(run["prereg"]).read_text(encoding="utf-8"))
    commit, dirty = git_commit()
    assert commit and dirty is False, "M5 decisions run from a clean committed tree"
    dcfg, bcfg = run["decision"], run["bootstrap"]
    prim = primary_scores(run, pre, args.track)
    encoders = run[f"track_{args.track}"]["encoders"]
    d = Path(run["eval_dir"]) / args.set / f"track_{args.track}"
    out = d / "decision"
    start_run(out.relative_to(Path(run["eval_dir"]).parent).as_posix(),
              {"m5_decision": {"decision": dcfg, "bootstrap": bcfg, "primary_scores": prim, "set": args.set,
                               "track": args.track}}, results_root=Path(run["eval_dir"]).parent)
    pcounts, hcounts = bootstrap_counts(d, encoders, bcfg)
    levels = pre["splits"]["levels"]
    report = run["decision"]["report_scores"][args.track]
    jobs = [(enc, site, level, str(d), [prim[enc]] + [s for s in report if s != prim[enc]], pcounts, hcounts, dcfg,
             run["thresholds"]["alphas"]) for enc in encoders for site in SITES for level in levels]
    families = dcfg["families"][args.track]
    score_rows, comp_rows = [], []
    exact = {"float_precision": "round_trip"}            # exact score values (ties kept), as scripts/vault_decide.py
    m7_decide.set_per_query_read(exact)
    with ProcessPoolExecutor(max_workers=args.workers, initializer=m7_decide.set_per_query_read,
                             initargs=(exact,)) as ex:
        for job, (rows, seeds_aurc, boot_aurc, cert, seeds) in zip(jobs, ex.map(m7_decide._worker, jobs)):
            enc, site, level = job[:3]
            assert seeds == sorted(pre["splits"]["seeds"]), f"{enc} {site} {level}: seeds {seeds}"
            score_rows += rows
            for fam in families:
                ref = resolve(fam["reference"], enc, prim)
                cands = [resolve(c, enc, prim) for c in fam["candidates"]]
                for r in m7_decide.compare(enc, site, level, ref, cands, seeds_aurc, boot_aurc, cert, dcfg):
                    r["family"], r["role"], r["reference"] = fam["name"], fam["role"], r.pop("primary")
                    comp_rows.append(r)
            print(f"{enc} {site} {level}", flush=True)
    comp = pd.DataFrame(comp_rows)
    comp = comp[["family", "role"] + [c for c in comp if c not in ("family", "role")]]
    piv = comp.pivot_table(index=["family", "role", "encoder", "level", "candidate", "reference"], columns="site",
                           values="better_at_site", aggfunc="first").reset_index()
    piv["better"] = piv["seen"].astype(bool) & piv["unseen"].astype(bool)
    piv = piv.rename(columns={"seen": "better_seen", "unseen": "better_unseen"})
    piv.columns.name = None
    out.mkdir(parents=True, exist_ok=True)
    kw = dict(index=False, lineterminator="\n")
    pd.DataFrame(score_rows).to_csv(out / "scores.csv", **kw)
    comp.to_csv(out / "comparisons.csv", **kw)
    piv.to_csv(out / "decisions.csv", **kw)
    for fam, g in piv.groupby("family", sort=False):
        print(f"{fam}: {int(g.better.sum())} of {len(g)} encoder × level × candidate cells 'better'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
