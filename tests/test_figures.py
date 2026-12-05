"""figures/figlib.py: table formatting and the provenance sidecar (CLAUDE.md figures rule)."""

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "figures"))
import figlib  # noqa: E402


def test_fmt_ci():
    assert figlib.fmt_ci(0.7341, 0.7222, 0.7451) == "0.734 [0.722, 0.745]"
    assert figlib.fmt_ci(0.106, 0.088, 0.128, pct=True) == "10.6 [8.8, 12.8]"
    assert figlib.fmt_ci(float("nan"), 0, 1) == "–"


def test_save_table_writes_sidecar_with_input_hashes(tmp_path, monkeypatch):
    monkeypatch.setattr(figlib, "OUT", tmp_path / "out")
    monkeypatch.setattr(figlib, "ROOT", tmp_path)
    src = tmp_path / "results" / "x.csv"
    src.parent.mkdir()
    src.write_text("a,b\n1,2\n", encoding="utf-8")
    script = tmp_path / "figures" / "make_x.py"
    script.parent.mkdir()
    script.write_text("", encoding="utf-8")
    figlib.save_table(pd.DataFrame({"a": [1], "b": ["x|y"]}), "t", str(script), [src], "cap")
    meta = json.loads((tmp_path / "out" / "t.json").read_text(encoding="utf-8"))
    assert meta["script"] == "figures/make_x.py"
    assert meta["inputs"] == {"results/x.csv": hashlib.sha256(src.read_bytes()).hexdigest()}
    assert {Path(p).suffix for p in meta["outputs"]} == {".csv", ".md", ".tex"}
    md = (tmp_path / "out" / "t.md").read_text(encoding="utf-8")
    assert "| a | b |" in md and "do not edit" in md


@pytest.mark.parametrize("name", ["table_splits", "tables_stage1", "table_tile_vs_patient", "table_rq1",
                                  "fig_risk_coverage", "fig_threshold_calibration", "paper_numbers", "primary_score",
                                  "table_heldout_units", "tables_stage2", "table_stage2_hospitals", "fig_stage2",
                                  "table_rq2_sensitivity", "tables_stage3", "fig_stage3", "fig_oracle_centring",
                                  "fig_m3_encoders", "table_rq1_guarantee",
                                  "table_cluster_variants", "table_m7_dev", "table_m7", "table_m5", "fig_m5"])
def test_figure_scripts_hard_code_no_numbers(name):
    # every result number must come from results/; a crude guard against typed-in values with decimals
    src = (Path(figlib.__file__).parent / f"{name}.py").read_text(encoding="utf-8")
    import re
    allowed = {"0.0", "1.0", "0.01", "0.02", "0.05", "0.1", "0.2", "0.4", "0.5", "0.75", "0.9", "1e-12",
               "7.0", "2.8", "3.0", "3.2", "4.6", "0.7", "0.36", "0.45", "0.22", "1.1", "2.0", "7.2", "2.9", "0.8", "2.3"}   # α levels and layout constants only
    found = set(re.findall(r"(?<![\w.])\d+\.\d+(?:e-?\d+)?", src)) - allowed
    assert not found, f"{name}: literal decimals {found}"
