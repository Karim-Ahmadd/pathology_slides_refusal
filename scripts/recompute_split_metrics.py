"""Rebuild split_metrics.csv of a Stage 1 / Stage 2 result folder from its committed files (no features needed).

The point metrics of a split are a pure function of its per-query file and its frozen thresholds
(refusal.stage1.query_metrics), so they can be recomputed exactly. Used in M4a (v2.4) to add the stored test
counts (n_queries, n_nomatch, n_answered, n_errors_answered per score / rule / alpha) to the M2 and M2b results
without rerunning retrieval. Every metric that existed before must come out identical; the script checks this
and fails otherwise.

    python scripts/recompute_split_metrics.py results/m2_stage1 results/m2b_stage1 results/m2b_stage1_v22splits
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.runinfo import code_hash, git_commit, write_json
from refusal.stage1 import query_metrics, taus_from_thresholds


def recompute(enc_dir: Path, cfg: dict) -> pd.DataFrame:
    thr = pd.read_csv(enc_dir / "thresholds.csv")
    rows = []
    for f in sorted((enc_dir / "per_query").glob("*.csv.gz")):
        name = f.name.replace(".csv.gz", "")
        q = pd.read_csv(f)
        level, seed = name.rsplit("_seed", 1)
        point = query_metrics(q, taus_from_thresholds(thr[thr.split == name]), cfg)
        rows += [{"split": name, "level": level, "seed": int(seed), "metric": k[0], "score": k[1], "rule": k[2],
                  "alpha": k[3], "value": v} for k, v in point.items()]
    return pd.DataFrame(rows)


def _key(df: pd.DataFrame) -> pd.Series:
    d = df.fillna({"score": "", "rule": "", "alpha": ""}).astype({"alpha": str})
    return d.split + "|" + d.metric + "|" + d.score.astype(str) + "|" + d.rule.astype(str) + "|" + d.alpha


def check_unchanged(old: pd.DataFrame, new: pd.DataFrame) -> int:
    """Every (split, metric, score, rule, alpha) in the old file has the same value in the new one."""
    o = old.assign(k=_key(old.assign(alpha=old.alpha.map(lambda a: "" if pd.isna(a) else f"{float(a):g}"))))
    n = new.assign(k=_key(new))
    m = o.merge(n[["k", "value"]], on="k", how="left", suffixes=("_old", "_new"))
    if not (m.value_new.isna() == m.value_old.isna()).all():
        raise AssertionError(f"{int((m.value_new.isna() != m.value_old.isna()).sum())} metrics missing or newly missing")
    both = m.value_old.notna()
    if not np.allclose(m.value_old[both], m.value_new[both], rtol=1e-9, atol=1e-12):
        bad = m[both & ~np.isclose(m.value_old, m.value_new, rtol=1e-9, atol=1e-12)]
        raise AssertionError(f"{len(bad)} metrics changed, e.g. {bad.head(3).to_dict('records')}")
    return int(both.sum())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("track_dirs", nargs="+", type=Path)
    args = ap.parse_args(argv)
    for d in args.track_dirs:
        for enc_dir in sorted(e for e in d.iterdir() if (e / "split_metrics.csv").is_file()):
            cfg = yaml.safe_load((enc_dir / "config_stage1.yaml").read_text(encoding="utf-8"))
            old = pd.read_csv(enc_dir / "split_metrics.csv", dtype={"score": str, "rule": str})
            new = recompute(enc_dir, cfg)
            n_same = check_unchanged(old, new)
            new.to_csv(enc_dir / "split_metrics.csv", index=False, lineterminator="\n")
            commit, dirty = git_commit()
            write_json(enc_dir / "recompute_split_metrics.json", {
                "script": "scripts/recompute_split_metrics.py", "git_commit": commit, "git_dirty": dirty,
                "code_sha256": code_hash(), "n_rows_before": len(old), "n_values_unchanged": n_same,
                "n_rows_now": len(new)})
            print(f"{enc_dir}: {len(old)} rows before ({n_same} non-missing values unchanged), "
                  f"{len(new) - len(old)} rows added", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
