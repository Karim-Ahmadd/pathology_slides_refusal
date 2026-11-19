"""RQ1 guarantee check at small answered sets (methodology v2.8 §13; POST HOC), all encoders, tile and patient tracks.

"Test risk > α" in one run with a handful of answered test queries is mostly test-sample noise. So, per track,
encoder, α and rule (risk-controlled RC, hand-set HS), over all runs (seed, level ∈ far/near/very_near,
score ∈ r₁/r₂/r₃) where the rule's threshold is certified (thresholds.csv) and answers at least one test query:
  - pooled:  Σ errors / Σ answered test queries, with the two-sided Clopper–Pearson 95% CI (v2.8; nominal, since a
             patient is answered in several runs) and a patient-cluster bootstrap 95% CI (Poisson(1) per patient, shared
             by all runs; configs/m4a_posthoc.yaml n_boot / patient_seed), which is used for the comparison with α
             ("below α" = upper end ≤ α; "above α" = lower end > α; else "includes α");
  - per run: a run fails only if the lower end of the two-sided CP 95% CI of its own test risk exceeds α; share of
             such runs with a CP 95% CI (raw "test risk > α" counts next to it, as in rq1_rule);
  - answered test queries per run: median [min, max] (patients on the patient track, tiles on the tile track).
Errors are §4 errors (no-match, or wrong top-5 vote) among answered test queries, recomputed from the committed
per-query files (answer_<score>_<rule>_<α> columns) and checked against split_metrics.csv (n_answered,
n_errors_answered). No Stage 1–3 rerun. The per-cell rule (rq1_rule) stays the pre-registered decision.

Outputs figures/out/rq1_rule_pooled_errors.{csv,md,tex,json}.

    python figures/table_rq1_guarantee.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, TRACK_NAMES, TRACKS, save_table  # noqa: E402

from refusal.metrics import clopper_pearson_interval  # noqa: E402
from refusal.stage1 import poisson_patient_counts  # noqa: E402

CI_TAIL = 0.05 / 2                                       # two-sided 95% percentile CI
BOOT_CFG = Path(__file__).resolve().parents[1] / "configs" / "m4a_posthoc.yaml"   # bootstrap n_boot, patient_seed

GUARANTEE_TRACKS = ["tile", "patient"]          # v2.8: both main Stage 1 tracks
ENCODERS = ["conch_v15", "resnet50", "uni2_h", "virchow2"]
LEVELS = ["far", "near", "very_near"]
SCORES = ["r1", "r2", "r3"]
RULES = {"risk_controlled": "RC", "handset": "HS"}


def run_counts(track_dir: Path, enc: str, scores: list[str] = SCORES,
               levels: list[str] = LEVELS) -> tuple[pd.DataFrame, list[Path]]:
    """One row per (split, score, rule, α) with a certified threshold: answered test queries and errors among them.
    ``scores`` / ``levels``: the runs pooled (r₁/r₂/r₃ on far/near/very_near; M7 passes its candidates)."""
    ed = track_dir / enc
    thr = pd.read_csv(ed / "thresholds.csv")
    thr = thr[thr.level.isin(levels) & thr.score.isin(scores) & thr.rule.isin(list(RULES)) & thr.certified.astype(bool)]
    sm = pd.read_csv(ed / "split_metrics.csv", dtype={"score": str, "rule": str, "alpha": str})
    inputs = [ed / "thresholds.csv", ed / "split_metrics.csv"]
    rows, per_patient = [], []
    for split, t in thr.groupby("split", sort=True):
        p = ed / "per_query" / f"{split}.csv.gz"
        inputs.append(p)
        q = pd.read_csv(p)
        er = q.is_nomatch.to_numpy(bool) | ~q.vote_correct.to_numpy(bool)      # §4 error
        for r in t.itertuples():
            ans = q[f"answer_{r.score}_{r.rule}_{r.alpha:g}"].to_numpy(bool)
            n, k = int(ans.sum()), int(er[ans].sum())
            chk = sm[(sm.split == split) & (sm.score == r.score) & (sm.rule == r.rule) & (sm.alpha == f"{r.alpha:g}")]
            for metric, v in (("n_answered", n), ("n_errors_answered", k)):
                c = chk[chk.metric == metric]
                if not c.empty:
                    assert int(c.value.iloc[0]) == v, f"{enc} {split} {r.score} {r.rule} {r.alpha}: {metric} differs"
            rows.append({"split": split, "level": r.level, "score": r.score, "rule": r.rule, "alpha": float(r.alpha),
                         "n_answered": n, "n_errors": k})
            if n:
                per_patient.append(pd.DataFrame({"rule": r.rule, "alpha": float(r.alpha),
                                                 "patient_id": q.patient_id.to_numpy()[ans],
                                                 "answered": 1, "errors": er[ans].astype(int)}))
    cols = ["split", "level", "score", "rule", "alpha", "n_answered", "n_errors"]
    pp = (pd.concat(per_patient).groupby(["rule", "alpha", "patient_id"], as_index=False)[["answered", "errors"]].sum()
          if per_patient else pd.DataFrame(columns=["rule", "alpha", "patient_id", "answered", "errors"]))
    return pd.DataFrame(rows, columns=cols), pp, inputs


def patient_cluster_ci(pp: pd.DataFrame, counts: pd.DataFrame) -> tuple[float, float]:
    """95% percentile CI of sum(errors) / sum(answered) under the patient bootstrap: each patient's answers and errors,
    summed over every run of the cell (a patient appears in several seeds, levels and scores), get one Poisson(1)
    count per replicate, shared by all runs (same n_boot and seed as scripts/rq2_stage2.py)."""
    c = counts.reindex(columns=pp.patient_id.to_numpy()).to_numpy(float)
    num, den = c @ pp.errors.to_numpy(float), c @ pp.answered.to_numpy(float)
    r = np.divide(num, den, out=np.full(num.shape, np.nan), where=den > 0)
    return tuple(np.nanquantile(r, [CI_TAIL, 1 - CI_TAIL]))


def summarise(runs: pd.DataFrame, alpha: float, pp: pd.DataFrame, counts: pd.DataFrame) -> dict:
    """Pooled and per-run guarantee check for one set of runs (certified, answering ≥ 1 test query)."""
    r = runs[runs.n_answered > 0]
    n_runs = len(r)
    if n_runs == 0:
        return {"runs": 0}
    k_sum, n_sum = int(r.n_errors.sum()), int(r.n_answered.sum())
    lo, hi = clopper_pearson_interval(k_sum, n_sum)
    assert int(pp.answered.sum()) == n_sum and int(pp.errors.sum()) == k_sum
    blo, bhi = patient_cluster_ci(pp, counts)
    risk = r.n_errors / r.n_answered
    cp_lo = np.array([clopper_pearson_interval(int(k), int(n))[0] for k, n in zip(r.n_errors, r.n_answered)])
    fail = int((cp_lo > alpha).sum())
    flo, fhi = clopper_pearson_interval(fail, n_runs)
    return {"runs": n_runs, "errors": k_sum, "answered": n_sum, "pooled_risk": k_sum / n_sum, "pooled_lo": lo,
            "pooled_hi": hi, "verdict": "below α" if hi <= alpha else ("above α" if lo > alpha else "includes α"),
            "boot_lo": blo, "boot_hi": bhi, "unique_patients": int(len(pp)),
            "boot_verdict": "below α" if bhi <= alpha else ("above α" if blo > alpha else "includes α"),
            "raw_fail": int((risk > alpha).sum()), "cp_fail": fail, "cp_fail_lo": flo, "cp_fail_hi": fhi,
            "median_answered": float(np.median(r.n_answered)), "min_answered": int(r.n_answered.min()),
            "max_answered": int(r.n_answered.max())}


def guarantee_frame() -> tuple[pd.DataFrame, list[Path]]:
    bcfg = yaml.safe_load(BOOT_CFG.read_text(encoding="utf-8"))["bootstrap"]
    rows, inputs = [], [BOOT_CFG]
    for track in GUARANTEE_TRACKS:
        d = TRACKS[track]
        for enc in [e for e in ENCODERS if (d / e / "thresholds.csv").is_file()]:
            runs, pp, inp = run_counts(d, enc)
            inputs += inp
            counts = poisson_patient_counts(pp.patient_id.unique(), bcfg["n_boot"], bcfg["patient_seed"])
            alphas = sorted(pd.read_csv(d / enc / "thresholds.csv", usecols=["alpha"]).alpha.unique())
            for a in alphas:
                for rule in RULES:
                    s = summarise(runs[(runs.alpha == a) & (runs.rule == rule)], a,
                                  pp[(pp.alpha == a) & (pp.rule == rule)], counts)
                    rows.append({"track": track, "encoder": enc, "alpha": a, "rule": rule, **s})
    return pd.DataFrame(rows), inputs


def guarantee_table(g: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in g.itertuples():
        base = {"Track": TRACK_NAMES[r.track], "Encoder": ENCODER_NAMES[r.encoder], "α": f"{r.alpha:g}",
                "Rule": RULES[r.rule], "Certified runs answering": r.runs}
        if r.runs == 0:
            rows.append({**base, "Answered per run: median [min, max]": "–", "Pooled errors / answered": "–",
                         "Pooled risk [CP 95% CI, nominal]": "–",
                         "Patient-cluster 95% CI": "–", "Pooled vs α (patient-cluster CI)": "–", "Runs with risk > α": "–",
                         "Runs with CP lower bound > α [CP 95% CI]": "–"})
            continue
        rows.append({**base,
                     "Answered per run: median [min, max]": f"{r.median_answered:g} [{int(r.min_answered)}, {int(r.max_answered)}]",
                     "Pooled errors / answered": f"{int(r.errors)}/{int(r.answered)}",
                     "Pooled risk [CP 95% CI, nominal]": f"{r.pooled_risk:.3f} [{r.pooled_lo:.3f}, {r.pooled_hi:.3f}]",
                     "Patient-cluster 95% CI": f"[{r.boot_lo:.3f}, {r.boot_hi:.3f}] ({int(r.unique_patients)} patients)",
                     "Pooled vs α (patient-cluster CI)": r.boot_verdict,
                     "Runs with risk > α": f"{int(r.raw_fail)}/{r.runs}",
                     "Runs with CP lower bound > α [CP 95% CI]":
                         f"{int(r.cp_fail)}/{r.runs} = {r.cp_fail / r.runs:.3f} [{r.cp_fail_lo:.3f}, {r.cp_fail_hi:.3f}]"})
    return pd.DataFrame(rows)


def main() -> int:
    g, inputs = guarantee_frame()
    save_table(guarantee_table(g), "rq1_rule_pooled_errors", __file__, inputs,
               "RQ1 guarantee check at small answered sets (POST HOC, v2.8 §13). Per track, encoder, α and rule "
               "(RC risk-controlled, HS hand-set): all runs (seed × far/near/very_near × r₁/r₂/r₃) whose threshold is "
               "certified and answers ≥ 1 test query. Pooled = total errors / total answered test queries with a "
               "two-sided Clopper–Pearson 95% CI, nominal only: the same patients are answered in several runs (seeds, "
               "levels, scores), and CP treats repeated answers as independent. The patient-cluster bootstrap CI (one "
               "Poisson(1) count per patient shared by all runs, as in rq2_stage2) accounts for this and decides 'below "
               "α' (upper end ≤ α) / 'above α' (lower end > α). Per run, a "
               "failure is counted only when the lower end of the two-sided CP 95% CI of that run's test risk exceeds α "
               "(the CI on the share of failing runs is nominal too: runs share patients); "
               "'risk > α' is the raw count used by rq1_rule. Answered = test patients (patient track) or test tiles "
               "(tile track; the bootstrap resamples patients). The per-cell rule (rq1_rule) stays the pre-registered decision.")
    print("RQ1 guarantee check")
    return 0


if __name__ == "__main__":
    sys.exit(main())
