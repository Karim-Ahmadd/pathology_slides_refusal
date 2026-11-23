"""EXPLORATION idea 4 - stain stability (SST), GPU part. NOT a study result.

Re-encodes a fixed subset of tiles (N_TILES per patient, seed 0) with the frozen CONCHv1.5 encoder (study config
configs/encoders/conch_v15.yaml, unchanged) under fixed small H&E colour perturbations in HED space
(x_c' = a_c * x_c + b_c per stain channel c in {H, E, D}; Tellez et al. 2018 style). Perturbation 0 is the identity
(same pipeline, so the unperturbed reference has the same numerics), and is also compared with the cached study
features (replication check: cosine ~ 1).

Writes explore/results/sst/features/p<k>.npy (git-ignored, float16, rows = subset tiles in subset.csv order),
explore/results/sst/subset.csv, perturbations.json, encode.json.

    docker run --rm --gpus all --env-file .env -e HF_TOKEN -v "$R:/workspace" -w /workspace pathorefusal:0.3.0 \
        python explore/ideas/sst_encode.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import yaml
from PIL import Image
from torch.utils.data import DataLoader, IterableDataset, get_worker_info

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sandbox  # noqa: E402
from refusal.data.pathorob import iter_tiles  # noqa: E402

N_TILES = 8
N_PERT = 4                      # + identity
PERT_SEED = 2026
A_RANGE, B_RANGE = 0.08, 0.03   # "small": a in [0.92, 1.08], b in [-0.03, 0.03]
OUT = sandbox.RESULTS / "sst"

# skimage.color HED (Ruifrok & Johnston), implemented here (skimage is not in the image)
RGB_FROM_HED = np.array([[0.65, 0.70, 0.29], [0.07, 0.99, 0.11], [0.27, 0.57, 0.78]])
RGB_FROM_HED[2] = np.cross(RGB_FROM_HED[0], RGB_FROM_HED[1])          # as skimage
HED_FROM_RGB = np.linalg.inv(RGB_FROM_HED)
LOG_ADJ = np.log(1e-6)


def perturbations() -> list[dict]:
    rng = np.random.default_rng(PERT_SEED)
    ps = [{"a": [1.0, 1.0, 1.0], "b": [0.0, 0.0, 0.0]}]
    for _ in range(N_PERT):
        ps.append({"a": (1 + rng.uniform(-A_RANGE, A_RANGE, 3)).round(4).tolist(),
                   "b": rng.uniform(-B_RANGE, B_RANGE, 3).round(4).tolist()})
    return ps


def hed_perturb(img: Image.Image, a, b) -> Image.Image:
    if np.allclose(a, 1) and np.allclose(b, 0):
        return img
    rgb = np.maximum(np.asarray(img, dtype=np.float64) / 255.0, 1e-6)
    hed = np.maximum((np.log(rgb) / LOG_ADJ) @ HED_FROM_RGB, 0)
    hed = hed * np.asarray(a) + np.asarray(b)
    out = np.clip(np.exp(-(hed * -LOG_ADJ) @ RGB_FROM_HED), 0, 1)
    return Image.fromarray((out * 255 + 0.5).astype(np.uint8))


def subset(meta: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    rows = []
    for pid, g in meta.groupby("patient_id", sort=True):
        ids = np.sort(g.tile_id.to_numpy())
        rows += [(pid, t) for t in np.sort(rng.choice(ids, size=N_TILES, replace=False))]
    return pd.DataFrame(rows, columns=["patient_id", "tile_id"])


class Tiles(IterableDataset):
    def __init__(self, root, wanted, transform, perts):
        self.root, self.wanted, self.transform, self.perts = root, wanted, transform, perts

    def __iter__(self):
        info = get_worker_info()
        w, n = (info.id, info.num_workers) if info else (0, 1)
        for tid, img in iter_tiles(self.root, "tcga", self.wanted, worker=w, n_workers=n):
            yield tid, torch.stack([self.transform(hed_perturb(img, p["a"], p["b"])) for p in self.perts])


def main() -> int:
    torch.manual_seed(0)
    torch.backends.cudnn.benchmark = False
    from refusal.encoders import build_encoder
    from refusal.features import FeatureStore
    cfg = yaml.safe_load(Path("configs/encoders/conch_v15.yaml").read_text(encoding="utf-8"))
    data_cfg = yaml.safe_load(Path("configs/data_pathorob.yaml").read_text(encoding="utf-8"))
    meta = sandbox.load_meta()
    sub = subset(meta)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "features").mkdir(exist_ok=True)
    sub.to_csv(OUT / "subset.csv", index=False, lineterminator="\n")
    perts = perturbations()
    (OUT / "perturbations.json").write_text(json.dumps({"seed": PERT_SEED, "a_range": A_RANGE, "b_range": B_RANGE,
                                                       "perturbations": perts}, indent=2), encoding="utf-8")
    enc = build_encoder(cfg, "cuda")
    pos = pd.Series(np.arange(len(sub)), index=sub.tile_id)
    feats = np.zeros((len(perts), len(sub), enc.dim), dtype=np.float16)
    seen = np.zeros(len(sub), bool)
    loader = DataLoader(Tiles(data_cfg["root"], set(sub.tile_id), enc.transform, perts), batch_size=2, num_workers=4)
    t0 = time.time()
    for ids, x in loader:
        b, p = x.shape[:2]
        f = enc(x.view(b * p, *x.shape[2:]).cuda()).view(b, p, -1).cpu().numpy()
        r = pos.loc[list(ids)].to_numpy()
        feats[:, r] = f.transpose(1, 0, 2)
        seen[r] = True
        if seen.sum() % 1000 < b:
            print(f"{seen.sum()}/{len(sub)} tiles, {seen.sum() / (time.time() - t0):.1f} tiles/s", flush=True)
    assert seen.all(), "some subset tiles were not found"
    for k in range(len(perts)):
        np.save(OUT / "features" / f"p{k}.npy", feats[k])
    ids, cached = FeatureStore("features", "conch_v15", "tcga").load(sub.tile_id.tolist())
    a = feats[0].astype(np.float32)
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    c = cached / np.linalg.norm(cached, axis=1, keepdims=True)
    cos = np.sum(a * c, axis=1)
    pc = [float(np.median(np.sum(a * (f := feats[k].astype(np.float32) / np.linalg.norm(feats[k].astype(np.float32),
                                                                                           axis=1, keepdims=True)), 1)))
          for k in range(1, len(perts))]
    sandbox.write_run(OUT / "encode.json", {
        "encoder_config": cfg, "n_tiles": len(sub), "n_tiles_per_patient": N_TILES, "perturbations": len(perts),
        "seconds": round(time.time() - t0, 1), "identity_vs_cached_cosine_min": float(cos.min()),
        "identity_vs_cached_cosine_median": float(np.median(cos)), "median_cosine_identity_vs_perturbation": pc})
    print("identity vs cached cosine min / median", cos.min(), np.median(cos), "perturbation cosines", pc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
