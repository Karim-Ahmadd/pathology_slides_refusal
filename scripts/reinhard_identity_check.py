"""Control for the Reinhard repair (M4b review): how much does the normalisation pipeline itself move the features?

A random sample of Group B tiles (seed 0) goes through ``reinhard_normalise`` with source = target (identity mapping:
uint8 -> lαβ -> uint8 round trip of the tissue pixels) and through the real Reinhard mapping of seed 0, and is encoded
with the encoder exactly as in scripts/reinhard_encode.py. Reported: cosine of each to the stored (unnormalised)
features, and the cosine of the real Reinhard features to the stored Reinhard features of seed 0
(re-extraction check). GPU, about 1 min. Output: <stats_dir>/identity_check/ for CONCHv1.5 (M4b),
<stats_dir>/identity_check_<encoder>/ for the other encoders (v2.7).

    python scripts/reinhard_identity_check.py --config configs/m4b_stage3.yaml --n 200
    python scripts/reinhard_identity_check.py --config configs/m4b_stage3.yaml --n 200 --encoder-config configs/encoders/resnet50.yaml
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import yaml
from PIL import Image

from refusal.data.pathorob import iter_tiles, load_tile_metadata
from refusal.encoders import build_encoder
from refusal.features import FeatureStore
from refusal.repairs import reinhard_normalise
from refusal.retrieval import l2_normalise
from refusal.runinfo import start_run, write_json


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m4b_stage3.yaml")
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    ap.add_argument("--encoder-config", default="configs/encoders/conch_v15.yaml")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    data_cfg = yaml.safe_load(Path(args.data_config).read_text(encoding="utf-8"))
    enc_cfg = yaml.safe_load(Path(args.encoder_config).read_text(encoding="utf-8"))
    rh = cfg["repairs"]["reinhard"]
    out = Path(rh["stats_dir"])
    sub = "identity_check" if enc_cfg["name"] == "conch_v15" else f"identity_check_{enc_cfg['name']}"
    start_run((out / sub).relative_to("results").as_posix(),
              {"stage3": cfg, "encoder": enc_cfg, "check": vars(args)}, results_root="results")
    stats = pd.read_csv(out / "stats.csv")
    st = stats[stats.seed == 0]
    t = st[st.kind == "target_common_archive"].iloc[0]
    tm, ts = t[["mean_l", "mean_a", "mean_b"]].to_numpy(float), t[["sd_l", "sd_a", "sd_b"]].to_numpy(float)
    split = pd.read_csv(Path(cfg["splits_dir"]) / "far_seed0.csv")
    b = split[split.role == "test_unseen"].set_index("patient_id").hospital
    meta = load_tile_metadata(data_cfg["root"], cfg["dataset"])
    meta = meta[meta.patient_id.isin(b.index)]
    rng = np.random.default_rng(args.seed)
    tiles = meta.iloc[np.sort(rng.choice(len(meta), args.n, replace=False))]
    hosp = dict(zip(tiles.tile_id, tiles.patient_id.map(b)))
    torch.manual_seed(0)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    enc = build_encoder(enc_cfg, device)
    ids, ident, real = [], [], []
    for tid, img in iter_tiles(data_cfg["root"], cfg["dataset"], set(tiles.tile_id)):
        s = st[(st.kind == "source_group_b") & (st.hospital == hosp[tid])].iloc[0]
        sm, ss = s[["mean_l", "mean_a", "mean_b"]].to_numpy(float), s[["sd_l", "sd_a", "sd_b"]].to_numpy(float)
        a = np.asarray(img)
        ident.append(enc.transform(Image.fromarray(reinhard_normalise(a, tm, ts, tm, ts))))
        real.append(enc.transform(Image.fromarray(reinhard_normalise(a, sm, ss, tm, ts))))
        ids.append(tid)

    def encode(xs):
        return np.concatenate([enc(torch.stack(xs[i:i + 8]).to(device)).cpu().numpy() for i in range(0, len(xs), 8)])
    fi, fr = l2_normalise(encode(ident)), l2_normalise(encode(real))
    _, orig = FeatureStore(cfg["features_root"], enc_cfg["name"], cfg["dataset"]).load(ids)
    _, stored_r = FeatureStore(cfg["features_root"], rh["features_encoder"].format(encoder=enc_cfg["name"]),
                               f"{cfg['dataset']}_seed0").load(ids)
    orig, stored_r = l2_normalise(orig), l2_normalise(stored_r)

    def summ(c):
        return {"mean": float(c.mean()), "min": float(c.min()), "p05": float(np.percentile(c, 5))}
    res = {"n_tiles": len(ids),
           "cosine_identity_vs_original": summ((fi * orig).sum(1)),
           "cosine_reinhard_vs_original": summ((fr * orig).sum(1)),
           "cosine_reinhard_vs_stored_reinhard": summ((fr * stored_r).sum(1))}
    write_json(out / sub / "identity_check.json", res)
    print(res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
