"""Stage 2 figures (M4a): seen vs unseen sites, patient level, v2.3 splits.

- stage2_risk_coverage (main text, v2.5): risk–coverage curves per main score (r1, r2, r3), seen-site (solid,
  results/m2b_stage1) vs unseen-site (dashed, results/m4a_stage2) queries, the unseen curve PREVALENCE-STANDARDISED:
  unseen queries reweighted to the seen-site no-match share π of the same split (no-match weight π/π_B, match weight
  (1−π)/(1−π_B)), because Group B has a lower no-match share by construction and the raw unseen curve sits lower for
  that reason alone; rows = encoders, columns = levels; mean over seeds (same step-function curve as
  figures/fig_risk_coverage.py).
- stage2_risk_coverage_raw (supplement): the same without reweighting.
- stage2_risk_vs_alpha: test risk of every certified frozen risk-controlled threshold against its α, seen vs
  unseen queries (one point per split × score × α; small horizontal offsets separate scores and sides);
  the dashed segments mark risk = α.

    python figures/fig_stage2.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fig_risk_coverage import GRID, curve  # noqa: E402
from figlib import ENCODER_NAMES, SCORE_NAMES, TRACKS, save_figure, use_style  # noqa: E402

from refusal.metrics import risk_coverage_weighted  # noqa: E402

# M3: every encoder with Stage 2 results, in the fixed order of figlib.ENCODER_NAMES
ENCODERS = [e for e in ENCODER_NAMES if (TRACKS["unseen"] / e / "per_query").is_dir()]
LEVELS = ["far", "near", "very_near"]
SCORES = ["r1", "r2", "r3"]
SIDES = {"seen": ("patient", "-"), "unseen": ("unseen", "--")}


def prevalence_weights(q: pd.DataFrame, pi: float) -> np.ndarray:
    """Weights giving query set ``q`` the no-match share ``pi`` (no-match: pi/pi_q, match: (1-pi)/(1-pi_q))."""
    nm = q.is_nomatch.to_numpy(bool)
    pq = nm.mean()
    return np.where(nm, pi / pq, (1 - pi) / (1 - pq))


def curve_weighted(q: pd.DataFrame, score: str, w: np.ndarray) -> np.ndarray:
    """Weighted selective risk on GRID (step function as ``curve``)."""
    err = q.is_nomatch.to_numpy(bool) | ~q.vote_correct.to_numpy(bool)
    cov, risk = risk_coverage_weighted(q[score].to_numpy(float), err, w)
    idx = np.minimum(np.searchsorted(cov, GRID - 1e-12, side="left"), len(cov) - 1)
    return risk[idx]


def risk_coverage_figure(standardised: bool) -> None:
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(len(ENCODERS), len(LEVELS), sharex=True, sharey=True, figsize=(7.0, 2.3 * len(ENCODERS)))
    colours = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    inputs = []
    for i, enc in enumerate(ENCODERS):
        for j, level in enumerate(LEVELS):
            ax = axes[i, j]
            qsets = {}
            for side, (track, _) in SIDES.items():
                files = sorted((TRACKS[track] / enc / "per_query").glob(f"{level}_seed*.csv.gz"))
                inputs += files
                qsets[side] = {f.name: pd.read_csv(f) for f in files}
            assert qsets["seen"].keys() == qsets["unseen"].keys()
            for side, (track, ls) in SIDES.items():
                for c, sc in zip(colours, SCORES):
                    if side == "unseen" and standardised:
                        ys = [curve_weighted(q, sc, prevalence_weights(q, qsets["seen"][n].is_nomatch.mean()))
                              for n, q in qsets[side].items()]
                        lab = f"{SCORE_NAMES[sc]}, unseen sites (standardised)"
                    else:
                        ys = [curve(q, sc) for q in qsets[side].values()]
                        lab = f"{SCORE_NAMES[sc]}, {side} sites"
                    ax.plot(GRID, np.mean(ys, axis=0), ls=ls, color=c, label=lab)
            ax.set_title(f"{ENCODER_NAMES[enc]}, {level}")
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            if i == len(ENCODERS) - 1:
                ax.set_xlabel("Coverage")
            if j == 0:
                ax.set_ylabel("Selective risk")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.tight_layout()
    fig.legend(handles, labels, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 0.0))
    save_figure(fig, "stage2_risk_coverage" if standardised else "stage2_risk_coverage_raw", __file__, inputs)
    plt.close(fig)


def certified_points(track: str, enc: str) -> tuple[pd.DataFrame, list[Path]]:
    d = TRACKS[track] / enc
    thr = pd.read_csv(d / "thresholds.csv")
    sm = pd.read_csv(d / "split_metrics.csv", dtype={"alpha": str})
    thr = thr[thr.certified & (thr.rule == "risk_controlled") & thr.score.isin(SCORES)].assign(
        alpha_s=lambda t: t.alpha.map(lambda a: f"{a:g}"))
    m = sm[(sm.metric == "risk") & (sm.rule == "risk_controlled")]
    pts = thr.merge(m[["split", "score", "alpha", "value"]], left_on=["split", "score", "alpha_s"],
                    right_on=["split", "score", "alpha"], suffixes=("", "_m")).dropna(subset=["value"])
    return pts, [d / "thresholds.csv", d / "split_metrics.csv"]


def risk_vs_alpha_figure() -> None:
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, len(ENCODERS), sharey=True, figsize=(7.0, 3.0))
    colours = {"seen": "#0072B2", "unseen": "#D55E00"}
    markers = dict(zip(SCORES, ["o", "s", "^"]))
    alphas = [0.05, 0.1, 0.2]
    inputs = []
    y_max = 0.0
    for ax, enc in zip(axes, ENCODERS):
        for si, (side, (track, _)) in enumerate(SIDES.items()):
            pts, ins = certified_points(track, enc)
            inputs += ins
            for ki, sc in enumerate(SCORES):
                p = pts[pts.score == sc]
                x = p.alpha.map(alphas.index).to_numpy(float) + (si - 0.5) * 0.36 + (ki - 1) * 0.1
                ax.scatter(x, p.value, s=12, marker=markers[sc], color=colours[side], alpha=0.7, linewidths=0,
                           label=f"{SCORE_NAMES[sc]}, {side} sites")
                y_max = max(y_max, p.value.max() if len(p) else 0.0)
        for i, a in enumerate(alphas):
            ax.plot([i - 0.45, i + 0.45], [a, a], color="black", ls="--", lw=0.9)
        ax.set_xticks(range(len(alphas)), [f"α = {a:g}" for a in alphas])
        ax.set_title(f"{ENCODER_NAMES[enc]}, risk-controlled, all levels")
    axes[0].set_ylabel("Test risk at the frozen threshold")
    axes[0].set_ylim(0, max(0.4, y_max + 0.02))
    handles, labels = axes[0].get_legend_handles_labels()
    fig.tight_layout()
    fig.legend(handles, labels, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 0.0))
    save_figure(fig, "stage2_risk_vs_alpha", __file__, inputs)
    plt.close(fig)


def main() -> int:
    if not TRACKS["unseen"].is_dir():
        print("no Stage 2 results yet; skipped")
        return 0
    use_style()
    risk_coverage_figure(standardised=True)
    risk_coverage_figure(standardised=False)
    risk_vs_alpha_figure()
    print("Stage 2 figures")
    return 0


if __name__ == "__main__":
    sys.exit(main())
