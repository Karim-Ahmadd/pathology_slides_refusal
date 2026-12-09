"""M6e late metrics from the committed per-query files (methodology §12 / §13). CPU only; no retrieval, no new split.

Late addition (M6e), planned in methodology §12/§13 but not computed before; computed after all other results were
known. Changes no existing result: writes only the new folder results/<run_id>/ (configs/m6e_late_metrics.yaml).

For every dataset (PathoROB study v2.3, vault, M5 Track M, M5 Track T), encoder, level, seed and site (seen / unseen),
and each encoder's primary score (+ ctrl_r1r3 and c_r1r3_lcs where the per-query files have them):
1. selective_f1.csv        true-label macro-F1 of the top-5 vote over the match queries answered at 80% coverage, next
                           to the no-refusal macro-F1 on the same match queries (§12); mean over seeds [95% patient
                           bootstrap CI]
2. operating_point.csv     FPIR / FNIR at the frozen risk-controlled threshold, alpha = 10% and 20% (§12 Level 2)
3. breakdown_nomatch.csv   per held-out diagnosis (no-match queries): refusal rate at the frozen threshold, mean
                           percentile score rank (§13; descriptive, pooled over seeds)
   breakdown_match.csv     per archive diagnosis (match queries): false-refusal rate, vote error
   breakdown_rarity.csv    the same, by rarity tercile of the diagnosis's patient count in the cohort
   Cells with fewer than `min_cell` distinct patients are suppressed.
Per-seed values: selective_f1_per_seed.csv, operating_point_per_seed.csv.

    python scripts/late_metrics.py --config configs/m6e_late_metrics.yaml
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from refusal.late_metrics import (LATE_LABEL, operating_point, percentile_rank, rarity_terciles,  # noqa: E402
                                  selective_macro_f1, summarise_seeds)
from refusal.runinfo import start_run, write_json  # noqa: E402
from refusal.stage1 import poisson_patient_counts  # noqa: E402

FILE = re.compile(r"^(?P<level>.+)_seed(?P<seed>\d+)\.csv\.gz$")
COLS = ["patient_id", "true_label", "is_nomatch", "vote", "vote_correct"]


def scores_for(ds: dict, encoder: str, primary: dict) -> list[tuple[str, str]]:
    """(role, column): the encoder's primary score first, then the extra scores."""
    return [("primary", primary[encoder])] + [(s, s) for s in ds["extra_scores"]]


def load_site(folder: Path, levels: list[str]) -> list[tuple[str, int, pd.DataFrame]]:
    out = []
    for f in sorted((folder / "per_query").glob("*.csv.gz")):
        m = FILE.match(f.name)
        if m and m["level"] in levels:
            out.append((m["level"], int(m["seed"]), pd.read_csv(f, dtype={"patient_id": str})))
    assert out, f"no per-query files in {folder}"
    return sorted(out, key=lambda t: (levels.index(t[0]), t[1]))


def certified(folder: Path, score: str, rule: str, alpha: float) -> dict[str, bool]:
    t = pd.read_csv(folder / "thresholds.csv")
    t = t[(t.score == score) & (t.rule == rule) & np.isclose(t.alpha, alpha)]
    return {r.split: str(r.certified).lower() == "true" for r in t.itertuples()}


def cohort_counts(spec: dict) -> pd.Series:
    """Patients per diagnosis in the dataset's cohort (for the rarity terciles)."""
    if "splits_dir" in spec:
        files = sorted((ROOT / spec["splits_dir"]).glob("*_seed*.csv"))
        assert files, spec
        s = pd.concat([pd.read_csv(f, dtype={"patient_id": str}, usecols=["patient_id", "label"]) for f in files])
        s = s.drop_duplicates()
    else:
        s = pd.read_csv(ROOT / spec["patients_csv"], dtype={"patient_id": str})
        s = s[s[spec["flag"]].astype(str).str.lower() == "true"][["patient_id", "label"]]
    assert s.patient_id.is_unique, "a patient has two diagnoses"
    return s.groupby("label").patient_id.nunique()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m6e_late_metrics.yaml")
    ap.add_argument("--results-root", default="results")
    args = ap.parse_args(argv)
    cfg = yaml.safe_load((ROOT / args.config).read_text(encoding="utf-8"))
    assert cfg["label"] == LATE_LABEL
    titan = json.loads((ROOT / cfg["titan_primary_file"]).read_text(encoding="utf-8"))["primary_score"]
    assert cfg["primary_scores"]["titan"] == titan, "TITAN primary score differs from its committed rule result"
    t0 = time.time()
    out = start_run(cfg["run_id"], {"late_metrics": cfg}, ROOT / args.results_root)
    levels, B, cov = cfg["levels"], cfg["bootstrap"]["n_boot"], cfg["coverage"]
    f1_seed, op_seed, nm_rows, m_rows = [], [], [], []
    f1_sum, op_sum = [], []
    for dname, ds in cfg["datasets"].items():
        counts = cohort_counts(ds["cohort"])
        tercile = rarity_terciles(counts)
        sites = {site: {e: load_site(ROOT / p.format(encoder=e), levels) for e in ds["encoders"]}
                 for site, p in ds["sites"].items()}
        ids = np.unique(np.concatenate([df.patient_id.to_numpy() for s in sites.values() for runs in s.values()
                                        for _, _, df in runs]))
        assert set(pd.concat([df for s in sites.values() for runs in s.values() for _, _, df in runs])
                   .true_label) <= set(counts.index), f"{dname}: a test diagnosis is not in the cohort"
        boot = poisson_patient_counts(ids, B, cfg["bootstrap"]["patient_seed"])        # shared by all runs
        for site, enc_runs in sites.items():
            folder_of = {e: ROOT / ds["sites"][site].format(encoder=e) for e in ds["encoders"]}
            for enc, runs in enc_runs.items():
                for role, sc in scores_for(ds, enc, cfg["primary_scores"]):
                    cert = {a: certified(folder_of[enc], sc, cfg["rule"], a) for a in cfg["alphas"]}
                    per_level: dict[str, dict] = {}
                    for level, seed, df in runs:
                        assert df.patient_id.is_unique, (dname, site, enc, level, seed)
                        w = boot[df.patient_id].to_numpy().astype(float)                     # (B, n)
                        key = dict(dataset=dname, site=site, encoder=enc, score=sc, score_role=role, level=level,
                                   seed=seed)
                        s = df[sc].to_numpy(float)
                        full, sel = selective_macro_f1(s, df.is_nomatch, df.true_label, df.vote, cov)
                        bfull, bsel = selective_macro_f1(s, df.is_nomatch, df.true_label, df.vote, cov, w)
                        n_match = int((~df.is_nomatch.astype(bool)).sum())
                        f1_seed.append({**key, "n_test": len(df), "n_match": n_match,
                                        "f1_no_refusal": float(full[0]), "f1_selective": float(sel[0])})
                        L = per_level.setdefault(level, {"f1": [], "f1b": [], "sel": [], "selb": [], "op": {}})
                        L["f1"].append(full[0]); L["f1b"].append(bfull)
                        L["sel"].append(sel[0]); L["selb"].append(bsel)
                        rank = percentile_rank(s)
                        split = df.split.iloc[0]
                        for a in cfg["alphas"]:
                            ans = df[f"answer_{sc}_{cfg['rule']}_{a}"].to_numpy().astype(bool)
                            fp, fn = operating_point(df.is_nomatch, ans, df.vote_correct)
                            bfp, bfn = operating_point(df.is_nomatch, ans, df.vote_correct, w)
                            op_seed.append({**key, "alpha": a, "certified": cert[a][split],
                                            "fpir": float(fp[0]), "fnir": float(fn[0])})
                            O = L["op"].setdefault(a, {"fp": [], "fpb": [], "fn": [], "fnb": [], "cert": 0})
                            O["fp"].append(fp[0]); O["fpb"].append(bfp); O["fn"].append(fn[0]); O["fnb"].append(bfn)
                            O["cert"] += int(cert[a][split])
                            rows = pd.DataFrame({"patient_id": df.patient_id, "label": df.true_label,
                                                 "nomatch": df.is_nomatch.astype(bool), "answered": ans,
                                                 "vote_ok": df.vote_correct.astype(bool), "rank": rank})
                            for r in rows.itertuples(index=False):
                                (nm_rows if r.nomatch else m_rows).append(
                                    (dname, site, enc, sc, role, level, a, seed, r.patient_id, r.label, r.answered,
                                     r.vote_ok, r.rank))
                    for level, L in per_level.items():
                        base = dict(dataset=dname, site=site, encoder=enc, score=sc, score_role=role, level=level,
                                    n_seeds=len(L["f1"]))
                        f_m, f_lo, f_hi = summarise_seeds(np.array(L["f1"]), np.vstack(L["f1b"]))
                        s_m, s_lo, s_hi = summarise_seeds(np.array(L["sel"]), np.vstack(L["selb"]))
                        d_m, d_lo, d_hi = summarise_seeds(np.array(L["sel"]) - np.array(L["f1"]),
                                                          np.vstack(L["selb"]) - np.vstack(L["f1b"]))
                        f1_sum.append({**base, "coverage": cov, "f1_no_refusal": f_m, "f1_no_refusal_lo": f_lo,
                                       "f1_no_refusal_hi": f_hi, "f1_selective": s_m, "f1_selective_lo": s_lo,
                                       "f1_selective_hi": s_hi, "diff": d_m, "diff_lo": d_lo, "diff_hi": d_hi})
                        for a, O in L["op"].items():
                            p_m, p_lo, p_hi = summarise_seeds(np.array(O["fp"]), np.vstack(O["fpb"]))
                            n_m, n_lo, n_hi = summarise_seeds(np.array(O["fn"]), np.vstack(O["fnb"]))
                            op_sum.append({**base, "alpha": a, "n_certified_seeds": O["cert"], "fpir": p_m,
                                           "fpir_lo": p_lo, "fpir_hi": p_hi, "fnir": n_m, "fnir_lo": n_lo,
                                           "fnir_hi": n_hi})
        print(f"{dname}: done ({time.time() - t0:.0f} s)", flush=True)
    cols = ["dataset", "site", "encoder", "score", "score_role", "level", "alpha", "seed", "patient_id", "label",
            "answered", "vote_ok", "rank"]
    nm = pd.DataFrame(nm_rows, columns=cols)
    mt = pd.DataFrame(m_rows, columns=cols)
    rarity = {d: rarity_terciles(cohort_counts(ds["cohort"])) for d, ds in cfg["datasets"].items()}
    counts = {d: cohort_counts(ds["cohort"]) for d, ds in cfg["datasets"].items()}
    for t in (nm, mt):
        t["rarity"] = [rarity[d][lab] for d, lab in zip(t.dataset, t.label)]
        t["cohort_patients"] = [int(counts[d][lab]) for d, lab in zip(t.dataset, t.label)]
    g = ["dataset", "site", "encoder", "score", "score_role", "level", "alpha"]
    mc = cfg["min_cell"]

    def agg(t: pd.DataFrame, by: list[str], match: bool) -> pd.DataFrame:
        a = t.groupby(by, sort=True).agg(n_queries=("patient_id", "size"), n_patients=("patient_id", "nunique"),
                                         n_seeds=("seed", "nunique"), answered=("answered", "mean"),
                                         mean_rank=("rank", "mean"))
        if match:
            a["vote_error"] = t.groupby(by, sort=True).vote_ok.apply(lambda v: 1 - v.mean())
            a["answered_wrong"] = t.assign(aw=t.answered & ~t.vote_ok).groupby(by, sort=True).aw.mean()
            a["false_refusal_rate"] = 1 - a.pop("answered")
            stats = ["false_refusal_rate", "vote_error", "answered_wrong", "mean_rank"]
        else:
            a["refusal_rate"] = 1 - a.pop("answered")
            stats = ["refusal_rate", "mean_rank"]
        a = a.reset_index()
        a["suppressed_small_cell"] = a.n_patients < mc
        a.loc[a.suppressed_small_cell, stats] = np.nan
        return a

    bn = agg(nm, g + ["label", "rarity", "cohort_patients"], match=False)
    bm = agg(mt, g + ["label", "rarity", "cohort_patients"], match=True)
    br = pd.concat([agg(nm, g + ["rarity"], match=False).assign(queries="no-match"),
                    agg(mt, g + ["rarity"], match=True).assign(queries="match")], ignore_index=True)
    write = dict(index=False, lineterminator="\n", float_format="%.6g")
    pd.DataFrame(f1_sum).to_csv(out / "selective_f1.csv", **write)
    pd.DataFrame(f1_seed).to_csv(out / "selective_f1_per_seed.csv", **write)
    pd.DataFrame(op_sum).to_csv(out / "operating_point.csv", **write)
    pd.DataFrame(op_seed).to_csv(out / "operating_point_per_seed.csv", **write)
    bn.to_csv(out / "breakdown_nomatch.csv", **write)
    bm.to_csv(out / "breakdown_match.csv", **write)
    br.to_csv(out / "breakdown_rarity.csv", **write)
    terc = pd.concat([pd.DataFrame({"dataset": d, "label": counts[d].index, "cohort_patients": counts[d].values,
                                    "rarity": rarity[d].reindex(counts[d].index).values})
                      for d in cfg["datasets"]], ignore_index=True)
    terc.to_csv(out / "rarity_terciles.csv", **write)
    write_json(out / "late_metrics.json", {"label": LATE_LABEL, "seconds": round(time.time() - t0, 1),
                                           "n_bootstrap": B, "suppressed_cells": {
                                               "nomatch": int(bn.suppressed_small_cell.sum()),
                                               "match": int(bm.suppressed_small_cell.sum()),
                                               "rarity": int(br.suppressed_small_cell.sum())}})
    print(f"written to {out.relative_to(ROOT)} ({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
