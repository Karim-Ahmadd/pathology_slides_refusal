"""M2b Stage 1 at patient level for one encoder (methodology v2.3 §3a, §3b; §10 stage 1). CPU.

One query = one patient (its PathoROB tiles used as a mosaic). The exact patient-to-patient similarity
matrix (median over query tiles of the best cosine to any tile of the archive patient) is computed once
from the cached tile features and indexed by every split of results/splits_v23/.

Writes under results/m2b_stage1/<encoder>/ the same files as the tile track (scripts/run_stage1.py):
  per_query/<level>_seed<k>.csv.gz   one row per seen-site test patient
  thresholds.csv                     tau per split, score, rule and alpha (+ calibration counts)
  split_metrics.csv                  point estimate per split and metric
The patient-level bootstrap is computed from these files by scripts/summarise_stage1.py.

    python scripts/run_stage1_patient.py --config configs/m2b_stage1.yaml --encoder conch_v15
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
from refusal.retrieval import l2_normalise
from refusal.retrieval_patient import patient_mean_embeddings, patient_similarity
from refusal.runinfo import start_run, write_json
from refusal.stage1 import run_split_patient


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m2b_stage1.yaml")
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    ap.add_argument("--encoder", required=True, help="feature folder name, e.g. resnet50 or conch_v15")
    ap.add_argument("--splits", nargs="*", help="only these split names (default: all levels x seeds)")
    ap.add_argument("--out-dir", help="override out_dir (quick checks)")
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    if args.out_dir:
        cfg["out_dir"] = args.out_dir
    data_cfg = yaml.safe_load(Path(args.data_config).read_text(encoding="utf-8"))

    out = Path(cfg["out_dir"]) / args.encoder
    run_dir = start_run(f"{Path(cfg['out_dir']).name}/{args.encoder}",
                        {"stage1": cfg, "encoder": {"name": args.encoder}}, results_root=Path(cfg["out_dir"]).parent)
    (out / "per_query").mkdir(parents=True, exist_ok=True)

    meta = load_tile_metadata(data_cfg["root"], cfg["dataset"])
    meta = meta.sort_values("tile_id", kind="mergesort").reset_index(drop=True)
    ids, x = FeatureStore(cfg["features_root"], args.encoder, cfg["dataset"]).load(meta.tile_id.tolist())
    assert ids == meta.tile_id.tolist()
    x = l2_normalise(x)
    label_names = sorted(meta.label.unique())

    # patients in sorted order; code = row of the similarity matrix
    patients = meta.drop_duplicates("patient_id")[["patient_id", "label"]].sort_values(
        "patient_id", kind="mergesort").reset_index(drop=True)
    assert meta.groupby("patient_id").label.nunique().max() == 1
    codes = meta.patient_id.map(pd.Series(np.arange(len(patients)), index=patients.patient_id)).to_numpy()
    t0 = time.time()
    sim = patient_similarity(x, codes, block_patients=cfg["similarity_block_patients"])
    xmean = patient_mean_embeddings(x, codes)
    t_sim = time.time() - t0
    print(f"{args.encoder}: {len(meta)} tiles, {len(patients)} patients, dim {x.shape[1]}; "
          f"patient similarity {t_sim:.0f} s", flush=True)
    write_json(run_dir / "similarity.json", {"n_tiles": len(meta), "n_patients": len(patients),
                                             "dim": int(x.shape[1]), "seconds": round(t_sim, 1),
                                             "tiles_per_patient": meta.groupby("patient_id").size()
                                             .value_counts().sort_index().to_dict()})

    names = args.splits or [f"{lv}_seed{s}" for lv in cfg["levels"] for s in cfg["seeds"]]
    thr, rows = [], []
    for i, name in enumerate(names):
        t0 = time.time()
        level, seed = name.rsplit("_seed", 1)
        split = pd.read_csv(Path(cfg["splits_dir"]) / f"{name}.csv", dtype={"cal_tile_id": str})
        r = run_split_patient(sim, xmean, patients, split, cfg, label_names)
        r.per_query.insert(0, "split", name)
        r.per_query.insert(1, "level", level)
        r.per_query.insert(2, "seed", int(seed))
        r.per_query.insert(3, "encoder", args.encoder)
        r.per_query.to_csv(out / "per_query" / f"{name}.csv.gz", index=False, lineterminator="\n")
        thr.append(r.thresholds.assign(split=name, level=level, seed=int(seed)))
        for k, v in r.point.items():
            rows.append({"split": name, "level": level, "seed": int(seed), "metric": k[0], "score": k[1],
                         "rule": k[2], "alpha": k[3], "value": v})
        print(f"[{i + 1}/{len(names)}] {name}: {len(r.per_query)} test patients, "
              f"AUROC r1 {r.point[('auroc', 'r1', '', '')]:.3f} r2 {r.point[('auroc', 'r2', '', '')]:.3f} "
              f"r3 {r.point[('auroc', 'r3', '', '')]:.3f} ({time.time() - t0:.0f} s)", flush=True)
    pd.concat(thr).to_csv(out / "thresholds.csv", index=False, lineterminator="\n")
    pd.DataFrame(rows).to_csv(out / "split_metrics.csv", index=False, lineterminator="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
