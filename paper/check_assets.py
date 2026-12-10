"""P1 checks: every paper asset equals its committed source (paper/make_assets.py wrote them).

- every file listed in paper/ASSETS.json exists with that SHA-256, and every file under paper/figures, paper/tables and
  paper/supplement is listed;
- copies (supplement files, figure PDFs) are byte-identical to the committed source today;
- figures: each sidecar's inputs equal those of the committed figures/out/<source>.json (same data, same script), the PNG
  is RGB at 600 dpi;
- Tables 2, 4, 5: every cell equals the cell of the committed source table (matched by row key and column name);
- Tables 7, 8: every cell is recomputed here, independently of make_assets.py, from results/m6e_late_metrics/.
Prints PASS / FAIL; exit code 1 on any failure.

    python paper/check_assets.py
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

PAPER = Path(__file__).resolve().parent
ROOT = PAPER.parent
FIG_OUT = ROOT / "figures" / "out"
LATE = ROOT / "results" / "m6e_late_metrics"
fails: list[str] = []


def ok(cond: bool, msg: str) -> None:
    if not cond:
        fails.append(msg)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def s(p: Path) -> pd.DataFrame:
    return pd.read_csv(p, dtype=str, keep_default_na=False)


def check_manifest() -> int:
    man = json.loads((PAPER / "ASSETS.json").read_text(encoding="utf-8"))
    for f, m in man.items():
        p = ROOT / f
        ok(p.is_file() and sha(p) == m["sha256"], f"{f}: missing or SHA-256 differs from ASSETS.json")
        if "copy_of" in m:
            src = ROOT / m["copy_of"]
            ok(src.is_file() and sha(src) == m["copy_of_sha256"] and sha(src) == sha(p),
               f"{f}: not byte-identical to {m['copy_of']}")
        for src, h in m.get("sources", {}).items():
            ok(sha(ROOT / src) == h, f"{f}: source {src} changed since the asset was built")
        if m["kind"] == "figure":
            ok(sha(ROOT / m["source"]) == m["source_sha256"], f"{f}: source sidecar changed")
    on_disk = {p.relative_to(ROOT).as_posix() for d in ("figures", "tables", "supplement")
               for p in (PAPER / d).rglob("*") if p.is_file() and p.suffix not in (".json", ".txt")
               and p.name != "CONTENTS.md"}
    ok(on_disk <= set(man), f"files not in ASSETS.json: {sorted(on_disk - set(man))[:5]}")
    return len(man)


def check_figures() -> int:
    from PIL import Image
    n = 0
    for side in sorted((PAPER / "figures").glob("fig*.json")):
        meta = json.loads(side.read_text(encoding="utf-8"))
        src = json.loads((FIG_OUT / f"{meta['source_figure']}.json").read_text(encoding="utf-8"))
        ok(meta["inputs"] == src["inputs"], f"{side.name}: inputs differ from figures/out/{meta['source_figure']}.json")
        png = side.with_suffix(".png")
        img = Image.open(png)
        dpi = img.info.get("dpi", (0, 0))
        ok(img.mode == "RGB" and round(dpi[0]) == 600, f"{png.name}: mode {img.mode}, dpi {dpi}")
        ok(sha(side.with_suffix(".pdf")) == sha(FIG_OUT / f"{meta['source_figure']}.pdf"), f"{side.name}: PDF differs")
        n += 1
    ok(n == 13, f"{n} figures, expected 13")
    return n


def same_cells(paper_tab: pd.DataFrame, src: pd.DataFrame, key: list[str], name: str) -> int:
    srci = src.set_index(key)
    n = 0
    for _, r in paper_tab.iterrows():
        k = tuple(r[c] for c in key) if len(key) > 1 else r[key[0]]
        ok(k in srci.index, f"{name}: row {k} not in the source")
        if k not in srci.index:
            continue
        row = srci.loc[k]
        for c in paper_tab.columns:
            if c in key:
                continue
            ok(r[c] == row[c], f"{name}: {k} / {c}: '{r[c]}' != source '{row[c]}'")
            n += 1
    return n


def rng(vals, fmt) -> str:
    lo, hi = fmt(min(vals)), fmt(max(vals))
    return lo if lo == hi else f"{lo}–{hi}"


def check_tables() -> int:
    t = PAPER / "tables"
    n = same_cells(s(t / "table2_demographics.csv"), s(FIG_OUT / "table_demographics.csv"), ["Partition"], "Table 2")
    ok(len(s(t / "table2_demographics.csv")) == 3, "Table 2: 3 rows expected")
    n += same_cells(s(t / "table4_closed_set.csv"), s(FIG_OUT / "stage1_patient_baselines.csv"),
                    ["Encoder", "Level"], "Table 4")
    src5 = s(FIG_OUT / "rq1_decision.csv")
    src5 = src5[src5.Track == "patient (v2.3 splits)"]
    p5 = s(t / "table5_rq1_signal.csv")
    ok(len(p5) == len(src5), "Table 5: row count differs from the v2.3 patient rows")
    n += same_cells(p5, src5, ["Encoder", "Level", "Score vs r₁"], "Table 5")
    # Table 7, recomputed from the result CSVs
    f = pd.read_csv(LATE / "selective_f1.csv")
    o = pd.read_csv(LATE / "operating_point.csv")
    names = {"CONCHv1.5": "conch_v15", "ResNet-50": "resnet50", "UNI2-h": "uni2_h", "Virchow2": "virchow2"}
    for _, r in s(t / "table7_late_metrics.csv").iterrows():
        e = names[r.Encoder]
        for site in ("seen", "unseen"):
            x = f.query("dataset == 'study' and score_role == 'primary' and encoder == @e and site == @site")
            want = (f"{rng(x.f1_no_refusal, lambda v: f'{v:.3f}')} → "
                    f"{rng(x.f1_selective, lambda v: f'{v:.3f}')}")
            ok(r[f"Macro-F1, {site}: no refusal → 80% coverage"] == want, f"Table 7 {e} {site} F1")
            y = o.query("dataset == 'study' and score_role == 'primary' and encoder == @e and site == @site "
                        "and alpha == 0.2")
            for m in ("fpir", "fnir"):
                ok(r[f"{m.upper()} (%), {site}, α = 20%"] == rng(y[m], lambda v: f"{100 * v:.1f}"),
                   f"Table 7 {e} {site} {m}")
            n += 3
    # Table 8, recomputed
    b = pd.read_csv(LATE / "breakdown_rarity.csv").query(
        "dataset == 'study' and score_role == 'primary' and queries == 'match' and alpha == 0.2")
    for _, r in s(t / "table8_rarity.csv").iterrows():
        enc = next((v for k, v in names.items() if r.Rows.startswith(k + " ")), None)
        sel = b if enc is None else b[b.encoder == enc]
        for site in ("seen", "unseen"):
            for terc in ("common", "middle", "rare"):
                v = sel[(sel.site == site) & (sel.rarity == terc)].vote_error.mean()
                ok(r[f"{site.capitalize()}: {terc}"] == f"{100 * v:.1f}", f"Table 8 {r.Rows} {site} {terc}")
                n += 1
    return n


def main() -> int:
    a = check_manifest()
    nf = check_figures()
    nt = check_tables()
    if fails:
        for x in fails[:30]:
            print("FAIL", x)
        print(f"FAIL: {len(fails)} problems")
        return 1
    print(f"PASS: {a} asset files match ASSETS.json and their committed sources; {nf} figures from committed "
          f"outputs (same inputs, 600 dpi RGB, PDF identical); {nt} table values equal their source")
    return 0


if __name__ == "__main__":
    sys.exit(main())
