"""Replication check: re-extract N tiles from scratch and compare with stored features (level 3).

Writes results/<run_id>/ (configs, run.json) and sanity_<encoder>.csv with, per tile, the L2 norm of the stored feature,
the first three dimensions and the cosine similarity to a fresh extraction. Expected: cosine ≈ 1
(fp16 GPU kernels are not bit-exact, so allow ~1e-3) and norms matching REPRODUCE.md.

    python scripts/check_features.py --encoder configs/encoders/resnet50.yaml \
        --tiles results/m1_pathorob_subset/subset_tiles.csv --n 10 --run-id m1_check_resnet50
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import yaml

from refusal.data.pathorob import iter_tiles
from refusal.encoders import build_encoder
from refusal.features import FeatureStore
from refusal.runinfo import config_fingerprint, start_run, write_json


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--encoder", required=True)
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    ap.add_argument("--tiles", required=True)
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--features-root", default="features")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--min-cosine", type=float, default=0.999)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    args = ap.parse_args(argv)

    enc_cfg = yaml.safe_load(Path(args.encoder).read_text(encoding="utf-8"))
    data_cfg = yaml.safe_load(Path(args.data_config).read_text(encoding="utf-8"))
    tiles = pd.read_csv(args.tiles, dtype=str).sort_values("tile_id").head(args.n)
    dataset = tiles.dataset.iloc[0]
    ids = tiles.tile_id.tolist()

    out_dir = start_run(args.run_id, {"encoder": enc_cfg, "run": vars(args)})
    store = FeatureStore(args.features_root, enc_cfg["name"], dataset)  # read-only
    fp_file = store.dir / "fingerprint.json"
    stored_fp = yaml.safe_load(fp_file.read_text(encoding="utf-8"))["hash"] if fp_file.is_file() else None
    if stored_fp != config_fingerprint(enc_cfg):
        raise SystemExit(f"stored features were made with config {stored_fp}, not {config_fingerprint(enc_cfg)}")
    _, stored = store.load(ids)
    enc = build_encoder(enc_cfg, args.device)
    imgs = dict(iter_tiles(data_cfg["root"], dataset, set(ids)))
    x = torch.stack([enc.transform(imgs[t]) for t in ids]).to(args.device)
    fresh = enc(x).cpu().numpy()

    cos = (stored * fresh).sum(1) / (np.linalg.norm(stored, axis=1) * np.linalg.norm(fresh, axis=1))
    out = pd.DataFrame({"tile_id": ids, "norm": np.linalg.norm(stored, axis=1).round(3),
                        "f0": stored[:, 0].round(4), "f1": stored[:, 1].round(4), "f2": stored[:, 2].round(4),
                        "cosine_fresh": cos.round(6)})
    out.to_csv(out_dir / f"sanity_{enc_cfg['name']}.csv", index=False)
    write_json(out_dir / "check.json", {"device": args.device, "min_cosine": float(cos.min()),
                                        "required": args.min_cosine, "passed": bool(cos.min() >= args.min_cosine)})
    print(out.to_string(index=False))
    print(f"min cosine {cos.min():.6f} (required >= {args.min_cosine})")
    return 0 if cos.min() >= args.min_cosine else 1


if __name__ == "__main__":
    sys.exit(main())
