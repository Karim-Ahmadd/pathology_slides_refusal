"""Download the PathoROB tile datasets + benchmark metadata and verify checksums.

Every file is pinned to a revision and SHA-256 in configs/data_pathorob.yaml. Files already
present with the right checksum are skipped, so reruns only verify. Each verified file is
recorded in data/MANIFEST.yaml.

    python scripts/download_pathorob.py --config configs/data_pathorob.yaml [--datasets tcga camelyon] [--verify-only]
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

import yaml
from huggingface_hub import hf_hub_download

from refusal.manifest import file_matches, sha256_file, upsert_sources

MANIFEST = Path("data/MANIFEST.yaml")


def _check(path: Path, f: dict) -> None:
    size = path.stat().st_size
    digest = sha256_file(path)
    if size != f["size_bytes"] or digest != f["sha256"]:
        raise SystemExit(
            f"CHECKSUM MISMATCH {path}: size {size} (expected {f['size_bytes']}), "
            f"sha256 {digest} (expected {f['sha256']})"
        )


def _download_url(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as out:
        while block := r.read(1 << 20):
            out.write(block)
    tmp.replace(dest)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/data_pathorob.yaml")
    ap.add_argument("--datasets", nargs="*", help="subset of dataset names (default: all, in config order)")
    ap.add_argument("--verify-only", action="store_true", help="do not download; fail on missing/bad files")
    ap.add_argument("--skip-metadata", action="store_true")
    args = ap.parse_args(argv)

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    root = Path(cfg["root"])
    wanted = set(args.datasets) if args.datasets else None
    entries: list[dict] = []

    # metadata first: small, and needed by the loader for every dataset
    if not args.skip_metadata:
        meta = cfg["metadata"]
        for f in meta["files"]:
            dest = root / "metadata" / Path(f["path"]).name
            url = meta["url_template"].format(revision=meta["revision"], path=f["path"])
            if not file_matches(dest, f["size_bytes"], f["sha256"]):
                if args.verify_only:
                    raise SystemExit(f"missing or bad: {dest}")
                print(f"download {url}", flush=True)
                _download_url(url, dest)
            _check(dest, f)
            print(f"ok  {dest}", flush=True)
            entries.append({
                "name": f"pathorob-metadata-{dest.stem}",
                "dataset": "PathoROB benchmark metadata (ID/OOD subsets)",
                "url": url,
                "version_or_revision": meta["revision"],
                "licence": meta["licence"],
                "size_bytes": f["size_bytes"],
                "sha256": f["sha256"],
                "local_path": dest.as_posix(),
                "access": "open",
            })

    for ds in cfg["datasets"]:
        if wanted and ds["name"] not in wanted:
            continue
        local_dir = root / ds["name"]
        for f in ds["files"]:
            dest = local_dir / f["path"]
            if not file_matches(dest, f["size_bytes"], f["sha256"]):
                if args.verify_only:
                    raise SystemExit(f"missing or bad: {dest}")
                print(f"download {ds['repo_id']}@{ds['revision'][:8]}:{f['path']} ({f['size_bytes'] / 1e6:.0f} MB)", flush=True)
                hf_hub_download(
                    repo_id=ds["repo_id"], filename=f["path"], repo_type="dataset",
                    revision=ds["revision"], local_dir=local_dir,
                )
            _check(dest, f)
            print(f"ok  {dest}", flush=True)
            entries.append({
                "name": f"pathorob-{ds['name']}-{Path(f['path']).stem}",
                "dataset": f"PathoROB {ds['name']} (Kömen et al. 2026)",
                "url": f"https://huggingface.co/datasets/{ds['repo_id']}/resolve/{ds['revision']}/{f['path']}",
                "version_or_revision": ds["revision"],
                "licence": ds["licence"],
                "size_bytes": f["size_bytes"],
                "sha256": f["sha256"],
                "local_path": dest.as_posix(),
                "access": "open",
            })
        # record after each dataset, so a partial run still leaves a correct manifest
        if not args.verify_only:
            upsert_sources(MANIFEST, entries)

    if not args.verify_only:  # verification never writes
        upsert_sources(MANIFEST, entries)
    print(f"verified {len(entries)} files; manifest: {MANIFEST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
