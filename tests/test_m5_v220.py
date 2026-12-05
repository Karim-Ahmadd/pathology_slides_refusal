"""M5 methodology v2.20: TITAN layer-consensus blocks and scores, the left-out sensitivity's pre-rule no-match share."""
from __future__ import annotations

import copy
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from refusal.vault_scores import add_candidates

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


run_m5 = _load("run_m5")
los = _load("m5_left_out_sensitivity")


def test_titan_blocks_python_round_half_to_even():
    # L = 6: round(2) - 1, round(3) - 1, round(4.5) - 1 = 1, 2, 3 (round half to even), all below the final block 5
    assert run_m5.titan_blocks(6) == [1, 2, 3]
    # the same rule gives the vault ViTs' blocks (configs/vault_scores.yaml `layers`)
    assert run_m5.titan_blocks(24) == [7, 11, 17]
    assert run_m5.titan_blocks(32) == [10, 15, 23]


def test_titan_candidates_equal_vault_add_candidates():
    """Track TL scores (run_m5.titan_candidates) = the vault's add_candidates on the same toy role dicts."""
    rng = np.random.default_rng(0)
    layers = ["block2", "block3", "block4"]
    roles = {}
    for r, n in (("archive", 9), ("calibration", 5), ("test_seen", 4), ("test_unseen", 3)):
        sc = {"r1": rng.random(n), "r2": rng.random(n), "r3": rng.choice([0.2, 0.4, 0.6, 0.8, 1.0], n),
              "vote": rng.integers(0, 3, n), "top_labels": rng.integers(0, 3, (n, 5))}
        for L in layers:
            sc[f"lcs_share_{L}"] = rng.choice([0.0, 0.2, 0.4, 0.6, 0.8, 1.0], n)
        roles[r] = sc
    mine = copy.deepcopy(roles)
    run_m5.titan_candidates(mine, layers)
    vault = {"titan": copy.deepcopy(roles)}
    add_candidates(vault, {"titan": "r1"}, {"titan": layers}, ["titan"])
    for r in roles:
        for s in ("lcs_soft", "ctrl_r1r3", "c_r1r3_lcs"):
            np.testing.assert_array_equal(mine[r][s], vault["titan"][r][s])
    plain = copy.deepcopy(roles)                       # Track T (no layers): ctrl_r1r3 only, the same values
    run_m5.titan_candidates(plain)
    assert "c_r1r3_lcs" not in plain["archive"]
    np.testing.assert_array_equal(plain["test_seen"]["ctrl_r1r3"], vault["titan"]["test_seen"]["ctrl_r1r3"])


def test_pre_rule_test_count_reproduces_the_generator_allocation():
    shares = {"calibration": 0.5, "test_seen": 0.5}
    # strata (hospital, label) of sizes 1, 3, 4: ties go to calibration -> test gets 0 + 1 + 2
    lo = pd.DataFrame({"hospital": ["H1"] + ["H2"] * 3 + ["H3"] * 4, "label": ["a"] + ["b"] * 3 + ["c"] * 4,
                       "is_nomatch": True, "role": "left_out", "group": "A"})
    assert los.pre_rule_test_count(lo, shares) == 3
    s = pd.concat([lo, pd.DataFrame({"hospital": ["H9"] * 4, "label": ["d", "d", "e", "e"],
                                     "is_nomatch": [False, False, True, False],
                                     "role": ["test_seen"] * 4, "group": "A"})], ignore_index=True)
    # test: 4 observed (1 no-match) + 3 left out -> (1 + 3) / (4 + 3)
    assert abs(los.pre_rule_nomatch_share(s, shares) - 4 / 7) < 1e-12
    assert los.pre_rule_nomatch_share(s[s.role != "left_out"], shares) == 0.25
