"""EXPLORATION idea 2 - image-text cross-check (ITC), CPU part. NOT a study result.

Inputs: explore/ideas/itc_encode.py (QuiltNet-B-32 image embedding of every tile, text embedding per diagnosis).
For a query patient Q of base encoder e with vote d̂ (the study vote of e, unchanged): q = normalised mean of Q's
normalised QuiltNet tile embeddings; c_d = cos(q, text_d) for the diagnoses d present in the split's archive.
Label-free: image vs diagnosis prompts and the vote; the query's label is never read.

Variants:
- itc_prob     softmax(100 * c) over the archive's diagnoses, probability of d̂ (CLIP logit scale)
- itc_margin   c_d̂ - max over the other archive diagnoses
- itc_rank     -(rank of d̂ among the archive's diagnoses), 0 = best
- itc_tile     share of Q's tiles whose zero-shot argmax over the archive's diagnoses is d̂
- itc_prob_x_primary  mean of the archive CDFs of itc_prob and the primary score
Also reported (evaluation only): QuiltNet zero-shot patient accuracy over all 21 diagnoses (the output key ends in
"_32" by mistake; kept so the committed X1 output stays reproducible).

    python explore/ideas/itc.py      # -> explore/results/itc/, explore/figures/itc_yardstick.png
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import report  # noqa: E402
import sandbox  # noqa: E402
from refusal.retrieval import l2_normalise  # noqa: E402
from refusal.retrieval_patient import _groups  # noqa: E402

DIR = sandbox.RESULTS / "itc"

if __name__ == "__main__":
    meta = sandbox.load_meta()
    patients, codes = sandbox.patient_table(meta)
    img = l2_normalise(np.load(DIR / "features" / "image.npy").astype(np.float32))      # tile_id order = meta order
    text = np.load(DIR / "features" / "text.npy").astype(np.float32)
    labels = json.loads((DIR / "prompts.json").read_text())["labels"]
    order, starts, ends = _groups(codes)
    pmean = l2_normalise(np.add.reduceat(img[order], starts, axis=0))                   # (P, 512)
    c_pat = pmean @ text.T                                                               # (P, 32)
    tile_cls = (img[order] @ text.T)                                                     # (tiles sorted by patient, 32)
    lab_idx = {l: i for i, l in enumerate(labels)}
    true = patients.label.map(lab_idx).to_numpy()
    zs = {"zero_shot_patient_accuracy_32": float(np.mean(c_pat.argmax(1) == true)),
          "zero_shot_tile_accuracy_32": float(np.mean(tile_cls.argmax(1) == np.repeat(true, ends - starts)))}
    print(zs, flush=True)
    prow = pd.Series(np.arange(len(patients)), index=patients.patient_id)
    tables = {}
    for (enc, n), t in report.load_tables().items():
        t = t[t.role != "sim_hidden"].reset_index(drop=True)
        arch_labels = sorted(set(t.true_label[t.role == "archive"]))                    # archive content, not queries
        cols = np.array([lab_idx[l] for l in arch_labels])
        p = t.patient_id.map(prow).to_numpy()
        c = c_pat[p][:, cols]                                                            # (rows, archive diagnoses)
        j = np.array([arch_labels.index(v) for v in t.vote])                             # d̂ is always an archive diagnosis
        r = np.arange(len(t))
        z = np.exp(100 * (c - c.max(1, keepdims=True)))
        t["itc_prob"] = z[r, j] / z.sum(1)
        other = c.copy()
        other[r, j] = -np.inf
        t["itc_margin"] = c[r, j] - other.max(1)
        t["itc_rank"] = -(c > c[r, j][:, None]).sum(1)
        share = np.empty(len(t))
        for i, (pp, jj) in enumerate(zip(p, j)):
            share[i] = np.mean(tile_cls[starts[pp]:ends[pp]][:, cols].argmax(1) == jj)
        t["itc_tile"] = share
        t["itc_prob_x_primary"] = (sandbox.archive_cdf(t, t.itc_prob) + sandbox.archive_cdf(t, t[sandbox.PRIMARY[enc]])) / 2
        tables[(enc, n)] = t
    variants = ["itc_prob", "itc_margin", "itc_rank", "itc_tile", "itc_prob_x_primary"]
    scores = {**sandbox.yardstick_scores(), **{v: (lambda v: lambda t, e: t[v])(v) for v in variants}}
    r = report.write_idea("itc", sandbox.evaluate_scores(tables, scores), {"variants": variants, **zs,
                                                                           "text_encoder": "wisdomik/QuiltNet-B-32"})
    for v in variants:
        print(f"--- {v} vs primary\n{report.short(r['vs_primary'], v)}")
