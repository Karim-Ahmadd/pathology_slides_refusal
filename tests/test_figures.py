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
                                  "table_cluster_variants", "table_m7_dev", "table_m7", "table_m5", "fig_m5",
                                  "table_late_metrics"])
def test_figure_scripts_hard_code_no_numbers(name):
    # every result number must come from results/; a crude guard against typed-in values with decimals
    src = (Path(figlib.__file__).parent / f"{name}.py").read_text(encoding="utf-8")
    import re
    allowed = {"0.0", "1.0", "0.01", "0.02", "0.05", "0.1", "0.2", "0.4", "0.5", "0.75", "0.9", "1e-12",
               "7.0", "2.8", "3.0", "3.2", "4.6", "0.7", "0.36", "0.45", "0.22", "1.1", "2.0", "7.2", "2.9", "0.8", "2.3"}   # α levels and layout constants only
    found = set(re.findall(r"(?<![\w.])\d+\.\d+(?:e-?\d+)?", src)) - allowed
    assert not found, f"{name}: literal decimals {found}"


# fig_presentation: every other decimal was checked by hand to be layout only (positions, font sizes, figure sizes,
# axis limits, bar widths) or the α level 0.10; a new decimal fails the test and must be checked the same way.
PRESENTATION_LAYOUT = {"0.004", "0.005", "0.01", "0.006", "0.012", "0.04", "0.10", "0.115", "0.24", "0.25", "0.27", "0.34",
                       "0.46", "0.48", "0.66", "0.70", "0.80", "0.92", "0.96", "0.99", "1.02", "1.2", "1.3", "1.6",
                       "10.5", "2.2", "3.4", "3.55", "3.6", "3.8", "3.9", "7.5", "8.4", "8.5", "8.8", "9.5"}


def test_presentation_figures_hard_code_no_numbers():
    import re
    src = (Path(figlib.__file__).parent / "fig_presentation.py").read_text(encoding="utf-8")
    allowed = {"0.0", "1.0", "0.1", "0.2", "0.5", "0.36", "0.22", "0.8", "7.0", "0.9", "0.45"} | PRESENTATION_LAYOUT
    found = set(re.findall(r"(?<![\w.])\d+\.\d+(?:e-?\d+)?", src)) - allowed
    assert not found, f"fig_presentation: literal decimals {found}"


def test_method_schematics_read_no_data():
    """fig_method draws schematics only: no input file, no result path, no count or percentage beyond α levels."""
    import re
    src = (Path(figlib.__file__).parent / "fig_method.py").read_text(encoding="utf-8")
    assert "results" not in src.replace("result is", "") and "read_csv" not in src
    assert all(c.endswith(", [])") for c in re.findall(r"save_figure\([^)]*\)", src))
    pct = set(re.findall(r"(\d+)\s*%", src))
    assert pct <= {"5", "10", "20", "95"}, pct              # α levels and the 1 − δ confidence only
    assert not re.findall(r"\d,\d{3}", src)                 # no cohort counts


def test_concept_schematic_shows_no_numbers(monkeypatch):
    """M6c Fig. 1 (concept schematic): drawn by matplotlib only, labelled a schematic, and no digit in any text of the image."""
    import re
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib.text import Text
    import fig_method as fm
    seen = {}

    def capture(fig, name, script, inputs):
        seen.update(name=name, inputs=inputs, texts=[t.get_text() for t in fig.findobj(Text) if t.get_text().strip()],
                    images=fig.findobj(matplotlib.image.AxesImage))
    monkeypatch.setattr(fm, "save_figure", capture)
    fm.use_style()
    fm.fig_concept()
    assert seen["name"] == "schematic_concept" and seen["inputs"] == [] and seen["images"] == []
    assert "Schematic (no data)" in seen["texts"]
    assert "No adequate match" in " ".join(seen["texts"])
    digits = [t for t in seen["texts"] if re.search(r"\d", t)]
    assert not digits, digits


def test_journal_figure_numbers_are_unique_and_match_names():
    import yaml
    import make_journal as mj
    cfg = yaml.safe_load(mj.CONFIG.read_text(encoding="utf-8"))
    mj.check_entries(cfg["figures"])                                  # the committed list passes
    assert cfg["figures"][0]["source"] == "schematic_concept"         # M6d: the concept schematic is Fig. 1
    bad = [{"number": 1, "name": "fig1_a"}, {"number": 1, "name": "fig1_b"}]
    with pytest.raises(AssertionError):
        mj.check_entries(bad)
    with pytest.raises(AssertionError):
        mj.check_entries([{"number": 1, "name": "fig2_a"}])
    mj.check_entries([{"number": 1, "name": "fig1_a"}, {"number": 1, "name": "x", "candidate": True}])


def test_journal_contrast_and_minimum_size():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import make_journal as mj
    assert abs(mj.contrast_vs_white((0, 0, 0)) - 21.0) < 1e-9
    assert abs(mj.contrast_vs_white((1, 1, 1)) - 1.0) < 1e-9
    fig, ax = plt.subplots()
    t_small = ax.text(0, 0, "small", fontsize=5, color="#000000")
    t_grey = ax.text(0, 0, "grey", fontsize=9, color="#9A9A9A")       # contrast ~2.8:1
    t_white = ax.text(0, 0, "on fill", fontsize=9, color="white")
    fix = mj.enforce_text(fig)
    from matplotlib.colors import to_rgb
    assert t_small.get_fontsize() == 7 and fix["texts_raised_to_7pt"] >= 1
    assert mj.contrast_vs_white(to_rgb(t_grey.get_color())) >= 4.5
    assert to_rgb(t_white.get_color()) == (1.0, 1.0, 1.0)
    plt.close(fig)
