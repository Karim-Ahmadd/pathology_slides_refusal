"""ORACLE check (methodology v2.6 §9; supplement only — uses Group B labels, NOT a deployable repair).

Diagnosis-balanced centring: for each Group B hospital, μ_B = mean of its per-diagnosis mean tile embeddings, so the
hospital's diagnosis mix does not enter μ_B; then x − μ_B + μ_A (μ_A = archive tile mean, as in plain centring),
L2-normalised, patient similarities to the same archive recomputed, frozen thresholds applied. Question: does it keep
closed-set accuracy where plain centring loses it (then case mix explains the failure of per-site embedding repairs)?

Per split the Stage 1 thresholds are recomputed and asserted equal to the committed ones, and the archive embeddings are
asserted unchanged. Analysis: the RQ3 metrics of scripts/rq3_stage3.py (same joint patient bootstrap, paired seeds)
for the oracle repair vs no repair; plain centring comes from results/m4b_stage3/rq3/repair_metrics.csv.

Writes <out_dir>/oracle_centring_dx/<encoder>/per_query/<split>.csv.gz and <out_dir>/oracle_metrics.csv.

Norm diagnostic (--norm-diagnostic; v2.7 follow-up): per encoder x split x Group B hospital, how far the oracle μ_B
moves from the plain μ_B relative to the plain centring shift: ‖μ_B,oracle − μ_B,plain‖ / ‖μ_B,plain − μ_A‖
(tile means of the L2-normalised embeddings, as the repairs use them) -> <out_dir>/norm_diagnostic.csv.

    python scripts/oracle_centring.py --config configs/m4b_stage3.yaml --out-dir results/m4b_stage3_oracle
    python scripts/oracle_centring.py --config configs/m4b_stage3.yaml --out-dir results/m4b_stage3_oracle --norm-diagnostic
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.data.pathorob import load_tile_metadata
from refusal.features import FeatureStore
from refusal.repairs import centring_dx_balanced_oracle, query_patient_similarity
from refusal.retrieval import l2_normalise
from refusal.retrieval_patient import patient_mean_embeddings, patient_similarity
from refusal.runinfo import start_run
from refusal.stage1 import poisson_patient_counts, run_split_patient

REPAIR = "oracle_centring_dx"


def _rq3():
    """scripts/rq3_stage3.py as an importable module (its worker must be picklable for the process pool)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import rq3_stage3
    return rq3_stage3


def run_encoder(cfg: dict, data_cfg: dict, enc: str, out: Path) -> None:
    frozen_thr = pd.read_csv(Path(cfg["stage1_dir"]) / enc / "thresholds.csv")
    meta = load_tile_metadata(data_cfg["root"], cfg["dataset"]).sort_values("tile_id", kind="mergesort").reset_index(drop=True)
    ids, x = FeatureStore(cfg["features_root"], enc, cfg["dataset"]).load(meta.tile_id.tolist())
    assert ids == meta.tile_id.tolist()
    x = l2_normalise(x)
    label_names = sorted(meta.label.unique())
    patients = meta.drop_duplicates("patient_id")[["patient_id", "label"]].sort_values(
        "patient_id", kind="mergesort").reset_index(drop=True)
    codes = meta.patient_id.map(pd.Series(np.arange(len(patients)), index=patients.patient_id)).to_numpy()
    sim = patient_similarity(x, codes, block_patients=cfg["similarity_block_patients"])
    xmean = patient_mean_embeddings(x, codes)
    d = out / REPAIR / enc
    start_run(d.relative_to(out.parent).as_posix(), {"stage3": cfg, "encoder": {"name": enc}, "repair": REPAIR,
                                                      "oracle": "uses Group B labels; not a deployable repair"},
              results_root=out.parent)
    (d / "per_query").mkdir(parents=True, exist_ok=True)
    for name in [f"{lv}_seed{s}" for lv in cfg["levels"] for s in cfg["seeds"]]:
        level, seed = name.rsplit("_seed", 1)
        split = pd.read_csv(Path(cfg["splits_dir"]) / f"{name}.csv", dtype={"cal_tile_id": str})
        r = run_split_patient(sim, xmean, patients, split, cfg, label_names, unseen=True)
        frozen = frozen_thr[frozen_thr.split == name].drop(columns=["split", "level", "seed"]).reset_index(drop=True)
        pd.testing.assert_frame_equal(r.thresholds.reset_index(drop=True), frozen, check_dtype=False)
        prole = patients.patient_id.map(split.set_index("patient_id").role).to_numpy()
        arch, uns = np.flatnonzero(prole == "archive"), np.flatnonzero(prole == "test_unseen")
        pa = np.full(len(patients), -1)
        pa[arch] = np.arange(len(arch))
        pu = np.full(len(patients), -1)
        pu[uns] = np.arange(len(uns))
        ar, br = np.flatnonzero(pa[codes] >= 0), np.flatnonzero(pu[codes] >= 0)
        a_hash = hashlib.sha256(x[ar].tobytes()).hexdigest()
        hosp = meta.patient_id.iloc[br].map(split.set_index("patient_id").hospital).to_numpy()
        xb = centring_dx_balanced_oracle(x[br], hosp, meta.label.to_numpy()[br], x[ar].mean(axis=0))
        s_ua = query_patient_similarity(xb, pu[codes[br]], x[ar], pa[codes[ar]], cfg["similarity_block_patients"])
        per = r.rescore_unseen(s_ua, patient_mean_embeddings(xb, pu[codes[br]]))
        assert hashlib.sha256(x[ar].tobytes()).hexdigest() == a_hash, "archive embeddings changed"
        for i, (c, v) in enumerate([("split", name), ("level", level), ("seed", int(seed)), ("encoder", enc)]):
            per.insert(i, c, v)
        per.to_csv(d / "per_query" / f"{name}.csv.gz", index=False, lineterminator="\n")
        print(f"{enc} {name}: {len(uns)} Group B patients", flush=True)


def norm_diagnostic(cfg: dict, data_cfg: dict, enc: str) -> list[dict]:
    """‖μ_B,oracle − μ_B,plain‖ and ‖μ_B,plain − μ_A‖ per split x Group B hospital (§9 oracle; uses Group B labels)."""
    meta = load_tile_metadata(data_cfg["root"], cfg["dataset"]).sort_values("tile_id", kind="mergesort").reset_index(drop=True)
    ids, x = FeatureStore(cfg["features_root"], enc, cfg["dataset"]).load(meta.tile_id.tolist())
    assert ids == meta.tile_id.tolist()
    x = l2_normalise(x).astype(np.float64)
    labels = meta.label.to_numpy()
    rows = []
    for name in [f"{lv}_seed{s}" for lv in cfg["levels"] for s in cfg["seeds"]]:
        level, seed = name.rsplit("_seed", 1)
        split = pd.read_csv(Path(cfg["splits_dir"]) / f"{name}.csv", dtype={"cal_tile_id": str}).set_index("patient_id")
        role = meta.patient_id.map(split.role).to_numpy()
        hosp = meta.patient_id.map(split.hospital).to_numpy()
        mu_a = x[role == "archive"].mean(axis=0)                       # as in centring: archive tile mean
        for h in sorted(np.unique(hosp[role == "test_unseen"])):
            m = (role == "test_unseen") & (hosp == h)
            lab = labels[m]
            mu_plain = x[m].mean(axis=0)
            mu_or = np.mean([x[m][lab == d].mean(axis=0) for d in np.unique(lab)], axis=0)
            shift, move = np.linalg.norm(mu_plain - mu_a), np.linalg.norm(mu_or - mu_plain)
            rows.append({"encoder": enc, "split": name, "level": level, "seed": int(seed), "hospital": h,
                         "n_tiles": int(m.sum()), "n_patients": int(meta.patient_id[m].nunique()),
                         "n_diagnoses": int(len(np.unique(lab))), "norm_plain_shift": shift,
                         "norm_oracle_move": move, "ratio": move / shift})
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m4b_stage3.yaml")
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    ap.add_argument("--out-dir", default="results/m4b_stage3_oracle")
    ap.add_argument("--n-boot", type=int)
    ap.add_argument("--workers", type=int, default=min(6, os.cpu_count() or 1))
    ap.add_argument("--analysis-only", action="store_true", help="reuse the per-query files under --out-dir")
    ap.add_argument("--norm-diagnostic", action="store_true", help="only the μ_B norm diagnostic")
    ap.add_argument("--encoders", nargs="+", help="default: every encoder in the config's primary_score")
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    data_cfg = yaml.safe_load(Path(args.data_config).read_text(encoding="utf-8"))
    out = Path(args.out_dir)
    encoders = sorted(args.encoders or cfg["primary_score"])
    if args.norm_diagnostic:
        start_run((out / "norm_diagnostic").relative_to("results").as_posix(), {"oracle_norm_diagnostic": cfg},
                  results_root="results")
        rows = [r for e in encoders for r in norm_diagnostic(cfg, data_cfg, e)]
        pd.DataFrame(rows).to_csv(out / "norm_diagnostic.csv", index=False, float_format="%.6g", lineterminator="\n")
        print(f"wrote {out / 'norm_diagnostic.csv'}")
        return 0
    if not args.analysis_only:
        for enc in encoders:
            run_encoder(cfg, data_cfg, enc, out)
    # analysis: the RQ3 metrics (same bootstrap, paired seeds), oracle vs no repair
    rq3 = _rq3()
    start_run(out.relative_to("results").as_posix(), {"oracle_analysis": cfg}, results_root="results")
    rq = cfg["rq3"]
    seen, none = Path(rq["seen_dir"]), Path(cfg["stage2_dir"])
    pids = pd.concat([pd.read_csv(p, usecols=["patient_id"]).patient_id for base in (seen, none) for e in encoders
                      for p in sorted((base / e / "per_query").glob("*.csv.gz"))]).unique()
    counts = poisson_patient_counts(pids, args.n_boot or cfg["bootstrap"]["n_boot"], cfg["bootstrap"]["seed"])
    alphas = [float(a) for a in rq["alphas"]]
    scores, rules = rq["embedding_scores"], cfg["thresholds"]["main_rules"]
    specs = [(s, r, a, f"answer_{s}_{r}_{a:g}") for s in scores for r in rules for a in alphas]
    jobs = [(e, lv, REPAIR, scores, specs, specs, (str(seen), str(none), str(out)), counts)
            for e in encoders for lv in cfg["levels"]]
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for r in ex.map(rq3._worker, jobs):
            rows += r
    pd.DataFrame(rows).to_csv(out / "oracle_metrics.csv", index=False, float_format="%.6g", lineterminator="\n")
    print(f"wrote {out / 'oracle_metrics.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
