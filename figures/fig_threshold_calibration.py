"""Calibration coverage vs test risk of the certified risk-controlled thresholds, against α (M2b report figure (c);
methodology §6, §12 Level 2).

One point per certified (split, score, rule, α) for scores r1 / r2 / r3: x = share of calibration queries the
frozen threshold answers (thresholds.csv: cal_answered / cal_n), y = test risk on the seen-site test
(split_metrics.csv). The dashed line is α; points above it are splits where the guarantee's target was missed
on test (expected in at most δ = 5% of splits per setting if calibration and test queries are exchangeable).

Output figures/out/threshold_calibration.{pdf,png,json}.

    python figures/fig_threshold_calibration.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, TRACK_NAMES, available_tracks, save_figure, use_style  # noqa: E402

RULES = {"risk_controlled": "o", "risk_controlled_cov30": "s", "risk_controlled_nmin": "^"}


def rule_names(track_dir: Path) -> dict[str, str]:
    """Rule -> label with its actual scan start (main start differs by track: tile 30%, patient 10%)."""
    t = yaml.safe_load((track_dir / "summary_config.yaml").read_text(encoding="utf-8"))["config"]["thresholds"]
    names = {"risk_controlled": f"{round(100 * t['min_coverage_start'])}% start (main)",
             "risk_controlled_nmin": "n_min start"}
    if "alt_coverage_start" in t:
        names["risk_controlled_cov30"] = f"{round(100 * t['alt_coverage_start'])}% start"
    return names


SCORES = ["r1", "r2", "r3"]
ALPHAS = [0.05, 0.1, 0.2]


def certified_points(track_dir: Path) -> tuple[pd.DataFrame, list[Path]]:
    rows, inputs = [], []
    for enc_dir in sorted(d for d in track_dir.iterdir() if (d / "thresholds.csv").is_file()):
        thr, sm = enc_dir / "thresholds.csv", enc_dir / "split_metrics.csv"
        inputs += [thr, sm]
        t = pd.read_csv(thr)
        m = pd.read_csv(sm, dtype={"alpha": str})
        m = m[m.metric == "risk"].rename(columns={"value": "test_risk"})
        t = t[t.certified & t.rule.isin(RULES) & t.score.isin(SCORES)].copy()
        t["alpha_s"] = t.alpha.map(lambda a: f"{a:g}")
        t = t.merge(m[["split", "score", "rule", "alpha", "test_risk"]],
                    left_on=["split", "score", "rule", "alpha_s"], right_on=["split", "score", "rule", "alpha"],
                    suffixes=("", "_m"))
        t["cal_coverage"] = t.cal_answered / t.cal_n
        rows.append(t.assign(encoder=enc_dir.name))
    return (pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()), inputs


def main() -> int:
    use_style()
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, len(ALPHAS), sharey=True, figsize=(7.0, 2.8))
    colours = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    inputs = []
    groups = []
    for track, d in available_tracks(stage1_only=True).items():
        pts, ins = certified_points(d)
        inputs += ins + [d / "summary_config.yaml"]
        names = rule_names(d)
        for enc in sorted(pts.encoder.unique()) if len(pts) else []:
            groups.append((track, enc, pts[pts.encoder == enc], names))
    y_max = max([0.4] + [g[2].test_risk.max() + 0.02 for g in groups if len(g[2])])   # never clip a point
    for ax, a in zip(axes, ALPHAS):
        for gi, (track, enc, pts, names) in enumerate(groups):
            for rule, marker in RULES.items():
                if rule not in names:
                    continue
                p = pts[(pts.alpha == a) & (pts.rule == rule)]
                ax.scatter(p.cal_coverage, p.test_risk, marker=marker, s=14, color=colours[gi % len(colours)],
                           alpha=0.75, linewidths=0,
                           label=f"{TRACK_NAMES[track]}, {ENCODER_NAMES[enc]}, {names[rule]}")
        ax.axhline(a, color="black", ls="--", lw=0.9)
        ax.set_title(f"α = {a:g}")
        ax.set_xlabel("Calibration coverage")
        ax.set_xlim(0, 1)
    axes[0].set_ylabel("Test risk")
    axes[0].set_ylim(0, y_max)
    handles, labels = [], []
    for ax in axes:                                   # one legend entry per (track, encoder, rule) that has points
        for h, lab in zip(*ax.get_legend_handles_labels()):
            if lab not in labels and len(h.get_offsets()):
                handles.append(h)
                labels.append(lab)
    order = sorted(range(len(labels)), key=lambda i: labels[i])          # grouped by track, encoder, rule
    handles, labels = [handles[i] for i in order], [labels[i] for i in order]
    fig.tight_layout()
    fig.legend(handles, labels, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 0.0))
    save_figure(fig, "threshold_calibration", __file__, inputs)
    print("threshold calibration figure")
    return 0


if __name__ == "__main__":
    sys.exit(main())
