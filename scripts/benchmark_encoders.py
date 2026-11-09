"""Throughput / VRAM benchmark of encoder architectures with RANDOM weights (no gated access needed).

Speed and memory depend on the architecture, input size, dtype and batch size, not on the weight
values, so this gives the numbers for the full-scale time estimate (M1) before gated weights are
available. Synthetic inputs, model forward only (fp16 autocast), after warm-up.

    python scripts/benchmark_encoders.py --encoders resnet50 conch_v15 uni2_h virchow2 --run-id m1_benchmark
"""

from __future__ import annotations

import argparse
import sys
import time

import timm
import torch

from refusal.encoders import _load_trident_conchv15_module
from refusal.runinfo import start_run, write_json


def build_random(name: str) -> tuple[torch.nn.Module, int, int]:
    """(model, input_size, feature_dim) with the published architecture of each encoder."""
    if name == "resnet50":
        trunk = timm.create_model("resnet50", pretrained=False, features_only=True, out_indices=[3])
        class Pooled(torch.nn.Module):
            def __init__(self):
                super().__init__(); self.t = trunk
            def forward(self, x):
                return self.t(x)[-1].mean((2, 3))
        return Pooled(), 224, 1024
    if name == "conch_v15":
        return _load_trident_conchv15_module().CONCHVisionTower(), 448, 768
    if name == "uni":  # UNI (v1): ViT-L/16, 224 px, CLS token
        return timm.create_model("vit_large_patch16_224", pretrained=False, init_values=1e-5,
                                 num_classes=0, dynamic_img_size=True), 224, 1024
    if name == "uni2_h":  # UNI2-h (model card timm kwargs): ViT-g/14, 224 px, SwiGLU, 8 register tokens, CLS 1536-d
        return timm.create_model("vit_giant_patch14_224", pretrained=False, img_size=224, patch_size=14, depth=24,
                                 num_heads=24, init_values=1e-5, embed_dim=1536, mlp_ratio=2.66667 * 2,
                                 num_classes=0, no_embed_class=True, mlp_layer=timm.layers.SwiGLUPacked,
                                 act_layer=torch.nn.SiLU, reg_tokens=8, dynamic_img_size=True), 224, 1536
    if name == "virchow2":  # Virchow2: ViT-H/14, 224 px, SwiGLU, 4 register tokens; CLS + mean patch = 2560
        return timm.create_model("vit_huge_patch14_224", pretrained=False, img_size=224, init_values=1e-5,
                                 mlp_ratio=5.3375, mlp_layer=timm.layers.SwiGLUPacked, act_layer=torch.nn.SiLU,
                                 reg_tokens=4, no_embed_class=True, num_classes=0), 224, 2560
    raise ValueError(name)


@torch.no_grad()
def bench(model, size, batch, device, iters=10, warmup=3):
    x = torch.randn(batch, 3, size, size, device=device)
    with torch.autocast(device_type="cuda", dtype=torch.float16):
        for _ in range(warmup):
            model(x)
        torch.cuda.synchronize(device)
        t = time.perf_counter()
        for _ in range(iters):
            model(x)
        torch.cuda.synchronize(device)
    return batch * iters / (time.perf_counter() - t)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--encoders", nargs="+", default=["resnet50", "conch_v15", "uni2_h", "virchow2"])
    ap.add_argument("--batch-sizes", nargs="+", type=int, default=[8, 16, 32])
    ap.add_argument("--half-weights", action="store_true", help="cast weights to fp16 (frozen encoders)")
    ap.add_argument("--run-id", required=True)
    args = ap.parse_args(argv)
    device = torch.device("cuda")
    torch.manual_seed(0)
    out = start_run(args.run_id, {"benchmark": vars(args)})
    rows = []
    for name in args.encoders:
        model, size, dim = build_random(name)
        model = model.eval().to(device)
        if args.half_weights:
            model = model.half()
        params = sum(p.numel() for p in model.parameters()) / 1e6
        for b in args.batch_sizes:
            torch.cuda.empty_cache(); torch.cuda.reset_peak_memory_stats(device)
            try:
                tps = bench(model, size, b, device)
                peak = torch.cuda.max_memory_reserved(device) / 2**20
                row = {"encoder": name, "params_M": round(params), "input": size, "dim": dim, "batch": b,
                       "half_weights": args.half_weights,
                       "tiles_per_s": round(tps, 1), "peak_vram_reserved_mib": round(peak)}
            except torch.cuda.OutOfMemoryError:
                row = {"encoder": name, "params_M": round(params), "input": size, "dim": dim, "batch": b,
                       "tiles_per_s": None, "peak_vram_reserved_mib": "OOM"}
            print(row, flush=True)
            rows.append(row)
        del model
        torch.cuda.empty_cache()
    write_json(out / "benchmark.json", {"gpu": torch.cuda.get_device_name(device), "rows": rows})
    return 0


if __name__ == "__main__":
    sys.exit(main())
