"""M5 Track T: TITAN slide embeddings from CONCHv1.5 patch features (methodology §17 Track T, v2.17 amendment).

Runs on the rented machine in the TITAN environment (cloud/jobs/titan.lock.txt: transformers 4.46.0 as the TITAN model
card), never on test labels. Per slide, from the release features (feature_source = release, pinned revision) or our
own TRIDENT extraction (feature_source = own):
- the final slide embedding (TITAN ``encode_slide_from_patch_features``, 768-d, no projection);
- for EVERY block i = 0..L-1 of the slide encoder, the block output passed through the final norm and pooled three
  ways (CLS token, mean of the tissue tokens, the contrastive attentional pooler). §17 fixes the blocks
  round(L/3)-1, round(L/2)-1, round(3L/4)-1 and "each passed through the final norm"; with L = 6 the last index is a
  rounding tie (4.5) and the pooling is not stated, so all blocks and poolings are stored and the PI fixes the
  choice before any Track T analysis (no rerun needed). For the last block, attentional pooling = the final embedding
  (asserted).
Checks (written to out/track_t/):
- agreement (v2.18, descriptive, not pass/fail): cosine of our final embedding vs the official
  TCGA_TITAN_features.pkl, every slide in both (median and range). The pass/fail code check is
  scripts/m5_titan_code_check.py (official patch features -> official embedding);
- equivalence (v2.17): for the check slides, own vs release features: coordinate overlap, median patch cosine over
  matched coordinates, TITAN cosine (deciding test >= 0.99).

    python scripts/m5_track_t.py --slides SLIDES.csv --release-dir DIR --own-dir DIR --pkl PKL --out out/track_t
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pickle
import sys
import time
from pathlib import Path

import h5py
import numpy as np
import pandas as pd
import torch

TITAN_REPO, TITAN_REV = "MahmoodLab/TITAN", "dac6773d9961cfc75503440676ff157a2c6e8d2e"
POOLS = ("cls", "mean", "attnpool")


def load_h5(path: Path) -> tuple[np.ndarray, np.ndarray, int]:
    """(features (N, D), coords (N, 2), patch_size_level0). Some files store a leading batch axis (1, N, D)."""
    with h5py.File(path, "r") as f:
        feats, coords = f["features"][:], f["coords"][:]
        ps0 = int(f["coords"].attrs["patch_size_level0"])
    feats, coords = feats.reshape(-1, feats.shape[-1]), coords.reshape(-1, 2)
    assert len(feats) == len(coords), (feats.shape, coords.shape)
    return feats, coords, ps0


def pin_main_ref(repo: str, rev: str) -> None:
    """TITAN's own code loads its tokenizer as from_pretrained("MahmoodLab/TITAN") WITHOUT a revision. Offline
    (HF_HUB_OFFLINE=1) that resolves through the cache's refs/main; pointing it at the pinned commit makes every
    unpinned lookup use the pinned snapshot (nothing unpinned is ever fetched)."""
    from huggingface_hub import constants
    snap = Path(constants.HF_HUB_CACHE) / f"models--{repo.replace('/', '--')}"
    assert (snap / "snapshots" / rev).is_dir(), f"pinned snapshot {rev} of {repo} not in the cache"
    (snap / "refs").mkdir(exist_ok=True)
    (snap / "refs" / "main").write_text(rev)


def build_titan(device: str):
    from transformers import AutoModel
    pin_main_ref(TITAN_REPO, TITAN_REV)
    model = AutoModel.from_pretrained(TITAN_REPO, revision=TITAN_REV, trust_remote_code=True)
    return model.eval().requires_grad_(False).to(device)          # frozen (CLAUDE.md rule 3)


@torch.inference_mode()
def titan_outputs(model, feats: np.ndarray, coords: np.ndarray, ps0: int, device: str) -> tuple[np.ndarray, np.ndarray]:
    """(final 768, layers (L, 3, 768)) for one slide, fp16 autocast as on the TITAN model card."""
    ve = model.vision_encoder
    blocks = ve.blocks.modules_list
    store: dict[int, torch.Tensor] = {}
    hooks = [b.register_forward_hook(lambda m, i, o, k=k: store.__setitem__(k, o)) for k, b in enumerate(blocks)]
    try:
        f = torch.from_numpy(feats).float().unsqueeze(0).to(device)
        c = torch.from_numpy(coords).long().unsqueeze(0).to(device)
        with torch.autocast("cuda", torch.float16, enabled=device.startswith("cuda")):
            final = model.encode_slide_from_patch_features(f, c, ps0)
            layers = []
            for k in range(len(blocks)):
                x = ve.norm(store[k])                       # (1, 1 + tissue tokens, 768); background tokens dropped
                pooled = ve.forward_attn_pool(x)[0]         # contrastive pooler (as the final embedding)
                layers.append(torch.stack([x[:, 0], x[:, 1:].mean(1), pooled.reshape(1, -1)], 1)[0])
        final = final.float().reshape(-1).cpu().numpy()
        layers = torch.stack(layers).float().cpu().numpy()
    finally:
        for h in hooks:
            h.remove()
    cos_last = float(np.dot(layers[-1, 2], final) / (np.linalg.norm(layers[-1, 2]) * np.linalg.norm(final)))
    assert cos_last > 0.9999, f"last-block attentional pool differs from the final embedding (cos {cos_last})"
    return final, layers


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def patch_equivalence(own: tuple, rel: tuple) -> dict:
    """Coordinate overlap and median patch-feature cosine over matched (identical level-0) coordinates."""
    fo, co, _ = own
    fr, cr, _ = rel
    ko = {tuple(x): i for i, x in enumerate(co.tolist())}
    kr = {tuple(x): i for i, x in enumerate(cr.tolist())}
    common = sorted(set(ko) & set(kr))
    if common:
        a = fo[[ko[k] for k in common]].astype(np.float64)
        b = fr[[kr[k] for k in common]].astype(np.float64)
        cos = (a * b).sum(1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
        med = float(np.median(cos))
    else:
        med = float("nan")
    return {"n_own": len(co), "n_release": len(cr), "n_matched": len(common),
            "overlap_of_release": len(common) / max(1, len(cr)), "overlap_of_own": len(common) / max(1, len(co)),
            "median_patch_cosine": med}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slides", required=True)
    ap.add_argument("--release-dir", required=True, help="release h5 files at their repo paths (pinned revision)")
    ap.add_argument("--own-dir", required=True, help="TRIDENT features_conch_v15/ folder of our own extraction")
    ap.add_argument("--pkl", required=True, help="TCGA_TITAN_features.pkl (pinned TITAN revision)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--device", default="cuda")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    s = pd.read_csv(a.slides)
    s["stem"] = s.file_name.str.replace(r"\.svs$", "", regex=True)
    torch.manual_seed(0)
    model = build_titan(a.device)
    L = len(model.vision_encoder.blocks.modules_list)

    ref = pickle.load(open(a.pkl, "rb"))
    ref_idx = {n.lower(): i for i, n in enumerate(ref["filenames"])}

    rows, finals, layers, keys = [], [], [], []
    for r in s.itertuples():
        sources = ["release"] if r.feature_source == "release" else ["own"]
        if getattr(r, "role", "") == "equivalence_check":
            sources = ["release", "own"]
        got = {}
        for src in sources:
            p = Path(a.release_dir) / r.trident_path if src == "release" else Path(a.own_dir) / f"{r.stem}.h5"
            row = {"file_name": r.file_name, "stem": r.stem, "label": r.label, "source": src}
            if not p.is_file():
                rows.append({**row, "status": "missing_features"}); continue
            t0 = time.time()
            h = load_h5(p)
            fin, lay = titan_outputs(model, *h, a.device)
            got[src] = (h, fin)
            finals.append(fin); layers.append(lay); keys.append(f"{r.stem}|{src}")
            k = ref_idx.get(r.stem.lower())
            rows.append({**row, "status": "ok", "n_patches": len(h[1]), "patch_size_level0": h[2],
                         "features_sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                         "seconds": round(time.time() - t0, 3),
                         "official_cosine": cosine(fin, ref["embeddings"][k]) if k is not None else np.nan})
        if len(got) == 2:
            eq = {"file_name": r.file_name, "label": r.label, **patch_equivalence(got["own"][0], got["release"][0]),
                  "titan_cosine": cosine(got["own"][1], got["release"][1])}
            pd.DataFrame([eq]).to_csv(out / "equivalence.csv", mode="a", header=not (out / "equivalence.csv").exists(),
                                      index=False)
    np.savez(out / "titan.npz", keys=np.array(keys), final=np.stack(finals).astype(np.float32),
             layers=np.stack(layers).astype(np.float32), pools=np.array(POOLS), n_blocks=L)
    t = pd.DataFrame(rows)
    t.to_csv(out / "titan_slides.csv", index=False)
    summary = {"titan_revision": TITAN_REV, "n_blocks": L, "slides": len(s), "embeddings": len(keys),
               "n_ok": int((t.status == "ok").sum()) if len(t) else 0,
               "n_missing_features": int((t.status == "missing_features").sum()) if len(t) else 0}
    for src in ("release", "own"):              # v2.18: descriptive agreement with the official pkl, per source
        v = t[(t.source == src) & t.official_cosine.notna()] if "official_cosine" in t else t.iloc[:0]
        if len(v):
            summary[f"agreement_{src}"] = {"n": int(len(v)), "median": float(v.official_cosine.median()),
                                           "min": float(v.official_cosine.min()), "max": float(v.official_cosine.max())}
    if (out / "equivalence.csv").exists():
        e = pd.read_csv(out / "equivalence.csv")
        summary.update({"equivalence_n": len(e), "equivalence_min_titan_cosine": float(e.titan_cosine.min()),
                        "equivalence_pass": bool((e.titan_cosine >= 0.99).all()),
                        "equivalence_median_patch_cosine_min": float(e.median_patch_cosine.min())})
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
