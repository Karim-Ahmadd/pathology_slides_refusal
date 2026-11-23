"""EXPLORATION idea 4 - stain stability (SST), CPU part, CONCHv1.5 only. NOT a study result.

Inputs: explore/ideas/sst_encode.py (subset of N tiles per patient re-encoded under the identity p0 and 4 fixed HED
perturbations p1..p4). For every perturbation k, the query patient's subset tiles (perturbed) are matched against the
archive patients' full, unperturbed cached tiles (same §3b rule: best tile match per archive patient, median over the
query's tiles), then top-5 retrieval / vote / r1 as in the study. The archive (reference) is never perturbed.

Variants (base vote d̂ = the study vote from all tiles, unchanged; errors unchanged):
- sst_vote     share of p1..p4 whose subset vote equals d̂
- sst_share    mean over p1..p4 of the top-5 share of d̂
- sst_share0   the same with p0 (subset, no perturbation; isolates the subset effect from the perturbation effect)
- sst_r1drop   -(r1(p0) - mean_k r1(pk)): small drop of the top-1 similarity = stable
- sst_r1min    min over p1..p4 of r1
- sst_share_x_primary   mean of the archive CDFs of sst_share and the primary score (r1)
Controls without any perturbation (is the gain stain stability, or just a vote-share term next to r1?):
- ctrl_r3_x_primary     mean of the archive CDFs of the study r3 (all tiles) and r1
- ctrl_share0_x_primary mean of the archive CDFs of sst_share0 (subset, identity) and r1
Archive rows (threshold grid): each archive patient's perturbed subset against the archive without itself (LOPO).

    python explore/ideas/sst.py      # -> explore/results/sst/, explore/figures/sst_yardstick.png
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import report  # noqa: E402
import sandbox  # noqa: E402
from refusal.features import FeatureStore  # noqa: E402
from refusal.retrieval import l2_normalise, majority_vote  # noqa: E402
from refusal.retrieval_patient import _groups, search_patients  # noqa: E402

ENC = "conch_v15"
DIR = sandbox.RESULTS / "sst"


def best_matrices(meta: pd.DataFrame, sub: pd.DataFrame, n_pert: int) -> list[np.ndarray]:
    """B_k[i, p] = best cosine of subset tile i (perturbation k) to any cached tile of patient p."""
    ids, x = FeatureStore("features", ENC, "tcga").load(meta.tile_id.tolist())
    assert ids == meta.tile_id.tolist()
    _, codes = sandbox.patient_table(meta)
    order, starts, _ = _groups(codes)
    xs = np.ascontiguousarray(l2_normalise(x)[order], dtype=np.float32)
    out = []
    for k in range(n_pert):
        f = l2_normalise(np.load(DIR / "features" / f"p{k}.npy").astype(np.float32))
        b = np.empty((len(f), len(starts)), dtype=np.float32)
        for i in range(0, len(f), 1024):
            b[i:i + 1024] = np.maximum.reduceat(f[i:i + 1024] @ xs.T, starts, axis=1)
        out.append(b)
    return out


def subset_retrieval(bk: np.ndarray, rows_of: dict, queries: np.ndarray, arch: np.ndarray, la: np.ndarray,
                     n_labels: int, lopo: bool):
    s = np.stack([np.median(bk[rows_of[q]][:, arch], axis=0) for q in queries])
    res = search_patients(s, la, n_labels, k=sandbox.K, exclude=np.arange(len(arch)) if lopo else None)
    top = la[res.top_idx]
    return top, res.top_sims[:, 0]


if __name__ == "__main__":
    t0 = time.time()
    meta = sandbox.load_meta()
    patients, _ = sandbox.patient_table(meta)
    sub = pd.read_csv(DIR / "subset.csv")
    n_pert = len(list((DIR / "features").glob("p*.npy")))
    B = best_matrices(meta, sub, n_pert)
    prow = pd.Series(np.arange(len(patients)), index=patients.patient_id)
    rows_of = {int(p): np.flatnonzero(sub.patient_id.map(prow).to_numpy() == p) for p in range(len(patients))}
    label_names = sorted(meta.label.unique())
    lab = patients.label.map({n: i for i, n in enumerate(label_names)}).to_numpy()
    print(f"best matrices {time.time() - t0:.0f} s", flush=True)
    tables = {}
    for n in sandbox.split_names():
        t = sandbox.load_base(ENC, n)
        split = sandbox.load_split(n)
        role = patients.patient_id.map(split.set_index("patient_id").role).to_numpy()
        arch = np.flatnonzero(role == "archive")
        la = lab[arch]
        names = np.array(label_names)
        cols = {c: np.full(len(t), np.nan) for c in ("sst_vote", "sst_share", "sst_share0", "sst_r1drop", "sst_r1min")}
        for r in ("archive", "calibration", "test_seen", "test_unseen"):
            m = (t.role == r).to_numpy()
            q = t.patient_id[m].map(prow).to_numpy()
            d = t.vote[m].to_numpy()
            per = [subset_retrieval(B[k], rows_of, q, arch, la, len(label_names), r == "archive") for k in range(n_pert)]
            share = [np.mean(names[tp] == d[:, None], axis=1) for tp, _ in per]
            vote = [names[majority_vote(tp)] == d for tp, _ in per]
            r1 = [s1 for _, s1 in per]
            cols["sst_vote"][m] = np.mean(vote[1:], axis=0)
            cols["sst_share"][m] = np.mean(share[1:], axis=0)
            cols["sst_share0"][m] = share[0]
            cols["sst_r1drop"][m] = -(r1[0] - np.mean(r1[1:], axis=0))
            cols["sst_r1min"][m] = np.min(r1[1:], axis=0)
        keep = (t.role != "sim_hidden").to_numpy()                       # LRJ simulation rows are not needed
        t = t[keep].reset_index(drop=True)
        for c, v in cols.items():
            assert not np.isnan(v[keep]).any()
            t[c] = v[keep]
        t["sst_share_x_primary"] = (sandbox.archive_cdf(t, t.sst_share) + sandbox.archive_cdf(t, t.r1)) / 2
        t["ctrl_r3_x_primary"] = (sandbox.archive_cdf(t, t.r3) + sandbox.archive_cdf(t, t.r1)) / 2
        t["ctrl_share0_x_primary"] = (sandbox.archive_cdf(t, t.sst_share0) + sandbox.archive_cdf(t, t.r1)) / 2
        tables[(ENC, n)] = t
        print(f"{n} ({time.time() - t0:.0f} s)", flush=True)
    variants = ["sst_vote", "sst_share", "sst_share0", "sst_r1drop", "sst_r1min", "sst_share_x_primary",
                "ctrl_r3_x_primary", "ctrl_share0_x_primary"]
    scores = {**sandbox.yardstick_scores(), **{v: (lambda v: lambda t, e: t[v])(v) for v in variants}}
    r = report.write_idea("sst", sandbox.evaluate_scores(tables, scores), {"variants": variants, "encoder": ENC,
                                                                           "perturbations": n_pert - 1})
    for v in variants:
        print(f"--- {v} vs primary\n{report.short(r['vs_primary'], v)}")
