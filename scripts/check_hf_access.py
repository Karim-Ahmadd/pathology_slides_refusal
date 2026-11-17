"""Check that HF_TOKEN can access gated encoder repos at their pinned revisions (M3 step 1). Never prints the token.

For each encoder config: repo metadata at the pinned revision (or, with --resolve, the current main commit for a config
without one), and every weight file's size and LFS SHA-256 as Hugging Face reports them. No weights are downloaded.

    python scripts/check_hf_access.py configs/encoders/uni2_h.yaml configs/encoders/virchow2.yaml
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import yaml
from huggingface_hub import HfApi, get_hf_file_metadata, hf_hub_url
from huggingface_hub.utils import GatedRepoError, HfHubHTTPError


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("configs", nargs="+")
    args = ap.parse_args(argv)
    print("HF_TOKEN set:", bool(os.environ.get("HF_TOKEN")))
    api = HfApi()
    ok = True
    for c in args.configs:
        cfg = yaml.safe_load(Path(c).read_text(encoding="utf-8"))
        repo, rev = cfg["hf_repo"], cfg.get("revision")
        try:
            info = api.model_info(repo, revision=rev, files_metadata=True)
            # a gated repo's metadata is public; the real test is reading a file's metadata at that revision
            weights = [s for s in info.siblings if s.rfilename.endswith((".bin", ".safetensors", ".pth"))]
            get_hf_file_metadata(hf_hub_url(repo, weights[0].rfilename, revision=info.sha))
            print(f"{repo}: ACCESS OK at {info.sha} (requested {rev or 'main'}); gated={info.gated}")
            for s in weights:
                lfs = s.lfs or {}
                sha = lfs.get("sha256") if isinstance(lfs, dict) else getattr(lfs, "sha256", None)
                print(f"   {s.rfilename}: {s.size} B, sha256 {sha}")
        except GatedRepoError:
            ok = False
            print(f"{repo}: REFUSED (gated; terms not accepted for this token)")
        except HfHubHTTPError as e:
            ok = False
            print(f"{repo}: ERROR {e.response.status_code if e.response is not None else ''}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
