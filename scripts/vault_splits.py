"""Draw the vault splits ONCE (methodology v2.14 §15c): seeds 400-409, the study's v2.3 generator (scripts/make_splits.py,
unchanged) with configs/vault_splits.yaml.

Before anything is drawn: the tree is clean and committed (so the pre-registration commit precedes the draw), the
config's seeds are the vault seeds 400-409 and differ from every earlier seed (configs/vault_scores.yaml
``earlier_seeds``: study 0-9, 100-109, 200-209; sandbox 300-309), and no vault split exists yet. After drawing: no vault
split has the same patient roles as any earlier split of its level (every reference split folder).

    python scripts/vault_splits.py      # -> results/vault/splits/
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from refusal.runinfo import git_commit, write_json
from refusal.vault_scores import assert_new_seeds

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_splits  # noqa: E402
from run_m7 import check_new_splits  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default="configs/vault_splits.yaml")
    ap.add_argument("--scores-config", default="configs/vault_scores.yaml")
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    sc = yaml.safe_load(Path(args.scores_config).read_text(encoding="utf-8"))
    commit, dirty = git_commit()
    assert commit and dirty is False, f"the vault splits are drawn from a clean committed tree (commit {commit}, dirty {dirty})"
    assert_new_seeds(cfg["seeds"], sc["earlier_seeds"])
    from run_vault import check_preregistration
    prereg = check_preregistration(sc)                      # the pre-registration commit precedes the draw
    assert cfg["seeds"] == sc["seeds"] and cfg["levels"] == sc["levels"] and cfg["out_dir"] == sc["splits_dir"]
    out = Path(cfg["out_dir"])
    assert not list(out.glob("*_seed*.csv")), f"{out} already holds vault splits: they are drawn once"
    rc = make_splits.main(["--config", args.config])
    names = [f"{lv}_seed{s}" for lv in cfg["levels"] for s in cfg["seeds"]]
    info = check_new_splits(out, names, sc["reference_splits_dirs"])
    write_json(out / "vault_check.json", {"commit": commit, "preregistration": prereg, "new_split_check": info})
    print(f"vault splits differ from every earlier split: {info['pairs_compared']} pairs compared")
    return rc


if __name__ == "__main__":
    sys.exit(main())
