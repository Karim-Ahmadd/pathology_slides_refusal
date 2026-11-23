"""EXPLORATION X2 - image-text cross-check with CONCH v1 (ITC-C), CPU part. NOT a study result.

Inputs: explore/ideas/itc_conch_encode.py. Two parts:

1. CONCH v1 as a FIFTH retrieval encoder ("conch_v1"): its retrieval embedding (pre-projection, 512-d) goes through
   exactly the sandbox / study patient pipeline (``sandbox.encoder_inputs`` with these features, ``sandbox.base_table``)
   -> explore/results/base/conch_v1/ (git-ignored). Its primary score is chosen by the §5 rule (v2.4) on the sandbox:
   the main score (r1 / r2 / r3) with the lowest mean seen-site patient AURC over the three levels and 10 seeds.

2. Text check, as in X1 (explore/ideas/itc.py) but with CONCH v1's contrastive image embedding and text tower.
   For query patient Q of base encoder e with vote d̂ (e's study vote, unchanged): q = normalised mean of Q's normalised
   contrastive tile embeddings; c_d = cos(q, text_d) for the diagnoses present in the split's archive.
   - itc_prob    softmax(100 c) over the archive's diagnoses, probability of d̂
   - itc_margin  c_d̂ - max over the other archive diagnoses
   - itc_tile    share of Q's tiles whose zero-shot argmax over the archive's diagnoses is d̂
   - itc_prob_x_primary  ½[F(itc_prob) + F(primary)];   c_r1r3_itc  ⅓[F(r1) + F(r3) + F(itc_prob)]
   Base encoder conch_v1: SINGLE-ENCODER (one model gives retrieval and text). Base = a study encoder: MULTI-MODEL
   (needs CONCH v1 next to it). Label-free: image vs diagnosis prompts and d̂; the query's label is never read.
   References: primary, TC, ctrl_r1r3, and CMC (study encoders only).

    python explore/ideas/itc_conch.py      # -> explore/results/itc_conch/, explore/figures/itc_conch_yardstick.png
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import report  # noqa: E402
import sandbox  # noqa: E402
from cmc import cmc_columns  # noqa: E402
from refusal.retrieval import l2_normalise  # noqa: E402
from refusal.retrieval_patient import _groups  # noqa: E402

DIR = sandbox.RESULTS / "itc_conch"
ENC5 = "conch_v1"


def build_conch_v1_base(meta: pd.DataFrame) -> dict:
    t0 = time.time()
    x = np.load(DIR / "features" / "retrieval.npy").astype(np.float32)
    e = sandbox.encoder_inputs(ENC5, meta, x=x)
    out = sandbox.RESULTS / "base" / ENC5
    out.mkdir(parents=True, exist_ok=True)
    for n in sandbox.split_names():
        sandbox.base_table(e, sandbox.load_split(n), simulate=False).to_csv(
            sandbox.base_path(ENC5, n), index=False, lineterminator="\n")
    return {"seconds_base_tables": round(time.time() - t0, 1)}


def choose_primary() -> tuple[str, dict]:
    """§5 rule (v2.4) on the sandbox: lowest mean seen-site AURC over levels (each level averaged over its seeds)."""
    rows = []
    for n in sandbox.split_names():
        t = sandbox.load_base(ENC5, n)
        level = n.rsplit("_seed", 1)[0]
        for s in ("r1", "r2", "r3"):
            r = sandbox.evaluate_split(t, s)[0]
            assert r["site"] == "seen"
            rows.append({"level": level, "score": s, "aurc": r["aurc"]})
    m = pd.DataFrame(rows).groupby(["score", "level"]).aurc.mean().groupby("score").mean()
    return str(m.idxmin()), {k: round(float(v), 4) for k, v in m.items()}


def itc_columns(t: pd.DataFrame, enc: str, c_pat: np.ndarray, tile_cls: np.ndarray, starts, ends,
                prow: pd.Series, lab_idx: dict) -> pd.DataFrame:
    t = t[t.role != "sim_hidden"].reset_index(drop=True)
    arch_labels = sorted(set(t.true_label[t.role == "archive"]))        # archive content, not queries
    cols = np.array([lab_idx[l] for l in arch_labels])
    p = t.patient_id.map(prow).to_numpy()
    c = c_pat[p][:, cols]
    j = np.array([arch_labels.index(v) for v in t.vote])
    r = np.arange(len(t))
    z = np.exp(100 * (c - c.max(1, keepdims=True)))
    t["itc_prob"] = z[r, j] / z.sum(1)
    other = c.copy()
    other[r, j] = -np.inf
    t["itc_margin"] = c[r, j] - other.max(1)
    t["itc_tile"] = [np.mean(tile_cls[starts[pp]:ends[pp]][:, cols].argmax(1) == jj) for pp, jj in zip(p, j)]
    F = lambda v: sandbox.archive_cdf(t, v)                               # noqa: E731
    t["itc_prob_x_primary"] = (F(t.itc_prob) + F(t[sandbox.PRIMARY[enc]])) / 2
    t["c_r1r3_itc"] = (F(t.r1) + F(t.r3) + F(t.itc_prob)) / 3
    return t


VARIANTS = ["itc_prob", "itc_margin", "itc_tile", "itc_prob_x_primary", "c_r1r3_itc"]

if __name__ == "__main__":
    meta = sandbox.load_meta()
    info = {}
    if not sandbox.base_path(ENC5, sandbox.split_names()[-1]).exists():
        info.update(build_conch_v1_base(meta))
    prim, prim_aurc = choose_primary()
    sandbox.PRIMARY[ENC5] = prim                                          # fifth encoder's primary score (§5 rule)
    info.update({"conch_v1_primary": prim, "conch_v1_seen_aurc_by_score": prim_aurc})
    print(info, flush=True)
    patients, codes = sandbox.patient_table(meta)
    img = l2_normalise(np.load(DIR / "features" / "contrast.npy").astype(np.float32))
    text = np.load(DIR / "features" / "text.npy").astype(np.float32)
    labels = json.loads((DIR / "prompts.json").read_text())["labels"]
    order, starts, ends = _groups(codes)
    c_pat = l2_normalise(np.add.reduceat(img[order], starts, axis=0)) @ text.T
    tile_cls = img[order] @ text.T
    lab_idx = {l: i for i, l in enumerate(labels)}
    true = patients.label.map(lab_idx).to_numpy()
    info.update({"n_diagnoses": len(labels),
                 "zero_shot_patient_accuracy": float(np.mean(c_pat.argmax(1) == true)),
                 "zero_shot_tile_accuracy": float(np.mean(tile_cls.argmax(1) == np.repeat(true, ends - starts)))})
    print(info, flush=True)
    prow = pd.Series(np.arange(len(patients)), index=patients.patient_id)
    base = report.load_tables()
    tables = {}
    for n in sandbox.split_names():
        cm = cmc_columns(sandbox.aligned(base, n))
        for e in (*sandbox.ENCODERS, ENC5):
            t = cm[e].assign(cmc=lambda d: d.cmc_soft4_x_primary) if e in cm else sandbox.load_base(ENC5, n)
            tables[(e, n)] = itc_columns(t, e, c_pat, tile_cls, starts, ends, prow, lab_idx)
    scores = {**sandbox.yardstick_scores(), "cmc": lambda t, e: t["cmc"] if "cmc" in t else None,
              **{v: (lambda v: lambda t, e: t[v])(v) for v in VARIANTS}}
    r = report.write_idea("itc_conch", sandbox.evaluate_scores(tables, scores),
                          {"variants": VARIANTS, **info, "text_encoder": "MahmoodLab/CONCH (CONCH v1)",
                           "single_encoder_base": ENC5, "multi_model_bases": list(sandbox.ENCODERS)})
    for v in VARIANTS:
        print(f"--- {v} vs primary\n{report.short(r['vs_primary'], v)}\n--- vs ctrl_r1r3\n"
              f"{report.short(r['vs_ctrl_r1r3'], v)}")
