"""M7 run for one encoder (methodology v2.10 §15b): candidates tc / r4 / cn and r1-r3, seen- and unseen-site. CPU.

Per split (development seeds 100-109 or evaluation seeds 200-209, from the same v2.3 generator): the Stage 1 / 2
pipeline of scripts/run_stage2_patient.py (``refusal.stage1.run_split_patient``) with the M7 candidates switched on.
Thresholds are chosen on the Group A calibration set only and frozen for the seen-site (Group A test) and unseen-site
(Group B) queries (CLAUDE.md rule 2). Candidate scores use no query label (rule 5; tests/test_m7_scores.py).

Checks before any split is scored: the splits' seeds are disjoint from every reference split folder's seeds, and no
split has the same patient roles as any reference split of the same level (reference_splits_dirs).

Writes under <out_dir>/:
  seen/<encoder>/    per_query/<split>.csv.gz (Group A test patients), thresholds.csv, split_metrics.csv
  unseen/<encoder>/  the same for Group B patients (the same frozen thresholds)
  runtime/<encoder>.csv  seconds per split: whole split and each candidate (archive LOPO + all query sets)

    python scripts/run_m7.py --config configs/m7_dev.yaml --encoder conch_v15
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.data.pathorob import load_tile_metadata
from refusal.features import FeatureStore
from refusal.m7_scores import M7Inputs, tile_patient_best
from refusal.retrieval import l2_normalise
from refusal.retrieval_patient import patient_mean_embeddings, patient_similarity
from refusal.runinfo import start_run, write_json
from refusal.stage1 import run_split_patient


def require_clean_tree_for_eval(cfg: dict) -> None:
    """The evaluation (phase: eval) runs once, from committed code and the committed pre-registration (§15b step 4)."""
    if cfg.get("phase") == "eval":
        from refusal.runinfo import git_commit
        commit, dirty = git_commit()
        assert commit and dirty is False, f"phase eval needs a clean committed tree (commit {commit}, dirty {dirty})"


def check_new_splits(splits_dir: Path, names: list[str], reference_dirs: list[str]) -> dict:
    """Assert the M7 splits are new (§15b step 2): seeds not used in any reference folder, and no split with the same
    patient roles as a reference split of its level. Returns counts for the run record."""
    seeds = {int(n.rsplit("_seed", 1)[1]) for n in names}
    n_compared = 0
    for ref in map(Path, reference_dirs):
        ref_files = sorted(ref.glob("*_seed*.csv"))
        assert ref_files, f"no reference splits in {ref}"
        ref_seeds = {int(p.stem.rsplit("_seed", 1)[1]) for p in ref_files}
        assert not seeds & ref_seeds, f"seeds {sorted(seeds & ref_seeds)} already used in {ref}"
        for n in names:
            level = n.rsplit("_seed", 1)[0]
            new = pd.read_csv(splits_dir / f"{n}.csv").set_index("patient_id").role.sort_index()
            for p in ref_files:
                if p.stem.rsplit("_seed", 1)[0] != level:
                    continue
                old = pd.read_csv(p).set_index("patient_id").role.sort_index()
                assert not new.equals(old), f"{n} has the same patient roles as {p}"
                n_compared += 1
    return {"seeds": sorted(seeds), "reference_dirs": list(reference_dirs), "pairs_compared": n_compared}


class Writer:
    """One output folder (per_query/, thresholds.csv, split_metrics.csv) for one encoder and site."""

    def __init__(self, root: Path, site: str, encoder: str, cfg: dict):
        self.dir = root / site / encoder
        start_run(self.dir.relative_to(root.parent).as_posix(), {"m7": cfg, "encoder": {"name": encoder}},
                  results_root=root.parent)
        (self.dir / "per_query").mkdir(parents=True, exist_ok=True)
        self.thr, self.rows = [], []

    def add(self, name: str, level: str, seed: int, encoder: str, per: pd.DataFrame, thr: pd.DataFrame, point: dict):
        per = per.copy()
        for i, (c, v) in enumerate([("split", name), ("level", level), ("seed", seed), ("encoder", encoder)]):
            per.insert(i, c, v)
        per.to_csv(self.dir / "per_query" / f"{name}.csv.gz", index=False, lineterminator="\n")
        self.thr.append(thr.assign(split=name, level=level, seed=seed))
        self.rows += [{"split": name, "level": level, "seed": seed, "metric": k[0], "score": k[1], "rule": k[2],
                       "alpha": k[3], "value": v} for k, v in point.items()]

    def close(self):
        pd.concat(self.thr).to_csv(self.dir / "thresholds.csv", index=False, lineterminator="\n")
        pd.DataFrame(self.rows).to_csv(self.dir / "split_metrics.csv", index=False, lineterminator="\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    ap.add_argument("--encoder", required=True)
    ap.add_argument("--splits", nargs="*", help="only these split names (quick checks)")
    ap.add_argument("--out-dir", help="override out_dir (quick checks)")
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    if args.out_dir:
        cfg["out_dir"] = args.out_dir
    data_cfg = yaml.safe_load(Path(args.data_config).read_text(encoding="utf-8"))
    out = Path(cfg["out_dir"])
    splits_dir = Path(cfg["splits_dir"])
    names = args.splits or [f"{lv}_seed{s}" for lv in cfg["levels"] for s in cfg["seeds"]]
    require_clean_tree_for_eval(cfg)
    new_check = check_new_splits(splits_dir, names, cfg.get("reference_splits_dirs", []))

    meta = load_tile_metadata(data_cfg["root"], cfg["dataset"])
    meta = meta.sort_values("tile_id", kind="mergesort").reset_index(drop=True)
    ids, x = FeatureStore(cfg["features_root"], args.encoder, cfg["dataset"]).load(meta.tile_id.tolist())
    assert ids == meta.tile_id.tolist()
    x = l2_normalise(x)
    label_names = sorted(meta.label.unique())
    patients = meta.drop_duplicates("patient_id")[["patient_id", "label"]].sort_values(
        "patient_id", kind="mergesort").reset_index(drop=True)
    codes = meta.patient_id.map(pd.Series(np.arange(len(patients)), index=patients.patient_id)).to_numpy()
    t0 = time.time()
    sim = patient_similarity(x, codes, block_patients=cfg["similarity_block_patients"])
    xmean = patient_mean_embeddings(x, codes)
    t_sim = time.time() - t0
    t0 = time.time()
    m7 = M7Inputs(*tile_patient_best(x, codes, block_patients=cfg["similarity_block_patients"]))
    t_tile = time.time() - t0
    # the tile x patient matrix is the one behind the patient similarity (§3b): its per-patient median reproduces it
    sim_check = max(float(np.max(np.abs(np.median(m7.tile_best[m7.starts[p]:m7.ends[p]], axis=0) - sim[p])))
                    for p in range(0, len(patients), 97))
    assert sim_check < 1e-5, f"tile x patient matrix does not reproduce the patient similarity ({sim_check})"
    del x
    print(f"{args.encoder}: {len(patients)} patients; patient similarity {t_sim:.0f} s, tile x patient {t_tile:.0f} s",
          flush=True)

    w = {site: Writer(out, site, args.encoder, cfg) for site in ("seen", "unseen")}
    write_json(w["seen"].dir / "similarity.json",
               {"n_patients": len(patients), "patient_similarity_seconds": round(t_sim, 1),
                "tile_patient_seconds": round(t_tile, 1), "max_abs_check_vs_patient_similarity": sim_check,
                "new_split_check": new_check})
    runtime = []
    for i, name in enumerate(names):
        t1 = time.time()
        level, seed = name.rsplit("_seed", 1)
        seed = int(seed)
        split = pd.read_csv(splits_dir / f"{name}.csv", dtype={"cal_tile_id": str})
        r = run_split_patient(sim, xmean, patients, split, cfg, label_names, unseen=True, m7=m7)
        w["seen"].add(name, level, seed, args.encoder, r.per_query, r.thresholds, r.point)
        w["unseen"].add(name, level, seed, args.encoder, r.per_query_unseen, r.thresholds, r.point_unseen)
        sec = time.time() - t1
        runtime.append({"split": name, "level": level, "seed": seed, "encoder": args.encoder,
                        "split_seconds": round(sec, 2),
                        **{f"{s}_seconds": round(v, 3) for s, v in r.m7_seconds.items()},
                        "n_archive": int((split.role == "archive").sum()),
                        "n_queries": int(len(r.per_query) + len(r.per_query_unseen) + (split.role == "calibration").sum())})
        pt, pu = r.point, r.point_unseen
        print(f"[{i + 1}/{len(names)}] {name}: AUROC seen/unseen "
              + " ".join(f"{s} {pt[('auroc', s, '', '')]:.3f}/{pu[('auroc', s, '', '')]:.3f}" for s in cfg["scores"])
              + f" ({sec:.0f} s)", flush=True)
    for wr in w.values():
        wr.close()
    (out / "runtime").mkdir(parents=True, exist_ok=True)
    pd.DataFrame(runtime).to_csv(out / "runtime" / f"{args.encoder}.csv", index=False, lineterminator="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
