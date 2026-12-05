"""M5 split rule (methodology v2.17): network-routed hospitals are never in Group B; an empty exclusion changes nothing."""
from __future__ import annotations

import numpy as np
import pandas as pd

from refusal.splits import choose_group_b


def _patients() -> pd.DataFrame:
    rows = []
    for h, n in [("H1", 30), ("H2", 30), ("H3", 30), ("Net", 30), ("Broker", 30)]:
        for i in range(n):
            rows.append({"patient_id": f"{h}-{i}", "hospital": h, "broker": h == "Broker",
                         "label": "D1" if i % 2 else "D2"})
    return pd.DataFrame(rows)


def test_excluded_hospital_never_eligible_or_chosen():
    p = _patients()
    for seed in range(20):
        chosen, eligible = choose_group_b(p, np.random.default_rng(seed), 0.5, 10, exclude=frozenset({"Net"}))
        assert "Net" not in eligible and "Net" not in chosen and "Broker" not in eligible


def test_empty_exclusion_reproduces_the_default_draw():
    p = _patients()
    for seed in range(20):
        a = choose_group_b(p, np.random.default_rng(seed), 0.3, 10)
        b = choose_group_b(p, np.random.default_rng(seed), 0.3, 10, exclude=frozenset())
        assert a == b


def test_per_split_seen_site_rule_leaves_out_queries_without_archive_site():
    """v2.19: a hospital whose only diagnosis is held out keeps no archive patient -> its Group A patients are left out
    (not calibration / seen-site test); with the option off the same draw fails (the old acceptance condition)."""
    import pytest
    from refusal.splits import LEFT_OUT, NoValidHeldOut, make_split
    rows = []
    for h, dx in [("H1", ["D1", "D2", "D3"]), ("H2", ["D1", "D2", "D3"]), ("Solo", ["D3"]), ("HB", ["D1", "D2", "D3"])]:
        for d in dx:
            for i in range(12):
                rows.append({"patient_id": f"{h}-{d}-{i}", "hospital": h, "broker": False, "label": d})
    p = pd.DataFrame(rows)
    p["organ"] = p.label.map({"D1": "o1", "D2": "o2", "D3": "o3"})
    meta = pd.DataFrame({"tile_id": p.patient_id, "patient_id": p.patient_id, "label": p.label})
    cfg = {"b_patient_share": 0.2, "min_a_patients_per_diagnosis": 10, "nomatch_patient_share": [0.2, 0.5],
           "match_shares": {"archive": 0.6, "calibration": 0.2, "test_seen": 0.2},
           "nomatch_shares": {"calibration": 0.5, "test_seen": 0.5}}
    sib = {"g": ["D1", "D2", "D3"]}
    on = cfg | {"seen_site_rule": "archive_per_split"}
    only_d3 = {("D1",), ("D2",)}                   # earlier "seeds" used D1 and D2 -> the held-out set must be D3
    s = None
    for seed in range(50):
        s = make_split(meta, p, seed, "very_near", on, sib, max_attempts=50, exclude_held_out=only_d3)
        if "Solo" not in s.group_b:
            break
    assert s.held_out == ["D3"] and "Solo" not in s.group_b
    q = s.patients
    assert set(q.loc[q.hospital == "Solo", "role"]) == {LEFT_OUT}
    assert not (q.role == LEFT_OUT).any() or not set(q.loc[q.role == LEFT_OUT, "hospital"]) & set(
        q.loc[q.role == "archive", "hospital"])
    assert s.info["left_out"]["patients"] == 12
    with pytest.raises(NoValidHeldOut):            # option off: the old condition rejects every D3-only draw
        make_split(meta, p, seed, "very_near", cfg, sib, max_attempts=50, exclude_held_out=only_d3)


def test_v23_study_splits_regenerate_with_the_m5_options_off():
    """The M5 options (network exclusion, per-split seen-site rule) are off by default: the committed v2.3 PathoROB
    splits are drawn again (same generator loop as scripts/make_splits.py, one pseudo-tile per patient; the tile pick
    of calibration patients uses the rng only after the roles) and group, role and no-match flag agree for every
    patient of all 30 splits."""
    import sys
    from pathlib import Path

    import yaml
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "scripts"))
    from m5_splits import draw_all
    cfg = yaml.safe_load((root / "configs" / "m2b_splits.yaml").read_text(encoding="utf-8"))
    diag = yaml.safe_load((root / cfg["diagnoses"]).read_text(encoding="utf-8"))
    d = root / cfg["out_dir"]
    cols = ["patient_id", "hospital", "broker", "label", "organ", "histotype"]
    p = pd.read_csv(d / "far_seed0.csv", usecols=cols).sort_values("patient_id", kind="mergesort").reset_index(drop=True)
    assert "seen_site_rule" not in cfg and "group_b_exclude_hospitals" not in cfg
    specs, rec = draw_all(p, cfg, cfg, diag["sibling_groups"], log=lambda m: None)
    assert all(r["drawn"] for r in rec)
    for seed in cfg["seeds"]:
        for lv in cfg["levels"]:
            ref = pd.read_csv(d / f"{lv}_seed{seed}.csv").set_index("patient_id")
            got = specs[seed][lv].patients.set_index("patient_id").loc[ref.index]
            for c in ("group", "role", "is_nomatch"):
                assert (got[c].to_numpy() == ref[c].to_numpy()).all(), f"{lv}_seed{seed}: {c} differs"


def test_check_split_rejects_bad_left_out_patients():
    """v2.19: a left-out patient must be in Group A and its hospital must have no archive patient in the split."""
    import pytest
    from refusal.splits import LEFT_OUT, SplitSpec, check_split
    p = pd.DataFrame({"patient_id": ["a1", "a2", "c1", "s1", "b1"], "hospital": ["H1", "H1", "H1", "Solo", "HB"],
                      "broker": False, "label": ["D1", "D1", "D2", "D2", "D2"], "organ": ["o1", "o1", "o2", "o2", "o2"],
                      "group": ["A", "A", "A", "A", "B"], "is_nomatch": [False, False, True, True, True],
                      "role": ["archive", "test_seen", "calibration", LEFT_OUT, "test_unseen"],
                      "cal_tile_id": [None, None, "c1", None, None]})
    meta = pd.DataFrame({"tile_id": p.patient_id, "patient_id": p.patient_id, "label": p.label})
    cfg = {"seen_site_rule": "archive_per_split", "min_a_patients_per_diagnosis": 0}
    spec = SplitSpec(0, "far", ["HB"], ["HB"], ["D2"], p)
    check_split(spec, meta, cfg)                                            # valid: Solo has no archive patient
    bad = p.copy()
    bad.loc[bad.patient_id == "c1", "role"] = LEFT_OUT                      # H1 has an archive patient
    bad.loc[bad.patient_id == "c1", "cal_tile_id"] = None
    with pytest.raises(AssertionError, match="left out although"):
        check_split(SplitSpec(0, "far", ["HB"], ["HB"], ["D2"], bad), meta, cfg)
    bad = p.copy()
    bad.loc[bad.patient_id == "b1", "role"] = LEFT_OUT                      # Group B patient left out
    with pytest.raises(AssertionError, match="outside Group A"):
        check_split(SplitSpec(0, "far", ["HB"], ["HB"], ["D2"], bad), meta, cfg)
