"""V1 implementation check: the study code (refusal.vault_scores / vault_pipeline) reproduces the exploration values
of the three vault candidates on 2 sandbox splits (seeds 300-309 only; no vault seed is read). CPU, ~15 min.

Reference values are recomputed with the exploration code, imported read-only (explore/sandbox.py, explore/ideas/cmc.py,
explore/ideas/single.py) from the git-ignored sandbox base tables and layer / consensus columns, and the committed
sandbox yardstick (explore/results/single/per_split.csv). Compared, per encoder, split and role (archive LOPO,
calibration, seen test, Group B):
- the vote (identical), r1, r3, tc, lcs_soft, ctrl_r1r3, c_r1r3_lcs, cmc (max |difference| <= 1e-9);
- per site (the sandbox yardstick file stores floats with %.6g): AURC and the coverage of the risk-controlled threshold
  at α = 10% / 20% equal at 6 significant digits, the certified and counted (C1) flags identical for the primary score, tc, ctrl_r1r3, c_r1r3_lcs and cmc.
The study side uses the layer embeddings under features/layers/ (fingerprint verified) and the study features.

Writes results/vault/sandbox_check/{rows.csv, splits.csv, check.json}; exits 1 if anything differs.

    python scripts/vault_sandbox_check.py --config configs/vault_scores.yaml
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.data.pathorob import load_tile_metadata
from refusal.runinfo import start_run, write_json
from refusal.vault_pipeline import evaluate_split, load_encoder, patient_table, score_encoder_splits

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_vault import prepare  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CHECK_SPLITS = ["far_seed300", "very_near_seed309"]
ROW_SCORES = ["r1", "r3", "tc", "lcs_soft", "ctrl_r1r3", "c_r1r3_lcs", "cmc"]
SPLIT_SCORES = ["primary", "tc", "ctrl_r1r3", "c_r1r3_lcs", "cmc"]
TOL = 1e-9


def g6(x: float) -> float:
    """The sandbox yardstick file stores floats with %.6g (explore/report.py): compare at that precision."""
    return float(f"{x:.6g}")


def sandbox_tables(encoders: list[str]) -> dict:
    """Exploration values: base tables + CMC columns + single-encoder columns (explore code, read-only)."""
    sys.path.insert(0, str(ROOT / "explore"))
    sys.path.insert(0, str(ROOT / "explore" / "ideas"))
    import sandbox                                                       # noqa: E402
    from cmc import cmc_columns                                          # noqa: E402
    import single                                                        # noqa: E402
    assert tuple(encoders) == sandbox.ENCODERS
    out = {}
    for n in CHECK_SPLITS:
        sandbox.seed_of(n)                                               # sandbox seeds only
        base = {(e, n): sandbox.load_base(e, n) for e in encoders}
        for e, t in cmc_columns(sandbox.aligned(base, n)).items():
            t = single.add_columns(t, e, n)
            t["ctrl_r1r3"] = sandbox.yardstick_scores()["ctrl_r1r3"](t, e)     # as the sandbox yardstick
            t["cmc"] = t["cmc_soft4_x_primary"]                               # as explore/ideas/single.py
            out[(e, n)] = t
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/vault_scores.yaml")
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    ap.add_argument("--out-dir", default="results/vault/sandbox_check")
    args = ap.parse_args(argv)
    cfg = prepare(yaml.safe_load(Path(args.config).read_text(encoding="utf-8")))
    out = Path(args.out_dir)
    start_run(out.name, {"vault": cfg, "check_splits": CHECK_SPLITS}, results_root=out.parent)
    data_cfg = yaml.safe_load(Path(args.data_config).read_text(encoding="utf-8"))
    prim = cfg["primary_scores"]
    encs = list(cfg["encoders"])
    ref = sandbox_tables(encs)
    splits = {n: pd.read_csv(ROOT / "explore" / "results" / "splits" / f"{n}.csv", dtype={"cal_tile_id": str})
              for n in CHECK_SPLITS}
    meta = load_tile_metadata(data_cfg["root"], cfg["dataset"]).sort_values("tile_id", kind="mergesort").reset_index(
        drop=True)
    patients, codes = patient_table(meta)
    label_names = sorted(meta.label.unique())
    base: dict[str, dict] = {n: {} for n in CHECK_SPLITS}
    for e in encs:
        enc_cfg = yaml.safe_load(Path(f"configs/encoders/{e}.yaml").read_text(encoding="utf-8"))
        data, rec = load_encoder(e, meta, codes, cfg, enc_cfg)
        for n, sc in score_encoder_splits(data, patients, label_names, splits, cfg["k"]).items():
            base[n][e] = sc
        del data
        print(f"{e} scored", flush=True)
    names = np.array(label_names)
    rows, srows = [], []
    ps = pd.read_csv(ROOT / "explore" / "results" / "single" / "per_split.csv")
    for n in CHECK_SPLITS:
        res = evaluate_split(base[n], patients, label_names, splits[n], cfg)
        level, seed = n.rsplit("_seed", 1)
        for e in encs:
            t = ref[(e, n)]
            for role in ("archive", "calibration", "test_seen", "test_unseen"):
                s = t[(t.role == role) & (t.hidden.fillna("") == "")]
                st = base[n][e][role]
                vote_same = bool((names[st["vote"]] == s.vote.to_numpy()).all())
                r = {"split": n, "encoder": e, "role": role, "n": len(s), "vote_identical": vote_same}
                for c in ROW_SCORES:
                    r[f"maxabs_{c}"] = float(np.max(np.abs(st[c] - s[c].to_numpy(float))))
                rows.append(r)
            for site, point in (("seen", res[e].point_seen), ("unseen", res[e].point_unseen)):
                thr = res[e].thresholds
                for sname in SPLIT_SCORES:
                    study = prim[e] if sname == "primary" else sname
                    p = ps[(ps.encoder == e) & (ps.score == sname) & (ps.level == level) & (ps.seed == int(seed))
                           & (ps.site == site)]
                    assert len(p) == 1, f"sandbox yardstick row missing: {e} {sname} {n} {site}"
                    p = p.iloc[0]
                    a_study = point[("aurc", study, "", "")]
                    r = {"split": n, "encoder": e, "site": site, "score": sname,
                         "abs_d_aurc": abs(a_study - p.aurc), "aurc_same_6g": g6(a_study) == p.aurc}
                    for a, tag in ((0.1, "10"), (0.2, "20")):
                        th = thr[(thr.score == study) & (thr.rule == "risk_controlled") & np.isclose(thr.alpha, a)].iloc[0]
                        cov = point[("coverage", study, "risk_controlled", f"{a:g}")]
                        risk = point[("risk", study, "risk_controlled", f"{a:g}")]
                        counted = bool(th.certified and (site == "seen" or (cov > 0 and risk <= a)))
                        r[f"certified_{tag}_same"] = bool(th.certified) == bool(p[f"certified_{tag}"])
                        r[f"counted_{tag}_same"] = counted == bool(p[f"counted_{tag}"])
                        r[f"coverage_{tag}_same"] = g6(cov) == p[f"coverage_{tag}"]
                    srows.append(r)
    rows, srows = pd.DataFrame(rows), pd.DataFrame(srows)
    rows.to_csv(out / "rows.csv", index=False, lineterminator="\n")
    srows.to_csv(out / "splits.csv", index=False, lineterminator="\n")
    worst = {c: float(rows[f"maxabs_{c}"].max()) for c in ROW_SCORES}
    flags = [c for c in srows if c.endswith("_same") or c.endswith("_same_6g")]
    ok = rows.vote_identical.all() and max(worst.values()) <= TOL and bool(srows[flags].all().all())
    info = {"splits": CHECK_SPLITS, "encoders": encs, "tolerance": TOL, "vote_identical": bool(rows.vote_identical.all()),
            "max_abs_difference": worst, "max_abs_d_aurc_vs_6g_file": float(srows.abs_d_aurc.max()),
            "flags_failing": {c: int((~srows[c]).sum()) for c in flags},
            "bit_identical_rows": {c: bool(rows[f"maxabs_{c}"].max() == 0) for c in ROW_SCORES},
            "threshold_flags_identical": bool(srows[flags].all().all()), "passed": bool(ok)}
    write_json(out / "check.json", info)
    print(info)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
