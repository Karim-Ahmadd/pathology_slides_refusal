"""Journal versions of the paper figures (M6; `make figures-journal`): EPS + 600-dpi RGB TIFF in figures/out/journal/.

For every entry of figures/journal_figures.yaml the source figure's own script is run unchanged, with three things
swapped in its namespace: the style (figures/style.mplstyle + figures/style_journal.mplstyle), `save_figure` (keeps
only the listed figures and saves them in the journal formats) and `save_table` (no output). So the journal figure
draws exactly the data of the normal figure; its sidecar's input hashes are asserted equal to figures/out/<source>.json.

Journal formatting (Journal of Imaging Informatics in Medicine, Springer):
- width 84 mm (single column) or 174 mm (double): the figure is rescaled until its tight bounding box has that width
  (fonts keep their point size), height <= 234 mm;
- lettering Liberation Sans (metric-compatible with Arial; DejaVu Sans as per-glyph fallback), every text >= 7 pt;
- text colours with contrast < 4.5:1 against white are darkened until they reach it (white text on fills is kept);
- schematics (`rescale: drawing`) are scaled as a whole, text included, before the 7-pt minimum;
- the source's figure-level title is dropped (the caption carries it); captions start "Fig. N" (sidecar, .txt), or
  "Candidate Fig. N" for an entry marked `candidate: true` (proposed, not yet in the confirmed list);
- EPS (TrueType fonts embedded, no timestamps) and TIFF (600 dpi, RGB, LZW).

    python figures/make_journal.py            # needs figures/out/<source>.json (make figures first)
"""

from __future__ import annotations

import colorsys
import importlib
import io
import json
import os
import shutil
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import figlib  # noqa: E402

CONFIG = HERE / "journal_figures.yaml"
JOURNAL_STYLE = HERE / "style_journal.mplstyle"
OUT = figlib.OUT / "journal"
MM = 1 / 25.4
MIN_PT = 7.0
MIN_CONTRAST = 4.5


def use_journal_style() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.style.use([figlib.STYLE, JOURNAL_STYLE])


def _luminance(rgb) -> float:
    def lin(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_vs_white(rgb) -> float:
    return 1.05 / (_luminance(rgb) + 0.05)


def enforce_text(fig) -> dict:
    """Every text >= 7 pt; dark text with contrast < 4.5:1 against white darkened (lightness only, hue kept)."""
    from matplotlib.colors import to_rgb
    from matplotlib.text import Text
    raised, darkened = 0, 0
    for t in fig.findobj(Text):
        if not t.get_text().strip() or not t.get_visible():
            continue
        if t.get_fontsize() < MIN_PT:
            t.set_fontsize(MIN_PT)
            raised += 1
        rgb = to_rgb(t.get_color())
        if _luminance(rgb) > 0.8:                      # white / near-white text sits on a coloured fill
            continue
        if contrast_vs_white(rgb) < MIN_CONTRAST:
            h, l, s = colorsys.rgb_to_hls(*rgb)
            while contrast_vs_white(colorsys.hls_to_rgb(h, l, s)) < MIN_CONTRAST and l > 0:
                l = max(0.0, l - 0.02)
            t.set_color(colorsys.hls_to_rgb(h, l, s))
            darkened += 1
    return {"texts_raised_to_7pt": raised, "texts_darkened_for_contrast": darkened}


def fit_width(fig, width_in: float) -> tuple[float, float]:
    """Rescale the figure until its tight bounding box (+ padding) is width_in wide; returns (width, height) in."""
    pad = 2 * 0.02
    for _ in range(6):
        fig.canvas.draw()
        bb = fig.get_tightbbox(fig.canvas.get_renderer())
        w, h = bb.width + pad, bb.height + pad
        if abs(w - width_in) / width_in < 0.002:
            break
        s = width_in / w
        fw, fh = fig.get_size_inches()
        fig.set_size_inches(fw * s, fh * s)
    return w, h


def font_record() -> dict:
    from matplotlib import font_manager
    path = font_manager.findfont(font_manager.FontProperties(family="Liberation Sans"), fallback_to_default=False)
    ver = Path("/opt/fonts-liberation.version")
    return {"font": "Liberation Sans", "file": Path(path).name, "file_sha256": figlib.sha256(Path(path)),
            "package": ver.read_text(encoding="utf-8").strip() if ver.is_file() else None}


class JournalSaver:
    def __init__(self, entries: dict[str, dict], cfg: dict):
        self.entries, self.cfg, self.done = entries, cfg, {}

    def __call__(self, fig, name: str, script: str, inputs: list[Path]) -> None:
        import matplotlib.pyplot as plt
        e = self.entries.get(name)
        if e is None:
            plt.close(fig)
            return
        if fig._suptitle is not None:                   # the caption carries the figure title
            fig._suptitle.remove()
            fig._suptitle = None
        width_in = self.cfg["widths_mm"][e["width"]] * MM
        if e.get("rescale") == "drawing":               # schematics: scale the drawing with its text, then >= 7 pt
            from matplotlib.text import Text
            fw, fh = fig.get_size_inches()
            s = width_in / fw
            fig.set_size_inches(fw * s, fh * s)
            for t in fig.findobj(Text):
                t.set_fontsize(t.get_fontsize() * s)
        fixes = enforce_text(fig)
        w, h = fit_width(fig, width_in * 0.998)          # just inside the column width
        max_h = self.cfg["max_height_mm"] * MM
        for _ in range(4):                              # too tall for the page: narrower until the height fits
            if h <= max_h * 1.001:
                break
            w, h = fit_width(fig, w * max_h / h * 0.995)
        assert h <= max_h * 1.001 and w <= width_in * 1.003, f"{name}: {w / MM:.0f} x {h / MM:.0f} mm"
        OUT.mkdir(parents=True, exist_ok=True)
        eps, tif = OUT / f"{e['name']}.eps", OUT / f"{e['name']}.tif"
        fig.savefig(eps, format="eps", metadata={"Creator": None, "CreationDate": None})
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=600, metadata={"Software": None})
        from PIL import Image
        img = Image.open(buf).convert("RGB")
        img.save(tif, format="TIFF", dpi=(600, 600), compression="tiff_lzw")
        txt = OUT / f"{e['name']}.txt"
        prefix = "Candidate Fig." if e.get("candidate") else "Fig."     # M6c: candidate figures, PI confirms the list
        caption = f"{prefix} {e['number']}. {e['caption'].strip()}"
        txt.write_text(caption + "\n", encoding="utf-8", newline="\n")
        self.done[name] = {"inputs": inputs, "outputs": [eps, tif, txt], "script": script, "entry": e,
                           "width_mm": round(w / MM, 1), "height_mm": round(h / MM, 1),
                           "tif_pixels": list(img.size), "caption": caption, **fixes}
        plt.close(fig)


def write_sidecar(rec: dict, fonts: dict) -> None:
    e = rec["entry"]
    src = json.loads((figlib.OUT / f"{e['source']}.json").read_text(encoding="utf-8"))
    status = figlib._git("status", "--porcelain", "--", "figures/*.py", "figures/*.mplstyle", "figures/*.yaml", "src")
    meta = {
        "name": e["name"], "figure_number": e["number"], "source_figure": e["source"],
        "script": figlib.rel(Path(rec["script"])), "journal_script": figlib.rel(Path(__file__)),
        "git_commit": figlib._git("rev-parse", "HEAD"), "code_dirty": None if status is None else bool(status),
        "inputs": {figlib.rel(p): figlib.sha256(p) for p in sorted(set(map(Path, rec["inputs"])), key=figlib.rel)},
        "outputs": [figlib.rel(p) for p in rec["outputs"]],
        "width_mm": rec["width_mm"], "height_mm": rec["height_mm"], "tif_pixels": rec["tif_pixels"], "tif_dpi": 600,
        "texts_raised_to_7pt": rec["texts_raised_to_7pt"],
        "texts_darkened_for_contrast": rec["texts_darkened_for_contrast"], "lettering": fonts,
        "caption": rec["caption"],
    }
    assert meta["inputs"] == src["inputs"], f"{e['name']}: inputs differ from figures/out/{e['source']}.json"
    (OUT / f"{e['name']}.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def check_entries(entries: list[dict]) -> None:
    """M6d: figure numbers and names are unique; numbered figures are 1..N in order and named fig<N>_...; a
    `candidate: true` entry (proposed, not yet confirmed) needs no number of its own."""
    names = [e["name"] for e in entries]
    assert len(set(names)) == len(names), f"duplicate journal figure names: {names}"
    final = [e for e in entries if not e.get("candidate")]
    nums = [e["number"] for e in final]
    assert nums == list(range(1, len(final) + 1)), f"journal figure numbers must be 1..N in order: {nums}"
    for e in final:
        assert e["name"].startswith(f"fig{e['number']}_"), f"{e['name']} does not match Fig. {e['number']}"


def main() -> int:
    os.environ["SOURCE_DATE_EPOCH"] = "0"                  # no timestamps in the EPS files
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    check_entries(cfg["figures"])
    shutil.rmtree(OUT, ignore_errors=True)
    use_journal_style()
    fonts = font_record()
    by_module: dict[str, dict[str, dict]] = {}
    for e in cfg["figures"]:
        by_module.setdefault(e["module"], {})[e["source"]] = e
    tmp_out = figlib.OUT / "_journal_tmp"                   # anything a script writes outside save_* lands here
    real_out = figlib.OUT
    for module, entries in by_module.items():
        saver = JournalSaver(entries, cfg)
        mod = importlib.import_module(module)
        mod.save_figure, mod.use_style = saver, use_journal_style
        if hasattr(mod, "save_table"):
            mod.save_table = lambda *a, **k: None
        figlib.OUT = tmp_out
        try:
            mod.main()
        finally:
            figlib.OUT = real_out
        missing = set(entries) - set(saver.done)
        assert not missing, f"{module}.main() drew no figure named {missing}"
        for rec in saver.done.values():
            write_sidecar(rec, fonts)
            print(f"{rec['entry']['name']}: {rec['width_mm']} x {rec['height_mm']} mm, "
                  f"{rec['texts_raised_to_7pt']} texts raised to 7 pt, {rec['texts_darkened_for_contrast']} darkened")
    shutil.rmtree(tmp_out, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
