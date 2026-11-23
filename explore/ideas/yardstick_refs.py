"""EXPLORATION: the yardstick itself - every base score (r1, r2, r3, TC, r4, CN) on the sandbox seeds, vs each
encoder's primary score and TC. Gives the reference numbers every idea is compared with.

    python explore/ideas/yardstick_refs.py     # -> explore/results/yardstick/, explore/figures/yardstick_yardstick.png
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import report  # noqa: E402
import sandbox  # noqa: E402

if __name__ == "__main__":
    tables = report.load_tables()
    scores = {**sandbox.yardstick_scores(), **{s: (lambda s: lambda t, e: t[s])(s) for s in ("r1", "r2", "r3", "r4", "cn")}}
    r = report.write_idea("yardstick", sandbox.evaluate_scores(tables, scores))
    ys = r["yardstick"]
    print(ys[ys.score.isin(["primary", "tc"])].to_string(index=False))
    print(report.short(r["vs_primary"], "tc"))
