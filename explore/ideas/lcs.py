"""EXPLORATION X2 - layer consensus (LCS), CPU part. NOT a study result.

Inputs: explore/ideas/lcs_encode.py (intermediate-layer embeddings of one encoder). For every layer L the study
patient retrieval is repeated with L's tile embeddings (§3b median-of-best-matches patient similarity, top-5 archive
patients, majority vote with ties to the best-ranked patient), for every row of the X1 base tables against the same
archive (archive rows leave-one-patient-out; sim_hidden rows without the hidden diagnosis). The base encoder's final-
layer vote d̂ (the study vote) is unchanged.
- lcs_vote_<L>: L's vote equals d̂ (0/1); lcs_share_<L>: share of L's top-5 patients with diagnosis d̂
Scores are formed in explore/ideas/single.py. Label-free: archive diagnoses, similarities and d̂ only.

    python explore/ideas/lcs.py --encoder conch_v15   # -> explore/results/lcs/cols/<encoder>/<split>.csv.gz
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sandbox  # noqa: E402
from refusal.retrieval import l2_normalise, majority_vote  # noqa: E402
from refusal.retrieval_patient import patient_similarity, search_patients  # noqa: E402

DIR = sandbox.RESULTS / "lcs"


def layer_columns(sim: np.ndarray, patients: pd.DataFrame, label_names: list[str], name: str,
                  t: pd.DataFrame, layer: str) -> pd.DataFrame:
    lab_idx = {n: i for i, n in enumerate(label_names)}
    plab = patients.label.map(lab_idx).to_numpy()
    code = pd.Series(np.arange(len(patients)), index=patients.patient_id)
    sr_roles = sandbox.load_split(name).set_index("patient_id").role
    arch = np.flatnonzero(patients.patient_id.map(sr_roles).to_numpy() == "archive")
    q_all = t.patient_id.map(code).to_numpy()
    d_all = t.vote.map(lab_idx).to_numpy()
    vote_ok = np.full(len(t), np.nan)
    share = np.full(len(t), np.nan)
    hidden = t.hidden.fillna("").to_numpy()
    role = t.role.to_numpy()
    for hid in sorted(set(hidden)):
        a = arch if not hid else arch[patients.label.to_numpy()[arch] != hid]
        groups = [(role == "archive") & (hidden == "")] if not hid else []
        groups += [(role != "archive") & (hidden == hid)]
        for g in groups:
            rows = np.flatnonzero(g)
            if not len(rows):
                continue
            q = q_all[rows]
            lopo = role[rows[0]] == "archive"
            if lopo:
                assert np.array_equal(q, a), "archive rows must be in archive order"
            res = search_patients(sim[np.ix_(q, a)], plab[a], len(label_names), k=sandbox.K,
                                  exclude=np.arange(len(a)) if lopo else None)
            top = plab[a][res.top_idx]
            vote_ok[rows] = majority_vote(top) == d_all[rows]
            share[rows] = (top == d_all[rows][:, None]).mean(1)
    assert not np.isnan(vote_ok).any()
    return pd.DataFrame({f"lcs_vote_{layer}": vote_ok, f"lcs_share_{layer}": share})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--encoder", required=True)
    ap.add_argument("--check", action="store_true", help="also check that the study features reproduce d̂ exactly")
    args = ap.parse_args()
    t0 = time.time()
    meta = sandbox.load_meta()
    patients, codes = sandbox.patient_table(meta)
    label_names = sorted(meta.label.unique())
    if args.check:                                                       # same code path, study features: all agree
        from refusal.features import FeatureStore
        _, x = FeatureStore("features", args.encoder, "tcga").load(meta.tile_id.tolist())
        s = patient_similarity(l2_normalise(x), codes, block_patients=32)
        n0 = sandbox.split_names()[0]
        c = layer_columns(s, patients, label_names, n0, sandbox.load_base(args.encoder, n0), "final")
        assert (c.lcs_vote_final == 1).all() and np.allclose(
            c.lcs_share_final, sandbox.load_base(args.encoder, n0).r3), "lcs retrieval differs from the study's"
        print("check: study features reproduce the study vote and r3 on", n0, flush=True)
    layers = sorted(p.stem for p in (DIR / "features" / args.encoder).glob("*.npy"))
    assert layers, "run lcs_encode.py first"
    sims = {}
    for L in layers:
        x = l2_normalise(np.load(DIR / "features" / args.encoder / f"{L}.npy").astype(np.float32))
        assert len(x) == len(meta)
        sims[L] = patient_similarity(x, codes, block_patients=32)
        print(f"{args.encoder} {L}: similarity {time.time() - t0:.0f} s", flush=True)
    out = DIR / "cols" / args.encoder
    out.mkdir(parents=True, exist_ok=True)
    for n in sandbox.split_names():
        t = sandbox.load_base(args.encoder, n)
        c = pd.concat([layer_columns(sims[L], patients, label_names, n, t, L) for L in layers], axis=1)
        c.insert(0, "patient_id", t.patient_id)
        c.insert(1, "role", t.role)
        c.insert(2, "hidden", t.hidden)
        c.to_csv(out / f"{n}.csv.gz", index=False, lineterminator="\n", float_format="%.6g")
    sandbox.write_run(out / "run.json", {"encoder": args.encoder, "layers": layers,
                                         "seconds": round(time.time() - t0, 1)})
    print(f"done {time.time() - t0:.0f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
