"""EXPLORATION: X1 + X2 overview - every idea's variants vs the primary score, ctrl_r1r3 and CMC. NOT a study result.

Pools the per-split yardstick rows of every idea (explore/results/<idea>/per_split.csv; all on the same sandbox splits
and base tables, so scores of different ideas are paired by encoder, level, seed and site). Names: X1's
``cmc_soft4_x_primary`` is "cmc"; CONCH v1 text scores are prefixed "itcC_" (X1's QuiltNet ones keep "itc_").

Outputs:
- explore/results/x2_table.csv: one row per score and encoder group ("study4" = the four study encoders, "FM3" = the
  three foundation models, "conch_v1" = the fifth encoder) with the type (single-encoder / multi-model), mean ΔAURC and
  seed-cells with lower AURC vs primary / ctrl_r1r3 / CMC, certified seed-cells at α = 10% (candidate and the three
  references) and mean coverage at α = 10%;
- explore/results/x2_guarantee.csv: pooled test risk over the certified runs (descriptive, v2.8 / C4);
- explore/figures/x2_overview.png.

    python explore/overview_x2.py
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import sandbox  # noqa: E402

IDEAS = ("cmc", "lrj", "itc", "sst", "single", "itc_conch")
MULTI = {"cmc", "lrj_lr_cross", "lrj_gb_cross", "itc_prob", "itc_margin", "itc_rank", "itc_tile", "itc_prob_x_primary"}
COST = {"cmc": "4 encoders per query", "lrj": "fitted judge per split", "itc": "QuiltNet image + text pass",
        "itcC": "CONCH v1 image + text pass", "sst": "5 extra encoder passes (8 tiles/patient)",
        "tsc": "CPU: 20 half-retrievals", "agc": "CPU: 3 extra aggregations", "lcs": "1 extra pass, 3 layers stored",
        "c": "free (rank average)", "ctrl": "free (rank average)", "tc": "CPU (tile matrix)"}


def pooled() -> pd.DataFrame:
    parts = []
    for idea in IDEAS:
        f = sandbox.RESULTS / idea / "per_split.csv"
        if not f.is_file():
            continue
        ps = pd.read_csv(f)
        if idea == "itc_conch":
            ps = ps.assign(score=ps.score.where(~ps.score.str.startswith(("itc_", "c_r1r3_itc")),
                                                "itcC_" + ps.score.str.replace("itc_", "", regex=False)))
        ps["score"] = ps.score.replace({"cmc_soft4_x_primary": "cmc"})
        parts.append(ps.assign(idea=idea))
    p = pd.concat(parts, ignore_index=True)
    key = ["encoder", "score", "level", "seed", "site"]
    # the same score from two files must agree exactly (same base tables)
    dup = p[p.duplicated(key, keep=False)].groupby(key).aurc.nunique()
    assert (dup <= 1).all(), "a reference score differs between idea files"
    return p.drop_duplicates(key)


def kind(score: str, enc_group: str) -> str:
    if score in ("primary", "ctrl_r1r3", "tc"):
        return "single-encoder"
    if score.startswith("itcC_"):
        return "single-encoder" if enc_group == "conch_v1" else "multi-model"
    return "multi-model" if score in MULTI or score.startswith("cmc") else "single-encoder"


def cost(score: str) -> str:
    for k in sorted(COST, key=len, reverse=True):
        if score.startswith(k):
            return COST[k]
    return "fitted judge per split" if score.startswith("lrj") else ""


if __name__ == "__main__":
    p = pooled()
    groups = {"study4": list(sandbox.ENCODERS), "FM3": ["conch_v15", "uni2_h", "virchow2"], "conch_v1": ["conch_v1"]}
    rows = []
    for g, encs in groups.items():
        d = p[p.encoder.isin(encs)]
        if d.empty:
            continue
        piv = {m: d.pivot_table(index=["encoder", "level", "seed", "site"], columns="score", values=m)
               for m in ("aurc", "counted_10", "coverage_10")}
        for s in piv["aurc"].columns:
            r = {"group": g, "score": s, "type": kind(s, g), "cost": cost(s), "seed_cells": 0}
            a = piv["aurc"][s].dropna()
            r["seed_cells"] = len(a)
            for ref in ("primary", "ctrl_r1r3", "cmc"):
                if ref not in piv["aurc"] or ref == s:
                    continue
                b = piv["aurc"][ref].reindex(a.index)
                ok = b.notna()
                if not ok.any():
                    continue
                r[f"d_aurc_vs_{ref}"] = float((a[ok] - b[ok]).mean())
                r[f"lower_vs_{ref}"] = f"{int(((a[ok] - b[ok]) < 0).sum())}/{int(ok.sum())}"
            for ref in ("primary", "ctrl_r1r3", "cmc"):
                if ref in piv["counted_10"]:
                    r[f"cert10_{ref}"] = int(piv["counted_10"][ref].reindex(a.index).fillna(0).sum())
            r["cert10"] = int(piv["counted_10"][s].reindex(a.index).sum())
            r["cov10"] = float(piv["coverage_10"][s].reindex(a.index).mean())
            rows.append(r)
    t = pd.DataFrame(rows).sort_values(["group", "type", "score"])
    for c in [c for c in t if c.startswith("cert10")]:
        t[c] = t[c].astype("Int64")                                       # NaN where a reference does not exist
    t.to_csv(sandbox.RESULTS / "x2_table.csv", index=False, lineterminator="\n", float_format="%.4f")
    g = []
    for (enc_g, encs) in groups.items():
        for s in p.score.unique():
            for site in ("seen", "unseen"):
                d = p[(p.score == s) & (p.site == site) & p.encoder.isin(encs) & p.certified_10.astype(bool)]
                if d.empty:
                    continue
                ans = (d.coverage_10 * d.n).round()
                err = (d.risk_10.fillna(0) * ans).round()
                g.append({"group": enc_g, "score": s, "site": site, "alpha": 0.10, "certified_runs": len(d),
                          "answered": int(ans.sum()), "errors": int(err.sum()),
                          "pooled_risk": err.sum() / ans.sum() if ans.sum() else np.nan,
                          "runs_risk_above_alpha": int((d.risk_10 > 0.10).sum())})
    pd.DataFrame(g).to_csv(sandbox.RESULTS / "x2_guarantee.csv", index=False, lineterminator="\n", float_format="%.4f")
    sandbox.write_run(sandbox.RESULTS / "x2_overview.json", {"inputs": [f"{i}/per_split.csv" for i in IDEAS]})
    s4 = t[(t.group == "study4") & t.d_aurc_vs_ctrl_r1r3.notna()].sort_values("d_aurc_vs_ctrl_r1r3")
    fig, axes = plt.subplots(1, 2, figsize=(14, max(5, 0.28 * len(s4))), sharey=True)
    col = s4.type.map({"single-encoder": "tab:blue", "multi-model": "tab:orange"})
    lab = [f"{s} [{n} only]" if n < 240 else s for s, n in zip(s4.score, s4.seed_cells)]   # SST: CONCHv1.5 only
    axes[0].barh(lab, s4.d_aurc_vs_ctrl_r1r3, color=col)
    axes[0].axvline(0, color="k", lw=0.8)
    axes[0].set_xlabel("mean ΔAURC vs ctrl_r1r3 (lower = better), 4 encoders x 3 levels x 2 sites x 10 seeds")
    axes[1].barh(lab, s4.cert10, color=col)
    axes[1].axvline(int(s4.cert10_ctrl_r1r3.iloc[0]), color="k", ls="--", lw=0.8, label="ctrl_r1r3")
    axes[1].set_xlabel("certified seed-cells at α = 10% (of 240); blue = single-encoder, orange = multi-model")
    axes[1].legend()
    fig.suptitle(f"{sandbox.TITLE}\nX1 + X2 scores vs ctrl_r1r3 (sandbox seeds 300-309)")
    fig.tight_layout()
    fig.savefig(sandbox.FIGURES / "x2_overview.png", dpi=110)
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(t.round(3).to_string(index=False))
