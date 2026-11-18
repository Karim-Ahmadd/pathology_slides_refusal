"""Stage 3 figures (M4b): repairs on Group B queries, patient level, v2.3 splits.

- stage3_gap_closed: gap closed per repair (results/m4b_stage3/rq3/decisions.csv) with 95% bootstrap CIs; left column
  AUROC gap (embedding / image repairs, scores r1 / r2 / r3), right column standardised-risk gap at the frozen
  risk-controlled threshold, α = 20% (Z-norm and recalibration, primary score); rows = encoders; filled markers =
  cells where Stage 2 declared degradation, hollow = not declared (shown for reference, no verdict). Dashed lines at
  0 (no change), 0.5 (the RQ3 bar) and 1 (gap fully closed). Points outside [-2, 2] are clipped to the frame. Only cells
  with a gap in that metric and >= MIN_SEEDS seeds with values on all three sides are drawn (others have no gap closed).
- stage3_risk_coverage: prevalence-standardised risk–coverage curves of each encoder's primary score: seen sites
  (solid), Group B without repair (dashed) and with each label-free repair (dotted); Group B queries reweighted to the
  seen-site no-match share of the split; mean over seeds.
- stage3_closed_set: change in closed-set top-5 accuracy (repaired − none, points, 95% CI) per embedding / image
  repair and level; dashed line at −2 points (the RQ3 allowance).

    python figures/fig_stage3.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fig_risk_coverage import GRID, curve  # noqa: E402
from fig_stage2 import curve_weighted, prevalence_weights  # noqa: E402
from figlib import ENCODER_NAMES, OUT, SCORE_NAMES, STAGE3_DIR, TRACKS, save_figure, use_style  # noqa: E402
from tables_stage2 import MIN_SEEDS  # noqa: E402
from tables_stage3 import REPAIR_NAMES  # noqa: E402

# M3: every encoder with Stage 3 results, in the fixed order of figlib.ENCODER_NAMES
ENCODERS = [e for e in ENCODER_NAMES if (STAGE3_DIR / "centring" / e / "per_query").is_dir()]
LEVELS = ["far", "near", "very_near"]
CLIP = 2.0


def gap_closed_figure(d: pd.DataFrame, inputs: list[Path]) -> None:
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(len(ENCODERS), 2, figsize=(7.0, 2.3 * len(ENCODERS)), sharey=True)
    colours = dict(zip(LEVELS, plt.rcParams["axes.prop_cycle"].by_key()["color"]))
    for i, enc in enumerate(ENCODERS):
        for j, (metric, sel) in enumerate([("auroc", d.metric == "auroc"),
                                           ("risk_std", (d.metric == "risk_std") & np.isclose(d.alpha, 0.2))]):
            ax = axes[i, j]
            g = d[(d.encoder == enc) & sel]
            cats = list(dict.fromkeys((r.repair, r.score) for r in g.itertuples()))
            for k, (rp, sc) in enumerate(cats):
                for li, lv in enumerate(LEVELS):
                    r = g[(g.repair == rp) & (g.score == sc) & (g.level == lv)]
                    if r.empty or not np.isfinite(r.gap_closed.iloc[0]) or r.n_paired_seeds.iloc[0] < MIN_SEEDS:
                        continue
                    r = r.iloc[0]
                    x = k + (li - 1) * 0.22
                    y = float(np.clip(r.gap_closed, -CLIP, CLIP))
                    lo, hi = (float(np.clip(v, -CLIP, CLIP)) for v in (r.gap_closed_ci_low, r.gap_closed_ci_high))
                    ax.errorbar(x, y, yerr=[[max(y - lo, 0)], [max(hi - y, 0)]], fmt="o", ms=4, color=colours[lv],
                                mfc=colours[lv] if r.stage2_declared else "white", lw=0.9)
            for yl, ls in ((0, "-"), (0.5, "--"), (1, ":")):
                ax.axhline(yl, color="black", lw=0.7, ls=ls)
            ax.set_xticks(range(len(cats)), [f"{REPAIR_NAMES[rp]}\n{SCORE_NAMES[sc]}" for rp, sc in cats],
                          rotation=60, ha="right", fontsize=6)
            ax.set_ylim(-CLIP - 0.1, CLIP + 0.1)
            ax.set_title(f"{ENCODER_NAMES[enc]}: {'AUROC gap' if metric == 'auroc' else 'std. risk gap, RC α = 0.2'}")
            if j == 0:
                ax.set_ylabel("Gap closed")
    from matplotlib.lines import Line2D
    handles = [Line2D([], [], marker="o", ls="", color=colours[lv], label=lv) for lv in LEVELS]
    handles.append(Line2D([], [], marker="o", ls="", color="grey", mfc="white", label="no Stage 2 degradation"))
    fig.tight_layout()
    fig.legend(handles=handles, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 0.0))
    save_figure(fig, "stage3_gap_closed", __file__, inputs)
    plt.close(fig)


def risk_coverage_figure(primary: dict, inputs: list[Path]) -> None:
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(len(ENCODERS), len(LEVELS), sharex=True, sharey=True, figsize=(7.0, 2.3 * len(ENCODERS)))
    colours = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    repairs = [r for r in ("centring", "combat", "reinhard", "znorm")]
    ins = []
    for i, enc in enumerate(ENCODERS):
        sc = primary[enc]
        for j, lv in enumerate(LEVELS):
            ax = axes[i, j]
            seen = {f.name: pd.read_csv(f) for f in sorted((TRACKS["patient"] / enc / "per_query").glob(f"{lv}_seed*.csv.gz"))}
            ins += [TRACKS["patient"] / enc / "per_query" / n for n in seen]
            sides = [("seen sites", None, "-", "black"), ("Group B, no repair", TRACKS["unseen"], "--", "black")]
            sides += [(f"Group B, {REPAIR_NAMES[r]}", STAGE3_DIR / r, ":", c) for r, c in zip(repairs, colours)]
            for lab, base, ls, col in sides:
                if base is None:
                    ys = [curve(q, sc) for q in seen.values()]
                else:
                    files = [base / enc / "per_query" / n for n in seen]
                    if not all(f.is_file() for f in files):
                        continue
                    ins += files
                    ys = []
                    for n, f in zip(seen, files):
                        q = pd.read_csv(f)
                        ys.append(curve_weighted(q, sc, prevalence_weights(q, seen[n].is_nomatch.mean())))
                ax.plot(GRID, np.mean(ys, axis=0), ls=ls, color=col, lw=1.1, label=lab)
            ax.set_title(f"{ENCODER_NAMES[enc]} {SCORE_NAMES[sc]}, {lv}")
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            if i == len(ENCODERS) - 1:
                ax.set_xlabel("Coverage")
            if j == 0:
                ax.set_ylabel("Selective risk (standardised)")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.tight_layout()
    fig.legend(handles, labels, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 0.0))
    save_figure(fig, "stage3_risk_coverage", __file__, inputs + ins)
    plt.close(fig)


def closed_set_figure(m: pd.DataFrame, inputs: list[Path]) -> None:
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, len(ENCODERS), figsize=(7.0, 2.8), sharey=True)
    colours = dict(zip(LEVELS, plt.rcParams["axes.prop_cycle"].by_key()["color"]))
    g = m[m.metric == "top5_accuracy"]
    for ax, enc in zip(axes, ENCODERS):
        x = g[g.encoder == enc]
        reps = [r for r in REPAIR_NAMES if r in set(x.repair)]
        for k, rp in enumerate(reps):
            for li, lv in enumerate(LEVELS):
                r = x[(x.repair == rp) & (x.level == lv)]
                if r.empty:
                    continue
                r = r.iloc[0]
                ax.errorbar(k + (li - 1) * 0.22, 100 * r["diff"],
                            yerr=[[100 * (r["diff"] - r.diff_ci_low)], [100 * (r.diff_ci_high - r["diff"])]],
                            fmt="o", ms=4, color=colours[lv], lw=0.9, label=lv if k == 0 else None)
        ax.axhline(0, color="black", lw=0.7)
        ax.axhline(-2, color="black", lw=0.7, ls="--")
        ax.set_xticks(range(len(reps)), [REPAIR_NAMES[r] for r in reps])
        ax.set_title(ENCODER_NAMES[enc])
    axes[0].set_ylabel("Top-5 accuracy change (points)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.tight_layout()
    fig.legend(handles, labels, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 0.0))
    save_figure(fig, "stage3_closed_set", __file__, inputs)
    plt.close(fig)


def main() -> int:
    rq3 = STAGE3_DIR / "rq3"
    fm, fd = rq3 / "repair_metrics.csv", rq3 / "decisions.csv"
    if not (fm.is_file() and fd.is_file()):
        print("no Stage 3 results yet; skipped")
        return 0
    use_style()
    d = pd.read_csv(fd)
    m = pd.read_csv(fm)
    pfile = OUT / "primary_score.json"
    primary = json.loads(pfile.read_text(encoding="utf-8"))["primary_score"]
    gap_closed_figure(d, [fd])
    risk_coverage_figure(primary, [pfile])
    closed_set_figure(m, [fm])
    print("Stage 3 figures")
    return 0


if __name__ == "__main__":
    sys.exit(main())
