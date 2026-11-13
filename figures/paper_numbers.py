"""Every number that may be quoted in the text, in one file (CLAUDE.md: `make paper-numbers`).

Writes figures/out/paper_numbers.json:
  stage1.<track>.<encoder>.<level>.<metric>[.<score>[.<rule>[.<alpha>]]] -> {mean, ci_low, ci_high, sd_over_seeds,
      n_seeds[, seeds_certified, n_splits]}     from results/<track>/summary.csv (+ thresholds.csv)
  splits.<splits dir>.<split>.<count>            from results/<splits dir>/summary.csv
plus a sidecar paper_numbers_meta.json (script, commit, input SHA-256).

    python figures/paper_numbers.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import OUT, ROOT, available_tracks, n_seeds_per_level, read_summary, write_sidecar  # noqa: E402

SPLIT_DIRS = ["splits", "splits_v23"]


def _num(v):
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return None
    return round(float(v), 6)


def main() -> int:
    out: dict[str, dict] = {}
    inputs: list[Path] = []
    for track, d in available_tracks().items():
        s = read_summary(d)
        n = n_seeds_per_level(d)
        inputs.append(d / "summary.csv")
        inputs += sorted(d.glob("*/thresholds.csv"))
        for r in s.itertuples():
            key = ".".join(x for x in ["stage1", track, r.encoder, r.level, r.metric, r.score, r.rule, r.alpha] if x)
            v = {"mean": _num(r.mean), "ci_low": _num(r.ci_low), "ci_high": _num(r.ci_high),
                 "sd_over_seeds": _num(r.sd_over_seeds), "n_seeds": int(r.n_seeds)}
            if r.metric == "risk" and r.alpha and not pd.isna(r.n_not_certifiable):
                v["seeds_certified"] = n[r.level] - int(r.n_not_certifiable)
                v["n_splits"] = n[r.level]
            out[key] = v
    for sd in SPLIT_DIRS:
        f = ROOT / "results" / sd / "summary.csv"
        if not f.is_file():
            continue
        inputs.append(f)
        t = pd.read_csv(f)
        for r in t.to_dict("records"):
            for k, v in r.items():
                if k.endswith(("_patients", "_tiles", "_attempt")) or k.startswith("nomatch_share"):
                    out[f"splits.{sd}.{r['split']}.{k}"] = _num(v)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "paper_numbers.json"
    path.write_text(json.dumps(dict(sorted(out.items())), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    write_sidecar("paper_numbers_meta", __file__, inputs, [path])
    print(f"{len(out)} numbers -> {path.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
