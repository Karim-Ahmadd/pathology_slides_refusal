"""M5 figures (methodology §17; prompts/next.md Phase 4 item 5), captioned "M5 (TCGA whole slides, independent patients)".

Inputs: results/m5/eval/main/track_{m,t}/ (scripts/run_m5.py, m5_stats.py, m5_decide.py); for the cross-track figure
also the committed PathoROB results (results/m2_stage1 tile track, results/m2b_stage1 patient mosaic, results/vault/eval
decision scores); reference values of other studies from configs/m5.yaml / configs/m5_run.yaml.
Outputs figures/out/m5_fig_<name>.{pdf,png,json}:
  (a) m5_fig_risk_coverage   prevalence-standardised risk–coverage, seen vs unseen sites (unseen reweighted to the seen
                             no-match share of the same split), per encoder and level: primary, ctrl_r1r3, c_r1r3_lcs
                             and TC (Track M); primary and ctrl_r1r3 (Track T); plus m5_fig_risk_coverage_raw
  (b) m5_fig_risk_vs_alpha   test risk at the frozen risk-controlled thresholds (certified seeds) vs α, seen / unseen
  (c) m5_fig_decisions       confirmatory family: better / not better per encoder × level × site, one panel per candidate
  (d) m5_fig_coverage        certified coverage at α = 10% and 20% (risk-controlled, seen sites) with patient-bootstrap CIs
  (e) m5_fig_cross_track     AUROC and certified coverage at α = 10% of the primary score and ctrl_r1r3: PathoROB tile
                             (M2), PathoROB patient mosaic (M2b; ctrl_r1r3 from the vault), M5 Track M, M5 Track T
  (f) m5_fig_rq2_forest      ΔAUROC seen − unseen with hospital-cluster 95% CIs (RQ2), primary score and r₁–r₃
  (g) m5_fig_titan_lcs       TITAN layer consensus (v2.20; pre-specified extension, not a confirmation): per level and
                             site, the mean share of each block's top-5 archive patients with the final vote d̂ (and r₃
                             for the final block); prevalence-standardised risk–coverage of the primary score,
                             ctrl_r1r3 and c_r1r3_lcs, seen vs unseen (results/m5/eval/main/track_tl)
  (h) m5_fig_closed_set      closed-set top-1 / top-5 macro-F1 next to Lei 2026 and Alfasly 2025 (reported values,
                             different setting)

    python figures/fig_m5.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fig_risk_coverage import GRID, curve  # noqa: E402
from fig_stage2 import curve_weighted, prevalence_weights  # noqa: E402
from figlib import ROOT, TRACKS as STUDY, save_figure, use_style  # noqa: E402
from table_m5 import ENC, LABEL, LEVELS, NAMES, PREREG, RUN_CFG, SITES, cfgs, primary, read_summary, run_dir  # noqa: E402

VAULT_SCORES = ROOT / "results" / "vault" / "eval" / "decision" / "scores.csv"


def encoders() -> list[tuple[str, str]]:
    run, _ = cfgs()
    return [("m", e) for e in run["track_m"]["encoders"]] + [("t", e) for e in run["track_t"]["encoders"]]


def scores_for(track: str, enc: str) -> list[str]:
    p = primary(track)[enc]
    return [p, "ctrl_r1r3", "c_r1r3_lcs", "tc"] if track == "m" else [p, "ctrl_r1r3"]


def risk_coverage(standardised: bool) -> None:
    import matplotlib.pyplot as plt
    encs = encoders()
    fig, axes = plt.subplots(len(encs), len(LEVELS), sharex=True, sharey=True, figsize=(7.0, 2.3 * len(encs)))
    colours = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    inputs = []
    for i, (tr, enc) in enumerate(encs):
        for j, lv in enumerate(LEVELS):
            ax = axes[i, j]
            q = {}
            for site in SITES:
                files = sorted((run_dir("main", tr) / site / enc / "per_query").glob(f"{lv}_seed*.csv.gz"))
                inputs += files
                q[site] = {f.name: pd.read_csv(f, float_precision="round_trip") for f in files}
            assert q["seen"].keys() == q["unseen"].keys()
            for c, sc in zip(colours, scores_for(tr, enc)):
                for site, ls in (("seen", "-"), ("unseen", "--")):
                    if site == "unseen" and standardised:
                        ys = [curve_weighted(x, sc, prevalence_weights(x, q["seen"][n].is_nomatch.mean()))
                              for n, x in q[site].items()]
                    else:
                        ys = [curve(x, sc) for x in q[site].values()]
                    lab = (NAMES[sc] + (" (primary)" if sc == primary(tr)[enc] else "")) if site == "seen" else None
                    ax.plot(GRID, np.mean(ys, axis=0), ls=ls, color=c, label=lab, lw=1.0)
            ax.set_title(f"{ENC[enc]}, {lv}", fontsize=8)
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            if i == len(encs) - 1:
                ax.set_xlabel("Coverage")
            if j == 0:
                ax.set_ylabel("Selective risk")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    h_t, l_t = axes[-1, 0].get_legend_handles_labels()
    fig.suptitle(f"{LABEL}: solid = seen sites, dashed = unseen sites"
                 + (" (standardised to the seen no-match share)" if standardised else " (raw)"), fontsize=8)
    fig.tight_layout()
    fig.legend(handles + [h for h, lab in zip(h_t, l_t) if lab not in labels],
               labels + [lab for lab in l_t if lab not in labels], loc="upper center", ncol=4,
               bbox_to_anchor=(0.5, 0.0), fontsize=7)
    save_figure(fig, "m5_fig_risk_coverage" if standardised else "m5_fig_risk_coverage_raw", __file__, inputs)
    plt.close(fig)


def certified_points(tr: str, enc: str, site: str, scores: list[str]) -> tuple[pd.DataFrame, list[Path]]:
    d = run_dir("main", tr) / site / enc
    thr = pd.read_csv(d / "thresholds.csv")
    sm = pd.read_csv(d / "split_metrics.csv", dtype={"alpha": str})
    thr = thr[thr.certified & (thr.rule == "risk_controlled") & thr.score.isin(scores)].assign(
        alpha_s=lambda t: t.alpha.map(lambda a: f"{a:g}"))
    m = sm[(sm.metric == "risk") & (sm.rule == "risk_controlled")]
    pts = thr.merge(m[["split", "score", "alpha", "value"]], left_on=["split", "score", "alpha_s"],
                    right_on=["split", "score", "alpha"], suffixes=("", "_m")).dropna(subset=["value"])
    return pts, [d / "thresholds.csv", d / "split_metrics.csv"]


def risk_vs_alpha() -> None:
    import matplotlib.pyplot as plt
    run, _ = cfgs()
    alphas = [float(a) for a in run["thresholds"]["alphas"]]
    encs = encoders()
    fig, axes = plt.subplots(1, len(encs), sharey=True, figsize=(7.0, 3.0))
    colours = {"seen": "#0072B2", "unseen": "#D55E00"}
    inputs, y_max = [], 0.0
    for ax, (tr, enc) in zip(axes, encs):
        scs = scores_for(tr, enc)
        markers = dict(zip(scs, ["o", "s", "^", "D"]))
        for si, site in enumerate(SITES):
            pts, ins = certified_points(tr, enc, site, scs)
            inputs += ins
            for ki, sc in enumerate(scs):
                p = pts[pts.score == sc]
                x = p.alpha.map(alphas.index).to_numpy(float) + (si - 0.5) * 0.4 + (ki - (len(scs) - 1) / 2) * 0.1
                ax.scatter(x, p.value, s=9, marker=markers[sc], color=colours[site], alpha=0.7, linewidths=0,
                           label=f"{NAMES[sc]}, {site}")
                y_max = max(y_max, p.value.max() if len(p) else 0.0)
        for i, a in enumerate(alphas):
            ax.plot([i - 0.45, i + 0.45], [a, a], color="black", ls="--", lw=0.8)
        ax.set_xticks(range(len(alphas)), [f"{a:g}" for a in alphas])
        ax.set_xlabel("α")
        ax.set_title(ENC[enc], fontsize=8)
    axes[0].set_ylabel("Test risk, frozen RC threshold")
    axes[0].set_ylim(0, max(0.4, y_max + 0.02))
    h, lab = axes[0].get_legend_handles_labels()
    fig.suptitle(f"{LABEL}: certified seeds, all levels; dashed = α", fontsize=8)
    fig.tight_layout()
    fig.legend(h, lab, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 0.0), fontsize=6)
    save_figure(fig, "m5_fig_risk_vs_alpha", __file__, inputs)
    plt.close(fig)


def decisions_heatmap() -> None:
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    panels, inputs = [], []
    for tr in ("m", "t"):
        f = run_dir("main", tr) / "decision" / "comparisons.csv"
        inputs.append(f)
        c = pd.read_csv(f)
        c = c[c.family == "confirmatory"]
        for cand in dict.fromkeys(c.candidate):
            panels.append((tr, cand, c[c.candidate == cand]))
    cols = [(lv, s) for lv in LEVELS for s in SITES]
    fig, axes = plt.subplots(1, len(panels), figsize=(7.0, 2.8), gridspec_kw={"width_ratios": [1] * len(panels)})
    cmap = ListedColormap(["#DDDDDD", "#BBBBBB", "#009E73"])          # not computable / not better / better
    for ax, (tr, cand, c) in zip(axes, panels):
        encs = list(dict.fromkeys(c.encoder))
        m = np.zeros((len(encs), len(cols)))
        for i, e in enumerate(encs):
            for j, (lv, s) in enumerate(cols):
                x = c[(c.encoder == e) & (c.level == lv) & (c.site == s)]
                m[i, j] = 0 if x.empty or pd.isna(x.delta_aurc.iloc[0]) else 1 + int(bool(x.better_at_site.iloc[0]))
        ax.imshow(m, cmap=cmap, vmin=0, vmax=2, aspect="auto")
        ax.set_xticks(range(len(cols)), [f"{lv}\n{s}" for lv, s in cols], fontsize=5, rotation=90)
        ax.set_yticks(range(len(encs)), [ENC[e] for e in encs], fontsize=6)
        ax.set_title(f"{NAMES[cand]} vs primary", fontsize=7)
        ax.grid(False)
    from matplotlib.patches import Patch
    fig.legend([Patch(color=cmap(k)) for k in (2, 1, 0)], ["better at site", "not better", "not computable"],
               loc="upper center", ncol=3, bbox_to_anchor=(0.5, 0.02), fontsize=7)
    fig.suptitle(f"{LABEL}: confirmatory family (better = AURC part and certified part at that site)", fontsize=8)
    fig.tight_layout()
    save_figure(fig, "m5_fig_decisions", __file__, inputs)
    plt.close(fig)


def coverage() -> None:
    import matplotlib.pyplot as plt
    encs = encoders()
    fig, axes = plt.subplots(2, len(LEVELS), sharey=True, figsize=(7.0, 4.6))
    colours = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    inputs = []
    sums = {tr: read_summary(run_dir("main", tr) / "seen") for tr in ("m", "t")}
    inputs += [run_dir("main", tr) / "seen" / "summary.csv" for tr in ("m", "t")]
    for r, a in enumerate(["0.1", "0.2"]):
        for j, lv in enumerate(LEVELS):
            ax = axes[r, j]
            for i, (tr, enc) in enumerate(encs):
                scs = scores_for(tr, enc)
                for k, sc in enumerate(scs):
                    s = sums[tr]
                    x = s[(s.encoder == enc) & (s.level == lv) & (s.metric == "coverage") & (s.score == sc)
                          & (s.rule == "risk_controlled") & (s.alpha == a)].iloc[0]
                    pos = i + (k - (len(scs) - 1) / 2) * 0.2
                    ax.bar(pos, x["mean"], 0.2, color=colours[k],
                           yerr=[[x["mean"] - x.ci_low], [x.ci_high - x["mean"]]], error_kw={"lw": 0.7},
                           label=["primary score", "ctrl r₁+r₃", "r₁+r₃+LCS", "TC"][k] if i == 0 else None)
            ax.set_xticks(range(len(encs)), [ENC[e] for _, e in encs], fontsize=6, rotation=45)
            ax.set_title(f"{lv}, α = {float(a):.0%}", fontsize=8)
            if j == 0:
                ax.set_ylabel("Certified coverage (seen)")
    h, lab = axes[0, 0].get_legend_handles_labels()
    fig.suptitle(f"{LABEL}: coverage of the risk-controlled threshold (0 when not certified); patient-bootstrap CIs",
                 fontsize=8)
    fig.tight_layout()
    fig.legend(h, lab, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 0.0), fontsize=7)
    save_figure(fig, "m5_fig_coverage", __file__, inputs)
    plt.close(fig)


def cross_track() -> None:
    """Mean over levels (and seeds) at seen sites. PathoROB tile / patient: committed study summaries (r-scores);
    ctrl_r1r3 for the PathoROB patient mosaic from the vault (seen sites, seeds 400-409)."""
    import matplotlib.pyplot as plt
    _, pre = cfgs()
    prim_m = dict(pre["analyses"]["primary_scores"])
    sources = ["PathoROB tile (M2)", "PathoROB patient mosaic (M2b / vault)", "M5 Track M", "M5 Track T"]
    inputs = [STUDY["tile"] / "summary.csv", STUDY["patient"] / "summary.csv", VAULT_SCORES]
    tile, patient, vault = read_summary(STUDY["tile"]), read_summary(STUDY["patient"]), pd.read_csv(VAULT_SCORES)
    m5 = {}
    for tr in ("m", "t"):
        f = run_dir("main", tr) / "decision" / "scores.csv"
        inputs.append(f)
        m5[tr] = pd.read_csv(f)

    def study_val(s, enc, sc, metric):
        if metric == "auroc":
            x = s[(s.encoder == enc) & (s.score == sc) & (s.metric == "auroc") & s.level.isin(LEVELS)]
        else:
            x = s[(s.encoder == enc) & (s.score == sc) & (s.metric == "coverage") & (s.rule == "risk_controlled")
                  & (s.alpha == "0.1") & s.level.isin(LEVELS)]
        return x["mean"].mean() if len(x) else np.nan        # tile track (v2.2 splits): far and very near only

    def scores_val(s, enc, sc, metric):
        x = s[(s.encoder == enc) & (s.score == sc) & (s.site == "seen")]
        return x[metric].mean() if len(x) == len(LEVELS) else np.nan

    encs = encoders()
    fig, axes = plt.subplots(2, 2, sharex=True, figsize=(7.0, 4.6))
    colours = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    for r, (metric, ylab) in enumerate((("auroc", "AUROC"), ("coverage", "Certified coverage α = 10%"))):
        for c, which in enumerate(("primary", "ctrl_r1r3")):
            ax = axes[r, c]
            for i, (tr, enc) in enumerate(encs):
                sc = (primary(tr)[enc] if which == "primary" else "ctrl_r1r3")
                vals = [np.nan, np.nan, np.nan, np.nan]
                if tr == "m":
                    if which == "primary":
                        vals[0] = study_val(tile, enc, prim_m[enc], metric)
                        vals[1] = study_val(patient, enc, prim_m[enc], metric)
                    else:
                        vals[1] = scores_val(vault, enc, "ctrl_r1r3", "auroc" if metric == "auroc" else "coverage_0.1")
                    vals[2] = scores_val(m5["m"], enc, sc, "auroc" if metric == "auroc" else "coverage_0.1")
                else:
                    vals[3] = scores_val(m5["t"], enc, sc, "auroc" if metric == "auroc" else "coverage_0.1")
                for k, v in enumerate(vals):
                    if np.isfinite(v):
                        x = i + (k - (len(vals) - 1) / 2) * 0.2
                        ax.bar(x, v, 0.2, color=colours[k], label=sources[k])
                        if v == 0:                      # nothing certified: mark it (an empty slot = not computed)
                            ax.text(x, 0, "0", ha="center", va="bottom", fontsize=5, color=colours[k])
            ax.set_xticks(range(len(encs)), [ENC[e] for _, e in encs], fontsize=6)
            ax.set_title(f"{'primary score' if which == 'primary' else NAMES['ctrl_r1r3']}", fontsize=8)
            if c == 0:
                ax.set_ylabel(ylab, fontsize=7)
    hs, ls = {}, []
    for ax in axes.ravel():
        for h, lab in zip(*ax.get_legend_handles_labels()):
            hs.setdefault(lab, h)
    fig.suptitle(f"{LABEL} vs PathoROB-TCGA: seen-site test, mean over far / near / very near (tile track: far and very "
                 "near, v2.2 splits); empty slot = not computed, '0' = nothing certified", fontsize=7)
    fig.tight_layout()
    fig.legend([hs[s] for s in sources if s in hs], [s for s in sources if s in hs], loc="upper center", ncol=2,
               bbox_to_anchor=(0.5, 0.0), fontsize=7)
    save_figure(fig, "m5_fig_cross_track", __file__, inputs)
    plt.close(fig)


def rq2_forest() -> None:
    import matplotlib.pyplot as plt
    run, _ = cfgs()
    rows, inputs = [], []
    for tr in ("m", "t"):
        f = run_dir("main", tr) / "rq2_posthoc" / "sensitivity.csv"
        inputs.append(f)
        c = pd.read_csv(f)
        rows.append(c[(c.variant == "cluster_bootstrap") & (c.metric == "delta_auroc")].assign(track=tr))
    d = pd.concat(rows)
    scs = list(run["rq2_scores"])
    fig, axes = plt.subplots(1, len(LEVELS), sharey=True, sharex=True, figsize=(7.0, 3.2))
    colours = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    encs = encoders()
    for ax, lv in zip(axes, LEVELS):
        for i, (tr, enc) in enumerate(encs):
            for k, sc in enumerate(scs):
                x = d[(d.encoder == enc) & (d.level == lv) & (d.score == sc)].iloc[0]
                y = i + (k - 1) * 0.22
                prim = sc == primary(tr)[enc]
                ax.errorbar(x.value, y, xerr=[[x.value - x.ci_low], [x.ci_high - x.value]], fmt="o" if prim else ".",
                            color=colours[k], ms=4 if prim else 3, lw=0.8,
                            label=NAMES[sc] if i == 0 else None)
        ax.axvline(0, color="black", lw=0.7)
        ax.set_yticks(range(len(encs)), [ENC[e] for _, e in encs], fontsize=7)
        ax.set_title(lv, fontsize=8)
        ax.set_xlabel("ΔAUROC seen − unseen", fontsize=7)
    h, lab = axes[0].get_legend_handles_labels()
    fig.suptitle(f"{LABEL}: RQ2, hospital-cluster bootstrap 95% CIs (large marker = primary score)", fontsize=8)
    fig.tight_layout()
    fig.legend(h, lab, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 0.0), fontsize=7)
    save_figure(fig, "m5_fig_rq2_forest", __file__, inputs)
    plt.close(fig)


def titan_lcs() -> None:
    """(g) v2.20 extension: block agreement with the final vote and the extension's risk–coverage curves."""
    import matplotlib.pyplot as plt
    run, _ = cfgs()
    d = run_dir("main", "tl")
    if not (d / "decision" / "decisions.csv").is_file():
        print("m5_fig_titan_lcs skipped: no results/m5/eval/main/track_tl (scripts/run_m5.py --track tl)")
        return
    prim = primary("t")["titan"]
    blocks = list(run["track_tl"]["blocks"])
    cols = [f"lcs_share_block{b + 1}" for b in blocks] + ["r3"]        # per-query names are 1-based (block<i+1>)
    ticks = [f"block {b}" for b in blocks] + ["final (r₃)"]
    colours = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    site_col = {"seen": "#0072B2", "unseen": "#D55E00"}
    fig, axes = plt.subplots(2, len(LEVELS), figsize=(7.0, 4.6), sharey="row")
    inputs = []
    for j, lv in enumerate(LEVELS):
        q = {}
        for site in SITES:
            files = sorted((d / site / "titan" / "per_query").glob(f"{lv}_seed*.csv.gz"))
            inputs += files
            q[site] = {f.name: pd.read_csv(f, float_precision="round_trip") for f in files}
        assert q["seen"].keys() == q["unseen"].keys()
        ax = axes[0, j]
        x = np.arange(len(cols))
        for k, site in enumerate(SITES):
            m = [np.mean([df[c].mean() for df in q[site].values()]) for c in cols]
            ax.bar(x + (k - 0.5) * 0.4, m, 0.36, color=site_col[site], label=f"{site} sites")
        ax.set_xticks(x, ticks, fontsize=6)
        ax.set_ylim(0, 1)
        ax.set_title(f"TITAN, {lv}", fontsize=8)
        if j == 0:
            ax.set_ylabel("Share of block's top-5\nwith the final vote d̂", fontsize=7)
        ax = axes[1, j]
        for c, sc in zip(colours, [prim, "ctrl_r1r3", "c_r1r3_lcs"]):
            for site, ls in (("seen", "-"), ("unseen", "--")):
                if site == "unseen":
                    ys = [curve_weighted(z, sc, prevalence_weights(z, q["seen"][n].is_nomatch.mean()))
                          for n, z in q[site].items()]
                else:
                    ys = [curve(z, sc) for z in q[site].values()]
                lab = (NAMES[sc] + (" (primary)" if sc == prim else "")) if site == "seen" else None
                ax.plot(GRID, np.mean(ys, axis=0), ls=ls, color=c, lw=1.0, label=lab)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.set_xlabel("Coverage")
        if j == 0:
            ax.set_ylabel("Selective risk (standardised)", fontsize=7)
    axes[0, 0].legend(fontsize=6, loc="upper left")
    axes[1, 0].legend(fontsize=6, loc="upper left")
    collect = ROOT / "results" / "m5" / "analysis" / "collect.json"
    n_blocks = json.loads(collect.read_text(encoding="utf-8"))["track_t"]["n_blocks"]
    fig.suptitle(f"{LABEL}: TITAN layer consensus, pre-specified extension, not a confirmation\n(blocks 0-based of "
                 f"L = {n_blocks}; bottom: solid = seen, dashed = unseen sites, unseen standardised to the seen "
                 "no-match share)", fontsize=7)
    fig.tight_layout()
    save_figure(fig, "m5_fig_titan_lcs", __file__, inputs + [RUN_CFG, collect])
    plt.close(fig)


def closed_set() -> None:
    import matplotlib.pyplot as plt
    run, pre = cfgs()
    encs = encoders()
    inputs = [PREREG, RUN_CFG]
    vals = []
    for tr, enc in encs:
        d = run_dir("main", tr) / "seen"
        inputs.append(d / "summary.csv")
        s = read_summary(d)
        g = s[(s.encoder == enc) & (s.score == "") & s.metric.isin(["top1_macro_f1", "top5_macro_f1"])]
        m = g.groupby("metric")["mean"].mean()
        vals.append((m["top1_macro_f1"], m["top5_macro_f1"]))
    fig, ax = plt.subplots(figsize=(7.0, 3.0))
    x = np.arange(len(encs))
    ax.bar(x - 0.2, [v[0] for v in vals], 0.36, label="M5 top-1 macro-F1")
    ax.bar(x + 0.2, [v[1] for v in vals], 0.36, label="M5 top-5 macro-F1")
    lei = pre["analyses"]["closed_set_sanity"]["lei_2026"]
    ls_cycle = iter(["--", ":", "-."])
    for k, v in lei.items():
        if isinstance(v, float):
            ax.axhline(v, color="black", ls=next(ls_cycle), lw=0.8,
                       label=f"Lei 2026 {k} (reported value, different setting)")
    a = run["closed_set_reference"]["alfasly_2025"]
    ax.axhline(a["value_fraction"], color="grey", ls=next(ls_cycle), lw=0.8,
               label=f"Alfasly 2025 {a['method']} (reported value, {a['setting'].split(',')[0]}; different setting)")
    ax.set_xticks(x, [ENC[e] for _, e in encs], fontsize=7)
    ax.set_ylabel("Macro-F1 (seen-site test, no refusal)")
    ax.set_ylim(0, 1)
    ax.set_title(f"{LABEL}: closed-set sanity check (mean over levels and seeds)", fontsize=8)
    ax.legend(fontsize=6, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    fig.tight_layout()
    save_figure(fig, "m5_fig_closed_set", __file__, inputs)
    plt.close(fig)


def main() -> int:
    if not (run_dir("main", "m") / "decision" / "decisions.csv").is_file():
        print("M5 figures skipped: no results/m5/eval/main/track_m/decision/ (make m5)")
        return 0
    use_style()
    risk_coverage(standardised=True)
    risk_coverage(standardised=False)
    risk_vs_alpha()
    decisions_heatmap()
    coverage()
    cross_track()
    rq2_forest()
    titan_lcs()
    closed_set()
    print("M5 figures")
    return 0


if __name__ == "__main__":
    sys.exit(main())
