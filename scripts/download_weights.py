"""Download encoder weights at the pinned revision into the Hugging Face cache (HF_HOME=weights/hf) and verify SHA-256.

Resumable: an interrupted download continues from the partial file on rerun. Never prints the token. Gated repos need
the terms accepted on Hugging Face for the account that owns HF_TOKEN (see the comment at the top of each config).

    python scripts/download_weights.py configs/encoders/uni2_h.yaml configs/encoders/virchow2.yaml
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import yaml
from huggingface_hub import hf_hub_download

from refusal.manifest import sha256_file

# the single weight file each builder in refusal.encoders loads
WEIGHT_FILE = {"resnet50_trunc": "model.safetensors", "conch_v15": "pytorch_model_vision.bin",
               "uni2_h": "pytorch_model.bin", "virchow2": "model.safetensors"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("configs", nargs="+")
    args = ap.parse_args(argv)
    for c in args.configs:
        cfg = yaml.safe_load(Path(c).read_text(encoding="utf-8"))
        fn = WEIGHT_FILE[cfg["arch"]]
        t0 = time.time()
        path = hf_hub_download(cfg["hf_repo"], fn, revision=cfg["revision"])
        sha = sha256_file(path)
        ok = sha == cfg["weights_sha256"]
        print(f"{cfg['hf_repo']}/{fn}@{cfg['revision'][:12]}: {Path(path).stat().st_size} B, "
              f"sha256 {'OK' if ok else 'MISMATCH ' + sha}, {time.time() - t0:.0f} s", flush=True)
        if not ok:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
