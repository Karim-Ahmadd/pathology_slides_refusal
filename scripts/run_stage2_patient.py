"""Stage 2 (RQ2, cross-site) at patient level for one encoder (methodology v2.4 §8, §10 stage 2, §13). CPU.

For every split: the Group B (unseen-hospital) patients are queried against the same archive, with the same
thresholds frozen on the Group A calibration set. Nothing is refitted (CLAUDE.md rule 2). The archive search,
scores and thresholds are recomputed exactly as in Stage 1 (scripts/run_stage1_patient.py); with
``stage1_dir`` set, every threshold must equal the committed Stage 1 thresholds.csv (asserted), so the
thresholds are provably the frozen ones.

Writes under <out_dir>/:
  [seen/]<encoder>/            only with write_seen (designs without a committed Stage 1, e.g. TCGA 4x4)
  [unseen/]<encoder>/          per_query/<split>.csv.gz (one row per Group B patient, incl. its hospital),
                               thresholds.csv (the frozen thresholds), split_metrics.csv
  unseen_<variant>/<encoder>/  unseen queries restricted to some Group B hospitals (sensitivity checks)

    python scripts/run_stage2_patient.py --config configs/m4a_stage2.yaml --encoder conch_v15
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
from refusal.stage1 import query_metrics, run_split_patient, taus_from_thresholds


def metric_rows(point: dict, name: str, level: str, seed: int) -> list[dict]:
    return [{"split": name, "level": level, "seed": seed, "metric": k[0], "score": k[1], "rule": k[2],
             "alpha": k[3], "value": v} for k, v in point.items()]


class Writer:
    """One output folder (per_query/, thresholds.csv, split_metrics.csv) for one encoder."""

    def __init__(self, root: Path, sub: str, encoder: str, cfg: dict):
        self.dir = root / sub / encoder if sub else root / encoder
        start_run(self.dir.relative_to(root.parent).as_posix(), {"stage1": cfg, "encoder": {"name": encoder}},
                  results_root=root.parent)
        (self.dir / "per_query").mkdir(parents=True, exist_ok=True)
        self.thr, self.rows = [], []

    def add(self, name: str, level: str, seed: int, encoder: str, per: pd.DataFrame, thr: pd.DataFrame, point: dict):
        per = per.copy()
        for i, (c, v) in enumerate([("split", name), ("level", level), ("seed", seed), ("encoder", encoder)]):
            per.insert(i, c, v)
        per.to_csv(self.dir / "per_query" / f"{name}.csv.gz", index=False, lineterminator="\n")
        self.thr.append(thr.assign(split=name, level=level, seed=seed))
        self.rows += metric_rows(point, name, level, seed)

    def close(self):
        pd.concat(self.thr).to_csv(self.dir / "thresholds.csv", index=False, lineterminator="\n")
        pd.DataFrame(self.rows).to_csv(self.dir / "split_metrics.csv", index=False, lineterminator="\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m4a_stage2.yaml")
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    ap.add_argument("--encoder", required=True)
    ap.add_argument("--splits", nargs="*", help="only these split names (default: all levels x seeds)")
    ap.add_argument("--out-dir", help="override out_dir (quick checks)")
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    if args.out_dir:
        cfg["out_dir"] = args.out_dir
    data_cfg = yaml.safe_load(Path(args.data_config).read_text(encoding="utf-8"))
    out = Path(cfg["out_dir"])
    write_seen = cfg.get("write_seen", False)
    variants = cfg.get("unseen_hospital_variants", {}) or {}
    stage1 = Path(cfg["stage1_dir"]) / args.encoder if cfg.get("stage1_dir") else None
    frozen = pd.read_csv(stage1 / "thresholds.csv") if stage1 else None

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
    print(f"{args.encoder}: {len(patients)} patients; patient similarity {time.time() - t0:.0f} s", flush=True)

    unseen_sub = "unseen" if write_seen else ""
    w_uns = Writer(out, unseen_sub, args.encoder, cfg)
    w_seen = Writer(out, "seen", args.encoder, cfg) if write_seen else None
    w_var = {v: Writer(out, f"unseen_{v}", args.encoder, cfg) for v in variants}
    write_json(w_uns.dir / "similarity.json", {"n_patients": len(patients), "seconds": round(time.time() - t0, 1)})

    names = args.splits or [f"{lv}_seed{s}" for lv in cfg["levels"] for s in cfg["seeds"]]
    for i, name in enumerate(names):
        t1 = time.time()
        level, seed = name.rsplit("_seed", 1)
        seed = int(seed)
        split = pd.read_csv(Path(cfg["splits_dir"]) / f"{name}.csv", dtype={"cal_tile_id": str})
        keep = patients.patient_id.isin(split.patient_id).to_numpy()      # designs with a patient subset (4x4)
        idx = np.flatnonzero(keep)
        r = run_split_patient(sim[np.ix_(idx, idx)], xmean[idx], patients.iloc[idx].reset_index(drop=True), split,
                              cfg, label_names, unseen=True)
        if frozen is not None:                                          # thresholds must be the frozen Stage 1 ones
            f = frozen[frozen.split == name].drop(columns=["split", "level", "seed"]).reset_index(drop=True)
            pd.testing.assert_frame_equal(r.thresholds.reset_index(drop=True), f, check_dtype=False)
        w_uns.add(name, level, seed, args.encoder, r.per_query_unseen, r.thresholds, r.point_unseen)
        if w_seen:
            w_seen.add(name, level, seed, args.encoder, r.per_query, r.thresholds, r.point)
        taus = taus_from_thresholds(r.thresholds)
        for v, hospitals in variants.items():
            q = r.per_query_unseen[r.per_query_unseen.hospital.isin(hospitals)].reset_index(drop=True)
            w_var[v].add(name, level, seed, args.encoder, q, r.thresholds, query_metrics(q, taus, cfg))
        pu = r.point_unseen
        print(f"[{i + 1}/{len(names)}] {name}: {len(r.per_query_unseen)} unseen patients "
              f"({int(r.per_query_unseen.is_nomatch.sum())} no-match); AUROC r1 seen {r.point[('auroc', 'r1', '', '')]:.3f} "
              f"unseen {pu[('auroc', 'r1', '', '')]:.3f} ({time.time() - t1:.0f} s)", flush=True)
    for w in [w_uns, w_seen, *w_var.values()]:
        if w:
            w.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
