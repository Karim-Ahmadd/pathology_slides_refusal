"""P1: the paper assets match their committed sources (paper/check_assets.py), and the checker catches a changed cell."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location("check_assets", ROOT / "paper" / "check_assets.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_paper_assets_match_their_sources():
    ca = _load()
    assert ca.main() == 0, ca.fails[:5]


def test_checker_detects_a_changed_cell():
    ca = _load()
    src = pd.DataFrame({"k": ["a", "b"], "v": ["0.730 [0.69, 0.75]", "1"]})
    bad = src.copy()
    bad.loc[0, "v"] = "0.731 [0.69, 0.75]"
    ca.same_cells(src, src, ["k"], "t")
    assert ca.fails == []
    ca.same_cells(bad, src, ["k"], "t")
    assert len(ca.fails) == 1 and "0.731" in ca.fails[0]
