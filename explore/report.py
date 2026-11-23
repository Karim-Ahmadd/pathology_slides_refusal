"""EXPLORATION: shared output of every idea (docs/exploration.md rule 5) - NOT a study result.

``write_idea(idea, per_split)``: per_split rows from ``sandbox.evaluate_scores`` that include the references
"primary" and "tc". Writes explore/results/<idea>/{per_split,yardstick,vs_primary,vs_tc}.csv and a quick figure
explore/figures/<idea>_yardstick.png (ΔAURC vs the primary score per encoder, level and site).
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import sandbox  # noqa: E402

# references every idea is compared with (besides the primary score); CMC is a reference from X2 on (v2.12)
REFS = ("tc", "ctrl_r1r3", "cmc")


def write_idea(idea: str, per_split: pd.DataFrame, info: dict | None = None) -> dict[str, pd.DataFrame]:
    out = sandbox.RESULTS / idea
    out.mkdir(parents=True, exist_ok=True)
    per_split = per_split.sort_values(["encoder", "score", "level", "seed", "site"], kind="mergesort")
    per_split.to_csv(out / "per_split.csv", index=False, lineterminator="\n", float_format="%.6g")
    ys = sandbox.yardstick(per_split)
    ys.to_csv(out / "yardstick.csv", index=False, lineterminator="\n", float_format="%.4f")
    refs = [r for r in REFS if r in set(per_split.score)]
    cands = [s for s in per_split.score.unique() if s not in ("primary", *REFS)]
    encs = list(per_split.encoder.unique())                              # X2: may include conch_v1 (fifth encoder)
    vp = pd.concat([sandbox.compare(per_split, c, {e: "primary" for e in encs}) for c in cands + refs],
                   ignore_index=True)
    vp.to_csv(out / "vs_primary.csv", index=False, lineterminator="\n", float_format="%.4f")
    vs = {}
    for ref in refs:
        vs[ref] = v = pd.concat([sandbox.compare(per_split, c, {e: ref for e in encs}) for c in cands],
                      ignore_index=True) if cands else pd.DataFrame()
        v.to_csv(out / f"vs_{ref}.csv", index=False, lineterminator="\n", float_format="%.4f")
    sandbox.write_run(out / "run.json", {"idea": idea, "scores": sorted(per_split.score.unique()), **(info or {})})
    figure(idea, vp)
    return {"yardstick": ys, "vs_primary": vp, **{f"vs_{r}": v for r, v in vs.items()}}


def figure(idea: str, vp: pd.DataFrame) -> None:
    sandbox.FIGURES.mkdir(parents=True, exist_ok=True)
    scores = list(dict.fromkeys(vp.candidate))
    encs = [e for e in (*sandbox.ENCODERS, "conch_v1") if e in set(vp.encoder)]
    fig, axes = plt.subplots(2, len(encs), figsize=(3.5 * len(encs), 6), sharey=True, squeeze=False)
    for i, site in enumerate(("seen", "unseen")):
        for j, enc in enumerate(encs):
            ax = axes[i, j]
            d = vp[(vp.site == site) & (vp.encoder == enc)]
            w = 0.8 / max(len(scores), 1)
            for k, s in enumerate(scores):
                v = [d[(d.candidate == s) & (d.level == lv)].d_aurc.mean() for lv in sandbox.LEVELS]
                ax.bar(np.arange(3) + k * w - 0.4 + w / 2, v, w, label=s)
            ax.axhline(0, color="k", lw=0.8)
            ax.set_xticks(range(3), sandbox.LEVELS)
            ax.set_title(f"{enc} - {site}", fontsize=9)
            if j == 0:
                ax.set_ylabel("ΔAURC vs primary (lower = better)")
    axes[0, 0].legend(fontsize=7)
    fig.suptitle(f"{sandbox.TITLE}\n{idea}: mean ΔAURC vs each encoder's primary score, sandbox seeds 300-309")
    fig.tight_layout()
    fig.savefig(sandbox.FIGURES / f"{idea}_yardstick.png", dpi=110)
    plt.close(fig)


def load_tables(encoders=sandbox.ENCODERS, names=None) -> dict[tuple[str, str], pd.DataFrame]:
    names = names or sandbox.split_names()
    return {(e, n): sandbox.load_base(e, n) for e in encoders for n in names}


def short(vp: pd.DataFrame, cand: str) -> str:
    """One line per encoder: cells (level x site) with lower mean AURC, and certified seeds at 10% cand vs ref."""
    lines = []
    for enc, d in vp[vp.candidate == cand].groupby("encoder", sort=False):
        lines.append(f"{enc}: lower AURC in {int((d.d_aurc < 0).sum())}/{len(d)} cells; ΔAURC "
                     f"{d.d_aurc.min():+.3f}..{d.d_aurc.max():+.3f}; cert10 {int(d.cert10_cand.sum())} vs "
                     f"{int(d.cert10_ref.sum())}; cert20 {int(d.cert20_cand.sum())} vs {int(d.cert20_ref.sum())}")
    return "\n".join(lines)
