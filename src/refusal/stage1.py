"""Stage 1 (RQ1): refusal on the seen-site test of one split (methodology §5, §6, §10–§13).

Two tracks (v2.3 §3a), same rules and metrics:
- ``run_split`` (tile track, M2, v2.2): one query = one tile; calibration = one tile per patient.
- ``run_split_patient`` (patient track, M2b, v2.3 main): one query = one patient's tile mosaic; calibration
  = the calibration patients themselves.
Per split: archive search (archive leave-one-patient-out for the label-free grid), refusal scores,
thresholds chosen on the calibration set, and Level-1 / Level-2 / closed-set metrics on the seen-site test
with a patient-level bootstrap. Labels of queries are used only to count errors (calibration) and to
evaluate (test), never inside a score (CLAUDE.md rule 5).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable
from functools import partial

import numpy as np
import pandas as pd
from sklearn.covariance import LedoitWolf
from sklearn.model_selection import GroupKFold

from refusal.metrics import (
    auroc,
    fnir_at_fpir,
    fpr_at_tpr,
    macro_f1,
    risk_coverage,
    select_threshold_handset,
    select_threshold_risk_controlled,
    select_threshold_sgr,
    threshold_grid_from_scores,
)
from refusal.retrieval import refusal_scores, search
from refusal.retrieval_patient import search_patients
from refusal.m7_scores import M7Inputs, candidate_scores


def rules_from_config(t: dict) -> dict:
    """Threshold rules by name (§6). Main: handset, risk_controlled; the rest are sensitivity checks.

    ``alt_coverage_start`` (v2.3: 0.30, the v2.2 start) adds ``risk_controlled_cov<NN>``."""
    c, d = t["min_coverage_start"], t["delta"]
    rules = {
        "handset": partial(select_threshold_handset, delta=d, min_coverage_start=c),
        "risk_controlled": partial(select_threshold_risk_controlled, delta=d, min_coverage_start=c),
        "risk_controlled_nmin": partial(select_threshold_risk_controlled, delta=d, min_coverage_start=0.0),
        "sgr": partial(select_threshold_sgr, delta=d),
        "handset_no_early_stop": partial(select_threshold_handset, delta=d, min_coverage_start=c,
                                         no_early_stop=True),
    }
    if "alt_coverage_start" in t:
        c2 = t["alt_coverage_start"]
        rules[f"risk_controlled_cov{round(100 * c2):02d}"] = partial(select_threshold_risk_controlled, delta=d,
                                                                     min_coverage_start=c2)
    return rules


def select_thresholds(sc_a: dict, sc_c: dict, err_c: np.ndarray, cfg: dict) -> tuple[list[dict], dict]:
    """Every (score, rule, alpha) threshold from calibration data only (§6; CLAUDE.md rule 2).

    The grid comes from the archive leave-one-patient-out scores ``sc_a`` (no labels); ``err_c`` marks
    calibration errors (no-match, or wrong vote). Returns (rows for thresholds.csv, {(s, rule, a): tau})."""
    t = cfg["thresholds"]
    rules = rules_from_config(t)
    thr_rows, taus = [], {}
    for s in cfg["scores"]:
        grid = threshold_grid_from_scores(sc_a[s], n_points=t["grid_points"])
        for rname in t["main_rules"] + t["sensitivity_rules"]:
            for a in t["alphas"]:
                ch = rules[rname](sc_c[s], err_c, grid, alpha=a)
                taus[(s, rname, float(a))] = ch.tau
                thr_rows.append({"score": s, "rule": rname, "alpha": a, "tau": ch.tau, "certified": ch.certified,
                                 "cal_answered": ch.n_answered, "cal_errors": ch.n_errors, "cal_n": len(err_c),
                                 "bound_or_observed": ch.bound, "grid_size": len(grid)})
    return thr_rows, taus


# --- Mahalanobis far-OOD gate (baseline 3; label-free stand-in for ACIR's image-level gate) ---------
def _maha_fit(x: np.ndarray):
    lw = LedoitWolf().fit(x)
    return lw.location_, lw.precision_


def _maha_score(x: np.ndarray, mu: np.ndarray, prec: np.ndarray) -> np.ndarray:
    d = x - mu
    return -np.einsum("ij,ij->i", d @ prec, d)        # confidence: higher = closer to the archive


def maha_scores(archive: np.ndarray, archive_groups: np.ndarray, queries: list[np.ndarray],
                folds: int) -> tuple[np.ndarray, list[np.ndarray]]:
    """(archive scores cross-fitted by patient, query scores from the full-archive fit)."""
    arch = np.empty(len(archive))
    for fit_idx, out_idx in GroupKFold(n_splits=folds).split(archive, groups=archive_groups):
        arch[out_idx] = _maha_score(archive[out_idx], *_maha_fit(archive[fit_idx]))
    mu, prec = _maha_fit(archive)
    return arch, [_maha_score(q, mu, prec) for q in queries]


# --- one split -----------------------------------------------------------------------------------
@dataclass
class SplitResult:
    per_query: pd.DataFrame       # one row per seen-site test query (everything the metrics need)
    thresholds: pd.DataFrame      # one row per (score, rule, alpha)
    point: dict                   # metric key (metric, score, rule, alpha) -> value
    per_query_unseen: pd.DataFrame | None = None   # Stage 2: Group B queries, same archive, same frozen taus
    point_unseen: dict | None = None
    # Stage 3 (v2.5 §9), patient track with unseen=True only: label-free inputs of the repairs
    scores_archive: dict | None = None             # archive leave-one-patient-out scores (threshold grid, §6 step 2)
    scores_cal: dict | None = None                 # Group A calibration queries' scores (Z-norm m_A, σ_A)
    taus: dict | None = None                       # {(score, rule, alpha): tau} frozen on calibration data
    # rescore_unseen(sim_ua, xmean_u) -> per-query table of the Group B queries from a (repaired) Group B x archive
    # patient similarity and mean embeddings, with the same archive, frozen thresholds and columns as Stage 2
    rescore_unseen: Callable[[np.ndarray, np.ndarray], pd.DataFrame] | None = None
    m7_seconds: dict | None = None                 # M7 (v2.10 §15b): seconds per candidate score in this split


def _scores_for(res, arch_labels):
    top_labels = arch_labels[res.top_idx]
    return refusal_scores(res.top_sims, top_labels, res.label_max), top_labels


def taus_from_thresholds(thr: pd.DataFrame) -> dict:
    """{(score, rule, alpha): tau} for one split, from its rows of thresholds.csv."""
    return {(r.score, r.rule, float(r.alpha)): float(r.tau) for r in thr.itertuples()}


def query_metrics(q: pd.DataFrame, taus: dict, cfg: dict, idx: np.ndarray | None = None) -> dict:
    """All Stage 1 test metrics from a per-query table (methodology §12).

    ``q`` has is_nomatch, vote_correct, true_label, top1_label, vote, hospital_archive_share and one
    column per score; ``taus`` maps (score, rule, alpha) -> tau frozen on calibration data. ``idx``
    selects (possibly repeated) rows, e.g. a patient-level bootstrap replicate.
    """
    t = cfg["thresholds"]
    rows = np.arange(len(q)) if idx is None else idx
    nm = q.is_nomatch.to_numpy(bool)[rows]
    ok = q.vote_correct.to_numpy(bool)[rows]
    er = nm | ~ok                                                   # §4: no-match, or wrong vote
    mt = ~nm
    out = {}
    for s in cfg["scores"]:
        v = q[s].to_numpy(float)[rows]
        out[("auroc", s, "", "")] = auroc(v[mt], v[nm])
        out[("fpr_at_95tpr", s, "", "")] = fpr_at_tpr(v[mt], v[nm], cfg["tpr_for_fpr"])
        for f in cfg["fpir"]:
            out[(f"fnir_at_fpir_{f:g}", s, "", "")] = fnir_at_fpir(v[mt], ok[mt], v[nm], f)[0]
        out[("aurc", s, "", "")] = risk_coverage(v, er).aurc
        for rname in t["main_rules"] + t["sensitivity_rules"]:
            for a in t["alphas"]:
                ans = v >= taus[(s, rname, float(a))]
                n_ans = ans.sum()
                key = (s, rname, f"{a:g}")
                out[("risk",) + key] = er[ans].mean() if n_ans else np.nan
                out[("coverage",) + key] = n_ans / len(v)
                out[("n_answered",) + key] = float(n_ans)                  # v2.4: stored test counts
                out[("n_errors_answered",) + key] = float(er[ans].sum())
                out[("false_refusal_rate",) + key] = (~ans[mt]).mean()
                out[("fpir",) + key] = ans[nm].mean()
    out[("risk", "none", "no_refusal", "")] = er.mean()                 # baseline 1: top-5 always answers
    out[("coverage", "none", "no_refusal", "")] = 1.0
    true = q.true_label.to_numpy()[rows]
    out[("top1_macro_f1", "", "", "")] = macro_f1(true[mt], q.top1_label.to_numpy()[rows][mt])
    out[("top5_macro_f1", "", "", "")] = macro_f1(true[mt], q.vote.to_numpy()[rows][mt])
    # M4a: label set = true diagnoses of the match queries (comparable across seen / unseen query sets) + accuracy
    out[("top1_macro_f1_true_labels", "", "", "")] = macro_f1(true[mt], q.top1_label.to_numpy()[rows][mt], "true")
    out[("top5_macro_f1_true_labels", "", "", "")] = macro_f1(true[mt], q.vote.to_numpy()[rows][mt], "true")
    out[("top5_accuracy", "", "", "")] = float(ok[mt].mean())
    out[("nomatch_share", "", "", "")] = nm.mean()
    out[("n_queries", "", "", "")] = float(len(rows))
    out[("n_nomatch", "", "", "")] = float(nm.sum())
    hs = q.hospital_archive_share.to_numpy(float)[rows]
    out[("hospital_only_auroc", "hospital_share", "", "")] = auroc(hs[mt], hs[nm])
    return out


def run_split(x: np.ndarray, tiles: pd.DataFrame, split: pd.DataFrame, cfg: dict,
              label_names: list[str]) -> SplitResult:
    """``x``: L2-normalised features aligned with ``tiles`` (tile_id, patient_id, label)."""
    roles = split.set_index("patient_id")
    role = tiles.patient_id.map(roles.role).to_numpy()
    if pd.isna(role).any():
        raise ValueError("tiles without a split role")
    lab = tiles.label.map({n: i for i, n in enumerate(label_names)}).to_numpy()
    pat = pd.factorize(tiles.patient_id)[0]
    arch = np.flatnonzero(role == "archive")
    test = np.flatnonzero(role == "test_seen")
    pos = pd.Series(np.arange(len(tiles)), index=tiles.tile_id)
    cal = pos.loc[split.loc[split.role == "calibration", "cal_tile_id"]].to_numpy()
    assert set(pat[cal]).isdisjoint(pat[arch]) and set(pat[test]).isdisjoint(pat[arch])  # CLAUDE.md rule 1
    assert set(pat[cal]).isdisjoint(pat[test])
    nomatch = tiles.patient_id.map(roles.is_nomatch).to_numpy().astype(bool)
    # no-match queries really have no case of their diagnosis in the archive (guards hand-edited splits)
    assert set(lab[arch]).isdisjoint(lab[cal][nomatch[cal]]) and set(lab[arch]).isdisjoint(lab[test][nomatch[test]])
    L = len(label_names)
    xa, la, pa = x[arch], lab[arch], pat[arch]

    res_a = search(xa, la, pa, xa, pa, L, k=cfg["k"])               # archive LOPO -> grid
    res_c = search(xa, la, pa, x[cal], None, L, k=cfg["k"])
    res_t = search(xa, la, pa, x[test], None, L, k=cfg["k"])
    sc_a, _ = _scores_for(res_a, la)
    sc_c, _ = _scores_for(res_c, la)
    sc_t, top_t = _scores_for(res_t, la)
    m_a, (m_c, m_t) = maha_scores(xa, pa, [x[cal], x[test]], cfg["maha"]["archive_folds"])
    sc_a["maha"], sc_c["maha"], sc_t["maha"] = m_a, m_c, m_t

    err_c = nomatch[cal] | (sc_c["vote"] != lab[cal])               # §4: wrong vote or no-match

    # thresholds on calibration data only (§6)
    t = cfg["thresholds"]
    thr_rows, taus = select_thresholds(sc_a, sc_c, err_c, cfg)

    # per-query file (one row per seen-site test query); scores at full precision
    hosp = tiles.patient_id.map(roles.hospital).to_numpy()
    arch_share = pd.Series(hosp[arch]).value_counts(normalize=True)   # hospital-only predictor (plausibility)
    q = tiles.iloc[test]
    arch_ids = tiles.tile_id.to_numpy()[arch]
    names = np.array(label_names)
    per = pd.DataFrame({
        "tile_id": q.tile_id.to_numpy(), "patient_id": q.patient_id.to_numpy(), "hospital": hosp[test],
        "true_label": q.label.to_numpy(), "is_nomatch": nomatch[test],
        "vote": names[sc_t["vote"]], "vote_correct": sc_t["vote"] == lab[test], "top1_label": names[top_t[:, 0]],
        "hospital_archive_share": pd.Series(hosp[test]).map(arch_share).fillna(0.0).to_numpy(),
    })
    for j in range(cfg["k"]):
        per[f"top{j + 1}_tile"] = arch_ids[res_t.top_idx[:, j]]
        per[f"top{j + 1}_label"] = names[top_t[:, j]]
        per[f"top{j + 1}_sim"] = np.round(res_t.top_sims[:, j], 6)
    for s in cfg["scores"]:
        per[s] = sc_t[s]
    for (s, rname, a), tau in taus.items():
        if rname in t["main_rules"]:
            per[f"answer_{s}_{rname}_{a:g}"] = (sc_t[s] >= tau).astype(np.int8)
    return SplitResult(per, pd.DataFrame(thr_rows), query_metrics(per, taus, cfg))


def run_split_patient(sim: np.ndarray, xmean: np.ndarray, patients: pd.DataFrame, split: pd.DataFrame,
                      cfg: dict, label_names: list[str], unseen: bool = False,
                      m7: M7Inputs | None = None) -> SplitResult:
    """Patient track (v2.3 §3a): one query = one patient's tile mosaic.

    ``sim``: (P, P) patient similarity from ``refusal.retrieval_patient.patient_similarity``, rows / columns
    aligned with ``patients`` (patient_id, label); ``xmean``: (P, d) mean tile embedding per patient (for the
    Mahalanobis gate). Calibration = the calibration patients (one query per patient, §6).
    ``unseen`` (Stage 2, §8 / §10): also score every Group B patient (role test_unseen) against the same
    archive with the same frozen thresholds; nothing is refitted (CLAUDE.md rule 2).
    ``m7`` (M7, v2.10 §15b): also compute the candidate scores tc / r4 / cn (``refusal.m7_scores``) for the archive
    (leave-one-patient-out, threshold grid), calibration, seen-site and Group B queries; r1-r3 are unchanged.
    """
    roles = split.set_index("patient_id")
    role = patients.patient_id.map(roles.role).to_numpy()
    if pd.isna(role).any():
        raise ValueError("patients without a split role")
    lab = patients.label.map({n: i for i, n in enumerate(label_names)}).to_numpy()
    arch = np.flatnonzero(role == "archive")
    cal = np.flatnonzero(role == "calibration")
    test = np.flatnonzero(role == "test_seen")
    uns = np.flatnonzero(role == "test_unseen") if unseen else np.array([], dtype=int)
    assert patients.patient_id.is_unique
    pid = patients.patient_id.to_numpy()
    pid_split = split.patient_id.to_numpy()
    assert set(pid[arch]) == set(pid_split[split.role.to_numpy() == "archive"])           # rule 1: roles as in the split
    assert not (set(pid[arch]) & set(pid[cal])) and not (set(pid[arch]) & set(pid[test]))
    assert not (set(pid[cal]) & set(pid[test]))
    assert not (set(pid[uns]) & (set(pid[arch]) | set(pid[cal]) | set(pid[test])))
    nomatch = patients.patient_id.map(roles.is_nomatch).to_numpy().astype(bool)
    assert set(lab[arch]).isdisjoint(lab[cal][nomatch[cal]]) and set(lab[arch]).isdisjoint(lab[test][nomatch[test]])
    L = len(label_names)
    la = lab[arch]

    res_a = search_patients(sim[np.ix_(arch, arch)], la, L, k=cfg["k"], exclude=np.arange(len(arch)))  # LOPO grid
    assert not np.any(pid[arch][res_a.top_idx] == pid[arch][:, None]), "an archive patient retrieved itself"
    res_c = search_patients(sim[np.ix_(cal, arch)], la, L, k=cfg["k"])
    res_t = search_patients(sim[np.ix_(test, arch)], la, L, k=cfg["k"])
    sc_a, _ = _scores_for(res_a, la)
    sc_c, _ = _scores_for(res_c, la)
    sc_t, top_t = _scores_for(res_t, la)
    m_a, (m_c, m_t, m_u) = maha_scores(xmean[arch], np.arange(len(arch)), [xmean[cal], xmean[test], xmean[uns]],
                                       cfg["maha"]["archive_folds"])
    sc_a["maha"], sc_c["maha"], sc_t["maha"] = m_a, m_c, m_t
    hosp = patients.patient_id.map(roles.hospital).to_numpy()
    m7_sec: dict[str, float] = {}

    def add_m7(sc: dict, q: np.ndarray, lopo: bool = False) -> None:   # M7 candidates (v2.10 §15b), label-free
        new, sec = candidate_scores(m7, sim, q, arch, la, hosp[arch], sc["vote"], sc["r1"], sc_a["r1"],
                                    k=cfg["k"], lopo=lopo)
        sc.update(new)
        for s, v in sec.items():
            m7_sec[s] = m7_sec.get(s, 0.0) + v

    if m7 is not None:
        assert m7.tile_best.shape[1] == len(patients) == len(m7.starts), "M7 inputs not aligned with the patients"
        add_m7(sc_a, arch, lopo=True)
        add_m7(sc_c, cal)
        add_m7(sc_t, test)

    err_c = nomatch[cal] | (sc_c["vote"] != lab[cal])               # §4: wrong vote or no-match
    t = cfg["thresholds"]
    thr_rows, taus = select_thresholds(sc_a, sc_c, err_c, cfg)

    arch_share = pd.Series(hosp[arch]).value_counts(normalize=True)   # hospital-only predictor (plausibility)
    arch_ids = patients.patient_id.to_numpy()[arch]
    names = np.array(label_names)

    def table(q, res, sc, top):
        per = pd.DataFrame({
            "patient_id": pid[q], "hospital": hosp[q],
            "true_label": names[lab[q]], "is_nomatch": nomatch[q],
            "vote": names[sc["vote"]], "vote_correct": sc["vote"] == lab[q], "top1_label": names[top[:, 0]],
            "hospital_archive_share": pd.Series(hosp[q]).map(arch_share).fillna(0.0).to_numpy(),
        })
        for j in range(cfg["k"]):
            per[f"top{j + 1}_patient"] = arch_ids[res.top_idx[:, j]]
            per[f"top{j + 1}_label"] = names[top[:, j]]
            per[f"top{j + 1}_sim"] = np.round(res.top_sims[:, j], 6)
        for s in cfg["scores"]:
            per[s] = sc[s]
        for (s, rname, a), tau in taus.items():
            if rname in t["main_rules"]:
                per[f"answer_{s}_{rname}_{a:g}"] = (sc[s] >= tau).astype(np.int8)
        return per

    per = table(test, res_t, sc_t, top_t)
    out = SplitResult(per, pd.DataFrame(thr_rows), query_metrics(per, taus, cfg))
    if unseen:
        # Group B: match iff the diagnosis is in this split's archive (§7, §8)
        assert (nomatch[uns] == ~np.isin(lab[uns], la)).all(), "Group B no-match flag disagrees with the archive"
        assert not set(hosp[uns]) & set(hosp[arch]), "Group B hospital in the archive"
        res_u = search_patients(sim[np.ix_(uns, arch)], la, L, k=cfg["k"])
        sc_u, top_u = _scores_for(res_u, la)
        sc_u["maha"] = m_u
        if m7 is not None:
            add_m7(sc_u, uns)
        out.per_query_unseen = table(uns, res_u, sc_u, top_u)
        out.point_unseen = query_metrics(out.per_query_unseen, taus, cfg)
        out.scores_archive, out.scores_cal, out.taus = sc_a, sc_c, taus
        mu, prec = _maha_fit(xmean[arch])                             # the full-archive fit used for m_u above

        def rescore(sim_ua: np.ndarray, xmean_u: np.ndarray) -> pd.DataFrame:
            assert sim_ua.shape == (len(uns), len(arch)) and xmean_u.shape[0] == len(uns)
            r = search_patients(sim_ua, la, L, k=cfg["k"])
            sc, top = _scores_for(r, la)
            sc["maha"] = _maha_score(xmean_u, mu, prec)
            return table(uns, r, sc, top)
        out.rescore_unseen = rescore if m7 is None else None        # Stage 3 repairs are not part of M7
    out.m7_seconds = m7_sec if m7 is not None else None
    return out


def poisson_patient_counts(patient_ids: np.ndarray, n_boot: int, seed: int) -> pd.DataFrame:
    """Patient-level bootstrap weights (v2.2 §13): one Poisson(1) count per patient and replicate.

    The same count is used for a patient in every split, so replicates are shared across seeds
    (test sets of different seeds overlap in patients) and paired across scores.
    """
    ids = np.sort(np.unique(patient_ids))
    rng = np.random.default_rng(seed)
    return pd.DataFrame(rng.poisson(1.0, size=(n_boot, len(ids))), columns=ids)


def bootstrap_rows(counts: np.ndarray) -> np.ndarray:
    """Row indices of one replicate: each row (tile) repeated by its patient's count."""
    return np.repeat(np.arange(len(counts)), counts)
