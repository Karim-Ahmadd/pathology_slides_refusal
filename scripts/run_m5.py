"""M5 evaluation (methodology §17; v2.17-v2.19): retrieval, refusal scores, thresholds and per-query tables. CPU.

Track M (Yottixel mosaics, 4 tile encoders): the vault pipeline unchanged (``refusal.vault_pipeline.evaluate_split``):
  §3b patient similarity = median over the query's mosaic tiles of the best cosine to any tile of the archive patient
  (study embedding, L2-normalised); top-5 patients, majority vote d̂, r1-r3 (§5); TC (M7); the layer retrievals of
  c_r1r3_lcs (the vault layers, configs/vault_scores.yaml `layers`); ctrl_r1r3, c_r1r3_lcs, cmc (4 encoders).
Track T (TITAN slide embeddings): one vector per patient; patient similarity = cosine of the final slide embeddings;
  the same search, r1-r3 and ctrl_r1r3 (TC and CMC do not apply, §17).
Track TL (TITAN layer-consensus extension, §17 v2.20; pre-specified extension, not a confirmation): Track T plus
  c_r1r3_lcs from TITAN blocks 1, 2, 3 (0-based; round(L/3)-1, round(L/2)-1, round(3L/4)-1 with Python's round at
  L = 6), each block through the final norm, then concat(CLS, mean of the tissue tokens), L2-normalised (as the vault's
  ViT layers). Written to its own folder after TITAN's primary score is committed; the thresholds of the scores it
  shares with Track T are asserted equal to the committed Track T ones.
Thresholds: every score its own label-free grid (archive leave-one-patient-out quantiles + -inf), the §6 rules on the
Group A calibration set, frozen for the seen-site and the unseen-site (Group B) queries (CLAUDE.md rule 2).
Left-out patients (v2.19 role ``left_out``) are in no role set: never queries, never archive.

Track T is run in two stages (§17: TITAN's primary score is set by the §5 rule on its own Stage 1, committed before its
Stage 2):
  --track t --stage 1   seen-site outputs only + <eval_dir>/titan_primary.json (main set)
  --track t --stage 2   asserts titan_primary.json is committed unchanged and the recomputed seen-site thresholds equal
                        the committed ones, then writes the unseen-site outputs
Track M: --track m (both sites; the primary scores are the study's, configs/m5.yaml `analyses.primary_scores`).
Track TL: --track tl (main set, both sites; after Track T Stage 2).

Writes <eval_dir>/<set>/track_<m|t|tl>/{seen,unseen}/<encoder>/{per_query/<split>.csv.gz, thresholds.csv,
split_metrics.csv, run.json} and <eval_dir>/<set>/track_<m|t>/inputs.json.

    python scripts/run_m5.py --set main --track m
    python scripts/run_m5.py --set main --track t --stage 1      # commit titan_primary.json, then
    python scripts/run_m5.py --set main --track t --stage 2
    python scripts/run_m5.py --set main --track tl               # v2.20 extension
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.layer_features import layer_names
from refusal.manifest import sha256_file
from refusal.m7_scores import tile_patient_best
from refusal.retrieval import l2_normalise
from refusal.retrieval_patient import _groups, patient_similarity
from refusal.runinfo import git_commit, start_run, write_json
from refusal.stage1 import query_metrics, select_thresholds
from refusal.vault_pipeline import evaluate_split, per_query_table, score_encoder_splits
from refusal.vault_scores import EncoderData, archive_cdf, c_r1r3_lcs, ctrl_r1r3, lcs_soft, split_roles

MAIN_SCORES = ("r1", "r2", "r3")


def load_cfg(path: str) -> tuple[dict, dict]:
    run = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    pre = yaml.safe_load(Path(run["prereg"]).read_text(encoding="utf-8"))
    return run, pre


def set_patients(run: dict, set_name: str) -> pd.DataFrame:
    p = pd.read_csv(Path(run["analysis_dir"]) / "patients.csv")
    return p[p[f"in_{set_name}"]][["patient_id", "label", "hospital", "feature_source"]].sort_values(
        "patient_id", kind="mergesort").reset_index(drop=True)


def read_splits(run: dict, pre: dict, set_name: str, patients: pd.DataFrame) -> dict[str, pd.DataFrame]:
    d = Path(run["splits_dir"]) / set_name
    sc = pre["splits"]
    names = [f"{lv}_seed{s}" for lv in sc["levels"] for s in sc["seeds"]]
    out = {}
    for n in names:
        s = pd.read_csv(d / f"{n}.csv", dtype={"cal_tile_id": str})
        assert set(s.patient_id) == set(patients.patient_id), f"{n}: split patients differ from the set {set_name}"
        out[n] = s
    return out


def eval_cfg(run: dict, pre: dict, track: str, primary: dict) -> dict:
    """The keys refusal.vault_pipeline / refusal.stage1 read (as configs/vault_scores.yaml)."""
    t = run[f"track_{track}"]
    return {"encoders": list(t["encoders"]), "scores": list(t["scores"]), "k": run["k"],
            "thresholds": run["thresholds"], "fpir": run["fpir"], "tpr_for_fpr": run["tpr_for_fpr"],
            "primary_scores": primary, "similarity_block_patients": run["similarity_block_patients"]}


# --- encoders -----------------------------------------------------------------------------------------------------------
def track_m_encoder(run: dict, encoder: str, patients: pd.DataFrame, layers: list[str]) -> tuple[EncoderData, dict]:
    """Study-embedding patient similarity, tile x patient best matches and the layer similarities of one encoder,
    on the mosaic tiles of ``patients`` (rows = patients sorted by id)."""
    root = Path(run["features_dir"]) / "track_m"
    tiles = pd.read_csv(root / "tiles.csv", usecols=["patient_id"])
    keep = tiles.patient_id.isin(set(patients.patient_id)).to_numpy()
    codes = tiles.patient_id[keep].map(pd.Series(np.arange(len(patients)), index=patients.patient_id)).to_numpy()
    assert np.isfinite(codes).all() and len(np.unique(codes)) == len(patients), "patients without mosaic tiles"
    order, _, _ = _groups(codes)
    assert np.array_equal(order, np.arange(len(codes))), "tiles.csv must be sorted by patient"
    block = run["similarity_block_patients"]
    t0 = time.time()
    x = l2_normalise(np.load(root / encoder / "study.npy")[keep].astype(np.float32))
    sim = patient_similarity(x, codes, block_patients=block)
    tb, starts, ends = tile_patient_best(x, codes, block_patients=block)
    chk = max(float(np.max(np.abs(np.median(tb[starts[p]:ends[p]], axis=0) - sim[p]))) for p in range(0, len(sim), 97))
    assert chk < 1e-5, f"tile x patient matrix does not reproduce the patient similarity ({chk})"
    del x
    rec = {"encoder": encoder, "tiles": int(keep.sum()), "seconds_study_embedding": round(time.time() - t0, 1),
           "max_abs_check_vs_patient_similarity": chk}
    data = EncoderData(encoder, sim, tb, starts, ends)
    for name in layers:
        t1 = time.time()
        xl = l2_normalise(np.load(root / encoder / f"{name}.npy")[keep].astype(np.float32))
        data.layer_sims[name] = patient_similarity(xl, codes, block_patients=block)
        del xl
        rec[f"seconds_{name}"] = round(time.time() - t1, 1)
    return data, rec


def track_t_encoder(run: dict, patients: pd.DataFrame) -> tuple[EncoderData, dict]:
    """TITAN: one vector per patient; similarity = cosine of the final slide embeddings (a one-'tile' mosaic, so the
    §3b median of best matches is the cosine itself)."""
    root = Path(run["features_dir"]) / "track_t"
    t = pd.read_csv(root / "titan_slides.csv")
    idx = pd.Series(np.arange(len(t)), index=t.patient_id).loc[patients.patient_id].to_numpy()
    x = l2_normalise(np.load(root / "titan_final.npy")[idx].astype(np.float32))
    sim = (x @ x.T).astype(np.float32)
    n = len(patients)
    data = EncoderData("titan", sim, sim.copy(), np.arange(n), np.arange(1, n + 1))
    return data, {"encoder": "titan", "patients": n, "dim": int(x.shape[1])}


def titan_blocks(n_blocks: int) -> list[int]:
    """§17 v2.20: round(L/3)-1, round(L/2)-1, round(3L/4)-1 with Python's round (half to even)."""
    return [round(n_blocks / 3) - 1, round(n_blocks / 2) - 1, round(3 * n_blocks / 4) - 1]


def add_titan_layers(run: dict, patients: pd.DataFrame, data: EncoderData) -> dict:
    """Track TL: one patient similarity per TITAN block (v2.20 pooling: final norm, concat(CLS, mean of tissue tokens),
    L2-normalised), stored in ``data.layer_sims`` as block<i + 1> (1-based names, as refusal.layer_features.layer_name:
    0-based blocks 1, 2, 3 -> block2, block3, block4)."""
    root = Path(run["features_dir"]) / "track_t"
    info = json.loads((Path(run["analysis_dir"]) / "collect.json").read_text(encoding="utf-8"))["track_t"]
    pools, n_blocks = list(info["pools"]), int(info["n_blocks"])
    tl = run["track_tl"]
    blocks = titan_blocks(n_blocks)
    assert blocks == list(tl["blocks"]) and max(blocks) < n_blocks - 1, (blocks, tl["blocks"])
    sel = [pools.index(p) for p in tl["pooling"]]                     # [cls, mean]: the stored post-norm poolings
    for f in ("titan_slides.csv", "titan_layers.npy"):                # the collected (or released) files, unchanged
        assert sha256_file(root / f) == info["sha256"][f], f"{f} differs from results/m5/analysis/collect.json"
    t = pd.read_csv(root / "titan_slides.csv")
    idx = pd.Series(np.arange(len(t)), index=t.patient_id).loc[patients.patient_id].to_numpy()
    arr = np.load(root / "titan_layers.npy", mmap_mode="r")
    assert arr.shape[1:] == (n_blocks, len(pools), 768), arr.shape
    for b in blocks:
        x = l2_normalise(np.concatenate([np.asarray(arr[idx, b, i], np.float32) for i in sel], axis=1))
        data.layer_sims[f"block{b + 1}"] = (x @ x.T).astype(np.float32)
    return {"blocks": blocks, "pooling": list(tl["pooling"]), "layer_dim": 768 * len(sel), "n_blocks": n_blocks}


# --- outputs ------------------------------------------------------------------------------------------------------------
class Writer:
    """One output folder (per_query/, thresholds.csv, split_metrics.csv) for one encoder and site."""

    def __init__(self, root: Path, site: str, encoder: str, cfg: dict):
        self.dir = root / site / encoder
        start_run(self.dir.relative_to(root.parents[2]).as_posix(), {"m5": cfg, "encoder": {"name": encoder}},
                  results_root=root.parents[2])
        (self.dir / "per_query").mkdir(parents=True, exist_ok=True)
        self.thr, self.rows = [], []

    def add(self, name: str, encoder: str, per: pd.DataFrame, thr: pd.DataFrame, point: dict):
        level, seed = name.rsplit("_seed", 1)
        per = per.copy()
        for i, (c, v) in enumerate([("split", name), ("level", level), ("seed", int(seed)), ("encoder", encoder)]):
            per.insert(i, c, v)
        per.to_csv(self.dir / "per_query" / f"{name}.csv.gz", index=False, lineterminator="\n")
        self.thr.append(thr.assign(split=name, level=level, seed=int(seed)))
        self.rows += [{"split": name, "level": level, "seed": int(seed), "metric": k[0], "score": k[1], "rule": k[2],
                       "alpha": k[3], "value": v} for k, v in point.items()]

    def close(self):
        pd.concat(self.thr).to_csv(self.dir / "thresholds.csv", index=False, lineterminator="\n")
        pd.DataFrame(self.rows).to_csv(self.dir / "split_metrics.csv", index=False, lineterminator="\n")


def titan_candidates(base: dict, layers: list[str] = ()) -> None:
    """ctrl_r1r3 (and with ``layers`` lcs_soft, c_r1r3_lcs) in every role dict, in place; F = archive LOPO CDF.
    Same values as refusal.vault_scores.add_candidates (tests/test_m5_v220.py), without CMC (one encoder)."""
    arch = base["archive"]
    if layers:
        for sc in base.values():                          # sorted layer-name order, as add_candidates
            sc["lcs_soft"] = lcs_soft([sc[f"lcs_share_{L}"] for L in sorted(layers)], sc["r3"])
    for sc in base.values():
        f_r1, f_r3 = archive_cdf(sc["r1"], arch["r1"]), archive_cdf(sc["r3"], arch["r3"])
        sc["ctrl_r1r3"] = ctrl_r1r3(f_r1, f_r3)
        if layers:
            sc["c_r1r3_lcs"] = c_r1r3_lcs(f_r1, f_r3, archive_cdf(sc["lcs_soft"], arch["lcs_soft"]))


def titan_split(base: dict, patients: pd.DataFrame, label_names: list[str], split: pd.DataFrame, cfg: dict,
                layers: list[str] = ()):
    """Track T: ctrl_r1r3 (F = archive LOPO CDF), thresholds on Group A calibration, seen / unseen tables.
    ``layers`` (Track TL): also lcs_soft and c_r1r3_lcs as refusal.vault_scores.add_candidates."""
    sr = split_roles(patients, split, label_names)
    titan_candidates(base, layers)
    lab = patients.label.map({n: i for i, n in enumerate(label_names)}).to_numpy()
    cal = sr.idx["calibration"]
    err_c = sr.nomatch[cal] | (base["calibration"]["vote"] != lab[cal])     # §4: wrong vote or no-match
    thr_rows, taus = select_thresholds(base["archive"], base["calibration"], err_c, cfg)
    extra = [f"lcs_share_{L}" for L in layers] + (["lcs_soft"] if layers else [])
    seen = per_query_table(sr.idx["test_seen"], base["test_seen"], patients, label_names, sr, taus, cfg, extra)
    uns = per_query_table(sr.idx["test_unseen"], base["test_unseen"], patients, label_names, sr, taus, cfg, extra)
    return seen, uns, pd.DataFrame(thr_rows), query_metrics(seen, taus, cfg), query_metrics(uns, taus, cfg)


def titan_primary(seen_dir: Path) -> dict:
    """§5 rule on TITAN's Stage 1: lowest mean seen-site AURC (mean over seeds per level, then over levels)."""
    sm = pd.read_csv(seen_dir / "split_metrics.csv")
    a = sm[(sm.metric == "aurc") & sm.score.isin(MAIN_SCORES)]
    per_level = a.groupby(["score", "level"]).value.mean().unstack("level")
    assert per_level.shape[1] == 3 and per_level.notna().all().all()
    mean = per_level.mean(axis=1)
    return {"rule": "lowest mean patient-level Stage 1 AURC over far/near/very_near among r1, r2, r3 (§5 v2.4)",
            "mean_aurc": {s: round(float(v), 6) for s, v in mean.items()},
            "mean_aurc_per_level": {s: {lv: round(float(v), 6) for lv, v in r.items()} for s, r in per_level.iterrows()},
            "primary_score": str(mean.idxmin()), "commit": git_commit()[0]}


def committed_unchanged(path: Path) -> bool:
    git = ["git", "-c", "safe.directory=*"]
    tracked = subprocess.run(git + ["ls-files", "--error-unmatch", str(path)], capture_output=True).returncode == 0
    clean = subprocess.run(git + ["diff", "--quiet", "HEAD", "--", str(path)]).returncode == 0
    return tracked and clean


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m5_run.yaml")
    ap.add_argument("--set", default="main")
    ap.add_argument("--track", choices=["m", "t", "tl"], required=True)
    ap.add_argument("--stage", type=int, choices=[1, 2], help="Track T only (§17: primary score before Stage 2)")
    args = ap.parse_args(argv)
    run, pre = load_cfg(args.config)
    commit, dirty = git_commit()
    assert commit and dirty is False, "M5 runs from a clean committed tree (splits committed: no result before them)"
    assert committed_unchanged(Path(run["splits_dir"]) / args.set / "summary.csv"), "splits not committed"
    patients = set_patients(run, args.set)
    splits = read_splits(run, pre, args.set, patients)
    label_names = sorted(patients.label.unique())
    out = Path(run["eval_dir"]) / args.set / f"track_{args.track}"
    records = {}
    t_start = time.time()

    if args.track == "m":
        primary = dict(pre["analyses"]["primary_scores"])
        cfg = eval_cfg(run, pre, "m", primary)
        vault_layers = yaml.safe_load(Path("configs/vault_scores.yaml").read_text(encoding="utf-8"))["layers"]
        cfg["layer_names"] = {e: layer_names(e, vault_layers) for e in cfg["encoders"]}
        assert not (out / "seen").exists(), f"{out} already holds a run"
        base: dict[str, dict] = {n: {} for n in splits}
        for e in cfg["encoders"]:                         # one encoder's large matrices in memory at a time
            data, rec = track_m_encoder(run, e, patients, cfg["layer_names"][e])
            t0 = time.time()
            for n, sc in score_encoder_splits(data, patients, label_names, splits, cfg["k"]).items():
                base[n][e] = sc
            rec["seconds_scoring_all_splits"] = round(time.time() - t0, 1)
            records[e] = rec
            del data
            print(f"{e}: {rec}", flush=True)
        w = {(site, e): Writer(out, site, e, cfg) for site in ("seen", "unseen") for e in cfg["encoders"]}
        for n in splits:
            res = evaluate_split(base[n], patients, label_names, splits[n], cfg)
            for e, r in res.items():
                w[("seen", e)].add(n, e, r.per_seen, r.thresholds, r.point_seen)
                w[("unseen", e)].add(n, e, r.per_unseen, r.thresholds, r.point_unseen)
            print(f"{n}: " + "; ".join(f"{e} AURC {primary[e]} {r.point_seen[('aurc', primary[e], '', '')]:.3f}/"
                                       f"{r.point_unseen[('aurc', primary[e], '', '')]:.3f}" for e, r in res.items()),
                  flush=True)
        for wr in w.values():
            wr.close()
    elif args.track == "tl":                              # v2.20 extension (pre-specified, not a confirmation)
        assert args.set == "main", "the TITAN layer-consensus extension runs on the main analysis set"
        prim_file = Path(run["track_t"]["primary_score_file"])
        assert committed_unchanged(prim_file), f"{prim_file} must be committed (TITAN's primary score) first"
        t_dir = Path(run["eval_dir"]) / args.set / "track_t"
        for site in ("seen", "unseen"):
            assert committed_unchanged(t_dir / site / "titan" / "thresholds.csv"), "Track T must be committed first"
            assert not (out / site / "titan").exists(), f"{out / site} already holds a run"
        prim = json.loads(prim_file.read_text(encoding="utf-8"))["primary_score"]
        cfg = eval_cfg(run, pre, "tl", {"titan": prim})
        data, rec = track_t_encoder(run, patients)
        rec |= add_titan_layers(run, patients, data)
        layers = sorted(data.layer_sims)
        records["titan"] = rec
        w = {site: Writer(out, site, "titan", cfg) for site in ("seen", "unseen")}
        scored = score_encoder_splits(data, patients, label_names, splits, cfg["k"])
        for n in splits:
            seen, uns, thr, p_seen, p_uns = titan_split(scored[n], patients, label_names, splits[n], cfg, layers)
            for site, per, pt in (("seen", seen, p_seen), ("unseen", uns, p_uns)):
                w[site].add(n, "titan", per, thr, pt)
            print(f"{n}: titan AURC {prim}/c_r1r3_lcs seen {p_seen[('aurc', prim, '', '')]:.3f}/"
                  f"{p_seen[('aurc', 'c_r1r3_lcs', '', '')]:.3f} unseen {p_uns[('aurc', prim, '', '')]:.3f}/"
                  f"{p_uns[('aurc', 'c_r1r3_lcs', '', '')]:.3f}", flush=True)
        for wr in w.values():
            wr.close()
        for site in ("seen", "unseen"):                   # shared scores: same thresholds as Track T, both sites
            a = pd.read_csv(t_dir / site / "titan" / "thresholds.csv")
            b = pd.read_csv(out / site / "titan" / "thresholds.csv")
            b = b[b.score.isin(set(a.score))].reset_index(drop=True)
            pd.testing.assert_frame_equal(a.reset_index(drop=True), b)
    else:
        assert args.stage in (1, 2), "Track T needs --stage 1 or 2"
        prim_file = Path(run["track_t"]["primary_score_file"])
        if args.stage == 1:
            assert args.set == "main", "TITAN's primary score is set on the main analysis set"
            assert not prim_file.exists(), f"{prim_file} exists: Stage 1 of Track T is run once"
            prim = "r1"                                   # placeholder: no score below depends on it (no CMC in T)
        else:
            assert committed_unchanged(prim_file), f"commit {prim_file} before Track T Stage 2 (§17)"
            prim = json.loads(prim_file.read_text(encoding="utf-8"))["primary_score"]
        cfg = eval_cfg(run, pre, "t", {"titan": prim})
        data, rec = track_t_encoder(run, patients)
        records["titan"] = rec
        sites = ("seen",) if args.stage == 1 else ("unseen",) if args.set == "main" else ("seen", "unseen")
        for site in sites:
            assert not (out / site / "titan").exists(), f"{out / site} already holds a run"
        w = {site: Writer(out, site, "titan", cfg) for site in sites}
        scored = score_encoder_splits(data, patients, label_names, splits, cfg["k"])
        for n in splits:
            seen, uns, thr, p_seen, p_uns = titan_split(scored[n], patients, label_names, splits[n], cfg)
            for site, per, pt in (("seen", seen, p_seen), ("unseen", uns, p_uns)):
                if site in w:
                    w[site].add(n, "titan", per, thr, pt)
            print(f"{n}: titan AURC r1/r3 seen {p_seen[('aurc', 'r1', '', '')]:.3f}/{p_seen[('aurc', 'r3', '', '')]:.3f}"
                  + (f" unseen {p_uns[('aurc', prim, '', '')]:.3f}" if "unseen" in w else ""), flush=True)
        for wr in w.values():
            wr.close()
        if args.stage == 2 and args.set == "main":       # the thresholds behind the committed Stage 1 are unchanged
            a = pd.read_csv(out / "seen" / "titan" / "thresholds.csv")
            b = pd.read_csv(out / "unseen" / "titan" / "thresholds.csv")
            pd.testing.assert_frame_equal(a, b)
        if args.stage == 1:
            res = titan_primary(out / "seen" / "titan")
            prim_file.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
            print(f"TITAN primary score (§5 rule): {res['primary_score']} {res['mean_aurc']}")
    write_json(out / f"inputs{'' if args.track != 't' else f'_stage{args.stage}'}.json",
               {"encoders": records, "set": args.set, "patients": len(patients), "splits": len(splits),
                "commit": commit, "seconds_total": round(time.time() - t_start, 1)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
