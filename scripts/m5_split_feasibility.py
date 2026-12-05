"""M5 split feasibility (methodology §7 v2.3, §8, v2.17, v2.19). Writes no split; looks at no feature or score.

--mode v2.18   (diagnostic that stopped Phase 4; kept for the record) replays the v2.3/v2.17 generator's draws for
               seeds 500-509 and counts which acceptance condition fails per held-out attempt:
                 sites  some Group A hospital would keep no archive patient (§8 seen-site rule, dropped in v2.19)
                 b<60   fewer than min_group_b_nomatch_patients Group B no-match patients (§8 v2.3)
               -> <analysis_dir>/split_feasibility.csv, split_single_diagnosis_hospitals.csv
--mode v2.19   (the v2.19 choice of the Group B share) runs the M5 generator exactly as scripts/m5_splits.py
               (refusal.splits with the v2.17 network exclusion and the v2.19 per-split seen-site rule; same seeds and
               attempt limits) in memory for the Group B patient shares 0.15, 0.20, 0.25, 0.30 in this order and stops
               at the first share for which all 30 seed x level splits are drawn. If none is, stop and ask the PI.
               -> <analysis_dir>/split_feasibility_v2.19.csv (one row per share tried x seed),
                  split_feasibility_v2.19.json (shares tried, chosen share). The chosen share is then written by hand
                  into configs/m5_run.yaml `splits.b_patient_share` and committed BEFORE scripts/m5_splits.py runs.

    python scripts/m5_split_feasibility.py --mode v2.19 --set main
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from refusal.runinfo import git_commit
from refusal.splits import _LEVEL_STREAM, choose_group_b, choose_held_out

sys.path.insert(0, str(Path(__file__).resolve().parent))
from m5_splits import draw_all, load, patient_frame, split_config  # noqa: E402

SHARES = (0.15, 0.20, 0.25, 0.30)          # v2.19 fixed fallback order


def v218(p: pd.DataFrame, sc: dict, diag: dict, net: frozenset, set_name: str, out: Path) -> None:
    rows = []
    for level in sc["levels"]:
        for seed in sc["seeds"]:
            cnt = {"sites": 0, "b<60": 0, "sites+b<60": 0, "empty": 0, "valid": 0}
            for ga in range(sc["max_group_b_attempts"]):
                rng_b = np.random.default_rng([seed, 0] if ga == 0 else [seed, 0, ga])
                gb, _ = choose_group_b(p, rng_b, sc["b_patient_share"], sc["min_a_patients_per_diagnosis"], net)
                q = p.assign(group=np.where(p.hospital.isin(gb), "B", "A"))
                pa = q[q.group == "A"]
                for att in range(sc["max_attempts"]):
                    stream = [seed, _LEVEL_STREAM[level], att] + ([ga] if ga else [])
                    held = choose_held_out(pa, level, np.random.default_rng(stream),
                                           tuple(sc["nomatch_patient_share"]), diag["sibling_groups"], True)
                    if not held:
                        cnt["empty"] += 1
                        continue
                    sites = pa.groupby("hospital").label.apply(lambda d: (~d.isin(held)).any()).all()
                    enough = ((q.group == "B") & q.label.isin(held)).sum() >= sc["min_group_b_nomatch_patients"]
                    cnt["valid" if sites and enough else "sites+b<60" if not (sites or enough)
                        else "sites" if not sites else "b<60"] += 1
            rows.append({"set": set_name, "level": level, "seed": seed, "draws": sum(cnt.values()), **cnt})
            print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(out / "split_feasibility.csv", index=False, lineterminator="\n")
    n_dx = p.groupby("hospital").label.nunique()
    single = p[p.hospital.isin(n_dx[n_dx == 1].index)].groupby(["label", "hospital"]).size().rename("patients")
    single.reset_index().to_csv(out / "split_single_diagnosis_hospitals.csv", index=False, lineterminator="\n")


def v219(p: pd.DataFrame, sc: dict, diag: dict, net: set, set_name: str, out: Path) -> dict:
    rows, tried, chosen = [], [], None
    for share in SHARES:
        _, rec = draw_all(p, split_config(sc, share, net), sc, diag["sibling_groups"], log=lambda m: None)
        tried.append(share)
        for r in rec:
            fl = r["failing_levels_per_attempt"]
            rows.append({"set": set_name, "b_patient_share": share, "seed": r["seed"], "drawn": r["drawn"],
                         "group_b_attempt": r["group_b_attempt"], "group_b_attempts_failed": len(fl),
                         **{f"attempts_failed_{lv}": sum(lv in f for f in fl) for lv in sc["levels"]}})
        n_drawn = sum(r["drawn"] for r in rec)
        print(f"share {share}: {n_drawn}/{len(rec)} seeds drawn (all 3 levels each)", flush=True)
        if n_drawn == len(rec):
            chosen = share
            break
    pd.DataFrame(rows).to_csv(out / "split_feasibility_v2.19.csv", index=False, lineterminator="\n")
    info = {"set": set_name, "patients": len(p), "order": list(SHARES), "tried": tried, "chosen": chosen,
            "commit": git_commit()[0], "git_dirty": git_commit()[1], "rule": "first share drawing all 30 seed x level splits (methodology v2.19)"}
    (out / "split_feasibility_v2.19.json").write_text(json.dumps(info, indent=1) + "\n", encoding="utf-8")
    if chosen is None:
        print("no share up to 0.30 draws every split: stop and ask the PI")
    return info


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m5_run.yaml")
    ap.add_argument("--set", default="main")
    ap.add_argument("--mode", choices=["v2.18", "v2.19"], default="v2.19")
    args = ap.parse_args(argv)
    run, sc, diag, pats = load(args.config)
    p = patient_frame(pats, args.set, diag["diagnoses"])
    net = set(pats.loc[pats.network_routed, "hospital"])
    out = Path(run["analysis_dir"])
    if args.mode == "v2.18":
        v218(p, sc, diag, frozenset(net), args.set, out)
        return 0
    return 0 if v219(p, sc, diag, net, args.set, out)["chosen"] is not None else 1


if __name__ == "__main__":
    sys.exit(main())
