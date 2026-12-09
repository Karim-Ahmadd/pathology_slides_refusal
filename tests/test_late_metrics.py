"""M6e late metrics (methodology §12 / §13) on hand-computed examples."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from refusal.late_metrics import (macro_f1_true_weighted, operating_point, percentile_rank,  # noqa: E402
                                  rarity_terciles, selective_answer_mask, selective_macro_f1, summarise_seeds)
from refusal.metrics import macro_f1  # noqa: E402

# five test queries; the third is a no-match query (its "true label" is a held-out diagnosis H)
SCORES = np.array([0.9, 0.8, 0.7, 0.6, 0.5])
NOMATCH = np.array([False, False, True, False, False])
TRUE = np.array(["A", "A", "H", "B", "B"])
VOTE = np.array(["A", "B", "A", "B", "A"])


def test_selective_mask_answers_ceil_of_coverage():
    assert selective_answer_mask(SCORES, 0.8)[0].tolist() == [True, True, True, True, False]    # ceil(0.8 * 5) = 4
    assert selective_answer_mask(SCORES, 0.5)[0].sum() == 3                                      # ceil(2.5) = 3
    # ties keep the file order (stable sort)
    assert selective_answer_mask(np.array([0.5, 0.5, 0.5]), 0.5)[0].tolist() == [True, True, False]
    # a patient with bootstrap count 0 is never answered; weights count, not rows
    m = selective_answer_mask(SCORES, 0.8, np.array([[0, 1, 1, 1, 1]]))[0]
    assert m.tolist() == [False, True, True, True, True]          # weight 4: 0, 1, 2, 3 answered before < 3.2


def test_selective_macro_f1_hand_computed():
    full, sel = selective_macro_f1(SCORES, NOMATCH, TRUE, VOTE, 0.8)
    # no refusal, match queries 1,2,4,5: A: TP 1, 2 true, 2 predicted -> 0.5; B: the same -> 0.5
    assert full[0] == pytest.approx(0.5)
    # 80%: query 5 (lowest score) refused; answered match 1,2,4: A: TP 1, true 2, pred 1 -> 2/3; B: TP 1, 1, 2 -> 2/3
    assert sel[0] == pytest.approx(2 / 3)


def test_weighted_macro_f1_equals_duplicated_rows():
    t, p = np.array(["A", "A", "B", "B", "C"]), np.array(["A", "B", "B", "A", "A"])
    assert macro_f1_true_weighted(t, p)[0] == pytest.approx(macro_f1(t, p, labels="true"))
    w = np.array([2, 0, 1, 3, 1])
    assert macro_f1_true_weighted(t, p, w)[0] == pytest.approx(macro_f1(np.repeat(t, w), np.repeat(p, w), "true"))
    assert np.isnan(macro_f1_true_weighted(t, p, np.zeros(5))[0])


def test_operating_point_hand_computed():
    nm = [True, True, False, False, False]
    answered = [1, 0, 1, 1, 0]
    ok = [False, False, True, False, True]
    fpir, fnir = operating_point(nm, answered, ok)
    assert fpir[0] == pytest.approx(1 / 2)          # one of two no-match queries answered
    assert fnir[0] == pytest.approx(2 / 3)          # match: answered right / answered wrong / refused -> 2 of 3 fail
    fpir2, fnir2 = operating_point(nm, answered, ok, np.array([[1, 0, 1, 1, 1], [0, 0, 1, 1, 1]]))
    assert fpir2[0] == 1.0 and np.isnan(fpir2[1]) and fnir2[1] == pytest.approx(2 / 3)


def test_percentile_rank_and_terciles():
    assert percentile_rank(np.array([0.1, 0.3, 0.3, 0.9])).tolist() == [0.25, 0.625, 0.625, 1.0]
    c = pd.Series({"a": 5, "b": 1, "c": 3, "d": 10, "e": 7, "f": 2})
    t = rarity_terciles(c)
    assert t.to_dict() == {"a": "middle", "b": "rare", "c": "middle", "d": "common", "e": "common", "f": "rare"}


def test_summarise_seeds_mean_and_interval():
    point = np.array([0.5, 0.7])
    reps = np.array([[0.4, 0.5, 0.6, np.nan], [0.6, 0.7, 0.8, np.nan]])
    m, lo, hi = summarise_seeds(point, reps)
    assert m == pytest.approx(0.6)
    assert lo == pytest.approx(np.percentile([0.5, 0.6, 0.7], 2.5)) and hi == pytest.approx(
        np.percentile([0.5, 0.6, 0.7], 97.5))                      # the all-NaN replicate is dropped
