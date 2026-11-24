"""Vault evaluation run (methodology v2.14 §15c; post-study addition), all four encoders. CPU, cached embeddings.

Run ONCE, from a clean committed tree, after the pre-registration commit (configs/vault_scores.yaml) and after the
vault splits were drawn (scripts/vault_splits.py, seeds 400-409). For every split and encoder: the study retrieval and
r1-r3, tile consensus (reference), the layer retrievals, and the candidates ctrl_r1r3, c_r1r3_lcs (single encoder) and
cmc (multi-model) of ``refusal.vault_scores``; thresholds from the Group A calibration set (§6 rules), frozen for the
seen-site and unseen-site queries (``refusal.vault_pipeline``).

Checks before anything is scored: clean tree (phase eval), the pre-registered code_commit is an ancestor of HEAD with
no change to the implementation since, the split seeds are the vault seeds and differ from every
earlier seed, and no vault split has the same patient roles as any earlier split of its level; the layer embeddings'
fingerprints match the pinned encoder configs, the pre-registered layers and the tile set.

Writes under <out_dir>/ (results/vault/eval/):
  seen/<encoder>/    per_query/<split>.csv.gz (Group A test patients), thresholds.csv, split_metrics.csv
  unseen/<encoder>/  the same for Group B patients (the same frozen thresholds)
  inputs.json        per-encoder records (timings, similarity checks, layer fingerprints), new-split check

    python scripts/run_vault.py --config configs/vault_scores.yaml
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pandas as pd
import yaml

from refusal.data.pathorob import load_tile_metadata
from refusal.layer_features import check_layer_spec, layer_names
from refusal.runinfo import git_commit, start_run, write_json
from refusal.vault_pipeline import evaluate_split, load_encoder, patient_table, score_encoder_splits
from refusal.vault_scores import assert_new_seeds

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_m7 import check_new_splits  # noqa: E402


def prepare(cfg: dict) -> dict:
    """Layer names from the pre-registered layer specification (asserted equal to the extraction code's)."""
    check_layer_spec(cfg["layers"])
    cfg = dict(cfg)
    cfg["layer_names"] = {e: layer_names(e, cfg["layers"]) for e in cfg["encoders"]}
    return cfg


# the implementation pinned by code_commit (the vault configs are the pre-registration itself, committed after it)
FROZEN_CODE = ["src", "scripts/run_vault.py", "scripts/vault_splits.py", "scripts/make_splits.py", "scripts/run_m7.py"]


def check_preregistration(cfg: dict) -> dict:
    """The pre-registration commit filled ``code_commit`` and ``layer_files_sha256``: the implementation at HEAD is the
    one of code_commit (no change under FROZEN_CODE) and code_commit is an ancestor of HEAD."""
    import subprocess
    c = cfg.get("code_commit")
    assert c, "configs/vault_scores.yaml: code_commit is empty (fill it in the pre-registration commit)"
    assert set(cfg.get("layer_files_sha256") or {}) == set(cfg["encoders"]), "layer_files_sha256 not filled"
    git = ["git", "-c", "safe.directory=*"]
    anc = subprocess.run(git + ["merge-base", "--is-ancestor", c, "HEAD"], capture_output=True)
    assert anc.returncode == 0, f"code_commit {c} is not an ancestor of HEAD"
    diff = subprocess.run(git + ["diff", "--name-only", c, "HEAD", "--", *FROZEN_CODE], capture_output=True,
                          text=True, check=True).stdout.split()
    assert not diff, f"implementation changed since the pre-registered code_commit {c}: {diff}"
    return {"code_commit": c, "frozen_paths": FROZEN_CODE}


class Writer:
    """One output folder (per_query/, thresholds.csv, split_metrics.csv) for one encoder and site."""

    def __init__(self, root: Path, site: str, encoder: str, cfg: dict):
        self.dir = root / site / encoder
        start_run(self.dir.relative_to(root.parent).as_posix(), {"vault": cfg, "encoder": {"name": encoder}},
                  results_root=root.parent)
        (self.dir / "per_query").mkdir(parents=True, exist_ok=True)
        self.thr, self.rows = [], []

    def add(self, name: str, level: str, seed: int, encoder: str, per: pd.DataFrame, thr: pd.DataFrame, point: dict):
        per = per.copy()
        for i, (c, v) in enumerate([("split", name), ("level", level), ("seed", seed), ("encoder", encoder)]):
            per.insert(i, c, v)
        per.to_csv(self.dir / "per_query" / f"{name}.csv.gz", index=False, lineterminator="\n")
        self.thr.append(thr.assign(split=name, level=level, seed=seed))
        self.rows += [{"split": name, "level": level, "seed": seed, "metric": k[0], "score": k[1], "rule": k[2],
                       "alpha": k[3], "value": v} for k, v in point.items()]

    def close(self):
        pd.concat(self.thr).to_csv(self.dir / "thresholds.csv", index=False, lineterminator="\n")
        pd.DataFrame(self.rows).to_csv(self.dir / "split_metrics.csv", index=False, lineterminator="\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/vault_scores.yaml")
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    args = ap.parse_args(argv)
    cfg = prepare(yaml.safe_load(Path(args.config).read_text(encoding="utf-8")))
    assert cfg["phase"] == "eval"
    commit, dirty = git_commit()
    assert commit and dirty is False, f"the vault evaluation needs a clean committed tree (commit {commit}, dirty {dirty})"
    assert_new_seeds(cfg["seeds"], cfg["earlier_seeds"])
    prereg = check_preregistration(cfg)
    data_cfg = yaml.safe_load(Path(args.data_config).read_text(encoding="utf-8"))
    out = Path(cfg["out_dir"])
    assert not (out / "seen").exists(), f"{out} already holds a vault run: the vault is evaluated once"
    splits_dir = Path(cfg["splits_dir"])
    names = [f"{lv}_seed{s}" for lv in cfg["levels"] for s in cfg["seeds"]]
    new_check = check_new_splits(splits_dir, names, cfg["reference_splits_dirs"])
    splits = {n: pd.read_csv(splits_dir / f"{n}.csv", dtype={"cal_tile_id": str}) for n in names}

    meta = load_tile_metadata(data_cfg["root"], cfg["dataset"])
    meta = meta.sort_values("tile_id", kind="mergesort").reset_index(drop=True)
    patients, codes = patient_table(meta)
    label_names = sorted(meta.label.unique())
    records = {}
    base: dict[str, dict] = {n: {} for n in names}
    for e in cfg["encoders"]:                                            # phase 1: one encoder in memory at a time
        enc_cfg = yaml.safe_load(Path(f"configs/encoders/{e}.yaml").read_text(encoding="utf-8"))
        data, rec = load_encoder(e, meta, codes, cfg, enc_cfg)
        assert rec["layer_fingerprint"]["files_sha256"] == cfg["layer_files_sha256"][e],             f"{e}: layer files differ from the pre-registered ones"
        t0 = time.time()
        for n, sc in score_encoder_splits(data, patients, label_names, splits, cfg["k"]).items():
            base[n][e] = sc
        rec["seconds_scoring_all_splits"] = round(time.time() - t0, 1)
        records[e] = rec
        del data
        print(f"{e}: {rec}", flush=True)
    w = {(site, e): Writer(out, site, e, cfg) for site in ("seen", "unseen") for e in cfg["encoders"]}
    write_json(out / "inputs.json", {"encoders": records, "new_split_check": new_check, "n_patients": len(patients),
                                     "commit": commit, "preregistration": prereg})
    for i, n in enumerate(names):                                        # phase 2: candidates, thresholds, tables
        level, seed = n.rsplit("_seed", 1)
        res = evaluate_split(base[n], patients, label_names, splits[n], cfg)
        for e, r in res.items():
            w[("seen", e)].add(n, level, int(seed), e, r.per_seen, r.thresholds, r.point_seen)
            w[("unseen", e)].add(n, level, int(seed), e, r.per_unseen, r.thresholds, r.point_unseen)
        print(f"[{i + 1}/{len(names)}] {n}: AURC seen/unseen " + "; ".join(
            f"{e} " + " ".join(f"{s} {r.point_seen[('aurc', s, '', '')]:.3f}/{r.point_unseen[('aurc', s, '', '')]:.3f}"
                               for s in (cfg["primary_scores"][e], "ctrl_r1r3", "c_r1r3_lcs", "cmc"))
            for e, r in res.items()), flush=True)
    for wr in w.values():
        wr.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
