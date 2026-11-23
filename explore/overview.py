"""EXPLORATION: X1 overview - the best variant of each idea vs the primary score and TC, per encoder and site.
NOT a study result.   python explore/overview.py   # -> explore/results/x1_overview.csv, explore/figures/x1_overview.png
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

import sandbox  # noqa: E402

BEST = {"cmc": ["cmc_soft4", "cmc_soft4_x_primary"], "lrj": ["lrj_gb_own", "lrj_gb_cross"],
        "itc": ["itc_prob", "itc_prob_x_primary"], "sst": ["sst_share", "sst_share_x_primary", "ctrl_share0_x_primary"]}

if __name__ == "__main__":
    rows = []
    for idea, cands in BEST.items():
        f = sandbox.RESULTS / idea / "per_split.csv"
        if not f.is_file():
            continue
        ps = pd.read_csv(f)
        for c in cands + ["tc", "ctrl_r1r3"]:
            for ref in ("primary", "tc", "ctrl_r1r3"):
                if c == ref or c not in set(ps.score):
                    continue
                cmp = sandbox.compare(ps, c, {e: ref for e in sandbox.ENCODERS})
                for (enc, site), d in cmp.groupby(["encoder", "site"], sort=False):
                    rows.append({"idea": idea if c not in ("tc", "ctrl_r1r3") else "yardstick", "candidate": c, "reference": ref,
                                 "encoder": enc, "site": site, "d_aurc": d.d_aurc.mean(), "d_auroc": d.d_auroc.mean(),
                                 "seeds_lower_aurc": int(d.seeds_lower_aurc.sum()), "seeds": int(d.seeds.sum()),
                                 "cert10_cand": int(d.cert10_cand.sum()), "cert10_ref": int(d.cert10_ref.sum()),
                                 "cert20_cand": int(d.cert20_cand.sum()), "cert20_ref": int(d.cert20_ref.sum()),
                                 "cov10_cand": d.cov10_cand.mean(), "cov10_ref": d.cov10_ref.mean()})
    o = pd.DataFrame(rows).drop_duplicates(["candidate", "reference", "encoder", "site"])
    # guarantee check (descriptive): pooled test risk over the runs certified on calibration data
    g = []
    for idea, cands in BEST.items():
        f = sandbox.RESULTS / idea / "per_split.csv"
        if not f.is_file():
            continue
        ps = pd.read_csv(f)
        for c in cands + ["primary", "tc", "ctrl_r1r3"]:
            for site in ("seen", "unseen"):
                for a in (10, 20):
                    d = ps[(ps.score == c) & (ps.site == site) & ps[f"certified_{a}"].astype(bool)]
                    ans = (d[f"coverage_{a}"] * d.n).round()
                    err = (d[f"risk_{a}"].fillna(0) * ans).round()
                    g.append({"idea": idea, "score": c, "site": site, "alpha": a / 100, "certified_runs": len(d),
                              "answered": int(ans.sum()), "errors": int(err.sum()),
                              "pooled_risk": err.sum() / ans.sum() if ans.sum() else float("nan"),
                              "runs_risk_above_alpha": int((d[f"risk_{a}"] > a / 100).sum())})
    gd = pd.DataFrame(g).drop_duplicates(["score", "site", "alpha"])
    gd.to_csv(sandbox.RESULTS / "x1_guarantee.csv", index=False, lineterminator=chr(10), float_format="%.4f")
    print(gd.round(3).to_string(index=False))
    o.to_csv(sandbox.RESULTS / "x1_overview.csv", index=False, lineterminator="\n", float_format="%.4f")
    sandbox.write_run(sandbox.RESULTS / "x1_overview.json", {"inputs": [f"{i}/per_split.csv" for i in BEST]})
    p = o[o.reference == "primary"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5), sharey=True)
    for ax, site in zip(axes, ("seen", "unseen")):
        d = p[p.site == site].pivot_table(index="candidate", columns="encoder", values="d_aurc")
        d.plot.barh(ax=ax)
        ax.axvline(0, color="k", lw=0.8)
        ax.set_title(f"{site} sites")
        ax.set_xlabel("mean ΔAURC vs primary (lower = better), 3 levels x 10 seeds")
    fig.suptitle(f"{sandbox.TITLE}\nX1 best variants vs each encoder's primary score (sandbox seeds 300-309)")
    fig.tight_layout()
    fig.savefig(sandbox.FIGURES / "x1_overview.png", dpi=110)
    print(o[o.reference == "primary"].round(3).to_string(index=False))
