"""Select a small, reproducible PathoROB tile subset for M1 (whole slides, several centres).

For each of the ``n_centres`` centres with the most tiles, whole slides are drawn at random
(fixed seed) until at least ``tiles_per_centre`` tiles are reached. The tile list is written to
results/<run_id>/subset_tiles.csv (committed) so the same subset can be re-selected.

    python scripts/make_subset.py --config configs/m1_subset.yaml
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.data.pathorob import load_tile_metadata
from refusal.runinfo import start_run, write_json


def select_subset(meta: pd.DataFrame, n_centres: int, tiles_per_centre: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    centres = meta.groupby("centre").size().sort_values(ascending=False, kind="mergesort")
    picked = []
    for centre in centres.index[:n_centres]:
        slides = sorted(meta.loc[meta.centre == centre, "slide_id"].unique())
        total = 0
        for s in rng.permutation(slides):
            tiles = meta[(meta.centre == centre) & (meta.slide_id == s)]
            picked.append(tiles)
            total += len(tiles)
            if total >= tiles_per_centre:
                break
    return pd.concat(picked).sort_values(["centre", "slide_id", "patch_id"], kind="mergesort").reset_index(drop=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m1_subset.yaml")
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    data_cfg = yaml.safe_load(Path(cfg["data_config"]).read_text(encoding="utf-8"))

    meta = load_tile_metadata(data_cfg["root"], cfg["dataset"])
    sub = select_subset(meta, cfg["n_centres"], cfg["tiles_per_centre"], cfg["seed"])
    out = start_run(cfg["run_id"], {"subset": cfg})
    cols = ["tile_id", "dataset", "centre", "label", "slide_id", "patch_id", "patient_id", "pathorob_subset"]
    sub[cols].to_csv(out / "subset_tiles.csv", index=False)
    summary = {
        "n_tiles": len(sub), "n_slides": int(sub.slide_id.nunique()), "n_patients": int(sub.patient_id.nunique()),
        "n_centres": int(sub.centre.nunique()), "n_labels": int(sub.label.nunique()),
        "tiles_per_centre": sub.groupby("centre").size().to_dict(),
        "tiles_per_label": sub.groupby("label").size().to_dict(),
    }
    write_json(out / "subset_summary.json", summary)
    print(f"{summary['n_tiles']} tiles, {summary['n_slides']} slides, {summary['n_centres']} centres, "
          f"{summary['n_labels']} labels -> {out / 'subset_tiles.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
