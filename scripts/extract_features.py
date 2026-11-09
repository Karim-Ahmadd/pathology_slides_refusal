"""Extract frozen-encoder features for PathoROB tiles (fp16, resumable).

Writes features/<encoder>/<dataset>/chunk_*.npz and results/<run_id>/ with the configs, git
commit, throughput (tiles/s) and peak VRAM. Tiles already stored are skipped.

    python scripts/extract_features.py --encoder configs/encoders/resnet50.yaml \
        --tiles results/m1_pathorob_subset/subset_tiles.csv --run-id m1_extract_resnet50
    # whole dataset instead of a tile list:
    python scripts/extract_features.py --encoder configs/encoders/conch_v15.yaml --dataset tcga --run-id ...
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import yaml
from torch.utils.data import DataLoader, IterableDataset, get_worker_info

from refusal.data.pathorob import iter_tiles, load_tile_metadata
from refusal.encoders import build_encoder
from refusal.features import FeatureStore
from refusal.runinfo import config_fingerprint, start_run, write_json


class _Tiles(IterableDataset):
    def __init__(self, root, dataset, wanted, transform):
        self.root, self.dataset, self.wanted, self.transform = root, dataset, wanted, transform

    def __iter__(self):
        info = get_worker_info()
        w, n = (info.id, info.num_workers) if info else (0, 1)
        for tile_id, img in iter_tiles(self.root, self.dataset, self.wanted, worker=w, n_workers=n):
            yield tile_id, self.transform(img)


def _sync(device):
    if device.type == "cuda":
        torch.cuda.synchronize(device)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--encoder", required=True, help="configs/encoders/<name>.yaml")
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--tiles", help="CSV with tile_id and dataset columns (e.g. a saved subset)")
    src.add_argument("--dataset", help="extract every tile of this dataset")
    ap.add_argument("--features-root", default="features")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--batch-size", type=int, help="override the encoder config")
    ap.add_argument("--num-workers", type=int, default=2)
    ap.add_argument("--chunk-size", type=int, default=1024, help="tiles per saved chunk")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    args = ap.parse_args(argv)

    enc_cfg = yaml.safe_load(Path(args.encoder).read_text(encoding="utf-8"))
    data_cfg = yaml.safe_load(Path(args.data_config).read_text(encoding="utf-8"))
    if args.batch_size:
        enc_cfg["batch_size"] = args.batch_size
    torch.manual_seed(0)
    torch.backends.cudnn.benchmark = False  # deterministic algorithm choice

    if args.tiles:
        wanted_df = pd.read_csv(args.tiles, dtype=str)
    else:
        wanted_df = load_tile_metadata(data_cfg["root"], args.dataset)[["tile_id", "dataset"]]
    run_cfg = {"encoder_config": args.encoder, "tiles": args.tiles, "dataset": args.dataset,
               "batch_size": enc_cfg["batch_size"], "num_workers": args.num_workers,
               "chunk_size": args.chunk_size, "device": args.device, "seed": 0}
    out = start_run(args.run_id, {"encoder": enc_cfg, "data": data_cfg, "run": run_cfg})

    device = torch.device(args.device)
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(device)
    t0 = time.perf_counter()
    encoder = build_encoder(enc_cfg, device)
    load_s = time.perf_counter() - t0

    stats = {"encoder": enc_cfg["name"], "dim": encoder.dim, "dtype": enc_cfg.get("dtype"),
             "input_size": enc_cfg["input_size"], "batch_size": enc_cfg["batch_size"],
             "device": str(device), "model_load_s": round(load_s, 1), "datasets": {}}
    if device.type == "cuda":
        stats["gpu"] = torch.cuda.get_device_name(device)

    fingerprint = {"hash": config_fingerprint(enc_cfg),
                   "config": {k: v for k, v in enc_cfg.items() if k != "batch_size"}}
    stats["config_fingerprint"] = fingerprint["hash"]
    for dataset, group in wanted_df.groupby("dataset", sort=False):
        store = FeatureStore(args.features_root, enc_cfg["name"], dataset, fingerprint)
        wanted = set(group.tile_id) - store.done_ids()
        print(f"[{dataset}] {len(group)} tiles requested, {len(group) - len(wanted)} already done", flush=True)
        if not wanted:
            continue
        loader = DataLoader(_Tiles(data_cfg["root"], dataset, wanted, encoder.transform),
                            batch_size=enc_cfg["batch_size"], num_workers=args.num_workers,
                            pin_memory=device.type == "cuda")
        buf_ids, buf_x, n_done, model_s = [], [], 0, 0.0
        t_start = time.perf_counter()
        for ids, x in loader:
            x = x.to(device, non_blocking=True)
            _sync(device); t = time.perf_counter()
            f = encoder(x)
            _sync(device); model_s += time.perf_counter() - t
            buf_ids.extend(ids); buf_x.append(f.cpu().numpy())
            n_done += len(ids)
            if len(buf_ids) >= args.chunk_size:
                store.write_chunk(buf_ids, np.concatenate(buf_x)); buf_ids, buf_x = [], []
                print(f"[{dataset}] {n_done}/{len(wanted)} tiles, {n_done / (time.perf_counter() - t_start):.1f} tiles/s", flush=True)
        if buf_ids:
            store.write_chunk(buf_ids, np.concatenate(buf_x))
        wall = time.perf_counter() - t_start
        if n_done != len(wanted):
            raise SystemExit(f"[{dataset}] extracted {n_done} of {len(wanted)} requested tiles: some tile ids not found")
        stats["datasets"][dataset] = {
            "tiles": n_done, "wall_s": round(wall, 1), "tiles_per_s": round(n_done / wall, 1),
            "model_only_tiles_per_s": round(n_done / model_s, 1),
        }
        print(f"[{dataset}] done: {n_done} tiles in {wall:.0f} s ({n_done / wall:.1f} tiles/s end-to-end, "
              f"{n_done / model_s:.1f} tiles/s model only)", flush=True)

    if device.type == "cuda":
        stats["peak_vram_allocated_mib"] = round(torch.cuda.max_memory_allocated(device) / 2**20)
        stats["peak_vram_reserved_mib"] = round(torch.cuda.max_memory_reserved(device) / 2**20)
    write_json(out / "extract_stats.json", stats)
    print(stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
