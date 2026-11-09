"""Leave-diagnosis-out splits with seen / unseen hospitals (methodology §6 "Calibration set", §7, §8, §13; v2.2).

One split = (seed, difficulty level). Steps:
1. Group B (unseen) hospitals: shuffled non-broker hospitals are added one at a time while every
   diagnosis contributed by Group B keeps >= ``min_a_patients`` patients in Group A (§8 rule), until
   Group B holds >= ``b_patient_share`` of the patients. Group B depends on the seed only, so the
   difficulty levels of one seed share it.
2. Held-out diagnoses (§7): removed from the archive entirely; their Group A patients become
   no-match queries (calibration / seen-site test), their Group B patients cross-site no-match queries.
   - far: whole organs are held out (no diagnosis of that organ stays).
   - very_near: single diagnoses of a sibling group, keeping >= 1 sibling in the archive.
3. Group A patients of the remaining diagnoses -> archive / calibration / seen-site test, stratified by
   (hospital, diagnosis); held-out Group A patients -> calibration / seen-site test.
4. Calibration uses one random tile per patient (v2.2).

Every split is checked by ``check_split`` (CLAUDE.md rule 1).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

ROLES = ("archive", "calibration", "test_seen", "test_unseen")
LEVELS = ("far", "very_near")


@dataclass
class SplitSpec:
    seed: int
    level: str
    group_b: list[str]
    group_b_eligible: list[str]
    held_out: list[str]
    patients: pd.DataFrame          # patient_id, hospital, broker, label, organ, group, role, is_nomatch, cal_tile_id
    info: dict = field(default_factory=dict)


def patient_table(meta: pd.DataFrame, hospitals: dict, diagnoses: dict) -> pd.DataFrame:
    """One row per patient with canonical hospital, broker flag, diagnosis and organ.

    ``meta`` are PathoROB tile rows (tile_id, patient_id, centre, label). A patient must have a single
    hospital and diagnosis; otherwise splitting by patient would not be well defined.
    """
    unknown = set(meta.centre) - set(hospitals)
    if unknown:
        raise ValueError(f"centres missing from the hospital map: {sorted(unknown)}")
    unknown = set(meta.label) - set(diagnoses)
    if unknown:
        raise ValueError(f"diagnoses missing from the diagnosis map: {sorted(unknown)}")
    m = meta.assign(hospital=meta.centre.map(lambda c: hospitals[c]["hospital"]),
                    broker=meta.centre.map(lambda c: bool(hospitals[c]["broker"])))
    per = m.groupby("patient_id").agg(hospital=("hospital", "nunique"), label=("label", "nunique"))
    bad = per[(per.hospital > 1) | (per.label > 1)]
    if len(bad):
        raise ValueError(f"patients with several hospitals or diagnoses: {bad.index.tolist()[:5]}")
    p = m.drop_duplicates("patient_id")[["patient_id", "hospital", "broker", "label"]].copy()
    p["organ"] = p.label.map(lambda d: diagnoses[d]["organ"])
    return p.sort_values("patient_id", kind="mergesort").reset_index(drop=True)


def _b_rule_ok(p: pd.DataFrame, group_b: set[str], min_a_patients: int) -> bool:
    """§8: every diagnosis contributed by Group B has >= min_a_patients patients in Group A."""
    in_b = p.hospital.isin(group_b)
    a_counts = p[~in_b].groupby("label").size()
    return all(a_counts.get(d, 0) >= min_a_patients for d in p[in_b].label.unique())


def choose_group_b(p: pd.DataFrame, rng: np.random.Generator, b_patient_share: float,
                   min_a_patients: int) -> tuple[list[str], list[str]]:
    """(chosen, eligible) Group B hospitals. Eligible = non-broker and passes the §8 rule on its own."""
    hosp = sorted(p.loc[~p.broker, "hospital"].unique())
    eligible = [h for h in hosp if _b_rule_ok(p, {h}, min_a_patients)]
    chosen: set[str] = set()
    target = b_patient_share * len(p)
    for h in rng.permutation(eligible):
        if p.hospital.isin(chosen).sum() >= target:
            break
        if _b_rule_ok(p, chosen | {h}, min_a_patients):
            chosen.add(str(h))
    return sorted(chosen), eligible


def choose_held_out(p_a: pd.DataFrame, level: str, rng: np.random.Generator, share_window: tuple[float, float],
                    sibling_groups: dict[str, list[str]]) -> list[str]:
    """Held-out diagnoses for one difficulty level (§7).

    Units are drawn in random order; a unit is added only if the held-out Group A patients stay
    <= share_window[1] of Group A, and drawing stops once they reach share_window[0].
    - far: a unit is a whole organ (all its diagnoses); >= 2 organs stay in the archive.
    - very_near: a unit is one diagnosis of a sibling group; >= 1 sibling of it stays in the archive.
    """
    lo, hi = share_window
    counts = p_a.groupby("label").size()
    n_a = len(p_a)
    held: list[str] = []

    def share(extra):
        return counts.reindex(held + extra).fillna(0).sum() / n_a

    if level == "far":
        organs = sorted(p_a.organ.unique())
        organ_dx = {o: sorted(p_a.loc[p_a.organ == o, "label"].unique()) for o in organs}
        n_held_organs = 0
        for organ in rng.permutation(organs):
            if share([]) >= lo:
                break
            if len(organs) - n_held_organs - 1 < 2 or share(organ_dx[organ]) > hi:
                continue
            held += organ_dx[organ]
            n_held_organs += 1
    elif level == "very_near":
        cands = sorted(d for g in sibling_groups.values() for d in g if d in counts.index)
        for d in rng.permutation(cands):
            if share([]) >= lo:
                break
            group = next(g for g in sibling_groups.values() if d in g)
            staying = [x for x in group if x in counts.index and x not in held and x != d]
            if staying and share([str(d)]) <= hi:
                held.append(str(d))
    else:
        raise ValueError(f"unknown difficulty level {level!r} (supported: {LEVELS})")
    return sorted(held)


def _stratified_roles(p: pd.DataFrame, shares: dict[str, float], rng: np.random.Generator) -> pd.Series:
    """Assign roles within each (hospital, label) stratum by largest remainder; whole patients only."""
    roles = pd.Series(index=p.index, dtype=object)
    names = list(shares)
    w = np.array([shares[r] for r in names], dtype=float)
    w = w / w.sum()
    for _, idx in p.groupby(["hospital", "label"], sort=True).groups.items():
        idx = np.asarray(sorted(idx))
        n = len(idx)
        exact = w * n
        k = np.floor(exact).astype(int)
        for j in np.argsort(-(exact - k), kind="mergesort")[: n - k.sum()]:
            k[j] += 1
        perm = rng.permutation(idx)
        start = 0
        for name, kk in zip(names, k):
            roles[perm[start:start + kk]] = name
            start += kk
    return roles


def make_split(meta: pd.DataFrame, p: pd.DataFrame, seed: int, level: str, cfg: dict,
               sibling_groups: dict[str, list[str]], exclude_held_out: set[tuple[str, ...]] = frozenset(),
               max_attempts: int = 100) -> SplitSpec:
    """One split. The held-out draw is repeated with the next attempt number (deterministic) until it is
    (i) new for this level (``exclude_held_out``: sets used by earlier seeds) and (ii) leaves every
    Group A hospital with archive patients, so every seen-site query's hospital is in the archive (§8)."""
    rng_b = np.random.default_rng([seed, 0])          # Group B: seed only (shared by levels)
    group_b, eligible = choose_group_b(p, rng_b, cfg["b_patient_share"], cfg["min_a_patients_per_diagnosis"])
    p = p.copy()
    p["group"] = np.where(p.hospital.isin(group_b), "B", "A")
    p_a = p[p.group == "A"]
    for attempt in range(max_attempts):
        rng = np.random.default_rng([seed, 1 + LEVELS.index(level), attempt])
        held = choose_held_out(p_a, level, rng, tuple(cfg["nomatch_patient_share"]), sibling_groups)
        keeps_sites = (p_a.groupby("hospital").label.apply(lambda d: (~d.isin(held)).any())).all()
        if held and tuple(held) not in exclude_held_out and keeps_sites:
            break
    else:
        raise RuntimeError(f"{level} seed {seed}: no new held-out set in {max_attempts} attempts")
    p["is_nomatch"] = p.label.isin(held)

    p["role"] = "test_unseen"
    a_match = p[(p.group == "A") & ~p.is_nomatch]
    a_nomatch = p[(p.group == "A") & p.is_nomatch]
    p.loc[a_match.index, "role"] = _stratified_roles(a_match, cfg["match_shares"], rng)
    p.loc[a_nomatch.index, "role"] = _stratified_roles(a_nomatch, cfg["nomatch_shares"], rng)

    # one random tile per calibration patient (v2.2)
    cal = p.loc[p.role == "calibration", "patient_id"]
    tiles = meta[meta.patient_id.isin(set(cal))].sort_values("tile_id", kind="mergesort")
    pick = tiles.groupby("patient_id").tile_id.apply(lambda t: t.iloc[rng.integers(len(t))])
    p["cal_tile_id"] = p.patient_id.map(pick)

    spec = SplitSpec(seed, level, group_b, eligible, held, p)
    check_split(spec, meta, cfg, sibling_groups)
    spec.info = split_info(spec, meta) | {"held_out_attempt": attempt}
    return spec


def check_split(s: SplitSpec, meta: pd.DataFrame, cfg: dict,
                sibling_groups: dict[str, list[str]] | None = None) -> None:
    """Leakage assertions (CLAUDE.md rule 1; methodology §8, §13). Raises AssertionError."""
    p = s.patients
    assert p.patient_id.is_unique, "a patient has more than one role"
    assert set(p.role) <= set(ROLES)
    by_role = {r: set(p.loc[p.role == r, "patient_id"]) for r in ROLES}
    for i, a in enumerate(ROLES):
        for b in ROLES[i + 1:]:
            assert not (by_role[a] & by_role[b]), f"patient overlap between {a} and {b}"
    # tiles: each tile's patient has exactly one role
    assert set(meta.patient_id) == set(p.patient_id), "tiles of patients without a role"
    b = set(s.group_b)
    assert not (set(p.loc[p.role.isin(["archive", "calibration", "test_seen"]), "hospital"]) & b), \
        "Group B hospital in archive / calibration / seen-site test"
    assert set(p.loc[p.role == "test_unseen", "hospital"]) <= b
    # seen-site = the query's hospital also contributed archive cases (§8)
    seen_query_sites = set(p.loc[p.role.isin(["calibration", "test_seen"]), "hospital"])
    assert seen_query_sites <= set(p.loc[p.role == "archive", "hospital"]), \
        "seen-site query from a hospital without archive patients"
    assert not p.loc[p.hospital.isin(b), "broker"].any(), "tissue broker in Group B"
    assert _b_rule_ok(p, b, cfg["min_a_patients_per_diagnosis"]), "Group B rule (§8) violated"
    arch_labels = set(p.loc[p.role == "archive", "label"])
    assert not (arch_labels & set(s.held_out)), "held-out diagnosis in the archive"
    assert set(p.loc[p.is_nomatch, "label"]) == set(s.held_out)
    assert not p.loc[(p.role == "archive") & p.is_nomatch].shape[0]
    # every match diagnosis of the seen-site test / calibration is in the archive
    for r in ("calibration", "test_seen"):
        assert set(p.loc[(p.role == r) & ~p.is_nomatch, "label"]) <= arch_labels, f"{r} match diagnosis not in archive"
    cal = p[p.role == "calibration"]
    assert cal.cal_tile_id.notna().all() and p.loc[p.role != "calibration", "cal_tile_id"].isna().all()
    owner = meta.set_index("tile_id").patient_id
    assert (owner.loc[cal.cal_tile_id].to_numpy() == cal.patient_id.to_numpy()).all(), "calibration tile of another patient"
    if s.level == "far":
        assert not (set(p.loc[p.role == "archive", "organ"]) & set(p.loc[p.is_nomatch, "organ"])), "far: organ in archive"
    if s.level == "very_near":
        assert sibling_groups is not None, "very_near check needs the sibling groups"
        for d in s.held_out:
            sibs = next(g for g in sibling_groups.values() if d in g)
            assert (set(sibs) - {d}) & arch_labels, f"very_near: no sibling of {d} in the archive"


def split_info(s: SplitSpec, meta: pd.DataFrame) -> dict:
    p = s.patients
    tiles_per_patient = meta.groupby("patient_id").size()
    def counts(role):
        q = p[p.role == role]
        t = q.patient_id.map(tiles_per_patient)
        return {"patients": int(len(q)), "nomatch_patients": int(q.is_nomatch.sum()),
                "tiles": int(t.sum()), "nomatch_tiles": int(t[q.is_nomatch].sum())}
    roles = {r: counts(r) for r in ROLES}
    roles["calibration"]["tiles"] = roles["calibration"]["patients"]           # one tile per patient
    roles["calibration"]["nomatch_tiles"] = roles["calibration"]["nomatch_patients"]
    share = {r: (v["nomatch_tiles"] / v["tiles"] if v["tiles"] else None) for r, v in roles.items() if r != "archive"}
    return {
        "seed": s.seed, "level": s.level,
        "group_b_eligible": s.group_b_eligible, "group_b": s.group_b,
        "held_out": s.held_out,
        "archive_diagnoses": sorted(set(p.loc[p.role == "archive", "label"])),
        "counts": roles, "nomatch_query_share": share,
    }
