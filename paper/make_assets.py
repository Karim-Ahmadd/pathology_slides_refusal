"""P1: collect and format the paper assets from committed outputs only (no new analysis; nothing drawn by hand).

- paper/figures/      the 13 main-text figures in paper order (paper/figures.yaml): each source figure's own script
                      run again with the journal style at 174 mm (figures/make_journal.py machinery; inputs asserted
                      equal to figures/out/<source>.json) -> figNN_<name>.png (600 dpi, RGB, white) and .eps; the
                      committed figures/out/<source>.pdf is copied as figNN_<name>.pdf
- paper/tables/       Tables 2, 4, 5 (rows / columns of committed tables, values copied as strings) and Tables 7, 8
                      (short summaries of results/m6e_late_metrics/), CSV and Markdown
- paper/figure_captions.md, paper/table_captions.md
- paper/supplement/   S-tables and S-figures copied byte for byte from figures/out/ (and results/m6e_late_metrics/), the
                      deviations register as CSV + MD, and CONTENTS.md
- paper/ASSETS.json   every output file with its SHA-256 and its source file(s) with theirs (checked by check_assets.py)

    python paper/make_assets.py          # needs figures/out/ (make figures)
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

import pandas as pd
import yaml

PAPER = Path(__file__).resolve().parent
ROOT = PAPER.parent
FIG_OUT = ROOT / "figures" / "out"
LATE = ROOT / "results" / "m6e_late_metrics"
sys.path.insert(0, str(ROOT / "figures"))
import figlib  # noqa: E402

ENC = {"conch_v15": "CONCHv1.5", "resnet50": "ResNet-50", "uni2_h": "UNI2-h", "virchow2": "Virchow2"}
SCN = {"r1": "r₁", "r3": "r₃"}
LEVELS = ["far", "near", "very_near"]
TERC = ["common", "middle", "rare"]


def sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def rel(p: Path) -> str:
    return Path(p).resolve().relative_to(ROOT).as_posix()


def read_str(p: Path) -> pd.DataFrame:
    """A committed table exactly as written (every cell a string, nothing parsed or re-rounded)."""
    return pd.read_csv(p, dtype=str, keep_default_na=False)


def md(df: pd.DataFrame, head: str) -> str:
    cols = [str(c) for c in df.columns]
    lines = [head, "", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(v).replace("|", "\\|") for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines) + "\n"


def write_table(df: pd.DataFrame, stem: Path, head: str) -> list[Path]:
    stem.parent.mkdir(parents=True, exist_ok=True)
    csv, mdp = stem.with_suffix(".csv"), stem.with_suffix(".md")
    df.to_csv(csv, index=False, lineterminator="\n")
    mdp.write_text(md(df, head), encoding="utf-8", newline="\n")
    return [csv, mdp]


# ---------------------------------------------------------------- figures
def build_figures(manifest: dict) -> list[dict]:
    import make_journal as mj
    cfg_path = PAPER / "figures.yaml"
    entries = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))["figures"]
    names = [e["name"] for e in entries]
    assert [e["number"] for e in entries] == list(range(1, len(entries) + 1)) and len(set(names)) == len(names)
    assert all(e["name"].startswith(f"fig{e['number']:02d}_") for e in entries)
    out = PAPER / "figures"

    def check(es):                                      # paper names are fig01_..., not the journal's fig1_...
        assert [e["name"] for e in es] == names
    mj.OUT, mj.CONFIG, mj.check_entries = out, cfg_path, check
    mj.main()                                           # EPS + 600-dpi TIFF + caption .txt + sidecar per figure
    for e in entries:
        tif, png = out / f"{e['name']}.tif", out / f"{e['name']}.png"
        from PIL import Image
        img = Image.open(tif).convert("RGB")
        img.save(png, format="PNG", dpi=(600, 600))
        tif.unlink()                                    # *.tif is git-ignored; the PNG is the deliverable
        pdf_src = FIG_OUT / f"{e['source']}.pdf"
        pdf = out / f"{e['name']}.pdf"
        shutil.copyfile(pdf_src, pdf)
        side = json.loads((out / f"{e['name']}.json").read_text(encoding="utf-8"))
        side["outputs"] = [rel(png) if o.endswith(".tif") else o for o in side["outputs"]] + [rel(pdf)]
        side["png_pixels"], side["png_dpi"] = list(img.size), 600
        (out / f"{e['name']}.json").write_text(json.dumps(side, indent=2) + "\n", encoding="utf-8")
        src_side = FIG_OUT / f"{e['source']}.json"
        for f in (png, out / f"{e['name']}.eps", pdf):
            manifest[rel(f)] = {"sha256": sha256(f), "kind": "figure", "source": rel(src_side),
                                "source_sha256": sha256(src_side),
                                **({"copy_of": rel(pdf_src), "copy_of_sha256": sha256(pdf_src)} if f == pdf else {})}
        assert png.stat().st_size < 5e6, f"{png.name}: {png.stat().st_size} bytes (limit 5 MB)"
    lines = ["# Figure captions (main text)", "",
             "Generated by `paper/make_assets.py` from `paper/figures.yaml`; numbering = the manuscript's. Each figure is "
             "redrawn by its own script from committed results (provenance: `paper/figures/figNN_*.json`).", ""]
    lines += [f"**Fig. {e['number']}.** {' '.join(e['caption'].split())}  \n*File:* `paper/figures/{e['name']}.png` "
              f"(source `figures/out/{e['source']}`)\n" for e in entries]
    (PAPER / "figure_captions.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return entries


# ---------------------------------------------------------------- tables
DEMO_ROWS = ["PathoROB-TCGA cohort (all study patients)", "far, seed 0: unseen-site test (Group B)",
             "M5 analysis set (GDC whole slides)"]
T4_COLS = ["Encoder", "Level", "No-refusal risk (%)", "Top-5 macro-F1", "No-match share (%)"]
T5_TRACK = "patient (v2.3 splits)"


def table2() -> pd.DataFrame:
    d = read_str(FIG_OUT / "table_demographics.csv")
    t = d.set_index(d.columns[0]).loc[DEMO_ROWS].reset_index()
    return t


def table4() -> pd.DataFrame:
    return read_str(FIG_OUT / "stage1_patient_baselines.csv")[T4_COLS]


def table5() -> pd.DataFrame:
    d = read_str(FIG_OUT / "rq1_decision.csv")
    return d[d.Track == T5_TRACK].drop(columns=["Track"]).reset_index(drop=True)


def _rng(v: pd.Series, f) -> str:
    lo, hi = f(v.min()), f(v.max())
    return lo if lo == hi else f"{lo}–{hi}"


def table7() -> pd.DataFrame:
    f = pd.read_csv(LATE / "selective_f1.csv")
    o = pd.read_csv(LATE / "operating_point.csv")
    f = f[(f.dataset == "study") & (f.score_role == "primary")]
    o = o[(o.dataset == "study") & (o.score_role == "primary") & (o.alpha == 0.2)]
    f3 = lambda v: f"{v:.3f}"                       # noqa: E731  same rounding as figures/out/late_selective_f1
    p1 = lambda v: f"{100 * v:.1f}"                 # noqa: E731  same rounding as figures/out/late_operating_point
    rows = []
    for e in ENC:
        r = {"Encoder": ENC[e], "Score": SCN[f[f.encoder == e].score.iloc[0]]}
        for site in ["seen", "unseen"]:
            x = f[(f.encoder == e) & (f.site == site)]
            assert len(x) == len(LEVELS)
            r[f"Macro-F1, {site}: no refusal → 80% coverage"] = (f"{_rng(x.f1_no_refusal, f3)} → "
                                                                 f"{_rng(x.f1_selective, f3)}")
        for site in ["seen", "unseen"]:
            y = o[(o.encoder == e) & (o.site == site)]
            assert len(y) == len(LEVELS)
            r[f"FPIR (%), {site}, α = 20%"] = _rng(y.fpir, p1)
            r[f"FNIR (%), {site}, α = 20%"] = _rng(y.fnir, p1)
        rows.append(r)
    return pd.DataFrame(rows)


def table8() -> pd.DataFrame:
    b = pd.read_csv(LATE / "breakdown_rarity.csv")
    b = b[(b.dataset == "study") & (b.score_role == "primary") & (b.queries == "match")]
    a10, a20 = b[b.alpha == 0.1], b[b.alpha == 0.2]
    key = ["site", "encoder", "level", "rarity"]
    assert (a10.set_index(key).vote_error.sort_index() == a20.set_index(key).vote_error.sort_index()).all(), \
        "vote error must not depend on alpha"
    b = a20
    p1 = lambda v: f"{100 * v:.1f}"                 # noqa: E731
    rows = []
    for label, sel in [("All encoders (mean of 12 encoder × level cells)", b)] + \
                      [(f"{ENC[e]} ({SCN[b[b.encoder == e].score.iloc[0]]}; mean of 3 levels)", b[b.encoder == e])
                       for e in ENC]:
        r = {"Rows": label}
        for site in ["seen", "unseen"]:
            for t in TERC:
                v = sel[(sel.site == site) & (sel.rarity == t)].vote_error
                assert len(v) == (12 if sel is b else 3), (label, site, t, len(v))
                r[f"{site.capitalize()}: {t}"] = p1(v.mean())
        rows.append(r)
    return pd.DataFrame(rows)


TABLES = {
    "table2_demographics": (table2, [FIG_OUT / "table_demographics.csv"],
                            "Table 2. Demographics of the PathoROB-TCGA cohort, the unseen-site test set (Group B, "
                            "v2.3 split seed 0; the same patients at all three difficulty levels of a seed) and the M5 "
                            "analysis set (TCGA clinical data from the GDC; age at index in years, median [IQR])."),
    "table4_closed_set": (table4, [FIG_OUT / "stage1_patient_baselines.csv"],
                          "Table 4. Closed-set check and the cost of always answering (seen-site test, patient track, "
                          "v2.3 splits): risk with no refusal, true-label top-5 macro-F1 and the no-match share; mean "
                          "over 10 splits [95% patient-bootstrap CI]."),
    "table5_rq1_signal": (table5, [FIG_OUT / "rq1_decision.csv"],
                          "Table 5. RQ1 signal test (patient track, v2.3 splits): r₂ and r₃ vs r₁ on AUROC, FNIR@FPIR "
                          "5% and AURC; 'better' / 'worse' = Wilcoxon p < 0.05 over the 10 splits and a 95% "
                          "patient-bootstrap CI excluding 0."),
    "table7_late_metrics": (table7, [LATE / "selective_f1.csv", LATE / "operating_point.csv"],
                            "Table 7. Late metrics (M6e; planned in §12, computed after all other results were known), "
                            "PathoROB study, primary score per encoder; ranges over the three difficulty levels of the "
                            "mean over 10 splits. Macro-F1 of the top-5 vote on match queries with no refusal and at "
                            "80% coverage; FPIR / FNIR at the frozen risk-controlled threshold, α = 20% (an uncertified "
                            "split refuses everything: FPIR 0, FNIR 100%)."),
    "table8_rarity": (table8, [LATE / "breakdown_rarity.csv"],
                      "Table 8. Vote error of match queries by rarity tercile of the diagnosis (patients per diagnosis "
                      "in the cohort), seen and unseen hospitals, PathoROB study, primary scores; pooled over splits "
                      "per encoder × level, then averaged (late addition, M6e; descriptive). The vote error does not "
                      "depend on the threshold."),
}


def build_tables(manifest: dict) -> None:
    caps = ["# Table captions (main text)", "",
            "Tables 1, 3 and 6 are in the manuscript text. Values are copied as strings from the committed tables "
            "(Tables 2, 4, 5) or computed from committed result files with the same rounding (Tables 7, 8); "
            "`paper/check_assets.py` checks every value.", ""]
    for name, (fn, srcs, cap) in TABLES.items():
        for f in write_table(fn(), PAPER / "tables" / name, cap):
            manifest[rel(f)] = {"sha256": sha256(f), "kind": "table",
                                "sources": {rel(s): sha256(s) for s in srcs}}
        caps.append(f"- **{cap.split('. ', 1)[0]}.** {cap.split('. ', 1)[1]} (`paper/tables/{name}.csv`)")
    (PAPER / "table_captions.md").write_text("\n".join(caps) + "\n", encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- supplement
SUPPLEMENT = [   # (title, [committed source files]); tables copied as .csv + .md, figures as .png
    ("Demographics, all partitions (15 rows)", ["table_demographics"]),
    ("Level-1 metrics, all scores, seen sites (patient track, v2.3)", ["stage1_patient_level1"]),
    ("Level-1 metrics, all scores, unseen sites (patient track, v2.3)", ["stage2_unseen_level1"]),
    ("Level-2 metrics, main rules, all α, seen sites", ["stage1_patient_level2"]),
    ("Level-2 metrics, sensitivity rules (30% start, n_min start, SGR, hand-set without early stop), seen sites",
     ["stage1_patient_level2_sensitivity"]),
    ("Level-2 metrics, main rules, all α, unseen sites", ["stage2_unseen_level2"]),
    ("Level-2 metrics, sensitivity rules, unseen sites", ["stage2_unseen_level2_sensitivity"]),
    ("RQ1 rule part, per seed and pooled", ["rq1_rule", "rq1_rule_pooled"]),
    ("Tile-level track (M2) and tile vs patient", ["stage1_tile_level1", "stage1_tile_level2", "tile_vs_patient_level1"]),
    ("RQ2 decision with patient and hospital-cluster CIs", ["stage2_main_rq2_decision"]),
    ("RQ2 sensitivities: Wilcoxon, cluster bootstrap, without Barretos, diagnosis-standardised ΔAUROC",
     ["stage2_main_rq2_sensitivity"]),
    ("Leave-one-Group-B-hospital-out", ["stage2_main_loho"]),
    ("TCGA 4×4 subset (all four and GPCC + JHU only)", ["stage2_tcga4x4_rq2_decision", "stage2_tcga4x4_gpcc_jhu_rq2_decision"]),
    ("H6 paired encoder comparisons", ["m3_h6_pairs"]),
    ("RQ3 decision", ["stage3_rq3_decision"]),
    ("Local recalibration: eligibility and certification (cost)", ["stage3_recalibration"]),
    ("Oracle diagnosis-balanced centring (table and figure)", ["oracle_centring", "oracle_centring_closed.png"]),
    ("M7 decisions", ["m7_decisions"]),
    ("M7 risk–coverage curves, seen and unseen sites (figures)", ["m7_risk_coverage_seen.png", "m7_risk_coverage_unseen.png"]),
    ("Vault: primary decision", ["vault_primary"]),
    ("Vault: secondary comparisons", ["vault_secondary"]),
    ("Vault: certified seeds at α = 10% per encoder, level and site (figure)", ["vault_certified.png"]),
    ("Vault risk–coverage curves, seen and unseen sites (figures)", ["vault_risk_coverage_seen.png", "vault_risk_coverage_unseen.png"]),
    ("M5: decisions", ["m5_decisions"]),
    ("M5: guarantee check", ["m5_guarantee"]),
    ("M5: sensitivity sets", ["m5_sensitivity"]),
    ("M5: left-out patients and left-out sensitivity", ["m5_left_out", "m5_left_out_rq1", "m5_left_out_rq2"]),
    ("M5: TITAN agreement with the official embeddings", ["m5_titan_agreement"]),
    ("Late metrics (M6e): selective macro-F1, every dataset and score", ["late_selective_f1_all"]),
    ("Late metrics (M6e): FPIR / FNIR at the frozen threshold, every dataset, score and α", ["late_operating_point_all"]),
    ("Late metrics (M6e): breakdown by diagnosis and rarity (tables per level; full per-diagnosis CSVs)",
     ["late_breakdown_far", "late_breakdown_near", "late_breakdown_very_near",
      "results/m6e_late_metrics/breakdown_nomatch.csv", "results/m6e_late_metrics/breakdown_match.csv",
      "results/m6e_late_metrics/breakdown_rarity.csv"]),
    ("Raw (not prevalence-standardised) risk–coverage curves, Stage 2", ["stage2_risk_coverage_raw.png"]),
    ("Raw (not prevalence-standardised) risk–coverage curves, M5", ["m5_fig_risk_coverage_raw.png"]),
    ("Deviations register (docs/deviations.md as a table)", ["docs/deviations.md"]),
]


def _sources(item: str) -> list[Path]:
    if "/" in item:
        return [ROOT / item]
    if item.endswith(".png"):
        return [FIG_OUT / item]
    return [FIG_OUT / f"{item}.csv", FIG_OUT / f"{item}.md"]


def deviations_table(src: Path) -> pd.DataFrame:
    """Every Markdown table row of docs/deviations.md, with its section (A, B, C)."""
    rows, section, header = [], "", None
    for line in src.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section, header = line[3:].strip(), None
        elif line.startswith("|") and not re.match(r"^\|[-| ]+\|$", line):
            cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
            if header is None:
                header = cells
            else:
                assert len(cells) == len(header), line
                rows.append({"Section": section, **dict(zip(header, cells))})
    return pd.DataFrame(rows)


def build_supplement(manifest: dict) -> None:
    # Fig. 7's caption cites "Supplementary Table S04": keep that item where it is
    assert SUPPLEMENT[3][0].startswith("Level-2 metrics, main rules, all α, seen sites")
    assert SUPPLEMENT[21][1] == ["vault_certified.png"]          # Fig. 11's caption cites S22
    out = PAPER / "supplement"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    lines = ["# Supplement contents (S-tables and S-figures)", "",
             "Generated by `paper/make_assets.py`. Every file is a byte-for-byte copy of a committed output (SHA-256 in "
             "`paper/ASSETS.json`), except the deviations register, converted to a table. Captions are in each "
             "Markdown file (first lines) or in the source figure's sidecar.", "",
             "| S | Content | Files | Source |", "|---|---|---|---|"]
    for i, (title, items) in enumerate(SUPPLEMENT, 1):
        files, srcs = [], []
        for item in items:
            for s in _sources(item):
                assert s.is_file(), s
                if s.name == "deviations.md":
                    d = deviations_table(s)
                    for f in write_table(d, out / f"S{i:02d}_deviations",
                                         "Deviations register (docs/deviations.md), one row per item."):
                        manifest[rel(f)] = {"sha256": sha256(f), "kind": "supplement", "sources": {rel(s): sha256(s)}}
                        files.append(f.name)
                else:
                    stem = s.stem if s.suffix != ".csv" or s.parent == FIG_OUT else f"m6e_{s.stem}"
                    dst = out / f"S{i:02d}_{stem}{s.suffix}"
                    shutil.copyfile(s, dst)
                    manifest[rel(dst)] = {"sha256": sha256(dst), "kind": "supplement", "copy_of": rel(s),
                                          "copy_of_sha256": sha256(s)}
                    files.append(dst.name)
                srcs.append(rel(s))
        lines.append(f"| S{i:02d} | {title} | {', '.join(f'`{f}`' for f in files)} | "
                     f"{', '.join(f'`{s}`' for s in dict.fromkeys(srcs))} |")
    (out / "CONTENTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    os.chdir(ROOT)
    manifest: dict = {}
    build_figures(manifest)
    build_tables(manifest)
    build_supplement(manifest)
    (PAPER / "ASSETS.json").write_text(json.dumps(dict(sorted(manifest.items())), indent=1) + "\n",
                                       encoding="utf-8", newline="\n")
    print(f"{len(manifest)} asset files; see paper/ASSETS.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
