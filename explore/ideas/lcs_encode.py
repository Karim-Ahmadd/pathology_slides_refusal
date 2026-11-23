"""EXPLORATION X2 idea - layer consensus (LCS), GPU part. NOT a study result.

One pass of a frozen study encoder (its study config in configs/encoders/, unchanged) over every PathoROB-TCGA tile,
storing intermediate-layer embeddings next to the study embedding:
- ViTs (CONCHv1.5 trunk, UNI2-h, Virchow2): output of blocks at about 1/3, 1/2 and 3/4 depth, passed through the
  model's final LayerNorm; embedding = concat(CLS token, mean of the patch tokens) (register tokens skipped).
- ResNet-50 (study embedding = pooled layer3): average-pooled layer1, layer2 and layer4.
The study embedding is recomputed in the same pass and compared with the cached study features (replication check:
cosine ~ 1).

Writes explore/results/lcs/features/<encoder>/<layer>.npy (git-ignored, float16, tiles in tile_id order) and
explore/results/lcs/encode_<encoder>.json.

    docker run --rm --gpus all --ipc=host --env-file .env -e HF_TOKEN -v "$R:/workspace" -w /workspace \
        pathorefusal-explore:x1 python explore/ideas/lcs_encode.py --encoder conch_v15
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sandbox  # noqa: E402
from refusal.data.pathorob import iter_tiles  # noqa: E402

OUT = sandbox.RESULTS / "lcs"
# 0-based block indices (about 1/3, 1/2, 3/4 depth); ResNet-50: timm features_only indices (1 = layer1, ...)
LAYERS = {"conch_v15": (7, 11, 17), "uni2_h": (7, 11, 17), "virchow2": (10, 15, 23), "resnet50": (1, 2, 4)}


def layer_name(encoder: str, i: int) -> str:
    return f"layer{i}" if encoder == "resnet50" else f"block{i + 1}"


class Tiles(IterableDataset):
    def __init__(self, root, transform):
        self.root, self.transform = root, transform

    def __iter__(self):
        info = get_worker_info()
        w, n = (info.id, info.num_workers) if info else (0, 1)
        for tid, img in iter_tiles(self.root, "tcga", None, worker=w, n_workers=n):
            yield tid, self.transform(img)


def vit_of(encoder: str, model: torch.nn.Module) -> torch.nn.Module:
    return {"conch_v15": lambda m: m.trunk, "uni2_h": lambda m: m, "virchow2": lambda m: m.vit}[encoder](model)


def build(encoder: str, cfg: dict):
    """(Encoder, run(x) -> (study embedding, {layer: embedding}))."""
    from refusal.encoders import build_encoder
    if encoder == "resnet50":
        enc = build_encoder({**cfg, "out_indices": [1, 2, 3, 4]}, "cuda")
        trunk = enc.model.trunk
        assert trunk.feature_info.channels() == [256, 512, 1024, 2048]

        @torch.no_grad()
        def run(x):
            with torch.autocast("cuda", dtype=enc.dtype):
                fs = [f.float().mean((2, 3)) for f in trunk(x)]                # pooled layer1..layer4
            return fs[2], {layer_name(encoder, i): fs[i - 1] for i in LAYERS[encoder]}
        return enc, run
    enc = build_encoder(cfg, "cuda")
    vit = vit_of(encoder, enc.model)
    npt = vit.num_prefix_tokens
    store: dict[int, torch.Tensor] = {}
    for i in LAYERS[encoder]:
        vit.blocks[i].register_forward_hook(lambda m, inp, out, i=i: store.__setitem__(i, out))

    @torch.no_grad()
    def run(x):
        store.clear()
        final = enc(x)
        layers = {}
        for i in LAYERS[encoder]:
            with torch.autocast("cuda", dtype=enc.dtype, enabled=not enc.half_weights):
                t = vit.norm(store[i]).float()
            layers[layer_name(encoder, i)] = torch.cat([t[:, 0], t[:, npt:].mean(1)], dim=-1)
        return final, layers
    return enc, run


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--encoder", required=True, choices=sorted(LAYERS))
    ap.add_argument("--num-workers", type=int, default=4)
    args = ap.parse_args()
    torch.manual_seed(0)
    torch.backends.cudnn.benchmark = False
    cfg = yaml.safe_load(Path(f"configs/encoders/{args.encoder}.yaml").read_text(encoding="utf-8"))
    data_cfg = yaml.safe_load(Path("configs/data_pathorob.yaml").read_text(encoding="utf-8"))
    meta = sandbox.load_meta()
    pos = pd.Series(np.arange(len(meta)), index=meta.tile_id)
    enc, run = build(args.encoder, cfg)
    out = OUT / "features" / args.encoder
    out.mkdir(parents=True, exist_ok=True)
    final = None
    feats: dict[str, np.ndarray] = {}
    seen = np.zeros(len(meta), bool)
    loader = DataLoader(Tiles(data_cfg["root"], enc.transform), batch_size=int(cfg.get("batch_size", 16)),
                        num_workers=args.num_workers)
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
    secs = time.time() - t0
    for k, v in feats.items():
        assert np.isfinite(v).all(), f"{k}: non-finite values"
        np.save(out / f"{k}.npy", v)
    from refusal.features import FeatureStore
    ids, cached = FeatureStore("features", args.encoder, "tcga").load(meta.tile_id.tolist())
    assert ids == meta.tile_id.tolist()
    a = final / np.linalg.norm(final, axis=1, keepdims=True)
    c = cached / np.linalg.norm(cached, axis=1, keepdims=True)
    cos = np.sum(a * c, axis=1)
    sandbox.write_run(OUT / f"encode_{args.encoder}.json", {
        "encoder": args.encoder, "encoder_config": cfg, "layers": {k: int(v.shape[1]) for k, v in feats.items()},
        "n_tiles": len(meta), "seconds": round(secs, 1), "tiles_per_s": round(len(meta) / secs, 1),
        "study_embedding_vs_cached_cosine_min": float(cos.min()),
        "study_embedding_vs_cached_cosine_median": float(np.median(cos)),
        "peak_vram_mib": round(torch.cuda.max_memory_reserved() / 2**20)})
    print(f"done {secs:.0f} s; study embedding vs cached cosine min {cos.min():.7f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
