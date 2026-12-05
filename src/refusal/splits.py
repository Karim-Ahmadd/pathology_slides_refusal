"""Leave-diagnosis-out splits with seen / unseen hospitals (methodology §6 "Calibration set", §7, §8, §13; v2.2/v2.3).

One split = (seed, difficulty level). Steps:
1. Group B (unseen) hospitals: shuffled non-broker hospitals are added one at a time while every
   diagnosis contributed by Group B keeps >= ``min_a_patients`` patients in Group A (§8 rule), until
   Group B holds >= ``b_patient_share`` of the patients. Group B depends on the seed only, so the
   difficulty levels of one seed share it.
2. Held-out diagnoses (§7): removed from the archive entirely; their Group A patients become
   no-match queries (calibration / seen-site test), their Group B patients cross-site no-match queries.
   - far (v2.2): whole organs are held out (no diagnosis of that organ stays).
   - far (v2.3, ``difficulty: v2.3``): whole organs, and no archive diagnosis shares a held-out histological type.
   - near (v2.3): whole organs, and every held-out diagnosis keeps a same-type diagnosis of another organ.
   - very_near: single diagnoses of a sibling group, keeping >= 1 sibling in the archive.
   v2.3 also redraws the held-out set until Group B holds >= ``min_group_b_nomatch_patients`` no-match
   patients (§8).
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
# v2.19 (M5 only, off by default): Group A patients whose hospital has no archive patient in the split are neither
# seen- nor unseen-site queries; they get this role and enter no role set of the evaluation
SEEN_SITE_PER_SPLIT = "archive_per_split"
LEFT_OUT = "left_out"
LEVELS = ("far", "near", "very_near")
# rng stream per level; far / very_near keep their v2.2 numbers so the v2.2 splits stay reproducible
_LEVEL_STREAM = {"far": 1, "very_near": 2, "near": 3}


@dataclass
class SplitSpec:
    seed: int
    level: str
    group_b: list[str]
    group_b_eligible: list[str]
    held_out: list[str]
    patients: pd.DataFrame          # patient_id, hospital, broker, label, organ, [histotype,] group, role, is_nomatch, cal_tile_id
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
    if any("histotype" in v for v in diagnoses.values()):       # v2.3; None = ambiguous type ("no group")
        p["histotype"] = p.label.map(lambda d: diagnoses[d].get("histotype"))
    return p.sort_values("patient_id", kind="mergesort").reset_index(drop=True)


def _b_rule_ok(p: pd.DataFrame, group_b: set[str], min_a_patients: int) -> bool:
    """§8: every diagnosis contributed by Group B has >= min_a_patients patients in Group A."""
    in_b = p.hospital.isin(group_b)
    a_counts = p[~in_b].groupby("label").size()
    return all(a_counts.get(d, 0) >= min_a_patients for d in p[in_b].label.unique())


def choose_group_b(p: pd.DataFrame, rng: np.random.Generator, b_patient_share: float,
                   min_a_patients: int, exclude: frozenset[str] | set[str] = frozenset()) -> tuple[list[str], list[str]]:
    """(chosen, eligible) Group B hospitals. Eligible = non-broker, not in ``exclude`` and passes the §8 rule on its
    own. ``exclude`` (M5, methodology v2.17): hospitals with >= 1 network-routed patient, never in Group B. Empty
    ``exclude`` leaves the draw unchanged (the earlier splits are reproduced exactly)."""
    hosp = sorted(h for h in p.loc[~p.broker, "hospital"].unique() if h not in exclude)
    eligible = [h for h in hosp if _b_rule_ok(p, {h}, min_a_patients)]
    chosen: set[str] = set()
    target = b_patient_share * len(p)
    for h in rng.permutation(eligible):
        if p.hospital.isin(chosen).sum() >= target:
            break
        if _b_rule_ok(p, chosen | {h}, min_a_patients):
            chosen.add(str(h))
    return sorted(chosen), eligible


def level_ok(held: list[str], labels: pd.DataFrame, level: str) -> bool:
    """v2.3 far / near condition (§7) for a whole held-out set; ``labels``: one row per diagnosis that could
    stay in the archive or be held out (index label; columns organ, histotype).

    far:  organ absent from the archive and no archive diagnosis of the same histological type.
    near: organ absent, but a same-type diagnosis (necessarily of another organ) stays.
    A diagnosis without a type (ambiguous, "no group") is never held out at either level.
    """
    stay = labels.drop(index=held)
    stay_organs, stay_types = set(stay.organ), set(stay.histotype.dropna())
    for d in held:
        organ, t = labels.at[d, "organ"], labels.at[d, "histotype"]
        if organ in stay_organs or pd.isna(t):
            return False
        if (level == "far") == (t in stay_types):
            return False
    return True


def choose_held_out(p_a: pd.DataFrame, level: str, rng: np.random.Generator, share_window: tuple[float, float],
                    sibling_groups: dict[str, list[str]], by_histotype: bool = False) -> list[str]:
    """Held-out diagnoses for one difficulty level (§7).

    Units are drawn in random order; a unit is added only if the held-out Group A patients stay
    <= share_window[1] of Group A, and drawing stops once they reach share_window[0].
    - far: a unit is a whole organ (all its diagnoses); >= 2 organs stay in the archive. With
      ``by_histotype`` (v2.3) the set must also pass ``level_ok`` (no shared histological type).
    - near (v2.3 only): whole organs; the set must pass ``level_ok`` (a same-type diagnosis stays).
    - very_near: a unit is one diagnosis of a sibling group; >= 1 sibling of it stays in the archive.
    """
    lo, hi = share_window
    counts = p_a.groupby("label").size()
    n_a = len(p_a)
    held: list[str] = []

    def share(extra):
        return counts.reindex(held + extra).fillna(0).sum() / n_a

    if level in ("far", "near"):
        if level == "near" and not by_histotype:
            raise ValueError("near needs histological types (difficulty: v2.3)")
        labels = p_a.drop_duplicates("label").set_index("label")[["organ", "histotype"]] if by_histotype else None
        organs = sorted(p_a.organ.unique())
        organ_dx = {o: sorted(p_a.loc[p_a.organ == o, "label"].unique()) for o in organs}
        n_held_organs = 0
        for organ in rng.permutation(organs):
            if share([]) >= lo:
                break
            if len(organs) - n_held_organs - 1 < 2 or share(organ_dx[organ]) > hi:
                continue
            if by_histotype and not level_ok(held + organ_dx[organ], labels, level):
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


class NoValidHeldOut(RuntimeError):
    """No held-out set within ``max_attempts`` passes the conditions for this Group B draw."""


def make_split(meta: pd.DataFrame, p: pd.DataFrame, seed: int, level: str, cfg: dict,
               sibling_groups: dict[str, list[str]], exclude_held_out: set[tuple[str, ...]] = frozenset(),
               max_attempts: int = 100, group_b_attempt: int = 0) -> SplitSpec:
    """One split. The held-out draw is repeated with the next attempt number (deterministic) until it is
    (i) new for this level (``exclude_held_out``: sets used by earlier seeds) and (ii) leaves every
    Group A hospital with archive patients, so every seen-site query's hospital is in the archive (§8), and
    (iii) v2.3: leaves >= ``min_group_b_nomatch_patients`` Group B no-match patients (§8).

    Group B depends on the seed and ``group_b_attempt`` only, so all levels of a seed share it.
    ``group_b_attempt`` > 0 is a deterministic Group B redraw, chosen by the caller for the whole seed when
    some level has no valid held-out set (v2.3; scripts/make_splits.py). Raises NoValidHeldOut."""
    rng_b = np.random.default_rng([seed, 0] if group_b_attempt == 0 else [seed, 0, group_b_attempt])
    group_b, eligible = choose_group_b(p, rng_b, cfg["b_patient_share"], cfg["min_a_patients_per_diagnosis"],
                                       frozenset(cfg.get("group_b_exclude_hospitals", ())))
    p = p.copy()
    p["group"] = np.where(p.hospital.isin(group_b), "B", "A")
    p_a = p[p.group == "A"]
    by_type = cfg.get("difficulty") == "v2.3"
    min_b_nm = cfg.get("min_group_b_nomatch_patients", 0)
    per_split_sites = cfg.get("seen_site_rule") == SEEN_SITE_PER_SPLIT
    assert cfg.get("seen_site_rule") in (None, SEEN_SITE_PER_SPLIT), cfg.get("seen_site_rule")
    for attempt in range(max_attempts):
        stream = [seed, _LEVEL_STREAM[level], attempt] + ([group_b_attempt] if group_b_attempt else [])
        rng = np.random.default_rng(stream)
        held = choose_held_out(p_a, level, rng, tuple(cfg["nomatch_patient_share"]), sibling_groups, by_type)
        # v2.19 (M5 option ``seen_site_rule: archive_per_split``): this acceptance condition is dropped; seen-site
        # queries of hospitals left without archive patients are left out below instead
        keeps_sites = per_split_sites or (p_a.groupby("hospital").label.apply(lambda d: (~d.isin(held)).any())).all()
        enough_b = ((p.group == "B") & p.label.isin(held)).sum() >= min_b_nm
        if held and tuple(held) not in exclude_held_out and keeps_sites and enough_b:
            break
    else:
        raise NoValidHeldOut(f"{level} seed {seed} (Group B attempt {group_b_attempt}): "
                             f"no valid held-out set in {max_attempts} attempts")
    p["is_nomatch"] = p.label.isin(held)

    p["role"] = "test_unseen"
    a_match = p[(p.group == "A") & ~p.is_nomatch]
    a_nomatch = p[(p.group == "A") & p.is_nomatch]
    p.loc[a_match.index, "role"] = _stratified_roles(a_match, cfg["match_shares"], rng)
    p.loc[a_nomatch.index, "role"] = _stratified_roles(a_nomatch, cfg["nomatch_shares"], rng)
    if per_split_sites:      # v2.19: a seen-site query needs >= 1 archive patient of its hospital in this split
        arch_h = set(p.loc[p.role == "archive", "hospital"])
        p.loc[p.role.isin(["calibration", "test_seen"]) & ~p.hospital.isin(arch_h), "role"] = LEFT_OUT

    # one random tile per calibration patient (v2.2)
    cal = p.loc[p.role == "calibration", "patient_id"]
    tiles = meta[meta.patient_id.isin(set(cal))].sort_values("tile_id", kind="mergesort")
    pick = tiles.groupby("patient_id").tile_id.apply(lambda t: t.iloc[rng.integers(len(t))])
    p["cal_tile_id"] = p.patient_id.map(pick)

    spec = SplitSpec(seed, level, group_b, eligible, held, p)
    check_split(spec, meta, cfg, sibling_groups)
    spec.info = split_info(spec, meta) | {"held_out_attempt": attempt}
    if by_type:                                   # v2.3 records the Group B draw (v2.2 files stay unchanged)
        spec.info["group_b_attempt"] = group_b_attempt
    return spec


def check_split(s: SplitSpec, meta: pd.DataFrame, cfg: dict,
                sibling_groups: dict[str, list[str]] | None = None) -> None:
    """Leakage assertions (CLAUDE.md rule 1; methodology §8, §13). Raises AssertionError."""
    p = s.patients
    assert p.patient_id.is_unique, "a patient has more than one role"
    if cfg.get("seen_site_rule") == SEEN_SITE_PER_SPLIT:      # v2.19: left-out Group A patients, never queries
        lo = p[p.role == LEFT_OUT]
        assert (lo.group == "A").all(), "left-out patient outside Group A"
        assert not set(lo.hospital) & set(p.loc[p.role == "archive", "hospital"]), "left out although site in archive"
        assert set(p.role) <= set(ROLES) | {LEFT_OUT}
    else:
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
    assert not b & set(cfg.get("group_b_exclude_hospitals", ())), "network-routed hospital in Group B (v2.17)"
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
    if s.level in ("far", "near"):
        assert not (set(p.loc[p.role == "archive", "organ"]) & set(p.loc[p.is_nomatch, "organ"])), \
            f"{s.level}: organ in archive"
    if cfg.get("difficulty") == "v2.3":
        if s.level in ("far", "near"):         # §7 v2.3, decided on the actual archive diagnoses
            labels = p.drop_duplicates("label").set_index("label")[["organ", "histotype"]]
            labels = labels.loc[sorted(arch_labels | set(s.held_out))]
            assert level_ok(list(s.held_out), labels, s.level), f"{s.level}: histological-type condition violated"
        n_b_nm = int((p.is_nomatch & (p.role == "test_unseen")).sum())
        assert n_b_nm >= cfg["min_group_b_nomatch_patients"], f"only {n_b_nm} Group B no-match patients (§8)"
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
    } | ({"left_out": {"patients": int((p.role == LEFT_OUT).sum()),             # v2.19 (M5): only when present
                       "nomatch_patients": int(((p.role == LEFT_OUT) & p.is_nomatch).sum()),
                       "hospitals": sorted(set(p.loc[p.role == LEFT_OUT, "hospital"]))}}
         if (p.role == LEFT_OUT).any() else {})
