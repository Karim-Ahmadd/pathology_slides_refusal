"""M7 evaluation (methodology v2.10 §15b steps 4-5; exploratory): candidates vs each encoder's primary score.

Inputs: results/m7/eval/decision/{scores,comparisons,decisions}.csv (scripts/m7_decide.py) and the evaluation per-query
files results/m7/eval/{seen,unseen}/<encoder>/ (scripts/run_m7.py, configs/m7_scores.yaml; seeds 200-209).
Outputs (figures/out/):
  m7_scores             per encoder × level × site × score (primary + candidates): AUROC and AURC with 95% bootstrap CIs
                        (patient at seen sites, hospital-cluster at unseen sites), certified seeds per α, test coverage
                        and risk at the frozen risk-controlled threshold (means over seeds)
  m7_comparisons        per encoder × level × site × candidate: ΔAURC vs the primary score [CI], Wilcoxon and bootstrap p
                        (raw / Holm over the candidates), certified seeds at α = 10%, and the two parts of the rule
  m7_decisions          the pre-registered decision per encoder × level × candidate (better at seen, unseen, both)
  m7_guarantee          RQ1 guarantee check (v2.8, pooled; decided by the patient-cluster CI) for the candidates,
                        seen-site queries
  m7_risk_coverage_{seen,unseen}  figure: mean selective risk over the seeds vs coverage, primary score and candidates

    python figures/table_m7.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import table_rq1_guarantee as g1  # noqa: E402
from fig_risk_coverage import GRID, curve  # noqa: E402
from figlib import ENCODER_NAMES, ROOT, SCORE_NAMES, fmt_ci, save_figure, save_table, use_style  # noqa: E402

from refusal.stage1 import poisson_patient_counts  # noqa: E402

CONFIG = ROOT / "configs" / "m7_scores.yaml"
RUN = ROOT / "results" / "m7" / "eval"
LEVELS = ["far", "near", "very_near"]
SITES = ["seen", "unseen"]
M7_NAMES = {"tc": "TC", "r4": "r₄", "cn": "CN"}
NAMES = {**SCORE_NAMES, **M7_NAMES}
SITE_NAMES = {"seen": "seen sites (patient bootstrap)", "unseen": "unseen sites (hospital-cluster bootstrap)"}
YN = {True: "yes", False: "no"}
GUARANTEE_GROUPS = {"per_candidate": lambda c: [[x] for x in c], "pooled": lambda c: [list(c)],
                    "both": lambda c: [[x] for x in c] + [list(c)]}          # decision C4: both


def _p(p: float, holm: float) -> str:
    return f"{p:.3f} / {holm:.3f}" + (" *" if holm < 0.05 else "")


def load() -> tuple[dict, pd.DataFrame, pd.DataFrame, pd.DataFrame, list[Path]]:
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    d = RUN / "decision"
    files = {k: d / f"{k}.csv" for k in ("scores", "comparisons", "decisions")}
    for f in files.values():
        assert f.is_file(), f"missing {f} (make m7-eval)"
    return (cfg, *(pd.read_csv(files[k]) for k in ("scores", "comparisons", "decisions")), [CONFIG, *files.values()])


def scores_table(s: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    rows = []
    for r in s.to_dict("records"):                     # column names such as certified_0.1 are not identifiers
        prim = r["score"] == cfg["primary_scores"][r["encoder"]]
        rows.append({"Encoder": ENCODER_NAMES[r["encoder"]], "Level": r["level"], "Site": r["site"],
                     "Score": NAMES[r["score"]] + (" (primary)" if prim else ""),
                     "AUROC [CI]": fmt_ci(r["auroc"], r["auroc_ci_low"], r["auroc_ci_high"]),
                     "AURC [CI]": fmt_ci(r["aurc"], r["aurc_ci_low"], r["aurc_ci_high"]),
                     **{f"Certified α={a:g}": f"{int(r[f'certified_{a:g}'])}/{int(r['n_seeds'])}"
                        for a in cfg["thresholds"]["alphas"]},
                     **{f"Coverage α={a:g}": f"{r[f'coverage_{a:g}']:.3f}" for a in (0.1, 0.2)},
                     "Risk α=0.1": "–" if pd.isna(r["risk_0.1"]) else f"{r['risk_0.1']:.3f}"})
    return pd.DataFrame(rows)


def comparisons_table(c: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame([{
        "Encoder": ENCODER_NAMES[r.encoder], "Level": r.level, "Site": r.site,
        "Candidate − primary": f"{NAMES[r.candidate]} − {NAMES[r.primary]}",
        "ΔAURC [CI]": fmt_ci(r.delta_aurc, r.ci_low, r.ci_high),
        "Seeds lower": f"{r.seeds_candidate_lower}/{r.n_seeds}",
        "Wilcoxon p raw / Holm": _p(r.p_wilcoxon, r.p_wilcoxon_holm),
        "Bootstrap p raw / Holm": _p(r.p_bootstrap, r.p_bootstrap_holm),
        "Counted certified seeds α=0.1 cand. / primary": f"{r.certified_candidate} / {r.certified_primary}",
        "Sign test p (descr.)": f"{r.p_sign_certified:.3f}",
        "AURC part": YN[bool(r.aurc_part)], "Certified part": YN[bool(r.certified_part)],
        "Better at site": YN[bool(r.better_at_site)]} for r in c.itertuples()])


def decisions_table(d: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    return pd.DataFrame([{
        "Encoder": ENCODER_NAMES[r.encoder], "Level": r.level,
        "Candidate vs primary": f"{NAMES[r.candidate]} vs {NAMES[cfg['primary_scores'][r.encoder]]}",
        "Better at seen sites": YN[bool(r.better_seen)], "Better at unseen sites": YN[bool(r.better_unseen)],
        "Better (both)": YN[bool(r.better)]} for r in d.itertuples()])


def guarantee(cfg: dict) -> tuple[pd.DataFrame, list[Path], pd.DataFrame]:
    """v2.8 pooled check for the candidates (seen sites), with the v2.9 patient-cluster CI deciding."""
    bcfg, gcfg = cfg["bootstrap"], cfg["guarantee"]
    assert set(gcfg["rules"]) <= set(g1.RULES)
    rows, inputs = [], []
    for site in gcfg["sites"]:
        for enc in cfg["encoders"]:
            for group in GUARANTEE_GROUPS[gcfg["pooling"]](cfg["candidates"]):
                runs, pp, inp = g1.run_counts(RUN / site, enc, scores=group, levels=cfg["levels"])
                inputs += inp
                counts = poisson_patient_counts(pp.patient_id.unique(), bcfg["n_boot"], bcfg["patient_seed"])
                for a in gcfg["alphas"]:
                    for rule in gcfg["rules"]:
                        s = g1.summarise(runs[(runs.alpha == a) & (runs.rule == rule)], a,
                                         pp[(pp.alpha == a) & (pp.rule == rule)], counts)
                        rows.append({"track": "patient", "encoder": enc, "alpha": a, "rule": rule, **s,
                                     "site": site, "scores": " + ".join(NAMES[c] for c in group)})
    g = pd.DataFrame(rows)
    t = g1.guarantee_table(g).drop(columns="Track")
    t.insert(0, "Site", g.site.to_numpy())
    t.insert(2, "Candidate(s)", g.scores.to_numpy())
    return t, list(dict.fromkeys(inputs)), g


def plot_curves(cfg: dict, site: str) -> None:
    import matplotlib.pyplot as plt
    encs = cfg["encoders"]
    fig, axes = plt.subplots(len(encs), len(LEVELS), figsize=(9, 10), sharex=True, sharey=True)
    colours = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    inputs = []
    for i, enc in enumerate(encs):
        scores = [cfg["primary_scores"][enc]] + cfg["candidates"]
        for j, level in enumerate(LEVELS):
            files = sorted((RUN / site / enc / "per_query").glob(f"{level}_seed*.csv.gz"))
            inputs += files
            qs = [pd.read_csv(f) for f in files]
            ax = axes[i, j]
            for k, (c, sc) in enumerate(zip(colours, scores)):
                ax.plot(GRID, np.mean([curve(q, sc) for q in qs], axis=0), color=c, ls="-" if k == 0 else "--",
                        label="primary score" if k == 0 else NAMES[sc])
            ax.set_title(f"{ENCODER_NAMES[enc]} ({NAMES[scores[0]]}), {level}", fontsize=8)
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            if j == 0:
                ax.set_ylabel("Selective risk")
            if i == len(encs) - 1:
                ax.set_xlabel("Coverage")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.tight_layout()
    fig.legend(handles, labels, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 0.0))
    save_figure(fig, f"m7_risk_coverage_{site}", __file__, inputs)
    plt.close(fig)


def main() -> int:
    cfg, s, c, d, inputs = load()
    note = ("M7 EXPLORATORY evaluation (pre-registered in configs/m7_scores.yaml; seeds "
            f"{min(cfg['seeds'])}-{max(cfg['seeds'])}, run once). Primary score per encoder (§5): "
            + ", ".join(f"{ENCODER_NAMES[e]} {NAMES[s]}" for e, s in cfg["primary_scores"].items()) + ". ")
    save_table(scores_table(s, cfg), "m7_scores", __file__, inputs,
               note + "Means over the seeds; 95% CIs from the patient bootstrap (seen sites) or the hospital-cluster "
               "bootstrap (unseen sites, v2.6). Certified = risk-controlled rule (calibration set, Group A; the same "
               "thresholds serve both sites). Coverage and risk at the frozen risk-controlled threshold; risk is the "
               "mean over seeds that answer at least one query.")
    save_table(comparisons_table(c), "m7_comparisons", __file__, inputs,
               note + "ΔAURC = candidate − primary (negative = candidate better), mean over seeds with a bootstrap 95% "
               "percentile CI (shown for reading only); Holm over the candidates within encoder × level × site; * = Holm "
               "p < 0.05. AURC part: ΔAURC < 0 with Holm-adjusted Wilcoxon p < 0.05 and Holm-adjusted bootstrap p "
               "(refusal.metrics.bootstrap_p_two_sided) < 0.05; the bootstrap p, not the CI, decides. Certified part: candidate in strictly more "
               "counted seeds (risk-controlled, α = 10%); counted = certified on the Group A calibration set (seen sites), or certified AND the frozen "
               "threshold answers ≥ 1 Group B patient with test risk ≤ α (unseen sites; decision C1). The sign test p is "
               "descriptive. Better at site = both parts.")
    save_table(decisions_table(d, cfg), "m7_decisions", __file__, inputs,
               note + "Pre-registered decision rule (§15b step 5): better = better at seen AND at unseen sites.")
    gt, g_in, _ = guarantee(cfg)
    save_table(gt, "m7_guarantee", __file__, inputs + g_in,
               note + "RQ1 guarantee check (v2.8 pooled, POST HOC rule applied as pre-registered) for the candidates at "
               "seen sites: certified runs (seed × level × candidate) answering ≥ 1 test patient; pooled errors / "
               "answered with a nominal Clopper–Pearson CI and the patient-cluster bootstrap CI that decides (v2.9).")
    use_style()
    for site in SITES:
        plot_curves(cfg, site)
    print("m7 evaluation tables")
    return 0


if __name__ == "__main__":
    sys.exit(main())
