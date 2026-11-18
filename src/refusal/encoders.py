"""Frozen tile encoders (methodology §3 step 2; CLAUDE.md rule 3: never trained or fine-tuned).

Every encoder is built from a config in configs/encoders/ that pins the Hugging Face repo to a
commit hash and sets the input resolution, resize interpolation and dtype.

- ``resnet50_trunc``: ImageNet ResNet-50 (timm/resnet50.tv_in1k) cut after layer3 and
  average-pooled to 1024-d, the standard pathology baseline (CLAM / TRIDENT).
- ``conch_v15``: CONCHv1.5 vision tower (ViT-L/16 + attentional pooler, 768-d). The model code
  is TRIDENT's unmodified ``conchv1_5.py`` from a pinned TRIDENT install (CC-BY-NC-ND, so it is
  used, not copied); weights come from the gated MahmoodLab/conchv1_5 repo.
- ``uni2_h``: UNI2-h (gated MahmoodLab/UNI2-h), timm ViT with the model card's kwargs; CLS token, 1536-d.
- ``virchow2``: Virchow2 (gated paige-ai/Virchow2), timm ViT-H/14; CLS token concatenated with the mean patch token
  (register tokens skipped), 2560-d, as on the model card.
"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import torch
import torchvision.transforms as T
from huggingface_hub import hf_hub_download

from refusal.manifest import sha256_file

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)
_INTERP = {"bilinear": T.InterpolationMode.BILINEAR, "bicubic": T.InterpolationMode.BICUBIC}


def _download_weights(cfg: dict, filename: str) -> str:
    """Pinned download; verifies ``weights_sha256`` from the config when it is set."""
    path = hf_hub_download(cfg["hf_repo"], filename, revision=cfg["revision"])
    expected = cfg.get("weights_sha256")
    if expected and sha256_file(path) != expected:
        raise ValueError(f"{cfg['hf_repo']}/{filename}: SHA-256 mismatch (expected {expected})")
    return path


@dataclass
class Encoder:
    name: str
    model: torch.nn.Module
    transform: Callable
    dim: int
    dtype: torch.dtype
    half_weights: bool = False

    @torch.no_grad()
    def __call__(self, x: torch.Tensor) -> torch.Tensor:
        if self.half_weights:  # weights already cast to self.dtype: run the whole net in that dtype
            return self.model(x.to(self.dtype)).float()
        with torch.autocast(device_type=x.device.type, dtype=self.dtype, enabled=self.dtype != torch.float32):
            return self.model(x).float()


def make_transform(cfg: dict) -> Callable:
    """Resize the (square) tile to ``input_size``, center-crop, ImageNet-normalise (configurable)."""
    size = int(cfg["input_size"])
    return T.Compose([
        T.Resize(size, interpolation=_INTERP[cfg.get("interpolation", "bilinear")], antialias=True),
        T.CenterCrop(size),
        T.ToTensor(),
        T.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ])


class _PooledResNet(torch.nn.Module):
    def __init__(self, trunk: torch.nn.Module):
        super().__init__()
        self.trunk = trunk
        self.pool = torch.nn.AdaptiveAvgPool2d(1)

    def forward(self, x):
        return self.pool(self.trunk(x)[-1]).flatten(1)


def _build_resnet50_trunc(cfg: dict) -> tuple[torch.nn.Module, int]:
    import timm
    from safetensors.torch import load_file

    path = _download_weights(cfg, "model.safetensors")
    trunk = timm.create_model("resnet50", pretrained=False, features_only=True, out_indices=cfg.get("out_indices", [3]))
    missing, unexpected = trunk.load_state_dict(load_file(path), strict=False)
    # only the unused head and layer4 may be left out
    assert not missing, f"missing ResNet-50 weights: {missing}"
    assert all(k.startswith(("fc.", "layer4.")) for k in unexpected), unexpected
    return _PooledResNet(trunk), trunk.feature_info.channels()[-1]


def _load_trident_conchv15_module():
    """Load TRIDENT's conchv1_5.py by path, without running trident/__init__ (heavy WSI deps)."""
    spec = importlib.util.find_spec("trident")
    if spec is None or spec.origin is None:
        raise ImportError("TRIDENT not installed (see requirements-nodeps.txt)")
    path = Path(spec.origin).parent / "patch_encoder_models" / "model_zoo" / "conchv1_5" / "conchv1_5.py"
    mod_spec = importlib.util.spec_from_file_location("trident_conchv1_5", path)
    module = importlib.util.module_from_spec(mod_spec)
    mod_spec.loader.exec_module(module)
    return module


def _build_conch_v15(cfg: dict) -> tuple[torch.nn.Module, int]:
    m = _load_trident_conchv15_module()
    path = _download_weights(cfg, "pytorch_model_vision.bin")
    model = m.CONCHVisionTower()
    state = torch.load(path, map_location="cpu", weights_only=True)
    # same steps as TRIDENT's create_model_from_pretrained (positional embedding resized to the model grid)
    state["trunk.pos_embed"] = m.resize_pos_embed(model.trunk, state["trunk.pos_embed"], verbose=False)
    model.load_state_dict(state, strict=True)
    return model, 768


def uni2_h_architecture(**overrides) -> torch.nn.Module:
    """UNI2-h (MahmoodLab/UNI2-h model card timm kwargs): ViT-g/14 body, 224 px, SwiGLU, 8 register tokens; CLS 1536-d."""
    import timm
    kw = dict(img_size=224, patch_size=14, depth=24, num_heads=24, init_values=1e-5, embed_dim=1536,
              mlp_ratio=2.66667 * 2, num_classes=0, no_embed_class=True, mlp_layer=timm.layers.SwiGLUPacked,
              act_layer=torch.nn.SiLU, reg_tokens=8, dynamic_img_size=True)
    return timm.create_model("vit_giant_patch14_224", pretrained=False, **{**kw, **overrides})


def _build_uni2_h(cfg: dict) -> tuple[torch.nn.Module, int]:
    path = _download_weights(cfg, "pytorch_model.bin")
    model = uni2_h_architecture()
    # mmap: the 2.7 GB checkpoint is paged in, not copied, so loading fits next to CPU jobs in an 8 GB Docker VM
    model.load_state_dict(torch.load(path, map_location="cpu", weights_only=True, mmap=True), strict=True)
    return model, 1536                       # timm forward with num_classes=0, global_pool="token": the CLS token


class _Virchow2Embedding(torch.nn.Module):
    """Virchow2 model card: concat(CLS token, mean of the patch tokens), register tokens skipped -> 2 x 1280 = 2560-d."""

    def __init__(self, vit: torch.nn.Module):
        super().__init__()
        self.vit = vit

    def forward(self, x):
        t = self.vit.forward_features(x)                       # (B, 1 + 4 reg + 256 patches, 1280), final norm applied
        return torch.cat([t[:, 0], t[:, self.vit.num_prefix_tokens:].mean(1)], dim=-1)


def virchow2_architecture(**overrides) -> torch.nn.Module:
    """Virchow2 (paige-ai/Virchow2 model card): ViT-H/14, 224 px, SwiGLU, 4 register tokens. The checkpoint's position
    embedding covers the CLS and register tokens too (1 x 261 x 1280 = 5 + 16 x 16), so no_embed_class=False."""
    import timm
    vit = timm.create_model("vit_huge_patch14_224", pretrained=False, img_size=224, init_values=1e-5, num_classes=0,
                            mlp_ratio=5.3375, global_pool="", dynamic_img_size=True, reg_tokens=4, no_embed_class=False,
                            mlp_layer=timm.layers.SwiGLUPacked, act_layer=torch.nn.SiLU, **overrides)
    return _Virchow2Embedding(vit)


def _build_virchow2(cfg: dict) -> tuple[torch.nn.Module, int]:
    from safetensors.torch import load_file
    path = _download_weights(cfg, "model.safetensors")
    model = virchow2_architecture()
    model.vit.load_state_dict(load_file(path), strict=True)
    return model, 2560


_BUILDERS = {"resnet50_trunc": _build_resnet50_trunc, "conch_v15": _build_conch_v15,
             "uni2_h": _build_uni2_h, "virchow2": _build_virchow2}


def build_encoder(cfg: dict, device: str | torch.device = "cuda") -> Encoder:
    model, dim = _BUILDERS[cfg["arch"]](cfg)
    model.eval().requires_grad_(False).to(device)  # frozen (CLAUDE.md rule 3)
    dtype = {"float16": torch.float16, "bfloat16": torch.bfloat16, "float32": torch.float32}[cfg.get("dtype", "float16")]
    # half_weights: cast the frozen weights too (needed to fit ViT-H on a 4 GB GPU); default: autocast only
    half = bool(cfg.get("half_weights", False)) and dtype != torch.float32
    if half:
        model.to(dtype)
    return Encoder(cfg["name"], model, make_transform(cfg), dim, dtype, half)
