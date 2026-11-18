"""Reinhard colour normalisation of Group B tiles + re-encoding (methodology v2.5/v2.7 §9, image-level repair).

v2.7: every encoder (--encoder-config). The lαβ statistics and per-seed targets are shared by all encoders: the first
run (CONCHv1.5, M4b) wrote <stats_dir>/stats.csv; later runs recompute them and assert they equal the committed file.
Per encoder: features/<features_encoder with {encoder}>/tcga_seed<k>/; run info and encode log in <stats_dir>/ for
CONCHv1.5 (M4b layout) and in <stats_dir>/encode_<encoder>/ for the other encoders.

1. lαβ sufficient statistics of the tissue pixels of every PathoROB-TCGA tile (CPU, cached in
   features/<features_encoder>/tile_lab_stats.npz; refusal.repairs.tile_lab_stats).
2. Per seed (Group B is shared by the three levels of a seed, asserted):
   - target = pooled lαβ mean / SD over the tiles of the patients that are ARCHIVE patients in all three levels of the
     seed (a subset of every split's archive; no calibration or test patient). One target per seed instead of one per
     split, so the Group B tiles are re-encoded once per seed (10 x ~10k tiles instead of 30 x); the per-split
     full-archive targets are written next to it so the difference can be reported (deviation, M4b report);
   - source = pooled lαβ mean / SD over each Group B hospital's tiles in the seed (unlabelled).
   Written to <stats_dir>/stats.csv (committed).
3. Each Group B tile: tissue pixels mapped source -> target (background kept), then encoded with the frozen
   encoder exactly as in scripts/extract_features.py (fp16). Stored in features/<features_encoder>/tcga_seed<k>/
   (FeatureStore: resumable, fingerprint = encoder config + Reinhard settings + that seed's statistics).

    python scripts/reinhard_encode.py --config configs/m4b_stage3.yaml               # GPU, ~85 min on an RTX 3050 Ti
    python scripts/reinhard_encode.py --config configs/m4b_stage3.yaml --encoder-config configs/encoders/resnet50.yaml
    python scripts/reinhard_encode.py --config configs/m4b_stage3.yaml --stats-only  # CPU, steps 1-2
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.data.pathorob import iter_tiles, load_tile_metadata
from refusal.features import FeatureStore
from refusal.repairs import TISSUE_MAX_LUMINANCE, pooled_lab_stats, reinhard_normalise, tile_lab_stats
from refusal.runinfo import config_fingerprint, start_run, write_json

LEVELS_SHARED = ("far", "near", "very_near")


def _stats_worker(job):
    root, dataset, w, n = job
    ids, rows = [], []
    for tid, img in iter_tiles(root, dataset, None, worker=w, n_workers=n):
        ids.append(tid)
        rows.append(tile_lab_stats(np.asarray(img)))
    return ids, rows


def tile_stats(root: str, dataset: str, cache: Path, workers: int) -> pd.DataFrame:
    if cache.is_file():
        z = np.load(cache, allow_pickle=False)
        return pd.DataFrame(z["stats"], index=z["tile_id"])
    t0 = time.time()
    ids, rows = [], []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for i, r in ex.map(_stats_worker, [(root, dataset, w, workers) for w in range(workers)]):
            ids += i
            rows += r
    order = np.argsort(ids)
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(".tmp.npz")
    np.savez(tmp, tile_id=np.array(ids)[order], stats=np.array(rows)[order])
    tmp.replace(cache)
    print(f"lαβ statistics of {len(ids)} tiles in {time.time() - t0:.0f} s", flush=True)
    z = np.load(cache, allow_pickle=False)
    return pd.DataFrame(z["stats"], index=z["tile_id"])


def seed_roles(splits_dir: Path, seed: int) -> tuple[pd.DataFrame, set[str], dict[str, set[str]]]:
    """(Group B patients with hospital, archive patients common to all levels, per-level archive patients)."""
    d = {lv: pd.read_csv(splits_dir / f"{lv}_seed{seed}.csv") for lv in LEVELS_SHARED}
    b = [x[x.role == "test_unseen"].set_index("patient_id").hospital.sort_index() for x in d.values()]
    assert all(b[0].equals(x) for x in b[1:]), "Group B differs between levels of a seed"
    arch = {lv: set(x.patient_id[x.role == "archive"]) for lv, x in d.items()}
    common = set.intersection(*arch.values())
    assert not common & set(b[0].index)
    return b[0].reset_index(), common, arch


def stat_row(kind, seed, level, hospital, st: pd.DataFrame) -> dict:
    m, s = pooled_lab_stats(st.to_numpy())
    return {"kind": kind, "seed": seed, "level": level, "hospital": hospital, "n_tiles": len(st),
            "n_tissue_pixels": int(st.iloc[:, 0].sum()), "mean_l": m[0], "mean_a": m[1], "mean_b": m[2],
            "sd_l": s[0], "sd_a": s[1], "sd_b": s[2]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m4b_stage3.yaml")
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    ap.add_argument("--encoder-config", default="configs/encoders/conch_v15.yaml")
    ap.add_argument("--seeds", type=int, nargs="*")
    ap.add_argument("--stats-only", action="store_true")
    ap.add_argument("--stats-workers", type=int, default=4)
    ap.add_argument("--num-workers", type=int, default=2)
    ap.add_argument("--chunk-size", type=int, default=1024)
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    data_cfg = yaml.safe_load(Path(args.data_config).read_text(encoding="utf-8"))
    enc_cfg = yaml.safe_load(Path(args.encoder_config).read_text(encoding="utf-8"))
    rh = cfg["repairs"]["reinhard"]
    assert enc_cfg["name"] in rh["encoders"]
    seeds = args.seeds if args.seeds is not None else cfg["seeds"]
    stats_dir = Path(rh["stats_dir"])
    enc_name = enc_cfg["name"]
    run_dir = stats_dir if enc_name == "conch_v15" else stats_dir / f"encode_{enc_name}"   # M4b layout kept for CONCHv1.5
    start_run(run_dir.relative_to("results").as_posix(),
              {"stage3": cfg, "encoder": enc_cfg, "reinhard": {"tissue_max_luminance": TISSUE_MAX_LUMINANCE,
                                                                "seeds": seeds, "stats_only": args.stats_only}},
              results_root="results")
    features_encoder = rh["features_encoder"].format(encoder=enc_name)
    meta = load_tile_metadata(data_cfg["root"], cfg["dataset"])
    st = tile_stats(data_cfg["root"], cfg["dataset"], Path(rh["lab_stats_cache"]), args.stats_workers)
    assert set(st.index) == set(meta.tile_id), "tile statistics do not cover the dataset"
    tiles_of = meta.groupby("patient_id").tile_id.apply(list)

    rows, per_seed = [], {}
    splits_dir = Path(cfg["splits_dir"])
    for seed in cfg["seeds"]:
        b, common, arch = seed_roles(splits_dir, seed)
        tgt_tiles = [t for p in sorted(common) for t in tiles_of[p]]
        rows.append(stat_row("target_common_archive", seed, "", "", st.loc[tgt_tiles]))
        for lv, a in arch.items():                                     # per-split targets, for the deviation check
            rows.append(stat_row("split_archive", seed, lv, "", st.loc[[t for p in sorted(a) for t in tiles_of[p]]]))
        src = {}
        for h, g in b.groupby("hospital"):
            src_tiles = [t for p in sorted(g.patient_id) for t in tiles_of[p]]
            rows.append(stat_row("source_group_b", seed, "", h, st.loc[src_tiles]))
            src[h] = src_tiles
        per_seed[seed] = (b, src)
    stats = pd.DataFrame(rows)
    stats_dir.mkdir(parents=True, exist_ok=True)
    text = stats.to_csv(index=False, lineterminator="\n", float_format="%.8g")
    if enc_name != "conch_v15" and (stats_dir / "stats.csv").is_file():
        # v2.7: the same targets and sources for every encoder (asserted equal to the committed M4b statistics)
        assert (stats_dir / "stats.csv").read_text(encoding="utf-8") == text, "Reinhard statistics differ from M4b"
        print(f"statistics equal to {stats_dir / 'stats.csv'}", flush=True)
    else:
        (stats_dir / "stats.csv").write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {stats_dir / 'stats.csv'}", flush=True)
    if args.stats_only:
        return 0

    import torch
    from torch.utils.data import DataLoader, IterableDataset, get_worker_info

    from refusal.encoders import build_encoder
    from PIL import Image

    class _Tiles(IterableDataset):
        def __init__(self, wanted, params, transform):
            self.wanted, self.params, self.transform = wanted, params, transform

        def __iter__(self):
            info = get_worker_info()
            w, n = (info.id, info.num_workers) if info else (0, 1)
            for tid, img in iter_tiles(data_cfg["root"], cfg["dataset"], self.wanted, worker=w, n_workers=n):
                sm, ss, tm, ts = self.params[tid]
                yield tid, self.transform(Image.fromarray(reinhard_normalise(np.asarray(img), sm, ss, tm, ts)))

    torch.manual_seed(0)
    torch.backends.cudnn.benchmark = False
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    encoder = build_encoder(enc_cfg, device)
    enc_fp = config_fingerprint(enc_cfg)
    log = {"encoder": enc_cfg["name"], "encoder_fingerprint": enc_fp, "device": str(device), "seeds": {}}
    for seed in seeds:
        b, src = per_seed[seed]
        srow = stats[(stats.seed == seed)]
        t = srow[srow.kind == "target_common_archive"].iloc[0]
        tm, ts = t[["mean_l", "mean_a", "mean_b"]].to_numpy(float), t[["sd_l", "sd_a", "sd_b"]].to_numpy(float)
        params = {}
        for h, tl in src.items():
            s = srow[(srow.kind == "source_group_b") & (srow.hospital == h)].iloc[0]
            sm, ss = s[["mean_l", "mean_a", "mean_b"]].to_numpy(float), s[["sd_l", "sd_a", "sd_b"]].to_numpy(float)
            for tid in tl:
                params[tid] = (sm, ss, tm, ts)
        rcfg = {"method": "reinhard_2001_lab", "tissue_max_luminance": TISSUE_MAX_LUMINANCE, "seed": seed,
                "stats": srow[srow.kind != "split_archive"].round(8).to_dict("records")}
        fp = {"hash": hashlib.sha256(json.dumps({"encoder": enc_fp, "reinhard": rcfg}, sort_keys=True,
                                                default=str).encode()).hexdigest(),
              "config": {"encoder": {k: v for k, v in enc_cfg.items() if k != "batch_size"},
                         "encoder_fingerprint": enc_fp, "reinhard": rcfg}}
        store = FeatureStore(cfg["features_root"], features_encoder, f"{cfg['dataset']}_seed{seed}", fp)
        wanted = set(params) - store.done_ids()
        print(f"[seed {seed}] {len(params)} Group B tiles, {len(params) - len(wanted)} already done", flush=True)
        t0, n_done = time.perf_counter(), 0
        if wanted:
            loader = DataLoader(_Tiles(wanted, params, encoder.transform), batch_size=enc_cfg["batch_size"],
                                num_workers=args.num_workers, pin_memory=device.type == "cuda")
            buf_ids, buf_x = [], []
            for ids, xb in loader:
                f = encoder(xb.to(device, non_blocking=True))
                buf_ids.extend(ids)
                buf_x.append(f.cpu().numpy())
                n_done += len(ids)
                if len(buf_ids) >= args.chunk_size:
                    store.write_chunk(buf_ids, np.concatenate(buf_x))
                    buf_ids, buf_x = [], []
                    print(f"[seed {seed}] {n_done}/{len(wanted)} tiles, "
                          f"{n_done / (time.perf_counter() - t0):.1f} tiles/s", flush=True)
            if buf_ids:
                store.write_chunk(buf_ids, np.concatenate(buf_x))
            if n_done != len(wanted):
                raise SystemExit(f"[seed {seed}] encoded {n_done} of {len(wanted)} tiles")
        assert set(params) <= store.done_ids()
        log["seeds"][seed] = {"tiles": len(params), "encoded_now": n_done,
                              "seconds": round(time.perf_counter() - t0, 1), "fingerprint": fp["hash"]}
        write_json(run_dir / "encode_log.json", log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
