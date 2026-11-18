"""Shared helpers for every figure / table script (CLAUDE.md "Figures and tables: generated from results only").

- Inputs are files under results/ only; every output gets a sidecar <name>.json with the script, the git
  commit and the SHA-256 of every input file.
- Figures: figures/out/<name>.pdf and .png with the shared style (figures/style.mplstyle); metadata that
  would change on every run (creation date, software version) is stripped so reruns are byte-stable.
- Tables: figures/out/<name>.csv, .md and .tex. The .tex tables keep Unicode (r₁, α, –): compile with
  xelatex or lualatex.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures" / "out"
STYLE = ROOT / "figures" / "style.mplstyle"

ENCODER_NAMES = {"conch_v15": "CONCHv1.5", "resnet50": "ResNet-50", "uni2_h": "UNI2-h", "virchow2": "Virchow2"}
LEVEL_ORDER = ["far", "near", "very_near", "ho_BRCA", "ho_COAD", "ho_LUAD", "ho_LUSC"]   # 4x4: held-out diagnosis
SCORE_NAMES = {"r1": "r₁", "r2": "r₂", "r2_plain": "r₂-plain", "r3": "r₃", "r3_rank": "r₃-rank",
               "maha": "Mahalanobis gate"}
TRACKS = {   # result folders (per encoder: per_query/, thresholds.csv, split_metrics.csv; summary.csv)
    "tile": ROOT / "results" / "m2_stage1",                     # M2: single tile, v2.2 splits
    "patient": ROOT / "results" / "m2b_stage1",                 # M2b main: patient mosaic, v2.3 splits
    "patient_v22splits": ROOT / "results" / "m2b_stage1_v22splits",   # same-split check: patient, v2.2 splits
    "unseen": ROOT / "results" / "m4a_stage2",                  # M4a Stage 2: Group B queries, v2.3 splits
    "tcga4x4_seen": ROOT / "results" / "m4a_tcga4x4" / "seen",  # M4a confound-free 4x4 design
    "tcga4x4_unseen": ROOT / "results" / "m4a_tcga4x4" / "unseen",
    "tcga4x4_unseen_gpcc_jhu": ROOT / "results" / "m4a_tcga4x4" / "unseen_gpcc_jhu",
}
TRACK_NAMES = {"tile": "tile (v2.2 splits)", "patient": "patient (v2.3 splits)",
               "patient_v22splits": "patient (v2.2 splits)", "unseen": "patient, unseen sites (v2.3 splits)",
               "tcga4x4_seen": "4x4 design, seen sites", "tcga4x4_unseen": "4x4 design, unseen sites",
               "tcga4x4_unseen_gpcc_jhu": "4x4 design, unseen sites GPCC + JHU"}
STAGE1_TRACKS = ("tile", "patient", "patient_v22splits")
RQ2_DIR = ROOT / "results" / "m4a_stage2" / "rq2"
STAGE3_DIR = ROOT / "results" / "m4b_stage3"                  # M4b Stage 3: <repair>/<encoder>/per_query, rq3/


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _git(*args: str) -> str | None:
    try:
        return subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def rel(p: Path) -> str:
    return Path(p).resolve().relative_to(ROOT).as_posix()


def write_sidecar(name: str, script: str, inputs: list[Path], outputs: list[Path]) -> None:
    status = _git("status", "--porcelain", "--", "figures/*.py", "figures/style.mplstyle", "src")
    meta = {
        "name": name,
        "script": rel(Path(script)),
        "git_commit": _git("rev-parse", "HEAD"),
        "code_dirty": None if status is None else bool(status),   # figures/ or src/ differ from the commit
        "inputs": {rel(p): sha256(p) for p in sorted(set(map(Path, inputs)), key=rel)},
        "outputs": [rel(p) for p in outputs],
    }
    (OUT / f"{name}.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def use_style() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.style.use(STYLE)


def save_figure(fig, name: str, script: str, inputs: list[Path]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    outs = [OUT / f"{name}.pdf", OUT / f"{name}.png"]
    fig.savefig(outs[0], metadata={"CreationDate": None, "ModDate": None, "Producer": None, "Creator": None})
    fig.savefig(outs[1], metadata={"Software": None})
    write_sidecar(name, script, inputs, outs)


def _md(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for row in df.itertuples(index=False):
        lines.append("| " + " | ".join("" if pd.isna(v) else str(v).replace("|", "\\|") for v in row) + " |")
    return "\n".join(lines) + "\n"


def save_table(df: pd.DataFrame, name: str, script: str, inputs: list[Path], caption: str = "") -> None:
    """CSV (machine-readable), Markdown (reports) and LaTeX (paper) versions of one table."""
    OUT.mkdir(parents=True, exist_ok=True)
    outs = [OUT / f"{name}.csv", OUT / f"{name}.md", OUT / f"{name}.tex"]
    df.to_csv(outs[0], index=False, lineterminator="\n")
    head = f"<!-- generated by {rel(Path(script))} from results/ (sidecar {name}.json); do not edit -->\n"
    outs[1].write_text(head + (f"{caption}\n\n" if caption else "") + _md(df), encoding="utf-8", newline="\n")
    tex = df.to_latex(index=False, escape=True, na_rep="", caption=caption or None, label=f"tab:{name}")
    outs[2].write_text(f"% generated by {rel(Path(script))}; do not edit\n" + tex, encoding="utf-8", newline="\n")
    write_sidecar(name, script, inputs, outs)


def fmt_ci(mean: float, lo: float, hi: float, pct: bool = False, digits: int = 3) -> str:
    """'0.734 [0.722, 0.745]'; percentages as '10.6 [8.1, 13.0]'."""
    if pd.isna(mean):
        return "–"
    f = (lambda v: f"{100 * v:.1f}") if pct else (lambda v: f"{v:.{digits}f}")
    if pd.isna(lo) or pd.isna(hi):
        return f(mean)
    return f"{f(mean)} [{f(lo)}, {f(hi)}]"


def available_tracks(stage1_only: bool = False) -> dict[str, Path]:
    return {k: v for k, v in TRACKS.items()
            if (v / "summary.csv").is_file() and (k in STAGE1_TRACKS or not stage1_only)}


def read_summary(track_dir: Path) -> pd.DataFrame:
    s = pd.read_csv(track_dir / "summary.csv", dtype={"alpha": str, "rule": str, "score": str})
    s[["score", "rule", "alpha"]] = s[["score", "rule", "alpha"]].fillna("")
    return s


def n_seeds_per_level(track_dir: Path) -> dict[str, int]:
    """Number of splits per level, from the threshold files of the first encoder."""
    enc = sorted(d for d in track_dir.iterdir() if (d / "thresholds.csv").is_file())[0]
    t = pd.read_csv(enc / "thresholds.csv", usecols=["level", "seed"]).drop_duplicates()
    return t.groupby("level").size().to_dict()
