"""EXPLORATION idea 2 - image-text cross-check (ITC), GPU part. NOT a study result.

Text encoder used: QuiltNet-B-32 (wisdomik/QuiltNet-B-32, MIT licence, NOT gated, open_clip ViT-B/32, 605 MB),
pinned to revision REVISION. Feasibility (docs/exploration.md idea 2) - see explore/X1_summary.md: CONCH v1
(MahmoodLab/CONCH) and TITAN (MahmoodLab/TITAN) are reachable with the project token but are new gated models for this
project (rule 6: ask first), and CONCHv1.5 (study encoder) ships no text tower; so ITC uses the ungated QuiltNet.

Encodes every PathoROB-TCGA tile with QuiltNet's frozen image tower (224 px, its own CLIP preprocessing) and the
diagnosis prompts with its text tower. Writes explore/results/itc/features/{image.npy (float16, tiles in tile_id order),
text.npy} (git-ignored) and explore/results/itc/{prompts.json, encode.json}.

    docker run --rm --gpus all --ipc=host -v "$R:/workspace" -w /workspace pathorefusal-explore:x1 \
        python explore/ideas/itc_encode.py
"""
from __future__ import annotations

import hashlib
import json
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

REPO = "wisdomik/QuiltNet-B-32"
REVISION = "8ce77289ce35a90b2f1db1137dfa4bc2df175e33"
WEIGHTS_SHA256 = "e88815d05f50493a54fc2bab7ccf54075d24339d7b217e6f173c0c158ace92e7"   # open_clip_pytorch_model.bin
OUT = sandbox.RESULTS / "itc"
TEMPLATES = ["an H&E image of {}.", "a histopathology image of {}.", "H&E stained tissue showing {}.",
             "a pathology slide of {}.", "{}."]


def class_names() -> dict[str, str]:
    d = yaml.safe_load(Path("configs/diagnoses_tcga.yaml").read_text(encoding="utf-8"))["diagnoses"]
    return {k: k.replace("_", " ").lower() for k in d}


def load_model():
    import open_clip
    from huggingface_hub import hf_hub_download
    cfg = json.loads(Path(hf_hub_download(REPO, "open_clip_config.json", revision=REVISION)).read_text())
    wpath = hf_hub_download(REPO, "open_clip_pytorch_model.bin", revision=REVISION)
    model = open_clip.model.CLIP(**cfg["model_cfg"])
    state = torch.load(wpath, map_location="cpu", weights_only=True)
    model.load_state_dict(state, strict=True)
    model.eval().requires_grad_(False)                                   # frozen (CLAUDE.md rule 3)
    pre = open_clip.transform.image_transform(cfg["model_cfg"]["vision_cfg"]["image_size"], is_train=False,
                                              mean=cfg["preprocess_cfg"]["mean"], std=cfg["preprocess_cfg"]["std"])
    sha = hashlib.sha256(Path(wpath).read_bytes()).hexdigest()
    assert sha == WEIGHTS_SHA256, "QuiltNet weights differ from the pinned file"
    return model, pre, open_clip.get_tokenizer("ViT-B-32"), sha


class Tiles(IterableDataset):
    def __init__(self, root, transform):
        self.root, self.transform = root, transform

    def __iter__(self):
        info = get_worker_info()
        w, n = (info.id, info.num_workers) if info else (0, 1)
        for tid, img in iter_tiles(self.root, "tcga", None, worker=w, n_workers=n):
            yield tid, self.transform(img)


def main() -> int:
    torch.manual_seed(0)
    data_cfg = yaml.safe_load(Path("configs/data_pathorob.yaml").read_text(encoding="utf-8"))
    model, pre, tok, sha = load_model()
    model = model.cuda()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "features").mkdir(exist_ok=True)
    names = class_names()
    with torch.no_grad():
        text = []
        for key, nm in names.items():
            t = model.encode_text(tok([tp.format(nm) for tp in TEMPLATES]).cuda()).float()
            t = torch.nn.functional.normalize(t, dim=-1).mean(0)
            text.append(torch.nn.functional.normalize(t, dim=0).cpu().numpy())
    np.save(OUT / "features" / "text.npy", np.stack(text))
    (OUT / "prompts.json").write_text(json.dumps({"labels": list(names), "names": names, "templates": TEMPLATES},
                                                 indent=2), encoding="utf-8")
    meta = sandbox.load_meta()
    pos = pd.Series(np.arange(len(meta)), index=meta.tile_id)
    feats = np.zeros((len(meta), model.visual.output_dim), dtype=np.float16)
    seen = np.zeros(len(meta), bool)
    t0 = time.time()
    loader = DataLoader(Tiles(data_cfg["root"], pre), batch_size=128, num_workers=4)
    with torch.no_grad(), torch.autocast("cuda", dtype=torch.float16):
        for ids, x in loader:
            f = model.encode_image(x.cuda()).float().cpu().numpy()
            r = pos.loc[list(ids)].to_numpy()
            feats[r] = f
            seen[r] = True
            if seen.sum() % 5120 < len(ids):
                print(f"{seen.sum()}/{len(meta)} tiles, {seen.sum() / (time.time() - t0):.0f} tiles/s", flush=True)
    assert seen.all()
    np.save(OUT / "features" / "image.npy", feats)
    sandbox.write_run(OUT / "encode.json", {"repo": REPO, "revision": REVISION, "weights_sha256": sha,
                                            "licence": "MIT", "gated": False, "n_tiles": len(meta),
                                            "seconds": round(time.time() - t0, 1), "dtype": "float16 autocast",
                                            "image": "open_clip image_transform (224, its CLIP mean/std)"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
