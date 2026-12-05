"""M5 splits (methodology §17 "Hospitals", §7 v2.3, §8, v2.17, v2.19): seeds 500-509 x far / near / very_near.

The study's v2.3 generator (``refusal.splits.make_split``, as scripts/make_splits.py) with the parameters of
configs/m5.yaml `splits`, on the patients of one analysis set (results/m5/analysis/patients.csv, scripts/m5_collect.py):
  main            the 1,243 patients with features in both tracks (main analysis, both tracks)
  track_m_all     1,245 Track M patients; track_t_all 1,257 Track T patients; track_t_release 1,197 (sensitivity)
v2.17: every hospital with >= 1 network-routed selected patient (map flag network: true) is never in Group B.
v2.19 (configs/m5_run.yaml `splits`): (1) seen-site rule per split: the "every Group A hospital keeps a non-held-out
patient" acceptance condition is dropped; calibration / seen-site test patients whose hospital has no archive patient
in the split get role ``left_out`` (no query); (2) the Group B patient share chosen by scripts/m5_split_feasibility.py
(first of 0.15, 0.20, 0.25, 0.30 drawable for all 30 seed x level splits), committed before this draw.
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

from refusal.runinfo import git_commit, start_run, write_json
from refusal.splits import LEFT_OUT, NoValidHeldOut, SplitSpec, _b_rule_ok, make_split

STUDY_SPLITS = Path("results/splits_v23")       # PathoROB-TCGA patients (every v2.3 split holds all 2,022)
COLS = ["patient_id", "hospital", "broker", "label", "organ", "histotype", "group", "role", "is_nomatch", "cal_tile_id"]


def patient_frame(patients: pd.DataFrame, set_name: str, diag: dict) -> pd.DataFrame:
    p = patients[patients[f"in_{set_name}"]].copy()
    p["organ"] = p.label.map(lambda d: diag[d]["organ"])
    p["histotype"] = p.label.map(lambda d: diag[d].get("histotype"))
    return p[["patient_id", "hospital", "broker", "label", "organ", "histotype"]].sort_values(
        "patient_id", kind="mergesort").reset_index(drop=True)


def group_b_pool(p: pd.DataFrame, network: set[str], min_a: int, share: float) -> dict:
    """Group B pool before / after the v2.17 network rule (eligible = non-broker and the §8 rule on its own)."""
    base = [h for h in sorted(p.loc[~p.broker, "hospital"].unique()) if _b_rule_ok(p, {h}, min_a)]
    n = lambda hs: int(p.hospital.isin(hs).sum())                                  # noqa: E731
    after = [h for h in base if h not in network]
    return {"eligible_before_network_rule": {"hospitals": len(base), "patients": n(base)},
            "removed_by_network_rule": {"hospitals": len(set(base) & network), "patients": n(set(base) & network),
                                        "names": sorted(set(base) & network)},
            "eligible_after_network_rule": {"hospitals": len(after), "patients": n(after)},
            "target_patients": round(share * len(p), 1)}


def split_config(sc: dict, share: float, network: set[str]) -> dict:
    """make_split parameters: configs/m5.yaml `splits` + v2.17 network exclusion + v2.19 rules."""
    assert sc["group_b_exclude_network_hospitals"] is True and sc["assert_no_pathorob_patient"] is True
    return {"difficulty": sc["difficulty"], "b_patient_share": share,
            "min_a_patients_per_diagnosis": sc["min_a_patients_per_diagnosis"],
            "min_group_b_nomatch_patients": sc["min_group_b_nomatch_patients"],
            "nomatch_patient_share": sc["nomatch_patient_share"], "match_shares": sc["match_shares"],
            "nomatch_shares": sc["nomatch_shares"], "group_b_exclude_hospitals": sorted(network),
            "seen_site_rule": "archive_per_split"}


def draw_all(p: pd.DataFrame, cfg: dict, sc: dict, sibling_groups: dict, log=print) -> tuple[dict, list[dict]]:
    """Every seed x level split, exactly as scripts/make_splits.py (levels of a seed share Group B; a seed's Group B is
    redrawn deterministically when some level has no valid held-out set; held-out sets differ across seeds of a level).
    Returns ({seed: {level: SplitSpec}}, one record per seed: drawn?, Group B attempt, levels failing per attempt).
    A seed that cannot be drawn is recorded and skipped (the caller decides)."""
    meta = pd.DataFrame({"tile_id": p.patient_id, "patient_id": p.patient_id, "label": p.label})   # 1 query = 1 patient
    used = {lv: set() for lv in sc["levels"]}
    out, rec = {}, []
    for seed in sc["seeds"]:
        fails = []
        for b_attempt in range(sc["max_group_b_attempts"]):
            specs, bad = {}, []
            for lv in sc["levels"]:
                try:
                    specs[lv] = make_split(meta, p, seed, lv, cfg, sibling_groups, exclude_held_out=used[lv],
                                           max_attempts=sc["max_attempts"], group_b_attempt=b_attempt)
                except NoValidHeldOut:
                    bad.append(lv)
            if not bad:
                break
            fails.append(bad)
            log(f"seed {seed}: no valid held-out set for {bad} (Group B attempt {b_attempt}); redrawing Group B")
        else:
            rec.append({"seed": seed, "drawn": False, "group_b_attempt": None,
                        "failing_levels_per_attempt": fails})
            continue
        for lv, s in specs.items():
            used[lv].add(tuple(s.held_out))
        out[seed] = specs
        rec.append({"seed": seed, "drawn": True, "group_b_attempt": b_attempt, "failing_levels_per_attempt": fails})
    return out, rec


def summary_row(s: SplitSpec, abbr: dict) -> dict:
    p = s.patients
    n = lambda m: int(m.sum())                                                     # noqa: E731
    return {"split": f"{s.level}_seed{s.seed}", "level": s.level, "seed": s.seed, "group_b": "; ".join(s.group_b),
            "n_group_b_hospitals": len(s.group_b), "n_group_b_eligible": len(s.group_b_eligible),
            "held_out": "; ".join(abbr[d] for d in s.held_out), "held_out_attempt": s.info["held_out_attempt"],
            "group_b_attempt": s.info["group_b_attempt"],
            **{f"{r}_patients": n(p.role == r) for r in ("archive", "calibration", "test_seen", "test_unseen")},
            **{f"{r}_nomatch_patients": n((p.role == r) & p.is_nomatch)
               for r in ("calibration", "test_seen", "test_unseen")},
            "left_out_patients": n(p.role == LEFT_OUT), "left_out_nomatch_patients": n((p.role == LEFT_OUT) & p.is_nomatch),
            "left_out_hospitals": int(p.loc[p.role == LEFT_OUT, "hospital"].nunique())}


def load(config: str) -> tuple[dict, dict, dict, pd.DataFrame]:
    run = yaml.safe_load(Path(config).read_text(encoding="utf-8"))
    pre = yaml.safe_load(Path(run["prereg"]).read_text(encoding="utf-8"))
    diag = yaml.safe_load(Path(run["diagnoses"]).read_text(encoding="utf-8"))
    patients = pd.read_csv(Path(run["analysis_dir"]) / "patients.csv")
    return run, pre["splits"], diag, patients


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m5_run.yaml")
    ap.add_argument("--set", default="main")
    args = ap.parse_args(argv)
    run, sc, diag, patients = load(args.config)
    assert args.set in run["sets"], f"unknown set {args.set}"
    share = run["splits"]["b_patient_share"]
    assert run["splits"]["seen_site_rule"] == "archive_per_split"          # v2.19 (1), = split_config
    assert share is not None, "configs/m5_run.yaml splits.b_patient_share: commit the v2.19 choice first"
    commit, dirty = git_commit()
    assert commit and dirty is False, "the M5 splits are drawn from a clean committed tree (v2.19 choice committed)"
    p = patient_frame(patients, args.set, diag["diagnoses"])
    # §17: asserted on the TCGA barcode (12 characters, TCGA-XX-XXXX) over every committed v2.3 study split
    study = set().union(*(set(pd.read_csv(f, usecols=["patient_id"]).patient_id.str[:12])
                          for f in sorted(STUDY_SPLITS.glob("*_seed*.csv"))))
    assert len(study) > 2000 and not study & set(p.patient_id.str[:12]), "M5 patient in PathoROB-TCGA"
    net = set(patients.loc[patients.network_routed, "hospital"])     # selection-wide (m5_select.network_hospitals)
    cfg = split_config(sc, share, net)

    out = Path(run["splits_dir"]) / args.set
    assert not list(out.glob("*_seed*.csv")), f"{out} already holds M5 splits: they are drawn once"
    out.mkdir(parents=True, exist_ok=True)
    start_run(f"{Path(run['splits_dir']).name}/{args.set}", {"splits": cfg, "prereg_splits": sc, "set": args.set},
              results_root=Path(run["splits_dir"]).parent)
    pool = group_b_pool(p, net, sc["min_a_patients_per_diagnosis"], share)
    print(f"{args.set}: {len(p)} patients; Group B share {share}; pool {pool}", flush=True)
    specs, rec = draw_all(p, cfg, sc, diag["sibling_groups"])
    write_json(out / "group_b.json", {"set": args.set, "patients": len(p), "b_patient_share": share,
                                      "network_routed_hospitals": sorted(net), **pool, "draw": rec})
    missing = [r["seed"] for r in rec if not r["drawn"]]
    assert not missing, f"seeds {missing} cannot be drawn with share {share} (stop and ask)"
    abbr = {k: v["abbr"] for k, v in diag["diagnoses"].items()}
    rows = []
    for seed in sc["seeds"]:
        for lv in sc["levels"]:
            s = specs[seed][lv]
            assert not set(s.group_b) & net, "network-routed hospital in Group B"
            s.patients[COLS].to_csv(out / f"{lv}_seed{seed}.csv", index=False, lineterminator="\n")
            write_json(out / f"{lv}_seed{seed}.json", s.info)
            rows.append(summary_row(s, abbr))
            print({k: rows[-1][k] for k in ("split", "held_out", "test_unseen_nomatch_patients", "left_out_patients")},
                  flush=True)
    rows.sort(key=lambda r: (sc["levels"].index(r["level"]), sc["seeds"].index(r["seed"])))
    pd.DataFrame(rows).to_csv(out / "summary.csv", index=False, lineterminator="\n")
    print(f"wrote {len(rows)} splits to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
