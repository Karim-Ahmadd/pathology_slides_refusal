"""Post-study refusal scores of the vault evaluation (methodology v2.14 §15c). Patient track, label-free.

Moved from the exploration code (explore/sandbox.py, explore/ideas/cmc.py, lcs.py, single.py; rounds X1 / X2)
unchanged in behaviour; scripts/vault_sandbox_check.py asserts that this module reproduces the sandbox values.

Notation for a query patient Q of base encoder e: d̂ = e's study vote (top-5 patient majority vote, §3a / §5),
r₁ / r₃ = e's study scores (§5), F_x = the weak empirical CDF #{v <= x} / #{v} over the split's archive
leave-one-patient-out (LOPO) values of the same quantity (``archive_cdf``).

- ctrl_r1r3   = ½ [F(r₁) + F(r₃)]                                     single encoder (primary candidate)
- c_r1r3_lcs  = ⅓ [F(r₁) + F(r₃) + F(lcs_soft)]                       single encoder (primary candidate)
    lcs_soft  = [share_1 + share_2 + share_3 + r₃] / 4, share_L = share of the top-5 archive patients retrieved with
                layer L's embeddings (§3b patient similarity, ties to the lowest archive column) that have diagnosis d̂
- cmc         = ½ [F(cmc_soft4) + F(primary score)]                   multi-model (secondary)
    cmc_soft4 = mean over the four encoders of the share of each encoder's own top-5 archive patients with diagnosis
                d̂ (d̂ = the base encoder's vote; the other encoders retrieve the same query against the same archive)
- tc          tile consensus (M7, ``refusal.m7_scores.tile_consensus``), reference only.

Only archive diagnoses, the encoders' similarities and d̂ enter a score; the query's label never does (CLAUDE.md
rule 5). Archive rows are scored leave-one-patient-out, so an archive patient never retrieves itself.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from refusal.m7_scores import tile_consensus
from refusal.retrieval import K, refusal_scores
from refusal.retrieval_patient import search_patients

ROLES = ("archive", "calibration", "test_seen", "test_unseen")
CANDIDATES = ("ctrl_r1r3", "c_r1r3_lcs", "cmc")


VAULT_SEEDS = tuple(range(400, 410))
# every seed used before the vault (hard-coded, so editing a config cannot shrink it): M2b / M4 0-9, M7 development
# 100-109, M7 evaluation 200-209, exploration sandbox 300-309
EARLIER_SEEDS = tuple(range(0, 10)) + tuple(range(100, 110)) + tuple(range(200, 210)) + tuple(range(300, 310))


def assert_new_seeds(seeds, earlier=()) -> None:
    """The vault seeds (400-409) differ from every earlier seed (``EARLIER_SEEDS`` and any listed in ``earlier``)."""
    seeds = [int(s) for s in seeds]
    assert len(set(seeds)) == len(seeds), "repeated vault seed"
    assert tuple(sorted(seeds)) == VAULT_SEEDS, f"vault seeds must be 400-409, got {sorted(seeds)}"
    used = sorted(set(seeds) & ({int(s) for s in earlier} | set(EARLIER_SEEDS)))
    assert not used, f"seeds {used} were used before"


# --- pure functions (unit-tested on hand examples, tests/test_vault_scores.py) --------------------------------------
def archive_cdf(values: np.ndarray, archive_values: np.ndarray) -> np.ndarray:
    """Weak empirical CDF of each value among the archive LOPO values: #{v <= x} / #{v}."""
    a = np.sort(np.asarray(archive_values, dtype=float))
    return np.searchsorted(a, np.asarray(values, dtype=float), side="right") / len(a)


def top_share(top_labels: np.ndarray, vote: np.ndarray) -> np.ndarray:
    """Share of the top-k labels (n, k) equal to ``vote`` (n,), as the sandbox's column-wise mean."""
    top_labels = np.asarray(top_labels)
    return np.mean([top_labels[:, j] == vote for j in range(top_labels.shape[1])], axis=0)


def ctrl_r1r3(f_r1: np.ndarray, f_r3: np.ndarray) -> np.ndarray:
    return (f_r1 + f_r3) / 2


def lcs_soft(layer_shares: list[np.ndarray], r3: np.ndarray) -> np.ndarray:
    """Mean of the intermediate layers' top-5 shares of d̂ and the final layer's (r₃)."""
    return (np.sum(np.stack(layer_shares, axis=1), axis=1) + r3) / (len(layer_shares) + 1)


def c_r1r3_lcs(f_r1: np.ndarray, f_r3: np.ndarray, f_lcs: np.ndarray) -> np.ndarray:
    return (f_r1 + f_r3 + f_lcs) / 3


def cmc_soft4(top_labels_by_encoder: list[np.ndarray], vote: np.ndarray) -> np.ndarray:
    """Mean over the encoders (in a fixed order) of the share of their top-5 labels equal to the base vote."""
    return np.mean([top_share(t, vote) for t in top_labels_by_encoder], axis=0)


def cmc(f_soft4: np.ndarray, f_primary: np.ndarray) -> np.ndarray:
    return (f_soft4 + f_primary) / 2


# --- per-encoder inputs and per-split scoring -----------------------------------------------------------------------
@dataclass
class EncoderData:
    """Split-independent inputs of one encoder; rows / columns = rows of the patient table (sorted patient_id)."""
    name: str
    sim: np.ndarray                                  # (P, P) §3b patient similarity, study embedding
    tile_best: np.ndarray                            # (tiles, P) best cosine of a tile to a patient (TC, §15b)
    starts: np.ndarray
    ends: np.ndarray
    layer_sims: dict[str, np.ndarray] = field(default_factory=dict)   # layer -> (P, P) patient similarity


@dataclass
class SplitRoles:
    idx: dict                                        # role -> patient rows
    hosp: np.ndarray                                 # hospital per patient row
    nomatch: np.ndarray                              # split file's no-match flag per patient row


def split_roles(patients: pd.DataFrame, split: pd.DataFrame, label_names: list[str]) -> SplitRoles:
    """Patient rows of every role, with the leakage assertions of CLAUDE.md rule 1."""
    roles = split.set_index("patient_id")
    role = patients.patient_id.map(roles.role).to_numpy()
    if pd.isna(role).any():
        raise ValueError("patients without a split role")
    idx = {r: np.flatnonzero(role == r) for r in ROLES}
    pid = patients.patient_id.to_numpy()
    hosp = patients.patient_id.map(roles.hospital).to_numpy()
    a = set(pid[idx["archive"]])
    for r in ROLES[1:]:
        assert not a & set(pid[idx[r]]), f"{r} overlaps the archive"
    assert not set(pid[idx["calibration"]]) & set(pid[idx["test_seen"]]), "calibration overlaps the seen test"
    assert not set(pid[idx["test_unseen"]]) & (set(pid[idx["calibration"]]) | set(pid[idx["test_seen"]]))
    assert not set(hosp[idx["test_unseen"]]) & set(hosp[idx["archive"]]), "Group B hospital in the archive"
    assert not set(hosp[idx["test_unseen"]]) & set(hosp[idx["calibration"]]), "Group B hospital in the calibration set"
    nomatch = patients.patient_id.map(roles.is_nomatch).to_numpy().astype(bool)
    lab = patients.label.map({n: i for i, n in enumerate(label_names)}).to_numpy()
    la = set(lab[idx["archive"]])
    for r in ROLES[1:]:
        q = idx[r]
        assert (nomatch[q] == ~np.isin(lab[q], list(la))).all(), f"{r}: no-match flag disagrees with the archive"
    return SplitRoles(idx, hosp, nomatch)


def score_role(e: EncoderData, queries: np.ndarray, arch: np.ndarray, la: np.ndarray, n_labels: int,
               lopo: bool, k: int = K) -> dict[str, np.ndarray]:
    """Retrieval, vote, r1-r3, TC and the layer shares of d̂ for ``queries`` against ``arch`` (one encoder).
    ``lopo``: queries == arch, each patient scored leave-one-patient-out."""
    excl = np.arange(len(arch)) if lopo else None
    if lopo:
        assert np.array_equal(queries, arch)
    res = search_patients(e.sim[np.ix_(queries, arch)], la, n_labels, k=k, exclude=excl)
    top_lab = la[res.top_idx]
    sc = refusal_scores(res.top_sims, top_lab, res.label_max)
    out = {"vote": sc["vote"], "r1": sc["r1"], "r2": sc["r2"], "r3": sc["r3"], "top_idx": res.top_idx,
           "top_sims": res.top_sims, "top_labels": top_lab}
    out["tc"] = tile_consensus(e.tile_best, e.starts, e.ends, queries, arch, la, sc["vote"], excl)
    for name, s in e.layer_sims.items():                  # per-layer retrieval of the same query, same archive
        r = search_patients(s[np.ix_(queries, arch)], la, n_labels, k=k, exclude=excl)
        out[f"lcs_share_{name}"] = (la[r.top_idx] == sc["vote"][:, None]).mean(1)
    return out


def score_split(encs: dict[str, EncoderData], patients: pd.DataFrame, label_names: list[str], sr: SplitRoles,
                k: int = K) -> dict[str, dict[str, dict[str, np.ndarray]]]:
    """{encoder: {role: score_role(...)}} for every role of one split."""
    lab = patients.label.map({n: i for i, n in enumerate(label_names)}).to_numpy()
    arch = sr.idx["archive"]
    la = lab[arch]
    return {n: {r: score_role(e, sr.idx[r], arch, la, len(label_names), lopo=(r == "archive"), k=k) for r in ROLES}
            for n, e in encs.items()}


def add_candidates(base: dict[str, dict[str, dict[str, np.ndarray]]], primary: dict[str, str],
                   layers: dict[str, list[str]], encoder_order: list[str]) -> None:
    """Add lcs_soft, ctrl_r1r3, c_r1r3_lcs, cmc_soft4 and cmc to every encoder's role dicts, in place.
    F = archive LOPO CDF of the same encoder and split. CMC needs all encoders of ``encoder_order``."""
    for e, roles in base.items():
        arch = roles["archive"]
        for r, sc in roles.items():
            # summed in sorted layer-name order, as the sandbox (same value; keeps the floating-point sum identical)
            sc["lcs_soft"] = lcs_soft([sc[f"lcs_share_{L}"] for L in sorted(layers[e])], sc["r3"])
            sc["cmc_soft4"] = cmc_soft4([base[o][r]["top_labels"] for o in encoder_order], sc["vote"])
        for r, sc in roles.items():
            F = {s: archive_cdf(sc[s], arch[s]) for s in ("r1", "r3", "lcs_soft", "cmc_soft4", primary[e])}
            sc["ctrl_r1r3"] = ctrl_r1r3(F["r1"], F["r3"])
            sc["c_r1r3_lcs"] = c_r1r3_lcs(F["r1"], F["r3"], F["lcs_soft"])
            sc["cmc"] = cmc(F["cmc_soft4"], F[primary[e]])
