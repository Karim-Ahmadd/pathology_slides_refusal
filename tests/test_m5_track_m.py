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
