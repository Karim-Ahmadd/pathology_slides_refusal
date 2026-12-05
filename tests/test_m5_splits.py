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
