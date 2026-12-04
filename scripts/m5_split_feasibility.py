"""M5 split feasibility (diagnostic for the PI; methodology §7 v2.3, §8, v2.17). Writes no split.

scripts/m5_splits.py stopped at seed 500 (far: no valid held-out set in any of the 20 Group B draws). This replays
exactly the generator's draws (refusal.splits: choose_group_b with the v2.17 network exclusion, choose_held_out with
the same rng streams) for seeds 500-509, every Group B attempt (max_group_b_attempts) and every held-out attempt
(max_attempts), and counts which acceptance condition of make_split fails:
  sites  some Group A hospital would keep no archive patient (all its patients held out; §8 seen-site rule)
  b<60   fewer than min_group_b_nomatch_patients Group B no-match patients (§8 v2.3)
  empty  no held-out set drawn
It also lists the hospitals that contribute a single diagnosis (they break "sites" when that diagnosis is held out).
Writes <analysis_dir>/split_feasibility.csv and split_single_diagnosis_hospitals.csv.

    python scripts/m5_split_feasibility.py --set main
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.splits import _LEVEL_STREAM, choose_group_b, choose_held_out

sys.path.insert(0, str(Path(__file__).resolve().parent))
from m5_splits import patient_frame  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m5_run.yaml")
    ap.add_argument("--set", default="main")
    args = ap.parse_args(argv)
    run = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    sc = yaml.safe_load(Path(run["prereg"]).read_text(encoding="utf-8"))["splits"]
    diag = yaml.safe_load(Path(run["diagnoses"]).read_text(encoding="utf-8"))
    pats = pd.read_csv(Path(run["analysis_dir"]) / "patients.csv")
    p = patient_frame(pats, args.set, diag["diagnoses"])
    net = frozenset(pats.loc[pats.network_routed, "hospital"])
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
            rows.append({"set": args.set, "level": level, "seed": seed, "draws": sum(cnt.values()), **cnt})
            print(rows[-1], flush=True)
    out = Path(run["analysis_dir"])
    pd.DataFrame(rows).to_csv(out / "split_feasibility.csv", index=False, lineterminator="\n")
    n_dx = p.groupby("hospital").label.nunique()
    single = p[p.hospital.isin(n_dx[n_dx == 1].index)].groupby(["label", "hospital"]).size().rename("patients")
    single.reset_index().to_csv(out / "split_single_diagnosis_hospitals.csv", index=False, lineterminator="\n")
    print(f"{int((n_dx == 1).sum())} of {len(n_dx)} hospitals contribute a single diagnosis")
    return 0


if __name__ == "__main__":
    sys.exit(main())
