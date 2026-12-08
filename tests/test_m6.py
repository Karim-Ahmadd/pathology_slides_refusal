"""M6 replication helpers: release allow-list, result comparison, anonymisation, replication index."""
from __future__ import annotations

import gzip
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rel = _load("make_release")
rep = _load("reproduce_experiments")
anon = _load("make_anonymous_copy")
idx = _load("replication_index")


def test_release_allow_list_refuses_gated_embeddings():
    assert rel.allowed("features/resnet50/tcga/chunk_00000.npz")
    assert rel.allowed("features/resnet50_reinhard/tcga_seed0/chunk_00000.npz")
    assert rel.allowed("features/layers/resnet50/tcga/layer1.npy")
    assert rel.allowed("features/m5/track_m/resnet50/study.npy")
    assert rel.allowed("features/m5/track_m/tiles.csv")
    for gated in ("features/conch_v15/tcga/chunk_00000.npz", "features/m5/track_m/uni2_h/study.npy",
                  "features/layers/virchow2/tcga/block11.npy", "features/m5/track_t/titan_final.npy",
                  "features/conch_v15_reinhard/tcga_seed0/chunk_00000.npz", "results/m5/selection/selected.csv"):
        assert not rel.allowed(gated), gated
    # every configured archive path is releasable
    for a in rel.ARCHIVES.values():
        for p in a["paths"]:
            assert rel.allowed(p if p.endswith(".csv") else p + "/x.npy"), p


def test_compare_frames_tolerance_nan_inf_and_text():
    a = pd.DataFrame({"x": [1.0, np.nan, np.inf], "s": ["a", "b", "c"]})
    ok, _ = rep.compare_frames(a, a.copy(), 1e-6, 1e-9)
    assert ok
    b = a.copy()
    b.loc[0, "x"] = 1.0 + 1e-9                                  # inside rtol
    assert rep.compare_frames(b, a, 1e-6, 1e-9)[0]
    b.loc[0, "x"] = 1.001
    assert not rep.compare_frames(b, a, 1e-6, 1e-9)[0]
    c = a.copy()
    c.loc[1, "x"] = 0.0                                         # NaN vs a number
    assert not rep.compare_frames(c, a, 1e-6, 1e-9)[0]
    d = a.copy()
    d.loc[2, "s"] = "z"
    assert not rep.compare_frames(d, a, 1e-6, 1e-9)[0]
    assert not rep.compare_frames(a[["s", "x"]], a, 1e-6, 1e-9)[0]   # column order matters
    assert not rep.compare_frames(a.iloc[:2], a, 1e-6, 1e-9)[0]      # row count


def test_compare_json_ignores_run_metadata_only():
    a = {"n": 3, "auroc": 0.81, "git_commit": "abc", "seconds_total": 12.0, "list": [1, 2]}
    b = {"n": 3, "auroc": 0.81, "git_commit": "def", "seconds_total": 99.0, "list": [1, 2]}
    assert rep._compare_json(a, b, 1e-6, 1e-9)[0]
    assert not rep._compare_json(a, b | {"auroc": 0.82}, 1e-6, 1e-9)[0]
    assert not rep._compare_json(a, b | {"extra": 1}, 1e-6, 1e-9)[0]


def test_partial_rerun_does_not_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(rep, "ROOT", tmp_path)
    for root in ("new", "old"):
        (tmp_path / root / "per_query").mkdir(parents=True)
    df = pd.DataFrame({"split": ["far_seed0"], "v": [1.0]})
    for root in ("new", "old"):
        df.to_csv(tmp_path / root / "per_query" / "far_seed0.csv.gz", index=False)
    df.assign(split="far_seed1").to_csv(tmp_path / "old" / "per_query" / "far_seed1.csv.gz", index=False)
    rows = rep.compare_tree(Path("new"), Path("old"), 1e-6, 1e-9, True)
    assert [r["ok"] for r in rows] == [True, False]             # the missing far_seed1 fails a full comparison
    assert all(r["ok"] for r in rep.compare_tree(Path("new"), Path("old"), 1e-6, 1e-9, True, full=False))


def test_anonymiser_replaces_and_finds_leftovers(tmp_path):
    rp = {"Jane Example": "[author]", "jexample": "[anonymous]", "LAU": "[institution]"}
    counts: dict[str, int] = {}
    text = "By Jane Example (jexample), LAU.\nCo-Authored-By: Someone <x@y.z>\nCLAUDE.md stays\n"
    out = anon.replace_text(text, rp, counts)
    assert "Jane" not in out and "jexample" not in out and "Co-Authored-By" not in out
    assert "[institution]" in out and "CLAUDE.md stays" in out           # LAU only as a whole word
    (tmp_path / "ok.txt").write_text(out, encoding="utf-8")
    (tmp_path / "left.csv.gz").write_bytes(gzip.compress(b"name\nJane Example\n"))
    hits = anon.leftovers(tmp_path, rp)
    assert hits == ["left.csv.gz: Jane Example"]


def test_replication_index_is_current():
    text, n = idx.render()
    assert n > 0
    assert (ROOT / "docs" / "replication_index.md").read_text(encoding="utf-8") == text, \
        "docs/replication_index.md is stale: run python scripts/replication_index.py"
