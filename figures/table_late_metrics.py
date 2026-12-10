"""M6e late metrics: tables from results/m6e_late_metrics/ only (scripts/late_metrics.py).

Late addition (M6e), planned in methodology §12/§13 but not computed before; computed after all other results were
known. Every caption says so.

Main tables (PathoROB study, v2.3 splits, each encoder's primary score):
- late_selective_f1           true-label macro-F1 of the top-5 vote on the match queries: no refusal vs 80% coverage
- late_operating_point        FPIR / FNIR at the frozen risk-controlled threshold (alpha from the config)
- late_breakdown_<level>      per held-out diagnosis (no-match) and per rarity tercile (match), alpha = the config's
                              main breakdown alpha
Supplement tables (every dataset and score): late_selective_f1_all, late_operating_point_all. The per-diagnosis CSVs
in results/m6e_late_metrics/ are the full breakdown.

    python figures/table_late_metrics.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, ROOT, SCORE_NAMES, fmt_ci, save_table  # noqa: E402

RES = ROOT / "results" / "m6e_late_metrics"
CFG = RES / "config_late_metrics.yaml"
ENC = {**ENCODER_NAMES, "titan": "TITAN"}
SCN = {**SCORE_NAMES, "ctrl_r1r3": "r₁ + r₃", "c_r1r3_lcs": "r₁ + r₃ + layers"}
LEV = {"far": "far", "near": "near", "very_near": "very near"}
SITE = {"seen": "seen", "unseen": "unseen"}
DATA = {"study": "PathoROB study (v2.3)", "vault": "Vault", "m5_track_m": "M5 Track M", "m5_track_t": "M5 Track T"}
ORDER_ENC = list(ENC)


def label(cfg: dict) -> str:
    return cfg["label"][0].upper() + cfg["label"][1:] + "."


def pct(v) -> str:
    return "–" if pd.isna(v) else f"{100 * v:.0f}"


def sort_rows(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    d["_l"] = d.level.map(list(LEV).index)
    d["_e"] = d.encoder.map(ORDER_ENC.index)
    d["_d"] = d.dataset.map(list(DATA).index)
    d["_s"] = d.site.map(list(SITE).index)
    keys = ["_d", "_l", "_s", "_e"] + (["alpha"] if "alpha" in d else [])
    return d.sort_values(keys + ["score_role"], kind="mergesort").drop(columns=["_l", "_e", "_d", "_s"])


def f1_table(f: pd.DataFrame, all_rows: bool) -> pd.DataFrame:
    rows = []
    for r in sort_rows(f).itertuples():
        row = {"Level": LEV[r.level], "Site": SITE[r.site], "Encoder": ENC[r.encoder], "Score": SCN[r.score],
               "Macro-F1, no refusal": fmt_ci(r.f1_no_refusal, r.f1_no_refusal_lo, r.f1_no_refusal_hi),
               "Macro-F1 at 80% coverage": fmt_ci(r.f1_selective, r.f1_selective_lo, r.f1_selective_hi),
               "Difference": fmt_ci(r.diff, r.diff_lo, r.diff_hi)}
        rows.append({"Dataset": DATA[r.dataset], **row} if all_rows else row)
    return pd.DataFrame(rows)


def op_table(o: pd.DataFrame, all_rows: bool) -> pd.DataFrame:
    rows = []
    for r in sort_rows(o).itertuples():
        row = {"Level": LEV[r.level], "Site": SITE[r.site], "Encoder": ENC[r.encoder], "Score": SCN[r.score],
               "α": f"{100 * r.alpha:.0f}%", "Certified seeds": f"{int(r.n_certified_seeds)} / {int(r.n_seeds)}",
               "FPIR (%)": fmt_ci(r.fpir, r.fpir_lo, r.fpir_hi, pct=True),
               "FNIR (%)": fmt_ci(r.fnir, r.fnir_lo, r.fnir_hi, pct=True)}
        rows.append({"Dataset": DATA[r.dataset], **row} if all_rows else row)
    return pd.DataFrame(rows)


def breakdown_table(nm: pd.DataFrame, rar: pd.DataFrame, level: str, alpha: float, encoders: list[str]) -> pd.DataFrame:
    """Rows: held-out diagnoses (refused %), then the three rarity terciles of the match queries (false refusal %,
    vote error %). Cells 'seen | unseen'; '–' = suppressed (< min_cell patients) or no query."""
    def cell(t: pd.DataFrame, enc: str, col: str, pc: bool = True) -> str:
        v = []
        for site in SITE:
            x = t[(t.encoder == enc) & (t.site == site)]
            v.append("–" if x.empty else (pct(x[col].iloc[0]) if pc else
                                          ("–" if pd.isna(x[col].iloc[0]) else f"{x[col].iloc[0]:.2f}")))
        return " | ".join(v)

    rows = []
    n = nm[(nm.dataset == "study") & (nm.level == level) & (nm.alpha == alpha) & (nm.score_role == "primary")]
    for (lab, rarity, cp), t in n.groupby(["label", "rarity", "cohort_patients"], sort=True):
        rows.append({"Queries": "no-match", "Diagnosis (rarity, cohort patients)":
                     f"{lab.replace('_', ' ')} ({rarity}, {int(cp)})",
                     **{f"{ENC[e]}: refused % / score rank": f"{cell(t, e, 'refusal_rate')} / "
                        f"{cell(t, e, 'mean_rank', pc=False)}" for e in encoders}})
    m = rar[(rar.dataset == "study") & (rar.level == level) & (rar.alpha == alpha) & (rar.score_role == "primary")
            & (rar.queries == "match")]
    for rarity in ["rare", "middle", "common"]:
        t = m[m.rarity == rarity]
        rows.append({"Queries": "match", "Diagnosis (rarity, cohort patients)": f"{rarity} tercile",
                     **{f"{ENC[e]}: refused % / score rank": f"FR {cell(t, e, 'false_refusal_rate')}, vote error "
                        f"{cell(t, e, 'vote_error')} / {cell(t, e, 'mean_rank', pc=False)}" for e in encoders}})
    return pd.DataFrame(rows)


def main() -> int:
    cfg = yaml.safe_load(CFG.read_text(encoding="utf-8"))
    lab = label(cfg)
    files = {k: RES / f"{k}.csv" for k in ["selective_f1", "operating_point", "breakdown_nomatch", "breakdown_rarity"]}
    f = pd.read_csv(files["selective_f1"])
    o = pd.read_csv(files["operating_point"])
    nm = pd.read_csv(files["breakdown_nomatch"])
    rar = pd.read_csv(files["breakdown_rarity"])
    study = lambda d: d[(d.dataset == "study") & (d.score_role == "primary")]       # noqa: E731
    cov = f"{100 * cfg['coverage']:.0f}%"
    nb = cfg["bootstrap"]["n_boot"]
    seeds = int(study(f).n_seeds.max())
    assert (study(f).n_seeds == seeds).all()
    save_table(f1_table(study(f), False), "late_selective_f1", __file__, [files["selective_f1"], CFG],
               f"Selective macro-F1 (PathoROB study, v2.3 splits, primary score per encoder). True-label macro-F1 of the "
               f"top-5 vote over the match queries: with no refusal, and over the match queries answered when the "
               f"lowest-scoring {100 - 100 * cfg['coverage']:.0f}% of all test queries are refused ({cov} coverage; the "
               f"group of tied scores at the cut is answered fractionally, i.e. the expected counts under a random order "
               f"within the tie, so that coverage is exactly {cov}). Mean over the {seeds} seeds [95% patient-bootstrap "
               f"CI, {nb} replicates]. No-match queries have no correct class, so "
               f"they do not enter the F1; this is why risk (errors among answered, counting answered no-match queries "
               f"as errors) stays the primary metric. {lab}")
    save_table(op_table(study(o), False), "late_operating_point", __file__, [files["operating_point"], CFG],
               "Operating point at the frozen risk-controlled threshold (PathoROB study, primary score). FPIR = share "
               "of no-match queries answered; FNIR = share of match queries refused or answered with a wrong vote. A "
               "seed whose threshold is not certified refuses everything (FPIR 0, FNIR 100%) and is included. Mean over "
               f"seeds [95% patient-bootstrap CI]. FPIR at the frozen threshold was already reported in the Stage 1 / "
               f"Stage 2 summaries (same values); FNIR at the frozen threshold is new. {lab}")
    ba = max(cfg["alphas"])
    encs = list(cfg["datasets"]["study"]["encoders"])
    for level in cfg["levels"]:
        save_table(breakdown_table(nm, rar, level, ba, encs), f"late_breakdown_{level}", __file__,
                   [files["breakdown_nomatch"], files["breakdown_rarity"], CFG],
                   f"Breakdown by diagnosis and rarity, {LEV[level]} level (PathoROB study, primary score, frozen "
                   f"risk-controlled threshold at α = {100 * ba:.0f}%; pooled over the seeds in which the diagnosis is "
                   f"held out (no-match) or in the archive (match)). Cells: seen | unseen sites. No-match rows: share "
                   f"refused and mean percentile score rank among all test queries of the split (low = refused first). "
                   f"Match rows (rarity terciles of the cohort patient count): false-refusal (FR) % and vote error % "
                   f"(wrong top-5 vote, answered or not). Seeds whose threshold is not certified refuse everything and "
                   f"are included. '–': fewer than {cfg['min_cell']} patients (suppressed) or no query. Descriptive, no "
                   f"test; every score, α and dataset is in results/m6e_late_metrics/. {lab}")
    save_table(f1_table(f, True), "late_selective_f1_all", __file__, [files["selective_f1"], CFG],
               f"Selective macro-F1 at {cov} coverage for every dataset and score (supplement). As "
               f"late_selective_f1. {lab}")
    save_table(op_table(o, True), "late_operating_point_all", __file__, [files["operating_point"], CFG],
               f"Operating-point FPIR / FNIR for every dataset, score and α (supplement). As late_operating_point. {lab}")
    print("late-metric tables written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
