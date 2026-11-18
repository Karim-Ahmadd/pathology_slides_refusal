"""Encoder heads (no weights needed): the Virchow2 pooling and the UNI2-h / Virchow2 architectures' token layout."""

import timm
import torch

from refusal.encoders import _Virchow2Embedding


def _tiny_vit(reg_tokens: int, global_pool: str):
    return timm.create_model("vit_tiny_patch16_224", pretrained=False, img_size=32, patch_size=8, num_classes=0,
                             reg_tokens=reg_tokens, no_embed_class=True, global_pool=global_pool).eval()


def test_virchow2_head_is_cls_plus_mean_patch_tokens_without_registers():
    torch.manual_seed(0)
    vit = _tiny_vit(reg_tokens=4, global_pool="")
    x = torch.randn(2, 3, 32, 32)
    with torch.no_grad():
        t = vit.forward_features(x)                    # 1 CLS + 4 registers + 16 patches
        got = _Virchow2Embedding(vit)(x)
    assert t.shape[1] == 1 + 4 + 16 and vit.num_prefix_tokens == 5
    exp = torch.cat([t[:, 0], t[:, 5:].mean(1)], dim=-1)
    assert got.shape == (2, 2 * vit.embed_dim)
    torch.testing.assert_close(got, exp)


def test_uni2_h_style_head_is_cls_token():
    # UNI2-h uses timm's default global_pool="token" with num_classes=0: the output is the normed CLS token
    torch.manual_seed(0)
    vit = _tiny_vit(reg_tokens=8, global_pool="token")
    x = torch.randn(2, 3, 32, 32)
    with torch.no_grad():
        torch.testing.assert_close(vit(x), vit.forward_features(x)[:, 0])
