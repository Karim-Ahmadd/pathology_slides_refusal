"""EXPLORATION X2 - single-encoder consensus ideas and combinations (yardstick). NOT a study result.

Every score here uses ONE encoder only (the base encoder; its own vote d̂ is unchanged), except the references "cmc"
(= X1 cmc_soft4_x_primary, multi-model, promoted as secondary in §15c v2.12-v2.13). References: the primary score,
TC, ctrl_r1r3 (½[F(r1) + F(r3)], promoted primary single-encoder candidate) and CMC.

Inputs: X1 base tables, explore/ideas/consensus.py (tsc_*, agc_*), explore/ideas/lcs.py (lcs_* where extracted).
F = weak empirical CDF over the split's archive LOPO rows (``sandbox.archive_cdf``); "x" = rank average of F's.

Variants (numbers = explore/LOG.md attempts):
- tile-split consensus:  tsc_vote, tsc_soft, tsc_soft_x_primary
- aggregation consensus: agc_vote, agc_soft, agc_soft_x_primary
- layer consensus:       lcs_vote (share of the 3 intermediate layers whose vote is d̂), lcs_soft (mean top-5 share of d̂
                         over the 3 layers and the final layer, i.e. incl. r3), lcs_soft_x_primary
- combinations:          c_r1r3tc = ⅓[F(r1) + F(r3) + F(TC)], c_r1r3_tsc, c_r1r3_agc, c_r1r3_lcs (same with the
                         soft signal in place of TC)
- single-encoder judge:  lrj_gb_single (X1 lrj_gb_own features + tsc/agc signals), lrj_gb_single_lcs (+ lcs signals);
                         trained on archive-internal simulations only (explore/ideas/lrj.py ``judge``)

    python explore/ideas/single.py      # -> explore/results/single/, explore/figures/single_yardstick.png
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import report  # noqa: E402
import sandbox  # noqa: E402
from cmc import cmc_columns  # noqa: E402
from lrj import OWN, judge, models  # noqa: E402

CONS = sandbox.RESULTS / "consensus" / "cols"
LCS = sandbox.RESULTS / "lcs" / "cols"
TSC_AGC = ["tsc_vote", "tsc_soft", "agc_vote", "agc_soft"]


def attach(t: pd.DataFrame, path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    c = pd.read_csv(path, keep_default_na=False, na_values=[""])
    for k in ("patient_id", "role"):
        assert (c[k].to_numpy() == t[k].to_numpy()).all(), f"{path}: rows differ in {k}"
    assert (c.hidden.fillna("").to_numpy() == t.hidden.fillna("").to_numpy()).all()
    return c.drop(columns=["patient_id", "role", "hidden"])


def add_columns(t: pd.DataFrame, enc: str, name: str) -> pd.DataFrame:
    F = lambda v: sandbox.archive_cdf(t, v)                               # noqa: E731
    c = attach(t, CONS / enc / f"{name}.csv.gz")
    assert c is not None, f"consensus columns missing for {enc} {name}"
    t = pd.concat([t, c], axis=1)
    prim = F(t[sandbox.PRIMARY[enc]])
    fr1, fr3 = F(t.r1), F(t.r3)
    t["tsc_soft_x_primary"] = (F(t.tsc_soft) + prim) / 2
    t["agc_soft_x_primary"] = (F(t.agc_soft) + prim) / 2
    t["c_r1r3tc"] = (fr1 + fr3 + F(t.tc)) / 3
    t["c_r1r3_tsc"] = (fr1 + fr3 + F(t.tsc_soft)) / 3
    t["c_r1r3_agc"] = (fr1 + fr3 + F(t.agc_soft)) / 3
    lc = attach(t, LCS / enc / f"{name}.csv.gz")
    if lc is not None:
        t = pd.concat([t, lc], axis=1)
        votes = [k for k in lc if k.startswith("lcs_vote_")]
        shares = [k for k in lc if k.startswith("lcs_share_")]
        t["lcs_vote"] = t[votes].mean(1)
        t["lcs_soft"] = (t[shares].sum(1) + t.r3) / (len(shares) + 1)
        t["lcs_soft_x_primary"] = (F(t.lcs_soft) + prim) / 2
        t["c_r1r3_lcs"] = (fr1 + fr3 + F(t.lcs_soft)) / 3
    return t


VARIANTS = ["tsc_vote", "tsc_soft", "tsc_soft_x_primary", "agc_vote", "agc_soft", "agc_soft_x_primary",
            "lcs_vote", "lcs_soft", "lcs_soft_x_primary", "c_r1r3tc", "c_r1r3_tsc", "c_r1r3_agc", "c_r1r3_lcs",
            "lrj_gb_single", "lrj_gb_single_lcs"]

if __name__ == "__main__":
    t0 = time.time()
    base = report.load_tables()
    gb = models()["gb"]
    tables = {}
    for n in sandbox.split_names():
        for e, t in cmc_columns(sandbox.aligned(base, n)).items():
            t = add_columns(t, e, n)
            t["cmc"] = t["cmc_soft4_x_primary"]
            t["lrj_gb_single"] = judge(t, t[OWN + TSC_AGC].astype(float), gb)
            if "lcs_soft" in t:
                lcs_f = [k for k in t if k.startswith(("lcs_vote_", "lcs_share_"))] + ["lcs_vote", "lcs_soft"]
                t["lrj_gb_single_lcs"] = judge(t, t[OWN + TSC_AGC + lcs_f].astype(float), gb)
            tables[(e, n)] = t[t.role != "sim_hidden"].reset_index(drop=True)
        print(f"{n} ({time.time() - t0:.0f} s)", flush=True)
    present = [v for v in VARIANTS if any(v in t for t in tables.values())]
    scores = {**sandbox.yardstick_scores(), "cmc": lambda t, e: t["cmc"],
              **{v: (lambda v: lambda t, e: t[v] if v in t else None)(v) for v in present}}
    r = report.write_idea("single", sandbox.evaluate_scores(tables, scores),
                          {"variants": present, "single_encoder": True, "references": ["primary", *report.REFS]})
    for v in present:
        print(f"--- {v} vs primary\n{report.short(r['vs_primary'], v)}\n--- vs ctrl_r1r3\n"
              f"{report.short(r['vs_ctrl_r1r3'], v)}")
