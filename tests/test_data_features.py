"""Loader, patient-ID rules, feature store and subset selection on a tiny synthetic PathoROB copy."""

import importlib.util
import io
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import torch
from PIL import Image

from refusal.data.pathorob import iter_tiles, load_tile_metadata, patient_id_from_slide
from refusal.features import FeatureStore

REPO = Path(__file__).resolve().parents[1]


def _load_script(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("dataset, slide, expected", [
    ("tcga", "TCGA-E9-A1R5-01Z-00-DX1", ("TCGA-E9-A1R5", "tcga_barcode")),
    ("camelyon", "patient_036_node_4", ("camelyon17_patient_036", "camelyon17_name")),
    ("camelyon", "tumor_058", ("camelyon16_tumor_058", "camelyon16_one_slide_per_patient")),
    ("tolkach_esca", "case_017", ("tolkach_case_017", "tolkach_case_as_patient")),
])
def test_patient_id_from_slide(dataset, slide, expected):
    assert patient_id_from_slide(dataset, slide) == expected


def test_patient_id_rejects_unknown():
    with pytest.raises(ValueError):
        patient_id_from_slide("tcga", "not-a-barcode")


def _png(value):
    buf = io.BytesIO()
    Image.new("RGB", (256, 256), (value, 0, 0)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def fake_root(tmp_path):
    """Two shards; two slides of the same patient; three centres; row groups of 2."""
    rows = [
        ("TCGA-AA-0001-01Z-00-DX1", "p0", "LUAD", "Centre A", 10),
        ("TCGA-AA-0001-01Z-00-DX1", "p1", "LUAD", "Centre A", 20),
        ("TCGA-AA-0001-01Z-00-DX2", "p0", "LUAD", "Centre A", 30),
        ("TCGA-BB-0002-01Z-00-DX1", "p0", "LUSC", "Centre B", 40),
        ("TCGA-BB-0002-01Z-00-DX1", "p1", "LUSC", "Centre B", 50),
        ("TCGA-CC-0003-01Z-00-DX1", "p0", "BRCA", "Centre C", 60),
    ]
    d = tmp_path / "tcga" / "data"
    d.mkdir(parents=True)
    for k, part in enumerate([rows[:4], rows[4:]]):
        t = pa.table({
            "image": [{"bytes": _png(v), "path": None} for *_, v in part],
            "slide_id": [r[0] for r in part], "patch_id": [r[1] for r in part],
            "biological_class": [r[2] for r in part], "medical_center": [r[3] for r in part],
        })
        pq.write_table(t, d / f"train-0000{k}-of-00002.parquet", row_group_size=2)
    (tmp_path / "metadata").mkdir()
    pd.DataFrame({"subset": ["ID", "OOD"], "slide_id": [rows[0][0], rows[3][0]],
                  "patch_id": ["p0", "p0"], "biological_class": ["x", "y"], "medical_center": ["a", "b"]}
                 ).to_csv(tmp_path / "metadata" / "tcga_4x4.csv", index=False)
    return tmp_path


def test_load_tile_metadata(fake_root):
    m = load_tile_metadata(fake_root, "tcga")
    assert len(m) == 6 and m.tile_id.is_unique
    assert m.tile_id.iloc[0] == "tcga/TCGA-AA-0001-01Z-00-DX1/p0"
    # two slides of one patient share a patient id
    assert m.loc[m.slide_id.str.startswith("TCGA-AA-0001"), "patient_id"].unique().tolist() == ["TCGA-AA-0001"]
    assert set(m.centre) == {"Centre A", "Centre B", "Centre C"}
    sub = dict(zip(m.tile_id, m.pathorob_subset))
    assert sub["tcga/TCGA-AA-0001-01Z-00-DX1/p0"] == "ID"
    assert sub["tcga/TCGA-BB-0002-01Z-00-DX1/p0"] == "OOD"
    assert m.pathorob_subset.isna().sum() == 4


def test_iter_tiles_filter_and_workers(fake_root):
    wanted = {"tcga/TCGA-AA-0001-01Z-00-DX2/p0", "tcga/TCGA-CC-0003-01Z-00-DX1/p0"}
    got = {t: img for t, img in iter_tiles(fake_root, "tcga", wanted)}
    assert set(got) == wanted
    assert got["tcga/TCGA-CC-0003-01Z-00-DX1/p0"].getpixel((0, 0)) == (60, 0, 0)
    # two workers together see every tile exactly once
    ids = [t for w in range(2) for t, _ in iter_tiles(fake_root, "tcga", None, worker=w, n_workers=2)]
    assert sorted(ids) == sorted(load_tile_metadata(fake_root, "tcga").tile_id)


FP = {"hash": "abc", "config": {}}


def test_feature_store_resume(tmp_path):
    s = FeatureStore(tmp_path, "enc", "tcga", FP)
    s.write_chunk(["a", "b"], np.ones((2, 3)))
    s.write_chunk(["c"], np.zeros((1, 3)))
    assert s.done_ids() == {"a", "b", "c"}
    ids, x = s.load(["c", "a"])
    assert ids == ["c", "a"] and x.tolist() == [[0, 0, 0], [1, 1, 1]]
    with pytest.raises(ValueError):
        s.write_chunk(["d"], np.full((1, 3), np.nan))
    # a deleted middle chunk never leads to overwriting the last one
    s.chunks()[0].unlink()
    s.write_chunk(["e"], np.zeros((1, 3)))
    assert sorted(p.name for p in s.chunks()) == ["chunk_00001.npz", "chunk_00002.npz"]


def test_feature_store_refuses_other_config(tmp_path):
    FeatureStore(tmp_path, "enc", "tcga", FP).write_chunk(["a"], np.ones((1, 3)))
    with pytest.raises(ValueError, match="encoder config"):
        FeatureStore(tmp_path, "enc", "tcga", {"hash": "other", "config": {}})
    # reading needs no fingerprint and creates nothing
    assert FeatureStore(tmp_path, "enc", "tcga").done_ids() == {"a"}
    assert not (tmp_path / "enc" / "camelyon").exists() and FeatureStore(tmp_path, "enc", "camelyon").chunks() == []
    with pytest.raises(ValueError, match="read-only"):
        FeatureStore(tmp_path, "enc", "tcga").write_chunk(["b"], np.ones((1, 3)))


def test_select_subset_whole_slides_deterministic(fake_root):
    mod = _load_script("make_subset")
    meta = load_tile_metadata(fake_root, "tcga")
    a = mod.select_subset(meta, n_centres=2, tiles_per_centre=2, seed=0)
    b = mod.select_subset(meta, n_centres=2, tiles_per_centre=2, seed=0)
    assert a.tile_id.tolist() == b.tile_id.tolist()
    assert set(a.centre) == {"Centre A", "Centre B"}  # the two largest centres
    # whole slides only: every picked slide keeps all its tiles
    for s in a.slide_id.unique():
        assert (a.slide_id == s).sum() == (meta.slide_id == s).sum()


def test_extract_features_resumable(fake_root, tmp_path, monkeypatch):
    """End-to-end extraction with a stand-in encoder; a rerun extracts nothing new."""
    from refusal import encoders

    mod = _load_script("extract_features")

    def fake_build(cfg, device):
        net = torch.nn.Sequential(torch.nn.AdaptiveAvgPool2d(1), torch.nn.Flatten())
        return encoders.Encoder(cfg["name"], net, encoders.make_transform(cfg), 3, torch.float32)

    monkeypatch.setattr(mod, "build_encoder", fake_build)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "enc.yaml").write_text("name: fake\narch: x\ninput_size: 32\ndtype: float32\nbatch_size: 2\n")
    (tmp_path / "data.yaml").write_text(f"root: {fake_root.as_posix()}\n")
    meta = load_tile_metadata(fake_root, "tcga")
    meta.iloc[:3][["tile_id", "dataset"]].to_csv(tmp_path / "tiles.csv", index=False)
    common = ["--encoder", "enc.yaml", "--data-config", "data.yaml", "--num-workers", "0",
              "--device", "cpu", "--chunk-size", "2"]
    assert mod.main([*common, "--tiles", "tiles.csv", "--run-id", "r1"]) == 0
    store = FeatureStore(tmp_path / "features", "fake", "tcga")  # read-only view
    assert store.done_ids() == set(meta.tile_id[:3])
    n_chunks = len(store.chunks())
    # rerun on the whole dataset: only the 3 missing tiles are extracted
    assert mod.main([*common, "--dataset", "tcga", "--run-id", "r2"]) == 0
    assert store.done_ids() == set(meta.tile_id) and len(store.chunks()) > n_chunks
    ids, x = store.load(sorted(meta.tile_id))
    # red channel mean of a solid (v, 0, 0) image after ImageNet normalisation
    expected_r = ((np.array([10, 20, 30, 40, 50, 60]) / 255 - 0.485) / 0.229)
    by_id = dict(zip(meta.tile_id, expected_r))
    np.testing.assert_allclose(x[:, 0], [by_id[i] for i in ids], atol=1e-2)
    assert (tmp_path / "results" / "r2" / "extract_stats.json").is_file()
