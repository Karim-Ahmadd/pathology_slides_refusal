"""Tile vs patient level, side by side, for both encoders (M2b report table (a)).

Tracks (figlib.TRACKS): tile = single tile on the v2.2 splits (M2); patient = patient mosaic on the v2.3 splits
(M2b main); patient (v2.2 splits) = patient mosaic on exactly the M2 splits (same-split check, so the tile vs
patient difference is not confounded by the v2.3 split changes). Values are means over the seeds of a level;
CIs are in the per-track tables (figures/tables_stage1.py).

Outputs figures/out/tile_vs_patient_{level1,baselines,level2}.{csv,md,tex,json}.

    python figures/table_tile_vs_patient.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import (ENCODER_NAMES, LEVEL_ORDER, SCORE_NAMES, TRACK_NAMES, available_tracks,  # noqa: E402
                    n_seeds_per_level, read_summary, save_table)

SCORES = ["r1", "r2", "r2_plain", "r3", "r3_rank", "maha"]
LEVEL1 = [("auroc", "AUROC"), ("fnir_at_fpir_0.05", "FNIR@FPIR 5%"), ("aurc", "AURC")]
# Level 2 columns: (track, rule, label)
LEVEL2 = [("tile", "risk_controlled", "tile, RC 30% start (M2 main)"),
          ("tile", "risk_controlled_nmin", "tile, RC n_min start"),
          ("patient_v22splits", "risk_controlled", "patient (v2.2 splits), RC 10% start"),
          ("patient", "risk_controlled", "patient, RC 10% start (v2.3 main)"),
          ("patient", "risk_controlled_cov30", "patient, RC 30% start"),
          ("patient", "risk_controlled_nmin", "patient, RC n_min start")]


def _val(s: pd.DataFrame, enc, level, metric, score="", rule="", alpha=""):
    r = s[(s.encoder == enc) & (s.level == level) & (s.metric == metric) & (s.score == score) & (s.rule == rule)
          & (s.alpha == alpha)]
    return r.iloc[0] if len(r) else None


def _keys(sums: dict) -> list[tuple[str, str]]:
    # only encoders run on every track (M3: UNI2-h / Virchow2 have no single-tile track by design)
    encs = set.intersection(*[set(s.encoder) for s in sums.values()])
    keys = {(e, lv) for s in sums.values() for e, lv in zip(s.encoder, s.level) if e in encs}
    return sorted(keys, key=lambda k: (k[0], LEVEL_ORDER.index(k[1])))


def main() -> int:
    tracks = available_tracks(stage1_only=True)
    sums = {t: read_summary(d) for t, d in tracks.items()}
    nseeds = {t: n_seeds_per_level(d) for t, d in tracks.items()}
    inputs = [d / "summary.csv" for d in tracks.values()] + [f for d in tracks.values()
                                                             for f in sorted(d.glob("*/thresholds.csv"))]
    order = [t for t in ("tile", "patient_v22splits", "patient") if t in tracks]

    rows = []
    for enc, level in _keys(sums):
        for sc in SCORES:
            row = {"Encoder": ENCODER_NAMES[enc], "Level": level, "Score": SCORE_NAMES[sc]}
            for m, mname in LEVEL1:
                for t in order:
                    r = _val(sums[t], enc, level, m, sc)
                    row[f"{mname}, {TRACK_NAMES[t]}"] = "–" if r is None else f"{r['mean']:.3f}"
            rows.append(row)
    save_table(pd.DataFrame(rows), "tile_vs_patient_level1", __file__, inputs,
               "Tile vs patient level: Level 1 score quality (mean over 10 seeds; '–' = level not run for that track; "
               "v2.2 and v2.3 'far' differ, v2.3 'near' is new).")

    rows = []
    for enc, level in _keys(sums):
        row = {"Encoder": ENCODER_NAMES[enc], "Level": level}
        for label, metric, score, pct in [("No-refusal risk (%)", "risk", "none", True),
                                          ("Top-1 macro-F1", "top1_macro_f1", "", False),
                                          ("Top-5 macro-F1", "top5_macro_f1", "", False)]:
            for t in order:
                r = _val(sums[t], enc, level, metric, score, "no_refusal" if score == "none" else "")
                row[f"{label}, {TRACK_NAMES[t]}"] = "–" if r is None else (
                    f"{100 * r['mean']:.1f}" if pct else f"{r['mean']:.3f}")
        rows.append(row)
    save_table(pd.DataFrame(rows), "tile_vs_patient_baselines", __file__, inputs,
               "Tile vs patient level: no-refusal risk and closed-set top-1 / top-5 macro-F1 on match queries "
               "(mean over 10 seeds).")

    rows = []
    for enc, level in _keys(sums):
        for sc in ["r1", "r2", "r3"]:
            for al in ["0.05", "0.1", "0.2"]:
                row = {"Encoder": ENCODER_NAMES[enc], "Level": level, "Score": SCORE_NAMES[sc], "α": al}
                for t, rule, label in LEVEL2:
                    if t not in tracks or level not in nseeds[t]:
                        row[label] = "–"
                        continue
                    risk = _val(sums[t], enc, level, "risk", sc, rule, al)
                    cov = _val(sums[t], enc, level, "coverage", sc, rule, al)
                    n = nseeds[t][level]
                    k = n - int(risk.n_not_certifiable)
                    row[label] = (f"{k}/{n}" if k == 0 else
                                  f"{k}/{n} · {100 * risk['mean']:.1f}% · {100 * cov['mean']:.1f}%")
                rows.append(row)
    save_table(pd.DataFrame(rows), "tile_vs_patient_level2", __file__, inputs,
               "Tile vs patient level: Level 2 risk-controlled (RC) thresholds. Cell = seeds certified / seeds · "
               "mean test risk over seeds that answer something · mean coverage over all seeds (uncertified "
               "seeds count as coverage 0).")
    print("tile vs patient tables")
    return 0


if __name__ == "__main__":
    sys.exit(main())
