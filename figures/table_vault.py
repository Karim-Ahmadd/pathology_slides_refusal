"""Vault evaluation — POST-STUDY ADDITION (methodology v2.14 §15c): promoted candidates vs each encoder's primary score.

Inputs: results/vault/eval/decision/{scores,comparisons,decisions}.csv (scripts/vault_decide.py) and the vault per-query
files results/vault/eval/{seen,unseen}/<encoder>/ (scripts/run_vault.py, configs/vault_scores.yaml; seeds 400-409).
Outputs (figures/out/), every caption labelled "post-study addition (§15c)":
  vault_scores        per encoder × level × site × score (primary, TC, ctrl_r1r3, c_r1r3_lcs, CMC): AUROC and AURC with
                      95% bootstrap CIs, certified seeds per α, test coverage at α = 10% / 20% and risk at α = 10%
  vault_primary       primary comparisons: ctrl_r1r3 and c_r1r3_lcs vs the primary score (Holm over the two)
  vault_secondary     secondary comparisons (a) c_r1r3_lcs vs ctrl_r1r3, (b) CMC vs primary, (c) CMC vs c_r1r3_lcs
  vault_decisions     the pre-registered decision per family × encoder × level × candidate (seen, unseen, both)
  vault_guarantee     guarantee check (v2.8 pooled, v2.9 patient-cluster CI decides; C4 per candidate and pooled) at
                      seen sites, and the same numbers at unseen sites (descriptive)
  vault_risk_coverage_{seen,unseen}  figure: mean selective risk over the seeds vs coverage
  vault_certified     figure: counted certified seeds at α = 10% (C1) per encoder, level and site

    python figures/table_vault.py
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

CONFIG = ROOT / "configs" / "vault_scores.yaml"
RUN = ROOT / "results" / "vault" / "eval"
LEVELS = ["far", "near", "very_near"]
SITES = ["seen", "unseen"]
LABEL = "POST-STUDY ADDITION (§15c v2.14), not part of the pre-registered study"
VAULT_NAMES = {"tc": "TC", "ctrl_r1r3": "ctrl r₁+r₃", "c_r1r3_lcs": "r₁+r₃+LCS", "cmc": "CMC (multi-model)"}
NAMES = {**SCORE_NAMES, **VAULT_NAMES}
FAMILY_NAMES = {"primary": "primary", "a_lcs_vs_ctrl": "(a) LCS vs ctrl", "b_cmc_vs_primary": "(b) CMC vs primary",
                "c_cmc_vs_lcs": "(c) CMC vs LCS"}
YN = {True: "yes", False: "no"}


def _p(p: float, holm: float, family_size: int) -> str:
    s = f"{p:.3f}" + (f" / {holm:.3f}" if family_size > 1 else "")
    return s + (" *" if holm < 0.05 else "")


def load() -> tuple[dict, pd.DataFrame, pd.DataFrame, pd.DataFrame, list[Path]]:
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    d = RUN / "decision"
    files = {k: d / f"{k}.csv" for k in ("scores", "comparisons", "decisions")}
    for f in files.values():
        assert f.is_file(), f"missing {f} (make vault-eval)"
    return (cfg, *(pd.read_csv(files[k]) for k in ("scores", "comparisons", "decisions")), [CONFIG, *files.values()])


def note(cfg: dict) -> str:
    x = cfg["exploration_counts"]
    return (f"{LABEL}. Vault seeds {min(cfg['seeds'])}-{max(cfg['seeds'])}, evaluated once (pre-registered in "
            f"configs/vault_scores.yaml). Candidates chosen on sandbox seeds {x['sandbox_seeds']} after "
            f"{x['numbered_attempts']} numbered attempts / {x['scores']} scores. "
            "Primary score per encoder (§5): " + ", ".join(f"{ENCODER_NAMES[e]} {NAMES[s]}"
                                                         for e, s in cfg["primary_scores"].items()) + ". ")


def scores_table(s: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    rows = []
    for r in s.to_dict("records"):
        prim = r["score"] == cfg["primary_scores"][r["encoder"]]
        rows.append({"Encoder": ENCODER_NAMES[r["encoder"]], "Level": r["level"], "Site": r["site"],
                     "Score": NAMES[r["score"]] + (" (primary)" if prim else ""),
                     "AUROC [CI]": fmt_ci(r["auroc"], r["auroc_ci_low"], r["auroc_ci_high"]),
                     "AURC [CI]": fmt_ci(r["aurc"], r["aurc_ci_low"], r["aurc_ci_high"]),
                     **{f"Certified α={a:g}": f"{int(r[f'certified_{a:g}'])}/{int(r['n_seeds'])}"
                        for a in cfg["thresholds"]["alphas"]},
                     **{f"Coverage α={a:g}": f"{r[f'coverage_{a:g}']:.3f}" for a in cfg["coverage_alphas"]},
                     "Risk α=0.1": "–" if pd.isna(r["risk_0.1"]) else f"{r['risk_0.1']:.3f}"})
    return pd.DataFrame(rows)


def comparisons_table(c: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    sizes = c.groupby(["family", "encoder", "site", "level"]).candidate.transform("size")
    rows = []
    for r, n in zip(c.itertuples(), sizes):
        rows.append({
            "Family": FAMILY_NAMES[r.family], "Encoder": ENCODER_NAMES[r.encoder], "Level": r.level, "Site": r.site,
            "Candidate − reference": f"{NAMES[r.candidate]} − {NAMES[r.reference]}",
            "ΔAURC [CI]": fmt_ci(r.delta_aurc, r.ci_low, r.ci_high),
            "Seeds lower": f"{r.seeds_candidate_lower}/{r.n_seeds}",
            "Wilcoxon p" + (" raw / Holm" if n > 1 else ""): _p(r.p_wilcoxon, r.p_wilcoxon_holm, n),
            "Bootstrap p" + (" raw / Holm" if n > 1 else ""): _p(r.p_bootstrap, r.p_bootstrap_holm, n),
            "Counted certified seeds α=0.1 cand. / ref.": f"{r.certified_candidate} / {r.certified_primary}",
            "Sign test p (descr.)": f"{r.p_sign_certified:.3f}",
            "AURC part": YN[bool(r.aurc_part)], "Certified part": YN[bool(r.certified_part)],
            "Better at site": YN[bool(r.better_at_site)]})
    return pd.DataFrame(rows)


def decisions_table(d: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame([{
        "Family": FAMILY_NAMES[r.family], "Encoder": ENCODER_NAMES[r.encoder], "Level": r.level,
        "Candidate vs reference": f"{NAMES[r.candidate]} vs {NAMES[r.reference]}",
        "Better at seen sites": YN[bool(r.better_seen)], "Better at unseen sites": YN[bool(r.better_unseen)],
        "Better (both)": YN[bool(r.better)]} for r in d.itertuples()])


def guarantee(cfg: dict) -> tuple[pd.DataFrame, list[Path], pd.DataFrame]:
    """v2.8 pooled check, v2.9 patient-cluster CI deciding; per candidate and pooled over the candidates (C4)."""
    bcfg, gcfg = cfg["bootstrap"], cfg["guarantee"]
    assert set(gcfg["rules"]) <= set(g1.RULES) and gcfg["pooling"] == "both"
    cands = gcfg["candidates"]
    groups = [[c] for c in cands] + [list(cands)]
    rows, inputs = [], []
    for site in gcfg["sites"]:
        for enc in cfg["encoders"]:
            for group in groups:
                runs, pp, inp = g1.run_counts(RUN / site, enc, scores=group, levels=cfg["levels"])
                inputs += inp
                counts = poisson_patient_counts(pp.patient_id.unique(), bcfg["n_boot"], bcfg["patient_seed"])
                for a in gcfg["alphas"]:
                    for rule in gcfg["rules"]:
                        s = g1.summarise(runs[(runs.alpha == a) & (runs.rule == rule)], a,
                                         pp[(pp.alpha == a) & (pp.rule == rule)], counts)
                        rows.append({"track": "patient", "encoder": enc, "alpha": a, "rule": rule, **s,
                                     "site": site, "scores": "+".join(group)})
    g = pd.DataFrame(rows)
    t = g1.guarantee_table(g).drop(columns="Track")
    t.insert(0, "Site", g.site.map({"seen": "seen (check)", "unseen": "unseen (descriptive)"}).to_numpy())
    t.insert(2, "Candidate(s)", [" + ".join(NAMES[x] for x in s.split("+")) for s in g.scores])
    return t, list(dict.fromkeys(inputs)), g


def plot_curves(cfg: dict, site: str) -> None:
    import matplotlib.pyplot as plt
    encs = cfg["encoders"]
    fig, axes = plt.subplots(len(encs), len(LEVELS), figsize=(9, 10), sharex=True, sharey=True)
    colours = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    inputs = []
    for i, enc in enumerate(encs):
        scores = [cfg["primary_scores"][enc], "ctrl_r1r3", "c_r1r3_lcs", "cmc"]
        for j, level in enumerate(LEVELS):
            files = sorted((RUN / site / enc / "per_query").glob(f"{level}_seed*.csv.gz"))
            inputs += files
            qs = [pd.read_csv(f, float_precision="round_trip") for f in files]   # exact score values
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
    fig.suptitle(f"Post-study addition (§15c): vault seeds 400-409, {site} sites", fontsize=9)
    fig.tight_layout()
    fig.legend(handles, labels, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 0.0))
    save_figure(fig, f"vault_risk_coverage_{site}", __file__, inputs)
    plt.close(fig)


def plot_certified(cfg: dict, c: pd.DataFrame, inputs: list[Path]) -> None:
    """Counted certified seeds at α = 10% (C1) of the primary score and each candidate, from comparisons.csv."""
    import matplotlib.pyplot as plt
    p = c[c.family == "primary"]
    b = c[c.family == "b_cmc_vs_primary"]
    encs = cfg["encoders"]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True)
    colours = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    cells = [(e, lv) for e in encs for lv in LEVELS]
    x = np.arange(len(cells))
    for ax, site in zip(axes, SITES):
        vals = {"primary score": [], "ctrl r₁+r₃": [], "r₁+r₃+LCS": [], "CMC (multi-model)": []}
        for e, lv in cells:
            q = p[(p.encoder == e) & (p.level == lv) & (p.site == site)].set_index("candidate")
            vals["primary score"].append(int(q.certified_primary.iloc[0]))
            vals["ctrl r₁+r₃"].append(int(q.loc["ctrl_r1r3", "certified_candidate"]))
            vals["r₁+r₃+LCS"].append(int(q.loc["c_r1r3_lcs", "certified_candidate"]))
            vals["CMC (multi-model)"].append(int(b[(b.encoder == e) & (b.level == lv) & (b.site == site)]
                                                 .certified_candidate.iloc[0]))
        w = 0.2
        for k, (lab, v) in enumerate(vals.items()):
            ax.bar(x + (k - 1.5) * w, v, w, color=colours[k], label=lab)
        ax.set_xticks(x, [f"{ENCODER_NAMES[e]}\n{lv}" for e, lv in cells], rotation=90, fontsize=6)
        ax.set_title(f"{site} sites", fontsize=9)
        ax.set_ylim(0, 10)
    axes[0].set_ylabel("Counted certified seeds, α = 10% (of 10)")
    axes[1].legend(fontsize=7)
    fig.suptitle("Post-study addition (§15c): vault seeds 400-409", fontsize=9)
    fig.tight_layout()
    save_figure(fig, "vault_certified", __file__, inputs)
    plt.close(fig)


def main() -> int:
    if not (RUN / "decision" / "decisions.csv").is_file():          # `make figures` before the vault run exists
        print("vault tables skipped: no results/vault/eval/decision/ (make vault-eval)")
        return 0
    cfg, s, c, d, inputs = load()
    n = note(cfg)
    save_table(scores_table(s, cfg), "vault_scores", __file__, inputs,
               n + "Means over the seeds; 95% CIs from the patient bootstrap (seen sites) or the hospital-cluster "
               "bootstrap (unseen sites). Certified = risk-controlled rule on the Group A calibration set (thresholds "
               "frozen for both sites). Coverage and risk at the frozen risk-controlled threshold; risk is the mean over "
               "seeds that answer at least one query.")
    cap = (n + "ΔAURC = candidate − reference (negative = candidate better), mean over seeds with a bootstrap 95% "
           "percentile CI (for reading only); * = (Holm-adjusted) p < 0.05. AURC part: ΔAURC < 0 with Wilcoxon p < "
           "0.05 and bootstrap p < 0.05 (both Holm-adjusted in the primary family); the bootstrap p, not the CI, "
           "decides. Certified part: candidate counted in strictly more seeds (risk-controlled, α = 10%); counted = "
           "certified on Group A calibration (seen sites), or certified AND the frozen threshold answers ≥ 1 Group B "
           "patient with test risk ≤ α (unseen sites; C1). Sign test descriptive. Better at site = both parts.")
    save_table(comparisons_table(c[c.role == "primary"], cfg), "vault_primary", __file__, inputs,
               cap + " Primary family: ctrl_r1r3 and c_r1r3_lcs vs the primary score, Holm over the two.")
    save_table(comparisons_table(c[c.role == "secondary"], cfg), "vault_secondary", __file__, inputs,
               cap + " Secondary, pre-specified, each a single comparison (no Holm): (a) c_r1r3_lcs vs ctrl_r1r3; "
               "(b) CMC vs the primary score; (c) CMC vs c_r1r3_lcs. CMC is multi-model (four encoders per query).")
    save_table(decisions_table(d), "vault_decisions", __file__, inputs,
               n + "Pre-registered decision rule (§15c = §15b step 5 with C1): better = better at seen AND unseen sites.")
    gt, g_in, _ = guarantee(cfg)
    save_table(gt, "vault_guarantee", __file__, inputs + g_in,
               n + "Guarantee check (v2.8 pooled; the v2.9 patient-cluster bootstrap CI decides) per candidate and "
               "pooled over the three candidates (C4): certified runs (seed × level) answering ≥ 1 test patient; pooled "
               "errors / answered with a nominal Clopper–Pearson CI. Seen sites = the check; unseen sites = the same "
               "numbers, descriptive (the calibration guarantee assumes exchangeable queries; its CI is the same patient-cluster "
               "bootstrap, not a hospital-cluster one).")
    use_style()
    for site in SITES:
        plot_curves(cfg, site)
    plot_certified(cfg, c, inputs)
    print("vault tables")
    return 0


if __name__ == "__main__":
    sys.exit(main())
