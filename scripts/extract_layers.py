"""Intermediate-layer embeddings for layer consensus (methodology v2.14 §15c, `c_r1r3_lcs`; V1). Three modes:

1. extract (GPU; default): one pass of the frozen study encoder over every PathoROB-TCGA tile, storing the three
   pre-registered layer embeddings (``refusal.layer_features``) and re-making the study embedding in the same pass,
   which is compared with the cached study features (cosine ~ 1). About 2 / 70 / 35 / 30 min on an RTX 3050 Ti for
   ResNet-50 / CONCHv1.5 / UNI2-h / Virchow2; 3.0 GB in total (float16).
2. --adopt DIR (CPU): reuse embeddings already made by the exploration round X2 (explore/results/lcs/, same code) ONLY
   if their record matches: the same encoder config (fingerprint of configs/encoders/<encoder>.yaml), the same layers
   and dimensions, every tile of the tile set, and a same-pass study embedding with cosine >= 0.9999 to the cached
   study features. The files are copied (the exploration copy is left untouched).
3. --check N (GPU): re-extract N random tiles (--seed) from scratch and compare every layer with the stored file
   (cosine >= --min-cosine), the replication check for the stored layer embeddings (replication level 3).

Writes features/layers/<encoder>/tcga/<layer>.npy + fingerprint.json (git-ignored), and results/<run_id>/ (configs,
run.json, layers.json).

    python scripts/extract_layers.py --encoder conch_v15 --run-id vault_layers_conch_v15
    python scripts/extract_layers.py --encoder conch_v15 --adopt explore/results/lcs --run-id vault_layers_conch_v15
    python scripts/extract_layers.py --encoder conch_v15 --check 200 --run-id vault_layers_check_conch_v15
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.data.pathorob import iter_tiles, load_tile_metadata
from refusal.features import FeatureStore
from refusal.layer_features import (LAYERS, file_sha256, layer_dims, layer_dir, layer_name, layer_names,
                                    tile_ids_sha256, verify_fingerprint)
from refusal.runinfo import config_fingerprint, start_run, write_json


def _cos_rows(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    return (a * b).sum(1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))


def write_fingerprint(encoder: str, enc_cfg: dict, tile_ids: list[str], cos_min: float, cos_median: float,
                      source: str) -> dict:
    d = layer_dir(encoder)
    fp = {"encoder": encoder, "encoder_config_hash": config_fingerprint(enc_cfg),
          "layers": {layer_name(encoder, i): int(i) for i in LAYERS[encoder]}, "dims": layer_dims(encoder),
          "n_tiles": len(tile_ids), "tile_ids_sha256": tile_ids_sha256(tile_ids), "dtype": "float16",
          "study_embedding_vs_cached_cosine_min": cos_min, "study_embedding_vs_cached_cosine_median": cos_median,
          "files_sha256": {n: file_sha256(d / f"{n}.npy") for n in layer_names(encoder)}, "source": source}
    (d / "fingerprint.json").write_text(json.dumps(fp, indent=2), encoding="utf-8")
    return fp


def adopt(encoder: str, enc_cfg: dict, meta: pd.DataFrame, src: Path) -> dict:
    """Copy the X2 layer embeddings if their record matches the pinned encoder, the layers and the tile set."""
    rec = json.loads((src / f"encode_{encoder}.json").read_text(encoding="utf-8"))
    assert config_fingerprint(rec["encoder_config"]) == config_fingerprint(enc_cfg), "other encoder config"
    assert rec["layers"] == layer_dims(encoder), f"other layers {rec['layers']}"
    assert rec["n_tiles"] == len(meta), "other tile count"
    assert rec["study_embedding_vs_cached_cosine_min"] >= 0.9999, "same-pass study embedding differs from the cache"
    d = layer_dir(encoder)
    d.mkdir(parents=True, exist_ok=True)
    for n in layer_names(encoder):
        x = np.load(src / "features" / encoder / f"{n}.npy", mmap_mode="r")
        assert x.shape == (len(meta), layer_dims(encoder)[n]) and x.dtype == np.float16
        shutil.copyfile(src / "features" / encoder / f"{n}.npy", d / f"{n}.npy")
    # the X2 record holds the cosine of every tile (tiles in tile_id order, the order of the cached study features)
    return write_fingerprint(encoder, enc_cfg, meta.tile_id.tolist(), rec["study_embedding_vs_cached_cosine_min"],
                             rec["study_embedding_vs_cached_cosine_median"],
                             f"adopted from {src.as_posix()} (exploration X2, commit {rec.get('commit')})")


def extract(encoder: str, enc_cfg: dict, data_cfg: dict, meta: pd.DataFrame, num_workers: int) -> dict:
    import torch
    from torch.utils.data import DataLoader, IterableDataset, get_worker_info
    from refusal.layer_features import build_layer_runner

    class Tiles(IterableDataset):
        def __init__(self, root, transform):
            self.root, self.transform = root, transform

        def __iter__(self):
            info = get_worker_info()
            w, n = (info.id, info.num_workers) if info else (0, 1)
            for tid, img in iter_tiles(self.root, "tcga", None, worker=w, n_workers=n):
                yield tid, self.transform(img)

    torch.manual_seed(0)
    torch.backends.cudnn.benchmark = False
    pos = pd.Series(np.arange(len(meta)), index=meta.tile_id)
    enc, run = build_layer_runner(encoder, enc_cfg, "cuda")
    final, feats = None, {}
    seen = np.zeros(len(meta), bool)
    loader = DataLoader(Tiles(data_cfg["root"], enc.transform), batch_size=int(enc_cfg.get("batch_size", 16)),
                        num_workers=num_workers)
    t0 = time.time()
    for ids, x in loader:
        f, layers = run(x.cuda())
        r = pos.loc[list(ids)].to_numpy()
        if final is None:
            final = np.zeros((len(meta), f.shape[1]), dtype=np.float32)
        final[r] = f.cpu().numpy()
        for k, v in layers.items():
            if k not in feats:
                feats[k] = np.zeros((len(meta), v.shape[1]), dtype=np.float16)
            feats[k][r] = v.cpu().numpy()
        seen[r] = True
        if seen.sum() % 2000 < len(ids):
            print(f"{seen.sum()}/{len(meta)} tiles, {seen.sum() / (time.time() - t0):.1f} tiles/s", flush=True)
    assert seen.all(), "some tiles were not found"
    d = layer_dir(encoder)
    d.mkdir(parents=True, exist_ok=True)
    for k, v in feats.items():
        assert np.isfinite(v).all(), f"{k}: non-finite values"
        np.save(d / f"{k}.npy", v)
    ids, cached = FeatureStore("features", encoder, "tcga").load(meta.tile_id.tolist())
    assert ids == meta.tile_id.tolist()
    cos = _cos_rows(final, cached)
    fp = write_fingerprint(encoder, enc_cfg, meta.tile_id.tolist(), float(cos.min()), float(np.median(cos)),
                           "extracted by scripts/extract_layers.py")
    return {**fp, "seconds": round(time.time() - t0, 1),
            "peak_vram_mib": round(torch.cuda.max_memory_reserved() / 2**20)}


def check(encoder: str, enc_cfg: dict, data_cfg: dict, meta: pd.DataFrame, n: int, seed: int,
          min_cosine: float) -> dict:
    import torch
    from refusal.layer_features import build_layer_runner, load_layer
    verify_fingerprint(encoder, enc_cfg, meta.tile_id.tolist())
    pick = np.sort(np.random.default_rng(seed).choice(len(meta), size=n, replace=False))
    ids = meta.tile_id.to_numpy()[pick].tolist()
    enc, run = build_layer_runner(encoder, enc_cfg, "cuda")
    imgs = dict(iter_tiles(data_cfg["root"], "tcga", set(ids)))
    fresh: dict[str, list] = {}
    bs = int(enc_cfg.get("batch_size", 16))
    for b in range(0, n, bs):
        x = torch.stack([enc.transform(imgs[t]) for t in ids[b:b + bs]]).cuda()
        _, layers = run(x)
        for k, v in layers.items():
            fresh.setdefault(k, []).append(v.cpu().numpy())
    out = {}
    for k in layer_names(encoder):
        stored = load_layer(encoder, k, len(meta))[pick].astype(np.float32)
        cos = _cos_rows(np.concatenate(fresh[k]), stored)
        out[k] = {"min_cosine": float(cos.min()), "median_cosine": float(np.median(cos))}
    ok = all(v["min_cosine"] >= min_cosine for v in out.values())
    return {"n_tiles_checked": n, "seed": seed, "required": min_cosine, "layers": out, "passed": ok}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--encoder", required=True, choices=sorted(LAYERS))
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    ap.add_argument("--run-id", required=True)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--adopt", help="reuse matching X2 layer embeddings from this folder (CPU)")
    mode.add_argument("--check", type=int, help="re-extract this many random tiles and compare (GPU)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--min-cosine", type=float, default=0.999)
    ap.add_argument("--num-workers", type=int, default=4)
    args = ap.parse_args(argv)
    enc_cfg = yaml.safe_load(Path(f"configs/encoders/{args.encoder}.yaml").read_text(encoding="utf-8"))
    data_cfg = yaml.safe_load(Path(args.data_config).read_text(encoding="utf-8"))
    out = start_run(args.run_id, {"encoder": enc_cfg, "run": vars(args)})
    meta = load_tile_metadata(data_cfg["root"], "tcga").sort_values("tile_id", kind="mergesort").reset_index(drop=True)
    if args.adopt:
        info = adopt(args.encoder, enc_cfg, meta, Path(args.adopt))
        verify_fingerprint(args.encoder, enc_cfg, meta.tile_id.tolist())
    elif args.check:
        info = check(args.encoder, enc_cfg, data_cfg, meta, args.check, args.seed, args.min_cosine)
    else:
        info = extract(args.encoder, enc_cfg, data_cfg, meta, args.num_workers)
        verify_fingerprint(args.encoder, enc_cfg, meta.tile_id.tolist())
    write_json(out / "layers.json", info)
    print(json.dumps(info, indent=1))
    return 0 if info.get("passed", True) else 1


if __name__ == "__main__":
    sys.exit(main())
