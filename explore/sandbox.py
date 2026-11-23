"""EXPLORATION sandbox core (docs/exploration.md) - NOT part of the study.

Shared pieces of every X1 idea:
- seed guards: sandbox seeds 300-309 only; vault seeds 400-409 and the study's seeds are never drawn or read as data;
- ``patient_inputs``: features, patient table, patient similarity and tile x patient matrix for one encoder
  (the same objects as scripts/run_m7.py);
- ``score_set``: retrieval + r1/r2/r3 + TC/r4/CN for a set of query patients against an archive (the study's code in
  ``refusal.*``, imported read-only);
- the base tables (one per encoder and split, ``explore/results/base/``): every role of the split scored once, plus
  the archive-internal simulation rows used by LRJ;
- ``yardstick``: the shared measures of docs/exploration.md rule 5 for any score.

Labels of queries are used only for errors / evaluation columns and are never an input of a score (CLAUDE.md rule 5).
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.m7_scores import M7Inputs, candidate_scores, tile_patient_best
from refusal.metrics import auroc, risk_coverage, select_threshold_risk_controlled, threshold_grid_from_scores
from refusal.retrieval import l2_normalise, refusal_scores
from refusal.retrieval_patient import patient_mean_embeddings, patient_similarity, search_patients

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"
SANDBOX_SEEDS = tuple(range(300, 310))
VAULT_SEEDS = tuple(range(400, 410))
STUDY_SEEDS = tuple(range(0, 10)) + tuple(range(100, 110)) + tuple(range(200, 210))
LEVELS = ("far", "near", "very_near")
ENCODERS = ("conch_v15", "resnet50", "uni2_h", "virchow2")
PRIMARY = {"conch_v15": "r1", "resnet50": "r3", "uni2_h": "r1", "virchow2": "r3"}   # configs/m4b_stage3.yaml
BASE_SCORES = ("r1", "r2", "r3", "tc", "r4", "cn")
TITLE = "EXPLORATION — not a study result"
K = 5


def assert_sandbox_seeds(seeds) -> None:
    """docs/exploration.md rule 2: only seeds 300-309; vault seeds 400-409 are never drawn."""
    seeds = [int(s) for s in seeds]
    vault = sorted(set(seeds) & set(VAULT_SEEDS))
    assert not vault, f"VAULT seeds {vault} must never be drawn during exploration"
    study = sorted(set(seeds) & set(STUDY_SEEDS))
    assert not study, f"study seeds {study} are not used in the sandbox"
    assert set(seeds) <= set(SANDBOX_SEEDS), f"seeds {sorted(set(seeds) - set(SANDBOX_SEEDS))} are not sandbox seeds"


def split_names(levels=LEVELS, seeds=SANDBOX_SEEDS) -> list[str]:
    assert_sandbox_seeds(seeds)
    return [f"{lv}_seed{s}" for lv in levels for s in seeds]


def seed_of(name: str) -> int:
    s = int(name.rsplit("_seed", 1)[1])
    assert_sandbox_seeds([s])
    return s


def load_split(name: str) -> pd.DataFrame:
    seed_of(name)
    return pd.read_csv(RESULTS / "splits" / f"{name}.csv", dtype={"cal_tile_id": str})


def git_state() -> dict:
    """Commit of the repo and whether explore/ or src/ has uncommitted changes (recorded with every output)."""
    try:
        c = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        d = subprocess.run(["git", "status", "--porcelain", "--", "explore", "src"], capture_output=True, text=True,
                           check=True).stdout.strip()
        return {"commit": c, "dirty_explore_or_src": bool(d)}
    except Exception:                                                    # noqa: BLE001 - no git in some containers
        return {"commit": None, "dirty_explore_or_src": None}


def write_run(path: Path, info: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({**info, **git_state(), "title": TITLE}, indent=2, default=str), encoding="utf-8")


# --- encoder inputs ------------------------------------------------------------------------------
@dataclass
class EncoderInputs:
    encoder: str
    patients: pd.DataFrame          # patient_id, label (sorted by patient_id)
    label_names: list[str]
    sim: np.ndarray                 # (P, P) patient similarity (§3b)
    xmean: np.ndarray               # (P, d) mean tile embedding
    m7: M7Inputs                    # tile x patient best-match matrix (TC)
    codes: np.ndarray               # patient code per tile (meta order)
    meta: pd.DataFrame              # tile metadata, sorted by tile_id


def load_meta(data_config: str = "configs/data_pathorob.yaml") -> pd.DataFrame:
    from refusal.data.pathorob import load_tile_metadata
    data_cfg = yaml.safe_load(Path(data_config).read_text(encoding="utf-8"))
    meta = load_tile_metadata(data_cfg["root"], "tcga")
    return meta.sort_values("tile_id", kind="mergesort").reset_index(drop=True)


def patient_table(meta: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    patients = meta.drop_duplicates("patient_id")[["patient_id", "label"]].sort_values(
        "patient_id", kind="mergesort").reset_index(drop=True)
    codes = meta.patient_id.map(pd.Series(np.arange(len(patients)), index=patients.patient_id)).to_numpy()
    return patients, codes


def encoder_inputs(encoder: str, meta: pd.DataFrame, x: np.ndarray | None = None, block: int = 32) -> EncoderInputs:
    """Same objects as scripts/run_m7.py. ``x``: optional tile features aligned with ``meta`` (else the cached ones)."""
    from refusal.features import FeatureStore
    if x is None:
        ids, x = FeatureStore("features", encoder, "tcga").load(meta.tile_id.tolist())
        assert ids == meta.tile_id.tolist()
    x = l2_normalise(x)
    patients, codes = patient_table(meta)
    sim = patient_similarity(x, codes, block_patients=block)
    xmean = patient_mean_embeddings(x, codes)
    m7 = M7Inputs(*tile_patient_best(x, codes, block_patients=block))
    return EncoderInputs(encoder, patients, sorted(meta.label.unique()), sim, xmean, m7, codes, meta)


# --- scoring one query set -----------------------------------------------------------------------
def score_set(e: EncoderInputs, queries: np.ndarray, arch: np.ndarray, hosp: np.ndarray, lopo: bool = False,
              s1_archive: np.ndarray | None = None) -> tuple[pd.DataFrame, np.ndarray]:
    """Retrieval, vote, r1-r3 and TC / r4 / CN for ``queries`` (patient rows) against ``arch`` (patient rows).

    ``lopo``: queries == arch, each scored leave-one-patient-out (threshold grid). ``s1_archive``: the archive's LOPO
    r1 values (CN reference); computed here when ``lopo``. ``hosp``: hospital per patient row. No query label is read.
    Returns (table, archive LOPO r1 values used as the CN reference).
    """
    lab = e.patients.label.map({n: i for i, n in enumerate(e.label_names)}).to_numpy()
    la = lab[arch]
    excl = np.arange(len(arch)) if lopo else None
    res = search_patients(e.sim[np.ix_(queries, arch)], la, len(e.label_names), k=K, exclude=excl)
    top_lab = la[res.top_idx]
    sc = refusal_scores(res.top_sims, top_lab, res.label_max)
    if lopo:
        assert np.array_equal(queries, arch)
        s1_archive = sc["r1"]
    m7s, _ = candidate_scores(e.m7, e.sim, queries, arch, la, hosp[arch], sc["vote"], sc["r1"], s1_archive,
                              k=K, lopo=lopo)
    names = np.array(e.label_names)
    pid = e.patients.patient_id.to_numpy()
    out = pd.DataFrame({"patient_id": pid[queries], "vote": names[sc["vote"]]})
    for j in range(K):
        out[f"top{j + 1}_label"] = names[top_lab[:, j]]
        out[f"top{j + 1}_sim"] = res.top_sims[:, j].astype(np.float64)
        out[f"top{j + 1}_hosp"] = hosp[arch][res.top_idx[:, j]]
    for s in ("r1", "r2", "r3"):
        out[s] = sc[s]
    for s in ("tc", "r4", "cn"):
        out[s] = m7s[s]
    return out, s1_archive


def split_rows(e: EncoderInputs, split: pd.DataFrame) -> dict:
    roles = split.set_index("patient_id")
    role = e.patients.patient_id.map(roles.role).to_numpy()
    assert not pd.isna(role).any(), "patients without a split role"
    hosp = e.patients.patient_id.map(roles.hospital).to_numpy()
    idx = {r: np.flatnonzero(role == r) for r in ("archive", "calibration", "test_seen", "test_unseen")}
    pid = e.patients.patient_id.to_numpy()
    a = set(pid[idx["archive"]])                                          # CLAUDE.md rule 1
    for r in ("calibration", "test_seen", "test_unseen"):
        assert not a & set(pid[idx[r]]), f"{r} overlaps the archive"
    assert not set(pid[idx["calibration"]]) & set(pid[idx["test_seen"]])
    assert not set(hosp[idx["test_unseen"]]) & set(hosp[idx["archive"]]), "Group B hospital in the archive"
    return {"idx": idx, "hosp": hosp, "roles": roles}


def base_table(e: EncoderInputs, split: pd.DataFrame, simulate: bool = True) -> pd.DataFrame:
    """Every role of one split scored once (archive LOPO, calibration, seen test, Group B), plus, with ``simulate``,
    the archive-internal hidden-diagnosis rows used by LRJ (role ``sim_hidden``): each archive diagnosis d in turn is
    removed from the archive and its archive patients are queried against the rest (all no-match by construction).
    Evaluation columns (true_label, is_nomatch, err) are added after scoring and are never a score input."""
    sr = split_rows(e, split)
    idx, hosp, roles = sr["idx"], sr["hosp"], sr["roles"]
    arch = idx["archive"]
    parts = []
    a, s1a = score_set(e, arch, arch, hosp, lopo=True)
    parts.append(a.assign(role="archive", hidden=""))
    for r in ("calibration", "test_seen", "test_unseen"):
        parts.append(score_set(e, idx[r], arch, hosp, s1_archive=s1a)[0].assign(role=r, hidden=""))
    if simulate:
        la = e.patients.label.to_numpy()[arch]
        for d in sorted(set(la)):
            keep = arch[la != d]
            q = arch[la == d]
            if len(np.unique(hosp[keep])) < K:                           # r4 needs 5 hospitals
                continue
            _, s1k = score_set(e, keep, keep, hosp, lopo=True)          # CN reference of the reduced archive
            parts.append(score_set(e, q, keep, hosp, s1_archive=s1k)[0].assign(role="sim_hidden", hidden=d))
    t = pd.concat(parts, ignore_index=True)
    lab = e.patients.set_index("patient_id").label
    t["hospital"] = t.patient_id.map(roles.hospital)
    t["true_label"] = t.patient_id.map(lab)                              # evaluation only
    arch_labels = set(e.patients.label.to_numpy()[arch])
    nm = ~t.true_label.isin(arch_labels)
    nm[t.role == "sim_hidden"] = True                                    # its diagnosis is removed from that archive
    t["is_nomatch"] = nm.to_numpy()
    t["err"] = (t.is_nomatch | (t.vote != t.true_label)).astype(int)     # §4: no-match, or wrong vote
    flag = t.patient_id.map(roles.is_nomatch).astype(bool)
    q = t.role.isin(["calibration", "test_seen", "test_unseen"])
    assert (t.is_nomatch[q] == flag[q]).all(), "no-match flag disagrees with the split file"
    return t


def base_path(encoder: str, name: str) -> Path:
    return RESULTS / "base" / encoder / f"{name}.csv.gz"


def load_base(encoder: str, name: str) -> pd.DataFrame:
    seed_of(name)
    return pd.read_csv(base_path(encoder, name), keep_default_na=False, na_values=[""])


# --- yardstick (docs/exploration.md rule 5) -------------------------------------------------------
ALPHAS = (0.10, 0.20)
DELTA, COV_START, GRID = 0.05, 0.10, 100                                 # §6, v2.3 patient track


def evaluate_split(t: pd.DataFrame, score: str | pd.Series) -> list[dict]:
    """Measures of one score on one split (a base table ``t`` with a column ``score`` or a Series aligned with t).

    Grid from archive LOPO values (label-free), risk-controlled threshold on the Group A calibration set (§6, 10%
    start), frozen for seen (Group A test) and unseen (Group B) queries. The vote and errors are the base encoder's."""
    v = t[score] if isinstance(score, str) else score
    v = np.asarray(v, dtype=float)
    role = t.role.to_numpy()
    err = t.err.to_numpy(bool)
    nm = t.is_nomatch.to_numpy(bool)
    grid = threshold_grid_from_scores(v[role == "archive"], n_points=GRID)
    c = role == "calibration"
    rows = []
    for site, r in (("seen", "test_seen"), ("unseen", "test_unseen")):
        m = role == r
        vs, es, ns = v[m], err[m], nm[m]
        row = {"site": site, "n": int(m.sum()),
               "auroc": auroc(vs[~ns], vs[ns]) if ns.any() and (~ns).any() else np.nan,
               "aurc": risk_coverage(vs, es).aurc}
        for a in ALPHAS:
            ch = select_threshold_risk_controlled(v[c], err[c], grid, alpha=a, delta=DELTA, min_coverage_start=COV_START)
            ans = vs >= ch.tau
            risk = es[ans].mean() if ans.any() else np.nan
            tag = f"{round(a * 100)}"
            row[f"certified_{tag}"] = bool(ch.certified)
            row[f"coverage_{tag}"] = float(ans.mean())
            row[f"risk_{tag}"] = risk
            # unseen sites: certified AND >= 1 Group B query answered with risk <= alpha (M7 decision C1)
            row[f"counted_{tag}"] = bool(ch.certified and (site == "seen" or (ans.any() and risk <= a)))
        rows.append(row)
    return rows


def yardstick(per_split: pd.DataFrame) -> pd.DataFrame:
    """Aggregate ``evaluate_split`` rows (columns encoder, score, level, seed, site, ...) over seeds."""
    g = per_split.groupby(["encoder", "score", "level", "site"], sort=False)
    out = g.agg(auroc=("auroc", "mean"), aurc=("aurc", "mean"),
                certified_10=("counted_10", "sum"), coverage_10=("coverage_10", "mean"),
                certified_20=("counted_20", "sum"), coverage_20=("coverage_20", "mean"),
                seeds=("seed", "nunique")).reset_index()
    return out


def compare(per_split: pd.DataFrame, candidate: str, references: dict[str, str]) -> pd.DataFrame:
    """Paired per-seed differences candidate - reference (ΔAURC, ΔAUROC, seeds with lower AURC) per encoder, level and
    site. ``references``: encoder -> reference score name (e.g. PRIMARY or {enc: "tc"})."""
    rows = []
    for (enc, lv, site), d in per_split.groupby(["encoder", "level", "site"], sort=False):
        ref = references[enc]
        a = d[d.score == candidate].set_index("seed")
        b = d[d.score == ref].set_index("seed")
        if a.empty or b.empty:
            continue
        s = a.index.intersection(b.index)
        da = a.loc[s, "aurc"] - b.loc[s, "aurc"]
        rows.append({"encoder": enc, "level": lv, "site": site, "candidate": candidate, "reference": ref,
                     "d_aurc": da.mean(), "seeds_lower_aurc": int((da < 0).sum()), "seeds": len(s),
                     "d_auroc": (a.loc[s, "auroc"] - b.loc[s, "auroc"]).mean(),
                     "cert10_cand": int(a.loc[s, "counted_10"].sum()), "cert10_ref": int(b.loc[s, "counted_10"].sum()),
                     "cert20_cand": int(a.loc[s, "counted_20"].sum()), "cert20_ref": int(b.loc[s, "counted_20"].sum()),
                     "cov10_cand": a.loc[s, "coverage_10"].mean(), "cov10_ref": b.loc[s, "coverage_10"].mean()})
    return pd.DataFrame(rows)


def evaluate_scores(tables: dict[tuple[str, str], pd.DataFrame], scores: dict[str, callable]) -> pd.DataFrame:
    """``tables``: (encoder, split) -> base table (optionally with extra columns); ``scores``: name -> f(table,
    encoder) returning a Series aligned with the table (or None to skip). Returns one row per encoder, score,
    split and site."""
    rows = []
    for (enc, name), t in tables.items():
        level, seed = name.rsplit("_seed", 1)
        for sname, f in scores.items():
            v = f(t, enc)
            if v is None:
                continue
            for r in evaluate_split(t, v):
                rows.append({"encoder": enc, "score": sname, "level": level, "seed": int(seed), **r})
    return pd.DataFrame(rows)


def yardstick_scores() -> dict[str, callable]:
    """The references every idea is compared with: each encoder's primary score and tile consensus (rule 5), plus a
    cheap control found in X1 (SST, LOG #23): ctrl_r1r3 = mean of the archive CDFs of r1 and r3 (no extra model)."""
    return {"primary": lambda t, enc: t[PRIMARY[enc]], "tc": lambda t, enc: t["tc"],
            "ctrl_r1r3": lambda t, enc: (archive_cdf(t, t.r1) + archive_cdf(t, t.r3)) / 2}


# --- helpers shared by the ideas ---------------------------------------------------------------------
def aligned(tables: dict[tuple[str, str], pd.DataFrame], name: str) -> dict[str, pd.DataFrame]:
    """The four encoders' base tables of one split, asserted row-aligned (same role, patient, hidden diagnosis)."""
    ts = {e: tables[(e, name)] for e in ENCODERS if (e, name) in tables}
    ref = next(iter(ts.values()))
    for e, t in ts.items():
        for c in ("role", "patient_id", "hidden"):
            assert (t[c].fillna("").to_numpy() == ref[c].fillna("").to_numpy()).all(), f"{e} {name}: rows differ in {c}"
    return ts


def archive_cdf(t: pd.DataFrame, values: pd.Series | np.ndarray) -> np.ndarray:
    """Weak empirical CDF of each row's value among the archive LOPO rows' values (label-free; §6 grid source)."""
    v = np.asarray(values, dtype=float)
    a = np.sort(v[t.role.to_numpy() == "archive"])
    return np.searchsorted(a, v, side="right") / len(a)
