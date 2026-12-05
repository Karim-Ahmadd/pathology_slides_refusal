"""M5 methodology v2.20: TITAN layer-consensus blocks and the left-out sensitivity's pre-rule no-match share."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from refusal.vault_scores import archive_cdf, c_r1r3_lcs, ctrl_r1r3, lcs_soft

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


def test_lcs_formula_with_three_titan_blocks():
    rng = np.random.default_rng(0)
    roles = {}
    for r, n in (("archive", 8), ("calibration", 5)):
        roles[r] = {"r1": rng.random(n), "r3": rng.random(n), "lcs_share_block2": rng.random(n),
                    "lcs_share_block3": rng.random(n), "lcs_share_block4": rng.random(n)}
    arch = roles["archive"]
    sc = roles["calibration"]
    soft = lcs_soft([sc[f"lcs_share_block{b}"] for b in (2, 3, 4)], sc["r3"])
    assert np.allclose(soft, (sc["lcs_share_block2"] + sc["lcs_share_block3"] + sc["lcs_share_block4"] + sc["r3"]) / 4)
    soft_a = lcs_soft([arch[f"lcs_share_block{b}"] for b in (2, 3, 4)], arch["r3"])
    want = c_r1r3_lcs(archive_cdf(sc["r1"], arch["r1"]), archive_cdf(sc["r3"], arch["r3"]), archive_cdf(soft, soft_a))
    assert np.all((want >= 0) & (want <= 1))
    assert not np.allclose(want, ctrl_r1r3(archive_cdf(sc["r1"], arch["r1"]), archive_cdf(sc["r3"], arch["r3"])))


def test_pre_rule_nomatch_share_counts_left_out_patients():
    s = pd.DataFrame({
        "group": ["A"] * 8 + ["B"] * 2,
        "role": ["archive", "archive", "calibration", "calibration", "test_seen", "test_seen", "left_out", "left_out",
                 "test_unseen", "test_unseen"],
        "is_nomatch": [False, False, False, True, False, False, True, True, True, True],
    })
    # seen test: 2 match patients; half of the 2 left-out no-match patients would have been test -> 1 / 3
    assert abs(los.pre_rule_nomatch_share(s, 0.5) - 1 / 3) < 1e-12
    # no left-out patient: the observed test share
    assert los.pre_rule_nomatch_share(s[s.role != "left_out"], 0.5) == 0.0
