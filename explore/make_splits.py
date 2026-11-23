"""EXPLORATION: sandbox splits, seeds 300-309, with the study's v2.3 generator (scripts/make_splits.py, unchanged).

Asserts before anything is drawn that the config holds only sandbox seeds (never vault seeds 400-409, never study
seeds), and afterwards that every sandbox split differs from every study split of its level.

    python explore/make_splits.py            # -> explore/results/splits/
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sandbox  # noqa: E402

CONFIG = "explore/configs/sandbox_splits.yaml"
STUDY_SPLITS = ["results/splits_v23", "results/m7/splits_dev", "results/m7/splits_eval"]


def main() -> int:
    cfg = yaml.safe_load(Path(CONFIG).read_text(encoding="utf-8"))
    sandbox.assert_sandbox_seeds(cfg["seeds"])                       # vault seeds 400-409 are never drawn
    assert Path(cfg["out_dir"]).resolve() == (sandbox.RESULTS / "splits").resolve()
    import make_splits                                               # scripts/make_splits.py (study code, read-only)
    rc = make_splits.main(["--config", CONFIG])
    from run_m7 import check_new_splits                              # roles differ from every study split
    names = sandbox.split_names()
    info = check_new_splits(Path(cfg["out_dir"]), names, [d for d in STUDY_SPLITS if Path(d).is_dir()])
    sandbox.write_run(sandbox.RESULTS / "splits" / "sandbox_check.json", {"new_split_check": info})
    print("sandbox splits differ from the study splits:", info["pairs_compared"], "pairs compared")
    return rc


if __name__ == "__main__":
    sys.exit(main())
