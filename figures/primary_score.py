"""Primary refusal score per encoder for Stage 3 (methodology v2.4 §5).

Rule: among the main scores r1 / r2 / r3, the one with the lowest mean patient-level AURC over far / near /
very_near in Stage 1 (results/m2b_stage1/summary.csv; mean over the 10 seeds of each level, then over levels).
The methodology states the outcome (configs/m4a_stage2.yaml ``primary_score_expected``); this script recomputes
it and exits with an error if they differ (prompt M4a decision 5: stop and report).

Outputs figures/out/primary_score.json (+ primary_score_meta.json) and primary_score_table.{csv,md,tex}.

    python figures/primary_score.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import ENCODER_NAMES, OUT, ROOT, SCORE_NAMES, TRACKS, read_summary, save_table, write_sidecar  # noqa: E402

MAIN_SCORES = ["r1", "r2", "r3"]
LEVELS = ["far", "near", "very_near"]
CONFIG = ROOT / "configs" / "m4a_stage2.yaml"


def main() -> int:
    summary = TRACKS["patient"] / "summary.csv"
    s = read_summary(TRACKS["patient"])
    a = s[(s.metric == "aurc") & s.score.isin(MAIN_SCORES) & s.level.isin(LEVELS)]
    assert a.groupby(["encoder", "score"])["level"].nunique().eq(len(LEVELS)).all(), "AURC missing for a level"
    mean = a.groupby(["encoder", "score"])["mean"].mean().unstack("score")[MAIN_SCORES]
    chosen = mean.idxmin(axis=1).to_dict()
    expected = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))["primary_score_expected"]
    # v2.6: the methodology states the outcome only for CONCHv1.5 and ResNet-50; for UNI2-h and Virchow2 (M3) the rule's
    # result IS their primary score (computed here before their Stage 2 is run)
    matches = all(chosen.get(e) == v for e, v in expected.items())
    result = {"rule": "lowest mean patient-level Stage 1 AURC over far/near/very_near among r1, r2, r3 (§5 v2.4)",
              "mean_aurc": {e: {sc: round(float(v), 6) for sc, v in row.items()} for e, row in mean.iterrows()},
              "primary_score": chosen, "expected": expected, "matches_methodology": matches,
              "set_by_rule_only": sorted(set(chosen) - set(expected))}
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "primary_score.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    write_sidecar("primary_score_meta", __file__, [summary, CONFIG], [path])
    table = pd.DataFrame([{"Encoder": ENCODER_NAMES[e], **{f"Mean AURC {SCORE_NAMES[sc]}": f"{row[sc]:.3f}"
                                                         for sc in MAIN_SCORES},
                           "Primary score": SCORE_NAMES[chosen[e]]} for e, row in mean.iterrows()])
    save_table(table, "primary_score_table", __file__, [summary],
               "Primary score per encoder (§5 v2.4): lowest mean Stage 1 patient-level AURC over the three levels.")
    print(f"primary score {chosen} (expected {expected})")
    if not matches:
        print("PRIMARY SCORE DIFFERS FROM THE METHODOLOGY: stop and report (M4a decision 5)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
