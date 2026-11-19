"""v2.9 cluster-bootstrap sensitivity (POST HOC): committed hospital-cluster CIs (AUROC per seed, mean over seeds; a
seed drops out of a replicate when all its Group B hospitals draw 0) vs the pooled-over-seeds variant
(scripts/cluster_pooled.py). The committed CIs stay primary (v2.9).

Input: results/cluster_pooled/{rq2,h6_pairs,rq3}.csv (which also carry the committed values they were compared with).
Outputs (figures/out/):
  cluster_bootstrap_variants     per analysis: cells compared, decisions under each variant, cells that differ
  cluster_variants_rq2           RQ2 ΔAUROC per encoder × level × score: committed vs pooled CI and declaration
  cluster_variants_h6            H6 pairs: committed vs pooled difference, CI and Holm p
  cluster_variants_rq3           RQ3 embedding / image repairs (AUROC): committed vs pooled gap closed and verdict
  cluster_variants_differences   every cell where a conclusion differs between the two variants

    python figures/table_cluster_variants.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, ROOT, SCORE_NAMES, fmt_ci, save_table  # noqa: E402

DIR = ROOT / "results" / "cluster_pooled"
FILES = {k: DIR / f"{k}.csv" for k in ("rq2", "h6_pairs", "rq3")}
METRIC_NAMES = {"delta_auroc": "ΔAUROC", "share_lost": "Share of margin lost"}
YN = {True: "yes", False: "no"}
# v2.10 (B2): the pooled variant is kept for all scores; the Mahalanobis gate's scale is specific to each archive, so its
# pooled AUROC ranks queries of different seeds on different scales
NOT_COMPARABLE = "not comparable across archives"


def _sig(p: float) -> str:
    return f"{p:.3f}" + (" *" if p < 0.05 else "")


def rq2_table(d: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame([{
        "Encoder": ENCODER_NAMES[r.encoder], "Level": r.level, "Score": SCORE_NAMES[r.score],
        "ΔAUROC, committed [cluster CI]": fmt_ci(r.delta_committed, r.ci_low_committed, r.ci_high_committed, digits=4),
        "ΔAUROC, pooled [cluster CI]": fmt_ci(r.delta_pooled, r.ci_low_pooled, r.ci_high_pooled, digits=4),
        "Pooled − committed point": f"{r.delta_pooled - r.delta_committed:+.4f}",
        "Risk part (committed)": YN[bool(r.risk_part_committed)],
        "Declared, committed": YN[bool(r.declared_committed)], "Declared, pooled": YN[bool(r.declared_pooled)],
        "Pooled variant": NOT_COMPARABLE if r.score == "maha" else ""}
        for r in d.itertuples()])


def h6_table(d: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame([{
        "Level": r.level, "Metric": METRIC_NAMES[r.metric],
        "A − B": f"{ENCODER_NAMES[r.encoder_a]} ({SCORE_NAMES[r.score_a]}) − {ENCODER_NAMES[r.encoder_b]} ({SCORE_NAMES[r.score_b]})",
        "Committed [CI]": fmt_ci(r.difference_committed, r.ci_low_committed, r.ci_high_committed),
        "Pooled [CI]": fmt_ci(r.difference, r.ci_low, r.ci_high),
        "Holm p, committed": _sig(r.p_holm_committed), "Holm p, pooled": _sig(r.p_holm)} for r in d.itertuples()])


def rq3_table(d: pd.DataFrame) -> pd.DataFrame:
    def gc(v):
        return "n/a" if pd.isna(v) else f"{v:.0%}"
    return pd.DataFrame([{
        "Encoder": ENCODER_NAMES[r.encoder], "Level": r.level, "Repair": r.repair, "Score": SCORE_NAMES[r.score],
        "Repaired − none, committed [CI]": fmt_ci(r.diff_committed, r.diff_ci_low_committed, r.diff_ci_high_committed),
        "Repaired − none, pooled [CI]": fmt_ci(r.diff_pooled, r.diff_ci_low_pooled, r.diff_ci_high_pooled),
        "Gap closed, committed": gc(r.gap_closed_committed), "Gap closed, pooled": gc(r.gap_closed_pooled),
        "Verdict, committed": r.verdict_committed, "Verdict, pooled": r.verdict_pooled} for r in d.itertuples()])


def differences(rq2: pd.DataFrame, h6: pd.DataFrame, rq3: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in rq2[rq2.declared_committed != rq2.declared_pooled].itertuples():
        rows.append({"Analysis": "RQ2 degradation", "Cell": f"{ENCODER_NAMES[r.encoder]} {r.level} {SCORE_NAMES[r.score]}",
                     "Committed": f"{'declared' if r.declared_committed else 'not declared'}; ΔAUROC "
                                  + fmt_ci(r.delta_committed, r.ci_low_committed, r.ci_high_committed, digits=4),
                     "Pooled": f"{'declared' if r.declared_pooled else 'not declared'}; ΔAUROC "
                               + fmt_ci(r.delta_pooled, r.ci_low_pooled, r.ci_high_pooled, digits=4)})
    for r in h6[h6.significant_committed != h6.significant_pooled].itertuples():
        rows.append({"Analysis": "H6 pair (Holm)", "Cell": f"{r.level} {METRIC_NAMES[r.metric]}: "
                     f"{ENCODER_NAMES[r.encoder_a]} − {ENCODER_NAMES[r.encoder_b]}",
                     "Committed": f"{fmt_ci(r.difference_committed, r.ci_low_committed, r.ci_high_committed)}, "
                                  f"Holm p {r.p_holm_committed:.3f}",
                     "Pooled": f"{fmt_ci(r.difference, r.ci_low, r.ci_high)}, Holm p {r.p_holm:.3f}"})
    for r in rq3[rq3.verdict_committed != rq3.verdict_pooled].itertuples():
        rows.append({"Analysis": "RQ3 verdict (AUROC)",
                     "Cell": f"{ENCODER_NAMES[r.encoder]} {r.level} {r.repair} {SCORE_NAMES[r.score]}",
                     "Committed": r.verdict_committed, "Pooled": r.verdict_pooled
                     + (f" (gap closed {r.gap_closed_pooled:.0%})" if pd.notna(r.gap_closed_pooled) else "")})
    return pd.DataFrame(rows, columns=["Analysis", "Cell", "Committed", "Pooled"])


def summary(rq2: pd.DataFrame, h6: pd.DataFrame, rq3: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for e in rq2.encoder.unique():
        g = rq2[rq2.encoder == e]
        rows.append({"Analysis": f"RQ2 degradation declared, {ENCODER_NAMES[e]}", "Cells": len(g),
                     "Committed": int(g.declared_committed.sum()), "Pooled": int(g.declared_pooled.sum()),
                     "Cells that differ": int((g.declared_committed != g.declared_pooled).sum())})
    rows.append({"Analysis": "H6 pairs significant after Holm", "Cells": len(h6),
                 "Committed": int(h6.significant_committed.sum()), "Pooled": int(h6.significant_pooled.sum()),
                 "Cells that differ": int((h6.significant_committed != h6.significant_pooled).sum())})
    for v in ("works", "does not work"):
        rows.append({"Analysis": f"RQ3 embedding / image repairs (AUROC): '{v}'", "Cells": len(rq3),
                     "Committed": int((rq3.verdict_committed == v).sum()), "Pooled": int((rq3.verdict_pooled == v).sum()),
                     "Cells that differ": int(((rq3.verdict_committed == v) != (rq3.verdict_pooled == v)).sum())})
    return pd.DataFrame(rows)


def load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    for f in FILES.values():
        assert f.is_file(), f"missing {f} (make cluster-pooled)"
    return tuple(pd.read_csv(FILES[k]) for k in ("rq2", "h6_pairs", "rq3"))


def main() -> int:
    rq2, h6, rq3 = load()
    inputs = list(FILES.values())
    note = ("POST HOC (v2.9). 'Committed' = the hospital-cluster bootstrap as reported (AUROC per seed, mean over "
            "seeds; a seed drops out of a replicate when all its Group B hospitals draw 0); it stays primary. 'Pooled' "
            "= the same shared replicates, each AUROC computed on the pooled queries of all seeds of a level, so no "
            "replicate loses a seed; point estimate = pooled difference on the original data. Pooling also changes the "
            "estimate (seeds weighted by their match × no-match pairs; pairs across seeds with different archives), so "
            "point estimates differ from the committed per-seed means. The RQ2 risk part stays the committed per-seed "
            "mean (v2.9 covers the AUROC only). ")
    save_table(summary(rq2, h6, rq3), "cluster_bootstrap_variants", __file__, inputs,
               note + "Per analysis: number of cells, decisions under each variant, and cells where the decision differs "
               "(listed in cluster_variants_differences).")
    save_table(rq2_table(rq2), "cluster_variants_rq2", __file__, inputs,
               note + "RQ2 (v2.5 rule): declared = ΔAUROC CI above 0, or the risk part (risk-controlled unseen risk CI "
               "above α with ≥ 3 certified seeds; thresholds and risk unchanged, committed cluster values). Mahalanobis-gate "
               "rows: the pooled variant is marked 'not comparable across archives' (v2.10, B2): the gate's scale "
               "differs between seeds' archives, so pooling ranks queries on different scales.")
    save_table(h6_table(h6), "cluster_variants_h6", __file__, inputs,
               note + "H6 test (v2.8): paired encoder differences, each encoder on its primary score; Holm over the 6 "
               "pairs per level × metric; * = Holm p < 0.05. With 1000 replicates the smallest raw p is 2/1001, so a "
               "Holm p just under 0.05 rests on very few replicates crossing 0.")
    save_table(rq3_table(rq3), "cluster_variants_rq3", __file__, inputs,
               note + "RQ3, embedding / image repairs on AUROC (§12/§13 rule unchanged; Stage 2 declaration taken from "
               "the same variant; closed-set loss = committed cluster value).")
    save_table(differences(rq2, h6, rq3), "cluster_variants_differences", __file__, inputs,
               note + "Every cell where a conclusion differs between the two variants.")
    print("cluster bootstrap variants")
    return 0


if __name__ == "__main__":
    sys.exit(main())
