"""M5 Track M manifest helpers (Phase 3: every slide's SHA-256; failed slides keep the CSV columns aligned)."""
from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("m5_track_m", ROOT / "scripts" / "m5_track_m.py")
tm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tm)


def test_digests_md5_and_sha256(tmp_path):
    p = tmp_path / "x.bin"
    p.write_bytes(b"abc" * 1000)
    m, s = tm.digests(p)
    assert m == hashlib.md5(b"abc" * 1000).hexdigest()
    assert s == hashlib.sha256(b"abc" * 1000).hexdigest()


def test_download_returns_sha_when_md5_matches_without_fetching(tmp_path):
    row = SimpleNamespace(file_id="fid", file_name="s.svs", md5sum=hashlib.md5(b"slide").hexdigest())
    (tmp_path / "fid").mkdir()
    (tmp_path / "fid" / "s.svs").write_bytes(b"slide")
    path, _, sha = tm.download(row, tmp_path, "/nonexistent/gdc-client", 1)   # cached file: no client call
    assert path.name == "s.svs" and sha == hashlib.sha256(b"slide").hexdigest()


def test_failed_rows_keep_columns_aligned(tmp_path):
    csv = tmp_path / "slides.csv"
    ok = {k: 1 for k in tm.SLIDE_COLUMNS} | {"file_name": "a.svs", "status": "ok"}
    failed = {"file_name": "b.svs", "file_id": "f", "label": "L", "bytes": 5, "status": "failed: X"}
    for r in (ok, failed):
        pd.DataFrame([r]).reindex(columns=tm.SLIDE_COLUMNS).to_csv(csv, mode="a", header=not csv.exists(),
                                                                   index=False)
    t = pd.read_csv(csv)
    assert list(t.columns) == tm.SLIDE_COLUMNS
    assert t.status.tolist() == ["ok", "failed: X"]


def test_stale_trident_rows_redo_only_unfinished_batches(tmp_path):
    feat = tmp_path / "tri" / "20x_512px_0px_overlap" / "features_conch_v15"
    feat.mkdir(parents=True)
    (feat / "a.h5").write_bytes(b"")                                   # TRIDENT finished
    pd.DataFrame({"file_name": ["c.svs"], "status": ["failed"]}).to_csv(tmp_path / "trident_slides.csv", index=False)
    done = pd.DataFrame({"file_name": ["a.svs", "b.svs", "c.svs", "d.svs", "e.svs"],
                         "needs_trident": [True, True, True, False, True],
                         "status": ["ok", "ok", "ok", "ok", "failed: X"]})
    # b: needs TRIDENT, no features, not recorded -> redo; c: TRIDENT failure recorded -> keep; d: no TRIDENT; e: failed
    assert tm.stale_trident_rows(done, tmp_path, tmp_path / "tri") == {"b.svs"}


def test_trident_too_large_only_without_pyramid():
    assert tm.trident_too_large([(190464, 251630)])                                  # TCGA-5P-A9KC: one level
    assert not tm.trident_too_large([(190464, 251630), (47616, 62907), (11904, 15726)])  # pyramid: small level exists
    assert not tm.trident_too_large([(80000, 90000)])                                # 7.2e9 px <= 8e9 budget
