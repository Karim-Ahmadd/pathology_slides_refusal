"""Risk–coverage curves per refusal score (M2b report figure (b); methodology §12).

From the per-query files (results/<track>/<encoder>/per_query/*.csv.gz): for every split, the selective
risk of answering the most confident queries (ties answered together, refusal.metrics.risk_coverage) read
off a coverage grid as a step function, then averaged over the 10 seeds of a level.
Error = no-match query, or wrong top-5 vote (§4).

Outputs (CONCHv1.5):
- risk_coverage_tile_vs_patient_conch_v15: tile vs patient on the SAME v2.2 splits (far, very_near), so the
  difference is the query unit only;
- risk_coverage_patient_v23_conch_v15: the patient track on the v2.3 splits (far, near, very_near).

    python figures/fig_risk_coverage.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, SCORE_NAMES, TRACK_NAMES, TRACKS, save_figure, use_style  # noqa: E402

from refusal.metrics import risk_coverage  # noqa: E402

ENCODER = "conch_v15"
SCORES = ["r1", "r2", "r3", "maha"]
GRID = np.linspace(0.01, 1.0, 100)
FIGURES = {   # name -> (levels, {track: line style})
    f"risk_coverage_tile_vs_patient_{ENCODER}": (["far", "very_near"], {"patient_v22splits": "-", "tile": "--"}),
    f"risk_coverage_patient_v23_{ENCODER}": (["far", "near", "very_near"], {"patient": "-"}),
}


def curve(q: pd.DataFrame, score: str) -> np.ndarray:
    """Selective risk on GRID for one split (step function: smallest answered set with coverage >= c)."""
    err = q.is_nomatch.to_numpy(bool) | ~q.vote_correct.to_numpy(bool)
    rc = risk_coverage(q[score].to_numpy(float), err)
    idx = np.minimum(np.searchsorted(rc.coverage, GRID - 1e-12, side="left"), len(rc.coverage) - 1)
    return rc.risk[idx]


def plot(name: str, levels: list[str], tracks: dict[str, str]) -> None:
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, len(levels), sharey=True)
    inputs = []
    colours = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    for ax, level in zip(axes, levels):
        for track, ls in tracks.items():
            files = sorted((TRACKS[track] / ENCODER / "per_query").glob(f"{level}_seed*.csv.gz"))
            inputs += files
            qs = [pd.read_csv(f) for f in files]
            for c, sc in zip(colours, SCORES):
                mean = np.mean([curve(q, sc) for q in qs], axis=0)
                ax.plot(GRID, mean, ls=ls, color=c, label=f"{SCORE_NAMES[sc]}, {TRACK_NAMES[track]}")
        ax.set_title(f"{ENCODER_NAMES[ENCODER]}, {level} ({len(files)} seeds)")
        ax.set_xlabel("Coverage")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
    axes[0].set_ylabel("Selective risk (errors among answered)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.tight_layout()
    fig.legend(handles, labels, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 0.0))
    save_figure(fig, name, __file__, inputs)
    plt.close(fig)


def main() -> int:
    use_style()
    for name, (levels, tracks) in FIGURES.items():
        plot(name, levels, tracks)
        print(f"risk-coverage figure {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
