"""M5 splits (methodology §17 "Hospitals", §7 v2.3, §8 + v2.17): seeds 500-509 x far / near / very_near.

The study's v2.3 generator (``refusal.splits.make_split``, as scripts/make_splits.py) with the parameters of
configs/m5.yaml `splits`, on the patients of one analysis set (results/m5/analysis/patients.csv, scripts/m5_collect.py):
  main            the 1,243 patients with features in both tracks (main analysis, both tracks)
  track_m_all     1,245 Track M patients; track_t_all 1,257 Track T patients; track_t_release 1,197 (sensitivity)
v2.17: every hospital with >= 1 network-routed selected patient (map flag network: true) is never in Group B.
A patient is one query; the generator's one-tile-per-calibration-patient step is given one pseudo-tile per patient
(tile_id = patient_id), so the calibration query is the patient itself (§6, patient track).
Asserted: no patient of PathoROB-TCGA (the committed v2.3 study splits) in any M5 split; every split passes
``check_split`` (CLAUDE.md rule 1). Writes <splits_dir>/<set>/<level>_seed<k>.{csv,json}, summary.csv, group_b.json.

    python scripts/m5_splits.py --set main          # (and track_m_all, track_t_all, track_t_release)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
import yaml

from refusal.runinfo import start_run, write_json
from refusal.splits import NoValidHeldOut, _b_rule_ok, make_split

STUDY_SPLITS = Path("results/splits_v23")       # PathoROB-TCGA patients (every v2.3 split holds all 2,022)


def patient_frame(patients: pd.DataFrame, set_name: str, diag: dict) -> pd.DataFrame:
    p = patients[patients[f"in_{set_name}"]].copy()
    p["organ"] = p.label.map(lambda d: diag[d]["organ"])
    p["histotype"] = p.label.map(lambda d: diag[d].get("histotype"))
    return p[["patient_id", "hospital", "broker", "label", "organ", "histotype"]].sort_values(
        "patient_id", kind="mergesort").reset_index(drop=True)


def group_b_pool(p: pd.DataFrame, network: set[str], min_a: int) -> dict:
    """Group B pool before / after the v2.17 network rule (eligible = non-broker and the §8 rule on its own)."""
    base = [h for h in sorted(p.loc[~p.broker, "hospital"].unique()) if _b_rule_ok(p, {h}, min_a)]
    n = lambda hs: int(p.hospital.isin(hs).sum())                                  # noqa: E731
    after = [h for h in base if h not in network]
    return {"eligible_before_network_rule": {"hospitals": len(base), "patients": n(base)},
            "removed_by_network_rule": {"hospitals": len(set(base) & network), "patients": n(set(base) & network),
                                        "names": sorted(set(base) & network)},
            "eligible_after_network_rule": {"hospitals": len(after), "patients": n(after)},
            "target_patients": round(0.15 * len(p), 1)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m5_run.yaml")
    ap.add_argument("--set", default="main")
    args = ap.parse_args(argv)
    run = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    assert args.set in run["sets"], f"unknown set {args.set}"
    pre = yaml.safe_load(Path(run["prereg"]).read_text(encoding="utf-8"))
    diag = yaml.safe_load(Path(run["diagnoses"]).read_text(encoding="utf-8"))
    hosp = yaml.safe_load(Path(run["hospitals"]).read_text(encoding="utf-8"))["centres"]
    patients = pd.read_csv(Path(run["analysis_dir"]) / "patients.csv")
    p = patient_frame(patients, args.set, diag["diagnoses"])

    # PathoROB-TCGA patients never enter M5 (§17; asserted again on the analysis set)
    study = set(pd.read_csv(next(STUDY_SPLITS.glob("far_seed0.csv")), usecols=["patient_id"]).patient_id)
    assert len(study) > 2000 and not study & set(p.patient_id), "M5 patient in PathoROB-TCGA"

    # v2.17 network rule: hospitals with >= 1 network-routed selected patient (selection-wide, so every set uses
    # the same list; m5_select.network_hospitals)
    net = set(patients.loc[patients.network_routed, "hospital"])
    sc = pre["splits"]
    cfg = {"difficulty": sc["difficulty"], "b_patient_share": sc["b_patient_share"],
           "min_a_patients_per_diagnosis": sc["min_a_patients_per_diagnosis"],
           "min_group_b_nomatch_patients": sc["min_group_b_nomatch_patients"],
           "nomatch_patient_share": sc["nomatch_patient_share"], "match_shares": sc["match_shares"],
           "nomatch_shares": sc["nomatch_shares"], "group_b_exclude_hospitals": sorted(net)}
    assert sc["group_b_exclude_network_hospitals"] is True and sc["assert_no_pathorob_patient"] is True
    meta = pd.DataFrame({"tile_id": p.patient_id, "patient_id": p.patient_id, "label": p.label})  # 1 query = 1 patient

    out = Path(run["splits_dir"]) / args.set
    out.mkdir(parents=True, exist_ok=True)
    start_run(f"{Path(run['splits_dir']).name}/{args.set}", {"splits": cfg, "prereg_splits": sc, "set": args.set},
              results_root=Path(run["splits_dir"]).parent)
    pool = group_b_pool(p, net, sc["min_a_patients_per_diagnosis"])
    write_json(out / "group_b.json", {"set": args.set, "patients": len(p), "network_routed_hospitals": sorted(net),
                                      **pool})
    print(f"{args.set}: {len(p)} patients; Group B pool {pool}", flush=True)

    rows, used = [], {lv: set() for lv in sc["levels"]}
    cols = ["patient_id", "hospital", "broker", "label", "organ", "histotype", "group", "role", "is_nomatch",
            "cal_tile_id"]
    for seed in sc["seeds"]:
        for b_attempt in range(sc["max_group_b_attempts"]):       # as scripts/make_splits.py (v2.3 §8)
            try:
                specs = {lv: make_split(meta, p, seed, lv, cfg, diag["sibling_groups"], exclude_held_out=used[lv],
                                        max_attempts=sc["max_attempts"], group_b_attempt=b_attempt)
                         for lv in sc["levels"]}
                break
            except NoValidHeldOut as e:
                print(f"seed {seed}: {e}; redrawing Group B", flush=True)
        else:
            raise RuntimeError(f"seed {seed}: no Group B draw gives valid splits for every level (stop and ask)")
        for level, s in specs.items():
            used[level].add(tuple(s.held_out))
            assert not set(s.group_b) & net, "network-routed hospital in Group B"
            name = f"{level}_seed{seed}"
            s.patients[cols].to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
            write_json(out / f"{name}.json", s.info)
            c = s.info["counts"]
            rows.append({"split": name, "level": level, "seed": seed, "group_b": "; ".join(s.group_b),
                         "n_group_b_eligible": len(s.group_b_eligible),
                         "held_out": "; ".join(diag["diagnoses"][d]["abbr"] for d in s.held_out),
                         "held_out_attempt": s.info["held_out_attempt"], "group_b_attempt": s.info["group_b_attempt"],
                         **{f"{r}_patients": v["patients"] for r, v in c.items()},
                         **{f"{r}_nomatch_patients": v["nomatch_patients"] for r, v in c.items()}})
            print(f"{name}: B={s.group_b} held_out={rows[-1]['held_out']} "
                  f"B no-match={c['test_unseen']['nomatch_patients']}", flush=True)
    rows.sort(key=lambda r: (sc["levels"].index(r["level"]), sc["seeds"].index(r["seed"])))
    pd.DataFrame(rows).to_csv(out / "summary.csv", index=False, lineterminator="\n")
    print(f"wrote {len(rows)} splits to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
