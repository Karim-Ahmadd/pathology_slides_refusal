"""M5 statistics (methodology §17 "Analyses"): the study's analysis scripts, unchanged, on the M5 run folders. CPU.

For one analysis set and track (results/m5/eval/<set>/track_<m|t>/, scripts/run_m5.py) this writes the configs the
study scripts read (generated from configs/m5_run.yaml into <run>/stats_configs/, so every number has its config next
to it) and runs, in this order:
  1. scripts/summarise_stage1.py on seen/ (Stage 1: all §12 metrics with patient-bootstrap CIs; RQ1 signal = r2 / r3
     vs r1 differences and Wilcoxon) and on unseen/ (the same metrics at unseen sites)
  2. scripts/rq2_stage2.py: RQ2 ΔAUROC (patient bootstrap), the frozen thresholds at unseen sites (risk, coverage,
     false-refusal rate, standardised risk), pooled FNIR@FPIR
  3. scripts/rq2_posthoc.py: RQ2 with the hospital-cluster bootstrap (primary under §17 / v2.6), leave-one-Group-B-
     hospital-out, diagnosis-standardised ΔAUROC; the "without_<hospital>" variant drops the Group B hospital with
     the most unseen-site queries over the set's splits (read from the split files)
  4. scripts/m5_decide.py: the confirmatory family and the secondary comparisons
Steps can be selected with --steps.

    python scripts/m5_stats.py --set main --track m
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
import yaml

from refusal.runinfo import git_commit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import m5_decide  # noqa: E402
import rq2_posthoc  # noqa: E402
import rq2_stage2  # noqa: E402
import summarise_stage1  # noqa: E402

STEPS = ("stage1", "rq2", "rq2_posthoc", "decide")


def largest_group_b_hospital(splits_dir: Path) -> str:
    """Group B hospital with the most unseen-site (test_unseen) patients summed over the set's splits; ties by name."""
    n = pd.concat([pd.read_csv(f, usecols=["hospital", "role"]) for f in sorted(splits_dir.glob("*_seed*.csv"))])
    c = n[n.role == "test_unseen"].groupby("hospital").size().sort_index()
    return str(c.idxmax())


def configs(run: dict, set_name: str, track: str) -> dict[str, dict]:
    d = Path(run["eval_dir"]) / set_name / f"track_{track}"
    t = run[f"track_{track}"]
    b = run["bootstrap"]
    what = {"m": "TCGA mosaics, Track M", "t": "TITAN, Track T", "tl": "TITAN layer-consensus extension, Track TL"}
    title = f"M5 ({what[track]}; set {set_name})"
    common = {"unit": "patient", "k": run["k"], "scores": list(t["scores"]), "thresholds": run["thresholds"],
              "fpir": run["fpir"], "tpr_for_fpr": run["tpr_for_fpr"],
              "bootstrap": {"n_boot": b["n_boot"], "seed": b["patient_seed"]}}
    leave = largest_group_b_hospital(Path(run["splits_dir"]) / set_name)
    return {
        "stage1_seen": common | {"title": f"{title}: Stage 1, seen-site test", "out_dir": str(d / "seen")},
        "stage1_unseen": common | {"title": f"{title}: unseen-site (Group B) test", "out_dir": str(d / "unseen")},
        "rq2": common | {"rq2": {"scores": run["rq2_scores"], "out_dir": str(d / "rq2"),
                                 "comparisons": {"m5": {"seen": str(d / "seen"), "unseen": str(d / "unseen")}}}},
        "rq2_posthoc": {"title": f"{title}: RQ2 hospital-cluster bootstrap and sensitivity", "seen": str(d / "seen"),
                        "unseen": str(d / "unseen"), "scores": run["rq2_scores"], "rules": ["risk_controlled"],
                        "alphas": run["thresholds"]["alphas"], "min_seeds": run["rq2_min_seeds"],
                        "bootstrap": dict(b), "leave_out_hospital": leave, "out_dir": str(d / "rq2_posthoc")},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m5_run.yaml")
    ap.add_argument("--set", default="main")
    ap.add_argument("--track", choices=["m", "t", "tl"], required=True,
                    help="tl = TITAN layer-consensus extension (v2.20; run with --steps stage1 decide)")
    ap.add_argument("--steps", nargs="*", default=list(STEPS), choices=STEPS)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args(argv)
    run = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    commit, dirty = git_commit()
    assert commit and dirty is False, "M5 statistics run from a clean committed tree"
    d = Path(run["eval_dir"]) / args.set / f"track_{args.track}"
    assert (d / "seen").is_dir() and (d / "unseen").is_dir(), f"run scripts/run_m5.py first ({d})"
    cdir = d / "stats_configs"
    cdir.mkdir(exist_ok=True)
    paths = {}
    for name, cfg in configs(run, args.set, args.track).items():
        paths[name] = cdir / f"{name}.yaml"
        paths[name].write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    w = ["--workers", str(args.workers)]
    if "stage1" in args.steps:
        for site in ("seen", "unseen"):
            assert summarise_stage1.main(["--config", str(paths[f"stage1_{site}"]), *w]) == 0
    if "rq2" in args.steps:
        assert rq2_stage2.main(["--config", str(paths["rq2"]), *w]) == 0
    if "rq2_posthoc" in args.steps:
        assert rq2_posthoc.main(["--config", str(paths["rq2_posthoc"]), *w]) == 0
    if "decide" in args.steps:
        assert m5_decide.main(["--config", args.config, "--set", args.set, "--track", args.track, *w]) == 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
