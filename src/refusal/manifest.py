"""data/MANIFEST.yaml helpers: checksums and upserting source entries (CLAUDE.md replication rules)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import yaml

MANIFEST_HEADER = """\
# Data sources: one entry per external file or dataset.
# Committed to git; the data themselves are not (data/ is git-ignored except this file).
#
# Schema (one list item per file):
#   - name: short id, e.g. pathorob-camelyon-train-00000
#     dataset: human-readable dataset name
#     url: direct download URL (pinned to a revision where the host supports it)
#     version_or_revision: release tag / commit hash (e.g. Hugging Face dataset commit sha)
#     licence: SPDX id or exact licence text
#     size_bytes: integer
#     sha256: hex digest of the downloaded file
#     local_path: path relative to the repo root (under data/)
#     access: open | "gated: <steps a replicator must take>"
#     notes: optional
#
# scripts/download_*.py re-download each entry and verify size_bytes and sha256.
"""


def sha256_file(path: str | Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def file_matches(path: str | Path, size_bytes: int, sha256: str) -> bool:
    """True if the file exists with the expected size and SHA-256."""
    p = Path(path)
    return p.is_file() and p.stat().st_size == size_bytes and sha256_file(p) == sha256


def load_manifest(path: str | Path) -> list[dict]:
    p = Path(path)
    if not p.is_file():
        return []
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return list(data.get("sources") or [])


def upsert_sources(path: str | Path, entries: list[dict]) -> None:
    """Insert or replace entries (matched by ``name``), keeping the order of existing ones."""
    sources = load_manifest(path)
    index = {s["name"]: i for i, s in enumerate(sources)}
    for e in entries:
        if e["name"] in index:
            sources[index[e["name"]]] = e
        else:
            index[e["name"]] = len(sources)
            sources.append(e)
    body = yaml.safe_dump({"sources": sources}, sort_keys=False, allow_unicode=True, width=120)
    Path(path).write_text(MANIFEST_HEADER + body, encoding="utf-8", newline="\n")
