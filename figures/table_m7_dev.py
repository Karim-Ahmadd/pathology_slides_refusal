"""M7 development run (methodology v2.10 §15b step 2; supplement): does each candidate work? No decision is made here.

Input: results/m7/dev/{seen,unseen}/<encoder>/{per_query/*.csv.gz, thresholds.csv, split_metrics.csv} and
results/m7/dev/runtime/<encoder>.csv (scripts/run_m7.py, configs/m7_dev.yaml; seeds 100-109).
Outputs (figures/out/):
  m7_dev_checks         per candidate × encoder: the "broken" checks (non-finite or out-of-range values, a score
                        constant over all queries of a split, a threshold grid with <= 2 points) and the verdict
  m7_dev_distributions  per encoder × site × candidate: pooled distribution (mean, sd, share at 0 and at 1, distinct
                        values per split, threshold grid points)
  m7_dev_runtime        per encoder: seconds per split (whole split and each candidate)
  m7_dev_signal         per encoder × level × site: AUROC / AURC means over the development seeds and certified seeds
                        at α = 10% for the candidates and the primary score (descriptive, point estimates only)
  m7_dev_top_decile     per encoder × site × candidate: error rate (§4) among the 10% most confident queries of each
                        split vs the rest (pooled over splits)
  m7_dev_histograms     figure: candidate score histograms, seen sites, by query outcome (correct match, wrong vote,
                        no-match), pooled over levels and seeds

    python figures/table_m7_dev.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, ROOT, SCORE_NAMES, save_figure, save_table, use_style  # noqa: E402

DEV = ROOT / "results" / "m7" / "dev"
ENCODERS = ["conch_v15", "resnet50", "uni2_h", "virchow2"]
LEVELS = ["far", "near", "very_near"]
SITES = ["seen", "unseen"]
CANDIDATES = ["tc", "r4", "cn"]
PRIMARY = {"conch_v15": "r1", "resnet50": "r3", "uni2_h": "r1", "virchow2": "r3"}   # §5 / M3; asserted below
M7_NAMES = {"tc": "TC (tile consensus)", "r4": "r₄ (site-diverse agreement)", "cn": "CN (class-normalised closeness)"}
NAMES = {**SCORE_NAMES, **M7_NAMES}
M7_SHORT = {"tc": "TC", "r4": "r₄", "cn": "CN"}
MIN_GRID = 3
TOP_SHARE_Q = 1 - 0.1              # top 10% of each split's queries by score (ties at the cut included)                       # a grid with <= 2 points (e.g. one quantile value + −∞) cannot rank thresholds


def load(enc: str, site: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, list[Path]]:
    d = DEV / site / enc
    files = sorted((d / "per_query").glob("*.csv.gz"))
    assert files, f"missing {d} (make m7-dev)"
    q = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    thr = pd.read_csv(d / "thresholds.csv")
    sm = pd.read_csv(d / "split_metrics.csv", dtype={"score": str, "rule": str, "alpha": str})
    return q, thr, sm, files + [d / "thresholds.csv", d / "split_metrics.csv"]


def check_primary() -> Path:
    """The primary score per encoder (§5 v2.4 rule, fixed in M3) must equal the Stage 3 config's."""
    import yaml
    p = ROOT / "configs" / "m4b_stage3.yaml"
    assert yaml.safe_load(p.read_text(encoding="utf-8"))["primary_score"] == PRIMARY, f"primary scores differ from {p}"
    return p


def main() -> int:
    inputs = [check_primary()]
    checks, dist, signal, hist, top = [], [], [], {}, []
    for enc in ENCODERS:
        for site in SITES:
            q, thr, sm, inp = load(enc, site)
            inputs += inp
            if site == "seen":
                hist[enc] = q
            err = q.is_nomatch.to_numpy(bool) | ~q.vote_correct.to_numpy(bool)
            for c in [PRIMARY[enc]] + CANDIDATES:
                in_top = (q[c] >= q.groupby("split")[c].transform(lambda x: x.quantile(TOP_SHARE_Q))).to_numpy()
                top.append({"Encoder": ENCODER_NAMES[enc], "Site": site,
                            "Score": NAMES[c] + (" (primary)" if c not in CANDIDATES else ""),
                            "Queries in top 10% (ties incl.)": int(in_top.sum()),
                            "Error rate, top 10%": f"{err[in_top].mean():.3f}",
                            "Error rate, rest": f"{err[~in_top].mean():.3f}"})
            for c in CANDIDATES:
                v = q[c].to_numpy(float)
                per_split = q.groupby("split")[c]
                g = thr[(thr.score == c)].groupby("split").grid_size.first()
                checks.append({"Candidate": NAMES[c], "Encoder": ENCODER_NAMES[enc], "Site": site,
                               "Queries": len(v), "Non-finite": int((~np.isfinite(v)).sum()),
                               "Outside [0, 1]": int(((v < 0) | (v > 1)).sum()),
                               "Splits with a constant score": int((per_split.nunique() <= 1).sum()),
                               "Splits": int(q.split.nunique()),
                               "Smallest grid (points incl. −∞)": int(g.min())})
                dist.append({"Encoder": ENCODER_NAMES[enc], "Site": site, "Score": NAMES[c], "Queries": len(v),
                             "Mean": f"{np.mean(v):.3f}", "SD": f"{np.std(v):.3f}",
                             "Share = 0": f"{np.mean(v == 0):.3f}", "Share = 1": f"{np.mean(v == 1):.3f}",
                             "Distinct values per split (median)": f"{per_split.nunique().median():g}",
                             "Grid points (median)": f"{g.median():g}"})
            for level in LEVELS:
                row = {"Encoder": ENCODER_NAMES[enc], "Level": level, "Site": site, "Primary": NAMES[PRIMARY[enc]]}
                for s in [PRIMARY[enc]] + CANDIDATES:
                    lab = M7_SHORT[s] if s in CANDIDATES else "primary"
                    for m in ("auroc", "aurc"):
                        x = sm[(sm.level == level) & (sm.metric == m) & (sm.score == s)].value
                        row[f"{m.upper()} {lab}"] = f"{x.mean():.3f}"
                    t = thr[(thr.level == level) & (thr.score == s) & (thr.rule == "risk_controlled")
                            & np.isclose(thr.alpha, 0.1)]
                    row[f"Certified α=10% {lab}"] = f"{int(t.certified.astype(bool).sum())}/{len(t)}"
                signal.append(row)
    ch = pd.DataFrame(checks)
    agg = ch.groupby("Candidate", sort=False).agg({"Non-finite": "sum", "Outside [0, 1]": "sum",
                                                   "Splits with a constant score": "sum",
                                                   "Smallest grid (points incl. −∞)": "min"}).reset_index()
    agg["Verdict"] = np.where((agg["Non-finite"] == 0) & (agg["Outside [0, 1]"] == 0)
                              & (agg["Splits with a constant score"] == 0)
                              & (agg["Smallest grid (points incl. −∞)"] >= MIN_GRID), "works", "broken")
    rt = []
    for enc in ENCODERS:
        p = DEV / "runtime" / f"{enc}.csv"
        inputs.append(p)
        r = pd.read_csv(p)
        rt.append({"Encoder": ENCODER_NAMES[enc], "Splits": len(r),
                   "Queries scored per split (median)": f"{r.n_queries.median():g}",
                   "Archive patients per split (median)": f"{r.n_archive.median():g}",
                   **{f"{NAMES[c]} s/split median [max]": f"{r[f'{c}_seconds'].median():.2f} [{r[f'{c}_seconds'].max():.2f}]"
                      for c in CANDIDATES},
                   "Whole split s (median)": f"{r.split_seconds.median():.1f}"})
    note = ("M7 DEVELOPMENT run (seeds 100-109; supplement): checks the implementation only; no definition was changed "
            "and no decision is made on these data (§15b step 2). ")
    save_table(pd.concat([agg.assign(Encoder="all", Site="all"), ch], ignore_index=True)[
        ["Candidate", "Encoder", "Site", "Non-finite", "Outside [0, 1]", "Splits with a constant score",
         "Smallest grid (points incl. −∞)", "Verdict", "Queries", "Splits"]].astype(object).map(
            lambda v: "–" if pd.isna(v) else (f"{v:g}" if isinstance(v, float) else v)),
        "m7_dev_checks", __file__, inputs,
        note + "A candidate is 'broken' if it has non-finite or out-of-range values, is constant over all queries of a "
        f"split, or its label-free threshold grid has fewer than {MIN_GRID} points. First rows: all encoders and sites.")
    save_table(pd.DataFrame(dist), "m7_dev_distributions", __file__, inputs,
               note + "Pooled over levels and seeds. Grid points = distinct thresholds of the label-free grid "
               "(archive leave-one-patient-out quantiles + −∞).")
    save_table(pd.DataFrame(rt), "m7_dev_runtime", __file__, inputs,
               note + "CPU seconds per split inside the Docker image (all archive leave-one-patient-out, calibration, "
               "seen and unseen queries); the shared patient similarity and tile × patient matrices are computed once "
               "per encoder (results/m7/dev/seen/<encoder>/similarity.json).")
    save_table(pd.DataFrame(signal), "m7_dev_signal", __file__, inputs,
               note + "Means over the 10 development seeds, point estimates only; certified = risk-controlled rule at "
               "α = 10%. Descriptive; the evaluation (seeds 200-209) is the only comparison.")
    save_table(pd.DataFrame(top), "m7_dev_top_decile", __file__, inputs,
               note + "Error (§4: no-match, or wrong top-5 vote) among each split's queries scoring at or above the "
               "split's 90th percentile of the score, vs the rest; pooled over levels and seeds. Descriptive.")
    plot_hist(hist, inputs)
    print("m7 development tables")
    return 0


def plot_hist(hist: dict[str, pd.DataFrame], inputs: list[Path]) -> None:
    import matplotlib.pyplot as plt
    use_style()
    fig, axes = plt.subplots(len(ENCODERS), len(CANDIDATES), figsize=(9, 9), sharex=True)
    bins = np.linspace(0, 1, 21)
    for i, enc in enumerate(ENCODERS):
        q = hist[enc]
        groups = {"correct match": ~q.is_nomatch & q.vote_correct, "wrong vote": ~q.is_nomatch & ~q.vote_correct,
                  "no-match": q.is_nomatch}
        for j, c in enumerate(CANDIDATES):
            ax = axes[i, j]
            for lab, sel in groups.items():
                ax.hist(q.loc[sel, c], bins=bins, histtype="step", density=True, label=lab)
            if i == 0:
                ax.set_title(NAMES[c])
            if j == 0:
                ax.set_ylabel(f"{ENCODER_NAMES[enc]}\ndensity")
            if i == len(ENCODERS) - 1:
                ax.set_xlabel("score")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.tight_layout()
    fig.legend(handles, labels, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 0.0))
    save_figure(fig, "m7_dev_histograms", __file__, inputs)
    plt.close(fig)


if __name__ == "__main__":
    sys.exit(main())
