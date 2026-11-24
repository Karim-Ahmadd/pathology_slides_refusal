"""Vault evaluation pipeline (methodology v2.14 §15c): encoders -> per-split scores -> thresholds -> per-query tables.

Used by scripts/run_vault.py (vault seeds 400-409) and scripts/vault_sandbox_check.py (2 sandbox splits, to show that
this study implementation reproduces the exploration values). Thresholds: every score its own label-free grid (archive
LOPO quantiles + -inf), the §6 rules on the Group A calibration set, frozen for the seen-site (Group A test) and the
unseen-site (Group B) queries; nothing is fitted on test data (CLAUDE.md rule 2).
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

from refusal.layer_features import load_layer, verify_fingerprint
from refusal.m7_scores import tile_patient_best
from refusal.retrieval import l2_normalise
from refusal.retrieval_patient import patient_similarity
from refusal.stage1 import query_metrics, select_thresholds
from refusal.vault_scores import EncoderData, SplitRoles, add_candidates, score_split, split_roles


def patient_table(meta: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    """Patients sorted by id and the patient code of every tile (``meta`` sorted by tile_id), as scripts/run_m7.py."""
    patients = meta.drop_duplicates("patient_id")[["patient_id", "label"]].sort_values(
        "patient_id", kind="mergesort").reset_index(drop=True)
    codes = meta.patient_id.map(pd.Series(np.arange(len(patients)), index=patients.patient_id)).to_numpy()
    return patients, codes


def load_encoder(encoder: str, meta: pd.DataFrame, codes: np.ndarray, cfg: dict, enc_cfg: dict,
                 with_layers: bool = True) -> tuple[EncoderData, dict]:
    """Study embedding -> patient similarity and tile x patient matrix; layer embeddings (fingerprint verified) ->
    one patient similarity per layer. Returns (inputs, run record)."""
    from refusal.features import FeatureStore
    block = cfg["similarity_block_patients"]
    t0 = time.time()
    ids, x = FeatureStore(cfg["features_root"], encoder, cfg["dataset"]).load(meta.tile_id.tolist())
    assert ids == meta.tile_id.tolist()
    x = l2_normalise(x)
    sim = patient_similarity(x, codes, block_patients=block)
    tb, starts, ends = tile_patient_best(x, codes, block_patients=block)
    # the tile x patient matrix is the one behind the patient similarity (§3b): its per-patient median reproduces it
    chk = max(float(np.max(np.abs(np.median(tb[starts[p]:ends[p]], axis=0) - sim[p]))) for p in range(0, len(sim), 97))
    assert chk < 1e-5, f"tile x patient matrix does not reproduce the patient similarity ({chk})"
    del x
    rec = {"encoder": encoder, "seconds_study_embedding": round(time.time() - t0, 1),
           "max_abs_check_vs_patient_similarity": chk}
    data = EncoderData(encoder, sim, tb, starts, ends)
    if with_layers:
        fp = verify_fingerprint(encoder, enc_cfg, meta.tile_id.tolist(), root=cfg["layer_root"])
        rec["layer_fingerprint"] = {k: fp[k] for k in ("encoder_config_hash", "layers", "dims", "tile_ids_sha256",
                                                        "files_sha256", "study_embedding_vs_cached_cosine_min")}
        for name in cfg["layer_names"][encoder]:
            t1 = time.time()
            xl = l2_normalise(load_layer(encoder, name, len(meta), root=cfg["layer_root"]).astype(np.float32))
            data.layer_sims[name] = patient_similarity(xl, codes, block_patients=block)
            del xl
            rec[f"seconds_{name}"] = round(time.time() - t1, 1)
    return data, rec


def score_encoder_splits(data: EncoderData, patients: pd.DataFrame, label_names: list[str],
                         splits: dict[str, pd.DataFrame], k: int) -> dict[str, dict]:
    """{split: {role: scores}} for one encoder (so only one encoder's large matrices are in memory at a time)."""
    out = {}
    for name, split in splits.items():
        sr = split_roles(patients, split, label_names)
        out[name] = score_split({data.name: data}, patients, label_names, sr, k=k)[data.name]
    return out


@dataclass
class EncoderSplitResult:
    per_seen: pd.DataFrame
    per_unseen: pd.DataFrame
    thresholds: pd.DataFrame
    point_seen: dict
    point_unseen: dict


def per_query_table(q: np.ndarray, sc: dict, patients: pd.DataFrame, label_names: list[str], sr: SplitRoles,
                    taus: dict, cfg: dict, extra: list[str]) -> pd.DataFrame:
    """One row per query patient, the columns of the study per-query files (``refusal.stage1.run_split_patient``)."""
    names = np.array(label_names)
    lab = patients.label.map({n: i for i, n in enumerate(label_names)}).to_numpy()
    arch = sr.idx["archive"]
    pid = patients.patient_id.to_numpy()
    arch_share = pd.Series(sr.hosp[arch]).value_counts(normalize=True)   # hospital-only predictor (plausibility)
    per = pd.DataFrame({
        "patient_id": pid[q], "hospital": sr.hosp[q], "true_label": names[lab[q]], "is_nomatch": sr.nomatch[q],
        "vote": names[sc["vote"]], "vote_correct": sc["vote"] == lab[q], "top1_label": names[sc["top_labels"][:, 0]],
        "hospital_archive_share": pd.Series(sr.hosp[q]).map(arch_share).fillna(0.0).to_numpy(),
    })
    for j in range(cfg["k"]):
        per[f"top{j + 1}_patient"] = pid[arch][sc["top_idx"][:, j]]
        per[f"top{j + 1}_label"] = names[sc["top_labels"][:, j]]
        per[f"top{j + 1}_sim"] = np.round(sc["top_sims"][:, j], 6)
    for s in list(cfg["scores"]) + extra:
        per[s] = sc[s]
    t = cfg["thresholds"]
    for (s, rname, a), tau in taus.items():
        if rname in t["main_rules"]:
            per[f"answer_{s}_{rname}_{a:g}"] = (sc[s] >= tau).astype(np.int8)
    return per


def evaluate_split(base: dict[str, dict], patients: pd.DataFrame, label_names: list[str], split: pd.DataFrame,
                   cfg: dict) -> dict[str, EncoderSplitResult]:
    """Candidates for every encoder of one split, thresholds on Group A calibration, seen / unseen per-query tables."""
    sr = split_roles(patients, split, label_names)
    add_candidates(base, cfg["primary_scores"], cfg["layer_names"], list(cfg["encoders"]))
    lab = patients.label.map({n: i for i, n in enumerate(label_names)}).to_numpy()
    cal = sr.idx["calibration"]
    out = {}
    for e in cfg["encoders"]:
        b = base[e]
        err_c = sr.nomatch[cal] | (b["calibration"]["vote"] != lab[cal])   # §4: wrong vote or no-match
        thr_rows, taus = select_thresholds(b["archive"], b["calibration"], err_c, cfg)
        extra = [f"lcs_share_{L}" for L in cfg["layer_names"][e]] + ["lcs_soft", "cmc_soft4"]
        seen = per_query_table(sr.idx["test_seen"], b["test_seen"], patients, label_names, sr, taus, cfg, extra)
        uns = per_query_table(sr.idx["test_unseen"], b["test_unseen"], patients, label_names, sr, taus, cfg, extra)
        out[e] = EncoderSplitResult(seen, uns, pd.DataFrame(thr_rows), query_metrics(seen, taus, cfg),
                                    query_metrics(uns, taus, cfg))
    return out
