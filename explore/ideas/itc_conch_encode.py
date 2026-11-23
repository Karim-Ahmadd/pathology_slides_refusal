"""EXPLORATION X2 - image-text cross-check with CONCH v1 (ITC-C), GPU part. NOT a study result.

CONCH v1 (MahmoodLab/CONCH, gated, CC-BY-NC-ND-4.0; PI approval X2 D3; access already granted; never redistributed),
weights pinned to REVISION and WEIGHTS_SHA256, model code github.com/mahmoodlab/CONCH@141cc09 (explore/Dockerfile.x2,
image pathorefusal-explore:x2). Frozen (CLAUDE.md rule 3), its own preprocessing (448 px, OpenAI mean / std).

One pass over every PathoROB-TCGA tile stores two image embeddings (one trunk forward):
- retrieval.npy: the pooled image embedding before the contrastive projection (``encode_image(proj_contrast=False,
  normalize=False)``, 512-d), the usual CONCH v1 patch feature (TRIDENT / UNI-CONCH benchmarks); used to make CONCH v1
  a fifth retrieval encoder;
- contrast.npy: the same after the contrastive projection (``encode_image(proj_contrast=True)``, before
  normalisation), which lives in the text embedding space; used for the text check.
text.npy: per diagnosis, the normalised mean of the normalised text embeddings of the X1 prompt templates
(explore/ideas/itc_encode.py TEMPLATES, class names from configs/diagnoses_tcga.yaml).

    docker run --rm --gpus all --ipc=host --env-file .env -e HF_TOKEN -v "$R:/workspace" -w /workspace \
        pathorefusal-explore:x2 python explore/ideas/itc_conch_encode.py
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
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sandbox  # noqa: E402
from itc_encode import TEMPLATES, class_names  # noqa: E402
from refusal.data.pathorob import iter_tiles  # noqa: E402

REPO = "MahmoodLab/CONCH"
REVISION = "f9ca9f877171a28ade80228fb195ac5d79003357"
WEIGHTS_SHA256 = "40a9644b9ba0e83a74576e0a5e5f7313599fa9c9cdaf3c20f8a3e271b0e9ae7c"   # pytorch_model.bin, 802,235,437 B
CODE = "github.com/mahmoodlab/CONCH@141cc09c7d4ff33d8eda562bd75169b457f71a62"
OUT = sandbox.RESULTS / "itc_conch"
BATCH = 32


class Tiles(IterableDataset):
    def __init__(self, root, transform):
        self.root, self.transform = root, transform

    def __iter__(self):
        info = get_worker_info()
        w, n = (info.id, info.num_workers) if info else (0, 1)
        for tid, img in iter_tiles(self.root, "tcga", None, worker=w, n_workers=n):
            yield tid, self.transform(img)


def load_model():
    from conch.open_clip_custom import create_model_from_pretrained
    from huggingface_hub import hf_hub_download
    path = hf_hub_download(REPO, "pytorch_model.bin", revision=REVISION)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 24), b""):
            h.update(chunk)
    assert h.hexdigest() == WEIGHTS_SHA256, "CONCH v1 weights differ from the pinned file"
    model, pre = create_model_from_pretrained("conch_ViT-B-16", checkpoint_path=path, device="cpu")
    model.eval().requires_grad_(False)                                   # frozen (CLAUDE.md rule 3)
    return model, pre


def main() -> int:
    torch.manual_seed(0)
    torch.backends.cudnn.benchmark = False
    from conch.open_clip_custom import get_tokenizer, tokenize
    data_cfg = yaml.safe_load(Path("configs/data_pathorob.yaml").read_text(encoding="utf-8"))
    model, pre = load_model()
    model = model.cuda()
    (OUT / "features").mkdir(parents=True, exist_ok=True)
    names = class_names()
    tok = get_tokenizer()
    with torch.no_grad():
        text = []
        for key, nm in names.items():
            t = model.encode_text(tokenize(tok, [tp.format(nm) for tp in TEMPLATES]).cuda()).float()   # normalised
            text.append(torch.nn.functional.normalize(t.mean(0), dim=0).cpu().numpy())
    np.save(OUT / "features" / "text.npy", np.stack(text))
    (OUT / "prompts.json").write_text(json.dumps({"labels": list(names), "names": names, "templates": TEMPLATES},
                                                 indent=2), encoding="utf-8")
    meta = sandbox.load_meta()
    pos = pd.Series(np.arange(len(meta)), index=meta.tile_id)
    ret = np.zeros((len(meta), 512), dtype=np.float16)
    con = np.zeros((len(meta), 512), dtype=np.float16)
    seen = np.zeros(len(meta), bool)
    checked = False
    loader = DataLoader(Tiles(data_cfg["root"], pre), batch_size=BATCH, num_workers=4)
    t0 = time.time()
    with torch.no_grad(), torch.autocast("cuda", dtype=torch.float16):
        for ids, x in loader:
            x = x.cuda()
            pooled = model.visual.forward_no_head(x, normalize=False)
            proj = model.visual.forward_project(pooled)
            if not checked:                                               # one pass = the two official calls
                a = model.encode_image(x, proj_contrast=False, normalize=False)
                b = model.encode_image(x, proj_contrast=True, normalize=False)
                assert torch.allclose(a.float(), pooled.float(), atol=1e-2)
                assert torch.allclose(b.float(), proj.float(), atol=1e-2)
                checked = True
            r = pos.loc[list(ids)].to_numpy()
            ret[r] = pooled.float().cpu().numpy()
            con[r] = proj.float().cpu().numpy()
            seen[r] = True
            if seen.sum() % 2000 < len(ids):
                print(f"{seen.sum()}/{len(meta)} tiles, {seen.sum() / (time.time() - t0):.1f} tiles/s", flush=True)
    assert seen.all() and np.isfinite(ret).all() and np.isfinite(con).all()
    np.save(OUT / "features" / "retrieval.npy", ret)
    np.save(OUT / "features" / "contrast.npy", con)
    sandbox.write_run(OUT / "encode.json", {
        "repo": REPO, "revision": REVISION, "weights_sha256": WEIGHTS_SHA256, "code": CODE,
        "licence": "CC-BY-NC-ND-4.0", "gated": True, "approval": "PI, X2 instructions D3",
        "n_tiles": len(meta), "seconds": round(time.time() - t0, 1), "dtype": "float16 autocast",
        "image": "CONCH image_transform (448, OpenAI mean/std)", "peak_vram_mib":
            round(torch.cuda.max_memory_reserved() / 2**20)})
    print(f"done {time.time() - t0:.0f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
