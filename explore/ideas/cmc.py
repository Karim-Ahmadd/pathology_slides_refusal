"""EXPLORATION idea 1 - cross-model consensus (CMC). NOT a study result.

The base encoder keeps its own vote d̂ (so errors are unchanged); the score says how strongly the OTHER encoders'
retrievals of the same query (same split, same archive) support d̂. Label-free: only votes / top-5 labels / similarities
of the encoders. Archive rows: every encoder's leave-one-patient-out retrieval.

Variants (all computed per split, nothing fitted on queries):
- cmc_vote      share of the other 3 encoders whose vote equals d̂
- cmc_vote_fm   same, other foundation models only (ResNet-50 never votes)
- cmc_soft      mean over the other 3 encoders of the share of their top-5 labels equal to d̂
- cmc_soft_fm   same, foundation models only
- cmc_soft4     mean over all 4 encoders (incl. the base) of the top-5 share equal to d̂
- cmc_soft_fm_x_primary  mean of the archive CDFs of cmc_soft_fm and the primary score (rank average)
- cmc_vote_lex  cmc_vote_fm, ties broken by the primary score's archive CDF (lexicographic)
- cmc_soft_fm_x_tc       mean of the archive CDFs of cmc_soft_fm and TC
- cmc_soft4_x_primary    mean of the archive CDFs of cmc_soft4 and the primary score
- cmc_rank4     mean over all 4 encoders of the rank-weighted (1/rank) top-5 share equal to d̂ (r3_rank analogue)

    python explore/ideas/cmc.py      # -> explore/results/cmc/, explore/figures/cmc_yardstick.png
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import report  # noqa: E402
import sandbox  # noqa: E402

FM = ("conch_v15", "uni2_h", "virchow2")


def top_share(t: pd.DataFrame, labels: np.ndarray) -> np.ndarray:
    return np.mean([t[f"top{j + 1}_label"].to_numpy() == labels for j in range(sandbox.K)], axis=0)


def cmc_columns(ts: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    out = {}
    for base, t in ts.items():
        d = t.vote.to_numpy()
        others = [e for e in ts if e != base]
        others_fm = [e for e in others if e in FM]
        c = t.copy()
        c["cmc_vote"] = np.mean([ts[e].vote.to_numpy() == d for e in others], axis=0)
        c["cmc_vote_fm"] = np.mean([ts[e].vote.to_numpy() == d for e in others_fm], axis=0)
        c["cmc_soft"] = np.mean([top_share(ts[e], d) for e in others], axis=0)
        c["cmc_soft_fm"] = np.mean([top_share(ts[e], d) for e in others_fm], axis=0)
        c["cmc_soft4"] = np.mean([top_share(ts[e], d) for e in ts], axis=0)
        prim = sandbox.archive_cdf(c, c[sandbox.PRIMARY[base]])
        c["cmc_soft_fm_x_primary"] = (sandbox.archive_cdf(c, c.cmc_soft_fm) + prim) / 2
        c["cmc_vote_lex"] = c.cmc_vote_fm + prim * 0.999 / max(len(others_fm), 1)
        c["cmc_soft_fm_x_tc"] = (sandbox.archive_cdf(c, c.cmc_soft_fm) + sandbox.archive_cdf(c, c.tc)) / 2
        c["cmc_soft4_x_primary"] = (sandbox.archive_cdf(c, c.cmc_soft4) + prim) / 2
        w = 1.0 / np.arange(1, sandbox.K + 1)
        c["cmc_rank4"] = np.mean([sum(w[j] * (ts[e][f"top{j + 1}_label"].to_numpy() == d) for j in range(sandbox.K))
                                  / w.sum() for e in ts], axis=0)
        out[base] = c
    return out


VARIANTS = ["cmc_vote", "cmc_vote_fm", "cmc_soft", "cmc_soft_fm", "cmc_soft4", "cmc_soft_fm_x_primary",
            "cmc_vote_lex", "cmc_soft_fm_x_tc", "cmc_soft4_x_primary", "cmc_rank4"]

if __name__ == "__main__":
    base = report.load_tables()
    tables = {}
    for n in sandbox.split_names():
        for e, c in cmc_columns(sandbox.aligned(base, n)).items():
            tables[(e, n)] = c
    scores = {**sandbox.yardstick_scores(), **{v: (lambda v: lambda t, e: t[v])(v) for v in VARIANTS}}
    r = report.write_idea("cmc", sandbox.evaluate_scores(tables, scores), {"variants": VARIANTS})
    for v in VARIANTS:
        print(f"--- {v} vs primary\n{report.short(r['vs_primary'], v)}")
