"""Stage 3 (RQ3, repairs) at patient level for one encoder (methodology v2.5 §9). CPU.

Per split (v2.3 splits), the Stage 1 / Stage 2 pipeline is recomputed exactly as in scripts/run_stage2_patient.py
(thresholds asserted equal to the committed Stage 1 thresholds, the no-repair Group B per-query table asserted equal
to the committed Stage 2 one). Then each repair is switched on alone, on Group B queries only:
- centring, combat (embedding): Group B tile features repaired with per-hospital statistics from the hospital's
  unlabelled query tiles (archive = reference), L2-normalised, patient similarities to the SAME archive recomputed
  (§3b), scores and the vote recomputed, the FROZEN thresholds applied;
- reinhard (image; every encoder in repairs.reinhard.encoders, v2.7): Group B tiles colour-normalised to the archive's lαβ statistics and re-encoded by
  scripts/reinhard_encode.py; then as an embedding repair;
- znorm (score): the primary score of each Group B hospital's queries mapped to the calibration queries' score
  mean / SD (unlabelled), frozen thresholds applied;
- recal30 / recal50 / recal30_pooled (threshold): per eligible Group B hospital, n_recal randomly chosen LABELLED
  patients select τ̂_B with the §6 risk-controlled rule (same grid, start rule and δ); the hospital's other patients
  are the test queries, compared with the frozen threshold on the same patients.
Checks asserted at run time (recorded in checks.json): archive embeddings byte-identical before / after every repair;
thresholds unchanged; no-repair table equal to Stage 2; recalibration patients disjoint from the test queries. That no
Group B label enters a label-free repair holds by construction (their inputs are features, hospital names and scores
only) and is unit-tested (tests/test_repairs.py: permuting Group B labels leaves the repaired scores unchanged).

Writes <out_dir>/<repair>/<encoder>/per_query/<split>.csv.gz (+ split_metrics.csv for repairs with frozen
thresholds), <out_dir>/recalibration/<encoder>/recalibration.csv, <out_dir>/checks/<encoder>.json.

    python scripts/run_stage3_patient.py --config configs/m4b_stage3.yaml --encoder conch_v15
    python scripts/run_stage3_patient.py --config configs/m4b_stage3.yaml --encoder resnet50 --only reinhard

--only <embedding repairs>: run just those (no Z-norm, no recalibration); the other repairs' outputs are left as they
are, and the run checks go to <out_dir>/checks/<encoder>_only_<repairs>.json (v2.7: ResNet-50's Reinhard addendum).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import sys
import time
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.data.pathorob import load_tile_metadata
from refusal.features import FeatureStore
from refusal.metrics import threshold_grid_from_scores
from refusal.repairs import centring, combat_reference, query_patient_similarity, znorm
from refusal.retrieval import l2_normalise
from refusal.retrieval_patient import patient_mean_embeddings, patient_similarity
from refusal.runinfo import start_run, write_json
from refusal.stage1 import query_metrics, rules_from_config, run_split_patient


def metric_rows(point: dict, name: str, level: str, seed: int) -> list[dict]:
    return [{"split": name, "level": level, "seed": seed, "metric": k[0], "score": k[1], "rule": k[2],
             "alpha": k[3], "value": v} for k, v in point.items()]


def sha(a: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


class Out:
    """One repair's output folder for one encoder."""

    def __init__(self, root: Path, repair: str, encoder: str, cfg: dict):
        self.dir = root / repair / encoder
        start_run(self.dir.relative_to(root.parent).as_posix(), {"stage3": cfg, "encoder": {"name": encoder},
                                                                  "repair": repair}, results_root=root.parent)
        (self.dir / "per_query").mkdir(parents=True, exist_ok=True)
        self.rows: list[dict] = []

    def add(self, name, level, seed, encoder, per: pd.DataFrame, point: dict | None):
        per = per.copy()
        for i, (c, v) in enumerate([("split", name), ("level", level), ("seed", seed), ("encoder", encoder)]):
            per.insert(i, c, v)
        per.to_csv(self.dir / "per_query" / f"{name}.csv.gz", index=False, lineterminator="\n")
        if point is not None:
            self.rows += metric_rows(point, name, level, seed)

    def close(self):
        if self.rows:
            pd.DataFrame(self.rows).to_csv(self.dir / "split_metrics.csv", index=False, lineterminator="\n")


def answer_cols(per: pd.DataFrame, score: str, taus: dict, rules: list[str]) -> pd.DataFrame:
    """Recompute the answer_<score>_<rule>_<alpha> columns of a per-query table with the frozen taus."""
    for (s, r, a), tau in taus.items():
        if s == score and r in rules:
            per[f"answer_{s}_{r}_{a:g}"] = (per[s].to_numpy(float) >= tau).astype(np.int8)
    return per


def recal_order(pids: np.ndarray, seed: int, split_seed: int, hospital: str) -> np.ndarray:
    """Random order of a hospital's patients; the first n_recal recalibrate. Same order at every level of a seed."""
    rng = np.random.default_rng([seed, split_seed, zlib.crc32(hospital.encode("utf-8"))])
    return rng.permutation(np.sort(pids))


def recalibrate(base: pd.DataFrame, primary: str, grid: np.ndarray, rule, alphas, frozen: dict, variant: dict,
                rseed: int, split_seed: int) -> tuple[pd.DataFrame, list[dict]]:
    """Local recalibration (§9 v2.5) on one split's Group B per-query table. Labels of the recalibration patients
    only (no-match flag and vote correctness = their errors). Returns (test queries with recalibrated and frozen
    answer columns, recalibration rows)."""
    n_rec, n_min, pooled = variant["n_recal"], variant["min_patients"], variant["pooled"]
    sizes = base.groupby("hospital").size()
    rec_ids, test_ids, rows = {}, {}, []
    for h, n in sizes.items():
        if n < n_min:
            rows.append({"hospital": h, "n_patients": int(n), "eligible": False})
            continue
        order = recal_order(base.patient_id[base.hospital == h].to_numpy(), rseed, split_seed, h)
        rec_ids[h], test_ids[h] = set(order[:n_rec]), set(order[n_rec:])
        assert not rec_ids[h] & test_ids[h]                                  # rule 1: recal patients never tested
    groups = {"__pooled__": list(rec_ids)} if pooled else {h: [h] for h in rec_ids}
    tests = []
    for g, hs in groups.items():
        rec = base[base.patient_id.isin(set().union(*[rec_ids[h] for h in hs]))]
        err = rec.is_nomatch.to_numpy(bool) | ~rec.vote_correct.to_numpy(bool)  # §4, recalibration labels only
        taus_b = {}
        for a in alphas:
            ch = rule(rec[primary].to_numpy(float), err, grid, alpha=a)
            taus_b[a] = ch.tau
            for h in hs:
                rows.append({"hospital": h, "n_patients": int(sizes[h]), "eligible": True, "pooled": pooled,
                             "n_recal": len(rec), "alpha": a, "tau_b": ch.tau, "tau_frozen": frozen[a],
                             "certified": ch.certified, "recal_answered": ch.n_answered, "recal_errors": ch.n_errors,
                             "bound": ch.bound, "n_test": len(test_ids[h])})
        for h in hs:
            t = base[base.patient_id.isin(test_ids[h])].copy()
            for a in alphas:
                col = f"answer_{primary}_risk_controlled_{a:g}"
                t[f"frozen_{col}"] = t[col]
                t[col] = (t[primary].to_numpy(float) >= taus_b[a]).astype(np.int8)
                t[f"recal_tau_{a:g}"] = taus_b[a]
            tests.append(t)
    test = pd.concat(tests).sort_values("patient_id", kind="mergesort").reset_index(drop=True) if tests else \
        base.iloc[:0].copy()
    return test, rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m4b_stage3.yaml")
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    ap.add_argument("--encoder", required=True)
    ap.add_argument("--splits", nargs="*", help="only these split names (default: all levels x seeds)")
    ap.add_argument("--out-dir", help="override out_dir (quick checks)")
    ap.add_argument("--no-reinhard", action="store_true", help="skip the Reinhard repair (quick checks only)")
    ap.add_argument("--only", nargs="+", help="only these embedding repairs (no Z-norm / recalibration)")
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    if args.out_dir:
        cfg["out_dir"] = args.out_dir
    data_cfg = yaml.safe_load(Path(args.data_config).read_text(encoding="utf-8"))
    out = Path(cfg["out_dir"])
    enc = args.encoder
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from rq3_stage3 import check_primary_scores
    check_primary_scores(cfg)                                   # §5 rule output == config (M3 review)
    primary = cfg["primary_score"][enc]
    rep = cfg["repairs"]
    t = cfg["thresholds"]
    frozen_thr = pd.read_csv(Path(cfg["stage1_dir"]) / enc / "thresholds.csv")
    stage2 = Path(cfg["stage2_dir"]) / enc / "per_query"

    meta = load_tile_metadata(data_cfg["root"], cfg["dataset"]).sort_values("tile_id", kind="mergesort").reset_index(drop=True)
    ids, x = FeatureStore(cfg["features_root"], enc, cfg["dataset"]).load(meta.tile_id.tolist())
    assert ids == meta.tile_id.tolist()
    x = l2_normalise(x)
    label_names = sorted(meta.label.unique())
    patients = meta.drop_duplicates("patient_id")[["patient_id", "label"]].sort_values(
        "patient_id", kind="mergesort").reset_index(drop=True)
    codes = meta.patient_id.map(pd.Series(np.arange(len(patients)), index=patients.patient_id)).to_numpy()
    t0 = time.time()
    sim = patient_similarity(x, codes, block_patients=cfg["similarity_block_patients"])
    xmean = patient_mean_embeddings(x, codes)
    print(f"{enc}: {len(patients)} patients; patient similarity {time.time() - t0:.0f} s", flush=True)

    rh = rep.get("reinhard") or {}
    use_reinhard = enc in rh.get("encoders", []) and not args.no_reinhard
    emb = list(rep["embedding"]) + (["reinhard"] if use_reinhard else [])
    recal = rep["recalibration"]
    if args.only:
        assert set(args.only) <= set(emb), f"--only {args.only}: not embedding repairs run for {enc} ({emb})"
        emb = [r for r in emb if r in args.only]
    others = [] if args.only else list(rep["score"]) + list(recal["variants"])
    outs = {r: Out(out, r, enc, cfg) for r in emb + others}
    recal_rows, checks = [], {"encoder": enc, "neuroCombat": importlib.metadata.version("neuroCombat"),
                              "numpy": np.__version__, "splits": {}}
    rule = rules_from_config(t)["risk_controlled"]
    alphas_rc = [float(a) for a in recal["alphas"]]

    names = args.splits or [f"{lv}_seed{s}" for lv in cfg["levels"] for s in cfg["seeds"]]
    for i, name in enumerate(names):
        t1 = time.time()
        level, seed = name.rsplit("_seed", 1)
        seed = int(seed)
        split = pd.read_csv(Path(cfg["splits_dir"]) / f"{name}.csv", dtype={"cal_tile_id": str})
        r = run_split_patient(sim, xmean, patients, split, cfg, label_names, unseen=True)
        frozen = frozen_thr[frozen_thr.split == name].drop(columns=["split", "level", "seed"]).reset_index(drop=True)
        pd.testing.assert_frame_equal(r.thresholds.reset_index(drop=True), frozen, check_dtype=False)
        s2 = pd.read_csv(stage2 / f"{name}.csv.gz").drop(columns=["split", "level", "seed", "encoder"])
        base = r.per_query_unseen
        pd.testing.assert_frame_equal(base.reset_index(drop=True), s2, check_dtype=False, atol=1e-6, rtol=0)  # float32 sims

        roles = split.set_index("patient_id").role
        prole = patients.patient_id.map(roles).to_numpy()
        arch = np.flatnonzero(prole == "archive")
        uns = np.flatnonzero(prole == "test_unseen")
        pos_a = np.full(len(patients), -1)
        pos_a[arch] = np.arange(len(arch))
        pos_u = np.full(len(patients), -1)
        pos_u[uns] = np.arange(len(uns))
        a_rows = np.flatnonzero(pos_a[codes] >= 0)
        b_rows = np.flatnonzero(pos_u[codes] >= 0)
        xa = x[a_rows]
        a_hash = sha(xa)
        thr_hash = sha(r.thresholds.to_numpy(dtype=str))
        hosp_tile = meta.patient_id.iloc[b_rows].map(split.set_index("patient_id").hospital).to_numpy()
        assert (base.hospital.to_numpy() == patients.patient_id.iloc[uns].map(split.set_index("patient_id").hospital)
                .to_numpy()).all()
        ck = {"archive_sha256": a_hash, "n_archive_tiles": len(a_rows), "n_groupb_tiles": len(b_rows), "repairs": {}}

        def finish(repair: str, xb_rep: np.ndarray, info: dict | None = None):
            s_ua = query_patient_similarity(xb_rep, pos_u[codes[b_rows]], xa, pos_a[codes[a_rows]],
                                            cfg["similarity_block_patients"])
            per = r.rescore_unseen(s_ua, patient_mean_embeddings(xb_rep, pos_u[codes[b_rows]]))
            outs[repair].add(name, level, seed, enc, per, query_metrics(per, r.taus, cfg))
            ck["repairs"][repair] = {"archive_unchanged": sha(x[a_rows]) == a_hash and sha(xa) == a_hash,
                                     **(info or {})}

        for repair in emb:
            if repair == "centring":
                xb_rep = centring(x[b_rows], hosp_tile, xa.mean(axis=0))
                finish(repair, xb_rep)
            elif repair == "combat":
                c = rep["combat"]
                assert c["parametric"]
                xb_rep, info = combat_reference(xa, x[b_rows], hosp_tile, eb=c["eb"], mean_only=c["mean_only"])
                finish(repair, xb_rep, info)
            elif repair == "reinhard":
                store = FeatureStore(cfg["features_root"], rh["features_encoder"].format(encoder=enc),
                                     f"{cfg['dataset']}_seed{seed}")
                rid, xr = store.load(meta.tile_id.iloc[b_rows].tolist())
                assert rid == meta.tile_id.iloc[b_rows].tolist()
                finish(repair, l2_normalise(xr))
        if not args.only:
            # Z-norm on the primary score (unlabelled per-hospital query scores; calibration scores for m_A, sigma_A)
            zc = r.scores_cal[primary]
            m_a, sd_a = float(np.mean(zc)), float(np.std(zc))
            per = base.copy()
            zstats = {}
            for h, g in per.groupby("hospital"):
                v = g[primary].to_numpy(float)
                m_b, sd_b = float(v.mean()), float(v.std())
                per.loc[g.index, primary] = znorm(v, m_b, sd_b, m_a, sd_a)
                zstats[h] = {"m_b": m_b, "sd_b": sd_b}
            per = answer_cols(per, primary, r.taus, t["main_rules"])
            outs["znorm"].add(name, level, seed, enc, per, query_metrics(per, r.taus, cfg))
            ck["repairs"]["znorm"] = {"m_a": m_a, "sd_a": sd_a, "hospitals": zstats}
            # local recalibration (labelled recalibration patients only)
            grid = threshold_grid_from_scores(r.scores_archive[primary], n_points=t["grid_points"])
            fr = {a: r.taus[(primary, "risk_controlled", a)] for a in alphas_rc}
            for vname, v in recal["variants"].items():
                test, rows = recalibrate(base, primary, grid, rule, alphas_rc, fr, v, recal["seed"], seed)
                outs[vname].add(name, level, seed, enc, test, None)
                recal_rows += [{"variant": vname, "split": name, "level": level, "seed": seed, **row} for row in rows]
        # nothing changed upstream: archive embeddings and frozen thresholds
        assert sha(x[a_rows]) == a_hash, "archive embeddings changed"
        assert sha(r.thresholds.to_numpy(dtype=str)) == thr_hash
        pd.testing.assert_frame_equal(r.thresholds.reset_index(drop=True), frozen, check_dtype=False)
        ck["thresholds_equal_stage1"] = True
        ck["baseline_equal_stage2"] = True
        checks["splits"][name] = ck
        print(f"[{i + 1}/{len(names)}] {name}: {len(uns)} Group B patients, {len(b_rows)} tiles "
              f"({time.time() - t1:.0f} s)", flush=True)
    for o in outs.values():
        o.close()
    if not args.only:
        (out / "recalibration").mkdir(parents=True, exist_ok=True)
        pd.DataFrame(recal_rows).to_csv(out / "recalibration" / f"{enc}.csv", index=False, lineterminator="\n",
                                        float_format="%.6g")
    (out / "checks").mkdir(parents=True, exist_ok=True)
    write_json(out / "checks" / (f"{enc}_only_{'_'.join(emb)}.json" if args.only else f"{enc}.json"), checks)
    print(json.dumps({"archive_unchanged_everywhere": all(
        v["archive_unchanged"] for c in checks["splits"].values() for k, v in c["repairs"].items()
        if "archive_unchanged" in v)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
