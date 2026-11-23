"""EXPLORATION X2 - single-encoder consensus signals (CPU). NOT a study result.

For every row of the X1 base tables (archive LOPO, calibration, seen test, Group B, and the LRJ simulation rows
``sim_hidden``) and the base encoder's own study vote d̂ (unchanged), from that encoder's tile x archive-patient
best-match matrix B (§3b; B[t, p] = best cosine of query tile t to any tile of archive patient p):

Tile-split consensus (TSC). The query's tiles are split N_SPLITS times into two random halves (fixed per patient:
generator seeded with (SPLIT_SEED, patient code), independent of the sandbox split; one tile is dropped when the count
is odd). Each half retrieves with the study rule (median over the half's tiles of B, top-5 archive patients, majority
vote with ties to the best-ranked patient).
- tsc_vote: share of the 2 * N_SPLITS halves whose vote is d̂
- tsc_soft: mean over the halves of the share of their top-5 patients with diagnosis d̂

Aggregation consensus (AGC). Patient similarity by other aggregations of B over the query's tiles: mean, upper
quartile (numpy linear quantile 0.75), and tile voting (each tile votes for the diagnosis of its nearest archive
patient = TC's nearest tile; majority over tiles, ties to the tied diagnosis with the highest single-tile best match).
- agc_vote: share of the 3 alternative aggregations whose vote is d̂ (the median one is the study vote)
- agc_soft: mean of the top-5 share of d̂ under median (= r3), mean and upper quartile, and TC (tile voting share)

Archive (LOPO) rows exclude the patient itself; sim_hidden rows use the archive without the hidden diagnosis (as in
``sandbox.base_table``). Only archive diagnoses, similarities and d̂ are used, never the query's label.
Checks: the median-aggregation vote reproduces the base table's vote for every row.

    python explore/ideas/consensus.py --encoder conch_v15     # -> explore/results/consensus/cols/<encoder>/<split>.csv.gz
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
from refusal.retrieval import majority_vote  # noqa: E402

N_SPLITS = 10
SPLIT_SEED = 2027
OUT = sandbox.RESULTS / "consensus" / "cols"
COLUMNS = ["tsc_vote", "tsc_soft", "agc_vote", "agc_soft", "agc_vote_mean", "agc_vote_q75", "agc_vote_tile"]


def halves(code: int, n: int) -> np.ndarray:
    """(2 * N_SPLITS, n // 2) tile positions of the random halves of one patient (fixed per patient)."""
    rng = np.random.default_rng([SPLIT_SEED, int(code)])
    h = n // 2
    out = []
    for _ in range(N_SPLITS):
        p = rng.permutation(n)
        out += [p[:h], p[h:2 * h]]
    return np.stack(out)


def top5(s: np.ndarray) -> np.ndarray:
    """Top-5 columns per row, ties to the lowest column (as ``search_patients``)."""
    return np.argsort(-s, axis=-1, kind="stable")[..., :sandbox.K]


def tile_vote(b: np.ndarray, la: np.ndarray) -> int:
    nearest = np.argmax(b, axis=1)
    lab = la[nearest]
    best = b[np.arange(len(b)), nearest]
    labs, counts = np.unique(lab, return_counts=True)
    tied = labs[counts == counts.max()]
    if len(tied) == 1:
        return int(tied[0])
    return int(max(tied, key=lambda d: best[lab == d].max()))


def row_signals(b: np.ndarray, la: np.ndarray, d: int, hv: np.ndarray) -> tuple[float, ...]:
    """b: (tiles of Q, archive patients available to Q); la: their diagnosis codes; d: vote code; hv: halves.
    Returns (median vote, tsc_vote, tsc_soft, vote_mean == d, vote_q75 == d, vote_tile == d, share_mean, share_q75)."""
    med_vote = majority_vote(la[top5(np.median(b, axis=0))][None])[0]
    lab_h = la[top5(np.median(b[hv], axis=1))]                          # (halves, 5)
    v_h = majority_vote(lab_h)
    lab_m = la[top5(b.mean(axis=0))]
    lab_q = la[top5(np.quantile(b, 0.75, axis=0))]
    vm, vq = majority_vote(lab_m[None])[0], majority_vote(lab_q[None])[0]
    vt = tile_vote(b, la)
    return (med_vote, np.mean(v_h == d), np.mean(lab_h == d), vm == d, vq == d, vt == d,
            np.mean(lab_m == d), np.mean(lab_q == d))


def columns_for_split(e: sandbox.EncoderInputs, name: str, t: pd.DataFrame, hv_all: dict) -> pd.DataFrame:
    split = sandbox.load_split(name)
    sr = sandbox.split_rows(e, split)
    arch = sr["idx"]["archive"]
    lab_names = {n: i for i, n in enumerate(e.label_names)}
    plab = e.patients.label.map(lab_names).to_numpy()
    code = pd.Series(np.arange(len(e.patients)), index=e.patients.patient_id)
    B, starts, ends = e.m7.tile_best, e.m7.starts, e.m7.ends
    arch_pos = {p: i for i, p in enumerate(arch)}
    archives = {"": arch}
    for d in sorted(set(t.hidden.fillna(""))):
        if d:
            archives[d] = arch[e.patients.label.to_numpy()[arch] != d]
    res = np.empty((len(t), 8))
    for i, (pid, role, hid, vote) in enumerate(zip(t.patient_id, t.role, t.hidden.fillna(""), t.vote)):
        q = int(code[pid])
        a = archives[hid]
        if role == "archive":
            a = np.delete(a, arch_pos[q])                                # LOPO: the patient itself is removed
        res[i] = row_signals(B[starts[q]:ends[q]][:, a], plab[a], lab_names[vote], hv_all[q])
    assert (res[:, 0] == t.vote.map(lab_names).to_numpy()).all(), f"{e.encoder} {name}: median vote != base vote"
    tc = t.tc.to_numpy()
    out = pd.DataFrame({"tsc_vote": res[:, 1], "tsc_soft": res[:, 2],
                        "agc_vote_mean": res[:, 3], "agc_vote_q75": res[:, 4], "agc_vote_tile": res[:, 5]})
    out["agc_vote"] = res[:, 3:6].mean(1)
    out["agc_soft"] = (t.r3.to_numpy() + res[:, 6] + res[:, 7] + tc) / 4
    return out[COLUMNS]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--encoder", required=True)
    args = ap.parse_args()
    t0 = time.time()
    meta = sandbox.load_meta()
    e = sandbox.encoder_inputs(args.encoder, meta)
    print(f"{args.encoder}: inputs {time.time() - t0:.0f} s", flush=True)
    hv_all = {q: halves(q, int(e.m7.ends[q] - e.m7.starts[q])) for q in range(len(e.patients))}
    out = OUT / args.encoder
    out.mkdir(parents=True, exist_ok=True)
    for n in sandbox.split_names():
        t = sandbox.load_base(args.encoder, n)
        c = columns_for_split(e, n, t, hv_all)
        c.insert(0, "patient_id", t.patient_id)
        c.insert(1, "role", t.role)
        c.insert(2, "hidden", t.hidden)
        c.to_csv(out / f"{n}.csv.gz", index=False, lineterminator="\n", float_format="%.6g")
        print(f"{n} ({time.time() - t0:.0f} s)", flush=True)
    sandbox.write_run(out / "run.json", {"encoder": args.encoder, "n_splits": N_SPLITS, "split_seed": SPLIT_SEED,
                                         "seconds": round(time.time() - t0, 1)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
