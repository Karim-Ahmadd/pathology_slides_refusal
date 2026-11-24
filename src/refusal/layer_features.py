"""Intermediate-layer tile embeddings for layer consensus (methodology v2.14 §15c, `c_r1r3_lcs`). GPU part.

Moved unchanged in behaviour from the exploration code (explore/ideas/lcs_encode.py, round X2). One pass of a frozen
study encoder (its study config in configs/encoders/, unchanged; CLAUDE.md rule 3) gives the study embedding and three
intermediate-layer embeddings per tile:
- ViT encoders (CONCHv1.5 trunk, UNI2-h, Virchow2): the outputs of three transformer blocks (0-based indices) passed
  through the ViT's final LayerNorm; embedding = concat(CLS token, mean of the patch tokens); register tokens skipped.
- ResNet-50 (study embedding = pooled layer3): global-average-pooled layer1, layer2 and layer4 (timm ``features_only``
  indices 1, 2, 4).
The layers are fixed in configs/vault_scores.yaml (``layers``); ``LAYERS`` below must equal them (asserted).

Stored under features/layers/<encoder>/tcga/<layer>.npy (float16, rows = tiles in tile_id order) with
fingerprint.json: the encoder config fingerprint (as the study features), the layer specification, a SHA-256 of the
ordered tile ids and of every layer file, and the cosine of the re-made study embedding vs the cached study features.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Callable

import numpy as np

# 0-based block indices (about 1/3, 1/2, 3/4 depth); ResNet-50: timm features_only indices (1 = layer1, ...)
LAYERS = {"conch_v15": (7, 11, 17), "uni2_h": (7, 11, 17), "virchow2": (10, 15, 23), "resnet50": (1, 2, 4)}
DIMS = {"conch_v15": 2048, "uni2_h": 3072, "virchow2": 2560}            # ViTs: 2 x width; ResNet-50: 256 / 512 / 2048
RESNET_DIMS = {1: 256, 2: 512, 4: 2048}
LAYER_ROOT = Path("features") / "layers"


def layer_name(encoder: str, i: int) -> str:
    """File / column name of a layer: ResNet-50 ``layer<i>``; ViTs ``block<i+1>`` (1-based block number)."""
    return f"layer{i}" if encoder == "resnet50" else f"block{i + 1}"


def layer_names(encoder: str, layers: dict | None = None) -> list[str]:
    return [layer_name(encoder, i) for i in (layers or LAYERS)[encoder]]


def layer_dims(encoder: str) -> dict[str, int]:
    if encoder == "resnet50":
        return {layer_name(encoder, i): RESNET_DIMS[i] for i in LAYERS[encoder]}
    return {layer_name(encoder, i): DIMS[encoder] for i in LAYERS[encoder]}


def check_layer_spec(layers: dict) -> None:
    """The pre-registered layers (configs/vault_scores.yaml) are the ones this module extracts."""
    got = {k: tuple(v) for k, v in layers.items()}
    assert got == LAYERS, f"layer specification {got} differs from refusal.layer_features.LAYERS {LAYERS}"


def tile_ids_sha256(tile_ids: list[str]) -> str:
    return hashlib.sha256("\n".join(tile_ids).encode("utf-8")).hexdigest()


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 24), b""):
            h.update(chunk)
    return h.hexdigest()


def layer_dir(encoder: str, dataset: str = "tcga", root: Path = LAYER_ROOT) -> Path:
    return Path(root) / encoder / dataset


def load_layer(encoder: str, layer: str, n_tiles: int, dataset: str = "tcga", root: Path = LAYER_ROOT) -> np.ndarray:
    x = np.load(layer_dir(encoder, dataset, root) / f"{layer}.npy")
    assert x.shape[0] == n_tiles, f"{encoder} {layer}: {x.shape[0]} rows, expected {n_tiles}"
    return x


def read_fingerprint(encoder: str, dataset: str = "tcga", root: Path = LAYER_ROOT) -> dict:
    return json.loads((layer_dir(encoder, dataset, root) / "fingerprint.json").read_text(encoding="utf-8"))


def verify_fingerprint(encoder: str, enc_cfg: dict, tile_ids: list[str], dataset: str = "tcga",
                       root: Path = LAYER_ROOT, check_files: bool = True, min_cosine: float = 0.9999) -> dict:
    """Assert the stored layer embeddings belong to the pinned encoder config, the pre-registered layers and this
    ordered tile set (V1 task 2). Returns the fingerprint."""
    from refusal.runinfo import config_fingerprint
    fp = read_fingerprint(encoder, dataset, root)
    assert fp["encoder"] == encoder
    assert fp["encoder_config_hash"] == config_fingerprint(enc_cfg), f"{encoder}: layer embeddings from another config"
    assert fp["layers"] == {layer_name(encoder, i): int(i) for i in LAYERS[encoder]}, f"{encoder}: other layers"
    assert fp["dims"] == layer_dims(encoder), f"{encoder}: layer dimensions differ"
    assert fp["n_tiles"] == len(tile_ids) and fp["tile_ids_sha256"] == tile_ids_sha256(tile_ids), \
        f"{encoder}: layer embeddings were made for another tile set or order"
    assert fp["study_embedding_vs_cached_cosine_min"] >= min_cosine, f"{encoder}: same-pass study embedding differs"
    if check_files:
        for name, h in fp["files_sha256"].items():
            assert file_sha256(layer_dir(encoder, dataset, root) / f"{name}.npy") == h, f"{encoder} {name}: file changed"
    return fp


# --- GPU extraction -----------------------------------------------------------------------------------------------
def _vit_of(encoder: str, model):
    return {"conch_v15": lambda m: m.trunk, "uni2_h": lambda m: m, "virchow2": lambda m: m.vit}[encoder](model)


def build_layer_runner(encoder: str, enc_cfg: dict, device: str = "cuda") -> tuple[object, Callable]:
    """(Encoder, run(x) -> (study embedding, {layer: embedding})), exactly as explore/ideas/lcs_encode.py ``build``."""
    import torch
    from refusal.encoders import build_encoder
    if encoder == "resnet50":
        enc = build_encoder({**enc_cfg, "out_indices": [1, 2, 3, 4]}, device)
        trunk = enc.model.trunk
        assert trunk.feature_info.channels() == [256, 512, 1024, 2048]

        @torch.no_grad()
        def run(x):
            with torch.autocast(x.device.type, dtype=enc.dtype):
                fs = [f.float().mean((2, 3)) for f in trunk(x)]                # pooled layer1..layer4
            return fs[2], {layer_name(encoder, i): fs[i - 1] for i in LAYERS[encoder]}
        return enc, run
    enc = build_encoder(enc_cfg, device)
    vit = _vit_of(encoder, enc.model)
    npt = vit.num_prefix_tokens
    store: dict[int, object] = {}
    for i in LAYERS[encoder]:
        vit.blocks[i].register_forward_hook(lambda m, inp, out, i=i: store.__setitem__(i, out))

    @torch.no_grad()
    def run(x):
        store.clear()
        final = enc(x)
        layers = {}
        for i in LAYERS[encoder]:
            with torch.autocast(x.device.type, dtype=enc.dtype, enabled=not enc.half_weights):
                t = vit.norm(store[i]).float()
            layers[layer_name(encoder, i)] = torch.cat([t[:, 0], t[:, npt:].mean(1)], dim=-1)
        return final, layers
    return enc, run
