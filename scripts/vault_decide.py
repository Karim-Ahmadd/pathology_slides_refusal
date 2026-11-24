"""Vault decision rule (methodology v2.14 §15c = §15b step 5 with C1), applied once to the vault run. CPU.

Reads configs/vault_scores.yaml (`decision`, `bootstrap`, `primary_scores`) and the vault run under
<out_dir>/{seen,unseen}/<encoder>/ (scripts/run_vault.py). The statistics are those of the M7 decision
(scripts/m7_decide.py, imported unchanged): per encoder × level × site,
  ΔAURC = AURC(candidate) − AURC(reference) per seed; Wilcoxon signed-rank over the 10 seeds (two-sided, scipy
  defaults; p = 1 if every difference is 0); two-sided bootstrap p of the mean ΔAURC (patient Poisson bootstrap at seen
  sites, hospital-cluster at unseen sites; this p decides, the 95% percentile CI is descriptive); Holm over the
  candidates of a family within encoder × level × site, separately for the two p-values;
  counted certified seeds at α = 10% (risk-controlled; seen: certified on Group A calibration; unseen: certified AND
  the frozen threshold answers >= 1 Group B patient with risk <= α, decision C1); candidate strictly more = certified
  part; better at a site = AURC part (mean ΔAURC < 0, both Holm p < 0.05) AND certified part; better = seen AND unseen.
Families (pre-registered):
  primary      ctrl_r1r3 and c_r1r3_lcs, each vs the encoder's primary score; Holm over these two
  secondary    (a) c_r1r3_lcs vs ctrl_r1r3; (b) cmc vs the primary score; (c) cmc vs c_r1r3_lcs; each a family of one
               comparison (no Holm), reported separately
Writes <out_dir>/decision/: scores.csv, comparisons.csv (all families), decisions.csv.

    python scripts/vault_decide.py --config configs/vault_scores.yaml
"""

from __future__ import annotations

import argparse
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


def resolve(name: str, enc: str, prim: dict) -> str:
    """'primary' -> the encoder's primary score (§5 v2.4 rule)."""
    return prim[enc] if name == "primary" else name


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/vault_scores.yaml")
    ap.add_argument("--out-dir", help="override out_dir (code checks only)")
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    if args.out_dir:
        cfg["out_dir"] = args.out_dir
    run = Path(cfg["out_dir"])
    dcfg, bcfg, prim = cfg["decision"], cfg["bootstrap"], cfg["primary_scores"]
    stage3 = yaml.safe_load(m7_decide.STAGE3_CONFIG.read_text(encoding="utf-8"))["primary_score"]
    assert prim == stage3, f"primary_scores differ from {m7_decide.STAGE3_CONFIG}"
    if cfg.get("phase") == "eval" and not args.out_dir:
        commit, dirty = git_commit()
        assert commit and dirty is False, f"phase eval needs a clean committed tree (commit {commit}, dirty {dirty})"
    out = run / "decision"
    start_run(out.relative_to(run.parent).as_posix(), {"vault": cfg}, results_root=run.parent)

    pids, hosps = set(), set()                         # shared bootstrap counts: every patient and Group B hospital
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
    families = [dcfg["primary"], *dcfg["secondary"]]
    jobs = [(enc, site, level, str(run), [prim[enc]] + [s for s in cfg["report_scores"] if s != prim[enc]],
             pcounts, hcounts, dcfg, alphas) for enc in cfg["encoders"] for site in SITES for level in cfg["levels"]]
    score_rows, comp_rows = [], []
    exact = {"float_precision": "round_trip"}          # exact score values (pandas' default parser can merge floats
    m7_decide.set_per_query_read(exact)                # that differ in the last bit, which creates ties)
    with ProcessPoolExecutor(max_workers=args.workers, initializer=m7_decide.set_per_query_read,
                             initargs=(exact,)) as ex:
        for job, (rows, seeds_aurc, boot_aurc, cert, seeds) in zip(jobs, ex.map(m7_decide._worker, jobs)):
            enc, site, level = job[:3]
            assert seeds == sorted(cfg["seeds"]), f"{enc} {site} {level}: seeds {seeds}"
            score_rows += rows
            for fam in families:
                ref = resolve(fam["reference"], enc, prim)
                cands = [resolve(c, enc, prim) for c in fam["candidates"]]
                for r in m7_decide.compare(enc, site, level, ref, cands, seeds_aurc, boot_aurc, cert, dcfg):
                    r["family"] = fam["name"]
                    r["role"] = fam["role"]
                    r["reference"] = r.pop("primary")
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
    pd.DataFrame(score_rows).to_csv(out / "scores.csv", index=False, lineterminator="\n")
    comp.to_csv(out / "comparisons.csv", index=False, lineterminator="\n")
    piv.to_csv(out / "decisions.csv", index=False, lineterminator="\n")
    for fam, d in piv.groupby("family", sort=False):
        print(f"{fam}: {int(d.better.sum())} of {len(d)} encoder × level × candidate cells 'better'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
