"""Cached tile embeddings: features/<encoder>/<dataset>/chunk_<k>.npz (resumable, append-only).

Each chunk holds ``tile_id`` (str array) and ``features`` (float32, n x d). Chunks are written
atomically (tmp file + rename) and never overwritten, so an interrupted run never leaves a
half-written chunk and a rerun skips every tile already stored.

``fingerprint.json`` records the hash of the encoder config that produced the store; writing
with a different config (e.g. another input size under the same encoder name) is refused, so
features from two settings are never mixed. Tile metadata (centre, label, patient, ...) lives in
the dataset loader and is joined on ``tile_id``.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import numpy as np

_CHUNK = re.compile(r"^chunk_(\d+)\.npz$")


class FeatureStore:
    def __init__(self, root: str | Path, encoder: str, dataset: str, fingerprint: dict | None = None):
        """``fingerprint`` (writers): {"hash": ..., "config": ...}; readers pass None."""
        self.dir = Path(root) / encoder / dataset
        self.fingerprint = fingerprint
        if fingerprint is not None:
            self.dir.mkdir(parents=True, exist_ok=True)
            self._check_fingerprint()

    def _check_fingerprint(self) -> None:
        path = self.dir / "fingerprint.json"
        if path.is_file():
            stored = json.loads(path.read_text(encoding="utf-8"))
            if stored["hash"] != self.fingerprint["hash"]:
                raise ValueError(
                    f"{self.dir} was written with encoder config {stored['hash']}, not {self.fingerprint['hash']}; "
                    "use another encoder name or a new features folder"
                )
        elif self.chunks():
            raise ValueError(f"{self.dir} has chunks but no fingerprint.json; refusing to mix features")
        else:
            path.write_text(json.dumps(self.fingerprint, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def chunks(self) -> list[Path]:
        if not self.dir.is_dir():
            return []
        return sorted(p for p in self.dir.iterdir() if _CHUNK.match(p.name))

    def done_ids(self) -> set[str]:
        done: set[str] = set()
        for c in self.chunks():
            with np.load(c, allow_pickle=False) as z:
                done.update(z["tile_id"].tolist())
        return done

    def write_chunk(self, tile_ids: list[str], features: np.ndarray) -> Path:
        if self.fingerprint is None:
            raise ValueError("read-only store: pass a fingerprint to write")
        features = np.asarray(features, dtype=np.float32)
        if len(tile_ids) != features.shape[0] or not np.all(np.isfinite(features)):
            raise ValueError("chunk ids/features mismatch or non-finite features")
        k = 1 + max((int(_CHUNK.match(p.name).group(1)) for p in self.chunks()), default=-1)
        path = self.dir / f"chunk_{k:05d}.npz"
        if path.exists():  # never overwrite (e.g. a concurrent writer)
            raise FileExistsError(path)
        tmp = self.dir / f".chunk_{k:05d}.tmp.npz"
        np.savez(tmp, tile_id=np.array(tile_ids, dtype=str), features=features)
        os.replace(tmp, path)
        return path

    def load(self, tile_ids: list[str] | None = None) -> tuple[list[str], np.ndarray]:
        """All stored features, or those for ``tile_ids`` in that order (KeyError if missing)."""
        ids, feats = [], []
        for c in self.chunks():
            with np.load(c, allow_pickle=False) as z:
                ids.extend(z["tile_id"].tolist())
                feats.append(z["features"])
        if not feats:
            return [], np.zeros((0, 0), np.float32)
        x = np.concatenate(feats)
        if len(set(ids)) != len(ids):
            raise ValueError(f"duplicate tile ids in {self.dir}")
        if tile_ids is None:
            return ids, x
        pos = {t: i for i, t in enumerate(ids)}
        return list(tile_ids), x[[pos[t] for t in tile_ids]]
