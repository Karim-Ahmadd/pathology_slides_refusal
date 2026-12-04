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
