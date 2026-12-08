"""Replication level 2 (M6): rerun the experiments from embeddings and compare them with the committed results.

Every step reruns the study's own script unchanged, but writes into repro/ (git-ignored) instead of results/, so the
committed results are never touched. Then every regenerated file (per-query tables, thresholds, split metrics) is
compared with its committed counterpart: same rows, same columns, text equal, numbers equal within --rtol / --atol.

Steps (per encoder; all CPU, from cached embeddings under features/):
  stage1       Stage 1, patient level, v2.3 splits        run_stage1_patient.py  configs/m2b_stage1.yaml
  stage1_v22   Stage 1, patient level, v2.2 splits (check) run_stage1_patient.py configs/m2b_stage1_v22splits.yaml
  stage1_tile  Stage 1, single tile, v2.2 splits          run_stage1.py          configs/m2_stage1.yaml
  stage2       Stage 2, unseen sites                       run_stage2_patient.py  configs/m4a_stage2.yaml
  stage2_4x4   Stage 2, PathoROB TCGA 4x4 design           run_stage2_patient.py  configs/m4a_tcga4x4.yaml
  stage3       Stage 3, every repair                        run_stage3_patient.py  configs/m4b_stage3.yaml
  m7_dev       M7 development (seeds 100-109)               run_m7.py              configs/m7_dev.yaml
  m7_eval      M7 evaluation (seeds 200-209)                run_m7.py              configs/m7_scores.yaml
  vault        vault evaluation (seeds 400-409)             run_vault.py           configs/vault_scores.yaml (*)
  m5           M5 Phase 4 Track M, main set (seeds 500-509) run_m5.py --track m    configs/m5_run.yaml (*)

(*) these scripts run all their encoders together. For a subset (e.g. ResNet-50 only, the released embeddings) a
derived config with the subset and the repro/ output folder is written to repro/configs/; the multi-model score CMC
(cmc, cmc_soft4) then needs all four encoders and is left out of the comparison. Every other score is per encoder.
The oracle centring check (supplement, scripts/oracle_centring.py) writes only under results/: rerun it with
`make oracle-centring` in a clean clone and compare with `git diff`.

Statistics (--stats; no embeddings needed, all encoders): the bootstrap CIs, Wilcoxon / Holm tests and decision rules
are rerun from the committed per-query files (which the steps above regenerate) for the Stage 1 summary
(summarise_stage1.py), the M7 evaluation decision (m7_decide.py) and the vault decision (vault_decide.py): the
committed run folder is copied to repro/stats/<name>/, the script writes its statistics there, and they are compared
with the committed ones. The other statistics scripts (rq2_stage2.py, rq2_posthoc.py, rq3_stage3.py, h6_pairs.py,
cluster_pooled.py, m5_stats.py) write only into results/: rerun their make targets (stage2-patient's last line,
stage2-posthoc, m3-stage23's rq3 line, h6-pairs, cluster-pooled, m5-stats) in a clean clone and compare with `git diff`.
Level 1 (make reproduce-figures) regenerates the tables from the committed statistics; it does not rerun them.

    python scripts/reproduce_experiments.py --encoders resnet50                    # every step, every split
    python scripts/reproduce_experiments.py --encoders conch_v15 --levels far --steps stage1 stage2 stage3
    python scripts/reproduce_experiments.py --compare-only --encoders resnet50     # compare an earlier rerun
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
REPRO = Path("repro")
ALL_ENCODERS = ["conch_v15", "resnet50", "uni2_h", "virchow2"]
TOGETHER = {"vault", "m5"}                       # steps whose script runs all its encoders in one process
STEPS = {   # name -> (script, config, committed results root, out-dir flag or derived-config key, supports --splits)
    "stage1": ("run_stage1_patient.py", "configs/m2b_stage1.yaml", "results/m2b_stage1", "--out-dir", True),
    "stage1_v22": ("run_stage1_patient.py", "configs/m2b_stage1_v22splits.yaml", "results/m2b_stage1_v22splits",
                   "--out-dir", True),
    "stage1_tile": ("run_stage1.py", "configs/m2_stage1.yaml", "results/m2_stage1", "--out-dir", True),
    "stage2": ("run_stage2_patient.py", "configs/m4a_stage2.yaml", "results/m4a_stage2", "--out-dir", True),
    "stage2_4x4": ("run_stage2_patient.py", "configs/m4a_tcga4x4.yaml", "results/m4a_tcga4x4", "--out-dir", True),
    "stage3": ("run_stage3_patient.py", "configs/m4b_stage3.yaml", "results/m4b_stage3", "--out-dir", True),
    "m7_dev": ("run_m7.py", "configs/m7_dev.yaml", "results/m7/dev", "--out-dir", True),
    "m7_eval": ("run_m7.py", "configs/m7_scores.yaml", "results/m7/eval", "--out-dir", True),
    "vault": ("run_vault.py", "configs/vault_scores.yaml", "results/vault/eval", "out_dir", False),
    "m5": ("run_m5.py", "configs/m5_run.yaml", "results/m5/eval/main/track_m", "eval_dir", False),
}
# --stats: name -> (script, config, committed run folder, folders the script reads, statistics outputs to compare)
STATS = {
    "stage1_summary": ("summarise_stage1.py", "configs/m2b_stage1.yaml", "results/m2b_stage1", ALL_ENCODERS,
                       ["summary.csv", "differences.csv", "wilcoxon.csv", "summary.md", "plausibility.json"]),
    "m7_decision": ("m7_decide.py", "configs/m7_scores.yaml", "results/m7/eval", ["seen", "unseen"],
                    ["decision/scores.csv", "decision/comparisons.csv", "decision/decisions.csv"]),
    "vault_decision": ("vault_decide.py", "configs/vault_scores.yaml", "results/vault/eval", ["seen", "unseen"],
                       ["decision/scores.csv", "decision/comparisons.csv", "decision/decisions.csv"]),
}
SKIP_FILES = {"run.json", "inputs.json", "similarity.json"}       # run metadata: times, commit, host
MULTI_MODEL = ("cmc",)                                            # needs all four encoders


def repro_root(step: str) -> Path:
    return REPRO / STEPS[step][2].removeprefix("results/")


def split_names(cfg: dict, levels: list[str] | None) -> list[str] | None:
    if not levels:
        return None
    lv = [x for x in cfg.get("levels", []) if x in levels]
    return [f"{x}_seed{s}" for x in lv for s in cfg["seeds"]]


def derived_config(step: str, encoders: list[str]) -> Path:
    """Copy of the step's config with the encoder subset and the repro/ output folder (vault, m5)."""
    script, config, _, key, _ = STEPS[step]
    cfg = yaml.safe_load((ROOT / config).read_text(encoding="utf-8"))
    if step == "vault":
        # run_vault.py refuses to run when the frozen implementation changed since the pre-registered code_commit (the
        # once-only study run). M5 later touched src/ (splits.py: an off-by-default option, v2.19; wsi.py: new), so
        # the replication rerun points the check at HEAD and records what changed; equal outputs then show that the
        # current code reproduces the committed vault run. The study config itself is not changed.
        from run_vault import FROZEN_CODE                                   # noqa: E402  (scripts/ on sys.path)
        git = ["git", "-c", "safe.directory=*"]
        head = subprocess.run(git + ["rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()
        changed = subprocess.run(git + ["diff", "--name-only", cfg["code_commit"], "HEAD", "--", *FROZEN_CODE],
                                 cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
        cfg["replication"] = {"preregistered_code_commit": cfg["code_commit"], "rerun_code_commit": head,
                              "frozen_code_changed_since": changed}
        print(f"[vault] replication rerun at {head[:7]}; frozen code changed since the pre-registered "
              f"{cfg['code_commit'][:7]}: {changed or 'nothing'}", flush=True)
        cfg["code_commit"] = head
        cfg["encoders"] = [e for e in cfg["encoders"] if e in encoders]
        cfg["layer_files_sha256"] = {e: v for e, v in cfg["layer_files_sha256"].items() if e in encoders}
        cfg["out_dir"] = repro_root(step).as_posix()
    else:
        cfg["track_m"]["encoders"] = [e for e in cfg["track_m"]["encoders"] if e in encoders]
        cfg["eval_dir"] = (REPRO / "m5" / "eval").as_posix()
    out = ROOT / REPRO / "configs" / Path(config).name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"# derived by scripts/reproduce_experiments.py from {config} (encoders {encoders})\n"
                   + yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return out.relative_to(ROOT)


def run_step(step: str, encoders: list[str], levels: list[str] | None) -> list[dict]:
    script, config, _, flag, has_splits = STEPS[step]
    cfg = yaml.safe_load((ROOT / config).read_text(encoding="utf-8"))
    names = split_names(cfg, levels)
    if levels and not has_splits:
        print(f"[{step}] runs every split (no level filter in {script}); skipped with --levels", flush=True)
        return []
    if levels and not names:
        print(f"[{step}] no split of levels {levels} in {config}; skipped", flush=True)
        return []
    out = repro_root(step)
    if step in TOGETHER:
        subset = [e for e in cfg.get("encoders", cfg.get("track_m", {}).get("encoders", [])) if e in encoders]
        assert not (ROOT / out / "seen").exists(), f"{out} holds an earlier rerun: delete it to rerun"
        cmds = [[sys.executable, f"scripts/{script}", "--config", derived_config(step, subset).as_posix()]
                + (["--set", "main", "--track", "m"] if step == "m5" else [])]
    else:
        cmds = [[sys.executable, f"scripts/{script}", "--config", config, "--encoder", e, flag, out.as_posix()]
                + (["--splits", *names] if names else []) for e in encoders]
    log = []
    for c in cmds:
        t0 = time.time()
        print(f"[{step}] {' '.join(c[1:])}", flush=True)
        subprocess.run(c, cwd=ROOT, check=True)
        log.append({"step": step, "command": " ".join(c[1:]), "seconds": round(time.time() - t0, 1)})
    return log


# --- comparison ----------------------------------------------------------------------------------------------------
def _drop_multi_model(df: pd.DataFrame) -> pd.DataFrame:
    df = df[[c for c in df.columns if not any(m in c for m in MULTI_MODEL)]]
    if "score" in df.columns:
        df = df[~df["score"].astype(str).str.contains("|".join(MULTI_MODEL))]
    return df.reset_index(drop=True)


def compare_frames(new: pd.DataFrame, old: pd.DataFrame, rtol: float, atol: float) -> tuple[bool, str]:
    if list(new.columns) != list(old.columns):
        return False, f"columns differ: only new {sorted(set(new.columns) - set(old.columns))}, " \
                      f"only committed {sorted(set(old.columns) - set(new.columns))}"
    if len(new) != len(old):
        return False, f"rows {len(new)} vs committed {len(old)}"
    worst = 0.0
    for c in new.columns:
        a, b = new[c], old[c]
        if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
            x, y = a.to_numpy(float), b.to_numpy(float)
            same_nan = np.isnan(x) == np.isnan(y)
            ok = same_nan & (np.isnan(x) | np.isclose(x, y, rtol=rtol, atol=atol))
            if not ok.all():
                i = int(np.argmin(ok))
                return False, f"column {c}: row {i} {x[i]!r} vs committed {y[i]!r} ({int((~ok).sum())} rows differ)"
            fin = np.isfinite(x) & np.isfinite(y)
            d = np.abs(x[fin] - y[fin])
            worst = max(worst, float(d.max()) if d.size else 0.0)
        elif not (a.astype(str).fillna("") == b.astype(str).fillna("")).all():
            i = int(np.argmin((a.astype(str) == b.astype(str)).to_numpy()))
            return False, f"column {c}: row {i} {a.iloc[i]!r} vs committed {b.iloc[i]!r}"
    return True, f"max |diff| {worst:.2e}"


def compare_file(f: Path, old: Path, rtol: float, atol: float, multi_model: bool) -> tuple[bool, str]:
    """One regenerated file vs its committed counterpart (CSV / CSV.GZ with tolerance, JSON with tolerance, text)."""
    if not old.is_file():
        return False, "no committed counterpart"
    if f.suffix == ".json":
        a, b = json.loads(f.read_text(encoding="utf-8")), json.loads(old.read_text(encoding="utf-8"))
        return _compare_json(a, b, rtol, atol)
    if f.suffix in {".md", ".txt"}:
        same = f.read_text(encoding="utf-8") == old.read_text(encoding="utf-8")
        return same, "text equal" if same else "text differs"
    new, com = pd.read_csv(f, low_memory=False), pd.read_csv(old, low_memory=False)
    if "split" in new.columns and "split" in com.columns:       # a level subset: the committed rows of those splits
        com = com[com["split"].isin(set(new["split"]))].reset_index(drop=True)
    if not multi_model:
        new, com = _drop_multi_model(new), _drop_multi_model(com)
    return compare_frames(new, com, rtol, atol)


def _compared(f: Path) -> bool:
    return f.is_file() and f.name not in SKIP_FILES and f.suffix not in {".yaml", ".log"} \
        and not f.name.startswith("config_") and f.parent.name != "runtime"


def compare_tree(new_root: Path, old_root: Path, rtol: float, atol: float, multi_model: bool,
                 full: bool = True) -> list[dict]:
    """Every regenerated file vs the committed one; with full (no --levels), also every committed per-query,
    threshold and split-metric file that the rerun did not produce (a partial rerun must not PASS)."""
    rows = []
    for f in sorted(p for p in (ROOT / new_root).rglob("*") if _compared(p)):
        rel = f.relative_to(ROOT / new_root)
        ok, detail = compare_file(f, ROOT / old_root / rel, rtol, atol, multi_model)
        rows.append({"file": (new_root / rel).as_posix(), "committed": (old_root / rel).as_posix(), "ok": ok,
                     "detail": detail})
    if full:
        for o in sorted((ROOT / old_root).rglob("*")):
            rel = o.relative_to(ROOT / old_root)
            wanted = o.is_file() and ("per_query" in rel.parts or o.name in {"thresholds.csv", "split_metrics.csv"})
            if wanted and not (ROOT / new_root / rel).is_file():
                rows.append({"file": (new_root / rel).as_posix(), "committed": (old_root / rel).as_posix(),
                             "ok": False, "detail": "committed file not regenerated"})
    return rows


def run_stats(rtol: float, atol: float) -> tuple[list[dict], list[dict]]:
    """--stats: rerun the statistics scripts on copies of the committed run folders and compare their outputs."""
    import shutil
    rows, log = [], []
    for name, (script, config, root, reads, outputs) in STATS.items():
        dst = REPRO / "stats" / name
        shutil.rmtree(ROOT / dst, ignore_errors=True)
        for d in reads:
            if (ROOT / root / d).is_dir():
                shutil.copytree(ROOT / root / d, ROOT / dst / d)
        c = [sys.executable, f"scripts/{script}", "--config", config, "--out-dir", dst.as_posix()]
        t0 = time.time()
        print(f"[stats] {' '.join(c[1:])}", flush=True)
        subprocess.run(c, cwd=ROOT, check=True)
        log.append({"step": f"stats:{name}", "command": " ".join(c[1:]), "seconds": round(time.time() - t0, 1)})
        for o in outputs:
            ok, detail = compare_file(ROOT / dst / o, ROOT / root / o, rtol, atol, True) \
                if (ROOT / dst / o).is_file() else (False, "not written by the rerun")
            rows.append({"step": f"stats:{name}", "file": (dst / o).as_posix(), "committed": f"{root}/{o}",
                         "ok": ok, "detail": detail})
    return rows, log


def _compare_json(a, b, rtol, atol, path="") -> tuple[bool, str]:
    skip = {"seconds", "time", "timestamp", "started", "finished", "git_commit", "git_dirty", "image_git_commit",
            "host", "hostname", "elapsed"}
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if any(s in k for s in skip):
                continue
            if k not in a or k not in b:
                return False, f"{path}/{k} missing on one side"
            ok, d = _compare_json(a[k], b[k], rtol, atol, f"{path}/{k}")
            if not ok:
                return ok, d
        return True, "equal"
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return (bool(np.isclose(a, b, rtol=rtol, atol=atol)) or (a != a and b != b)), f"{path}: {a} vs {b}"
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            ok, d = _compare_json(x, y, rtol, atol, f"{path}[{i}]")
            if not ok:
                return ok, d
        return True, "equal"
    return a == b, f"{path}: {a!r} vs {b!r}"


def committed_roots(step: str, encoders: list[str]) -> list[tuple[Path, Path]]:
    """(rerun folder, committed folder) pairs of one step, per encoder (and site / repair)."""
    new, old = repro_root(step), Path(STEPS[step][2])
    pairs = []
    if step in ("vault", "m5", "m7_dev", "m7_eval"):
        pairs += [(new / s / e, old / s / e) for s in ("seen", "unseen") for e in encoders]
    elif step == "stage2_4x4":
        pairs += [(new / d / e, old / d / e) for d in ("seen", "unseen", "unseen_gpcc_jhu") for e in encoders]
    elif step == "stage3":
        for d in sorted(p.name for p in (ROOT / new).iterdir() if p.is_dir()) if (ROOT / new).is_dir() else []:
            pairs += [(new / d / e, old / d / e) for e in encoders if (ROOT / new / d / e).is_dir()]
    else:
        pairs += [(new / e, old / e) for e in encoders]
    return [(n, o) for n, o in pairs if (ROOT / n).is_dir()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--encoders", nargs="+", default=["resnet50"], choices=ALL_ENCODERS)
    ap.add_argument("--steps", nargs="+", default=list(STEPS), choices=list(STEPS))
    ap.add_argument("--levels", nargs="+", help="only these levels (far near very_near); steps without a split "
                                               "filter are skipped")
    ap.add_argument("--rtol", type=float, default=1e-6)
    ap.add_argument("--atol", type=float, default=1e-9)
    ap.add_argument("--compare-only", action="store_true")
    ap.add_argument("--stats", action="store_true", help="also rerun and compare the statistics (see above)")
    ap.add_argument("--stats-only", action="store_true", help="only the statistics (no embeddings needed)")
    args = ap.parse_args(argv)
    t0 = time.time()
    log: list[dict] = []
    steps = [] if args.stats_only else args.steps
    if not args.compare_only:
        for step in steps:
            log += run_step(step, args.encoders, args.levels)
    multi_model = set(args.encoders) == set(ALL_ENCODERS)
    rows = []
    for step in steps:
        pairs = committed_roots(step, args.encoders)
        n_before = len(rows)
        for new, old in pairs:
            rows += [r | {"step": step} for r in compare_tree(new, old, args.rtol, args.atol, multi_model,
                                                              full=not args.levels)]
        if len(rows) == n_before and not (args.levels and not STEPS[step][4]):
            rows.append({"step": step, "file": repro_root(step).as_posix(), "committed": STEPS[step][2],
                         "ok": False, "detail": "nothing was compared for this step (not run?)"})
    if args.stats or args.stats_only:
        srows, slog = run_stats(args.rtol, args.atol)
        rows += srows
        log += slog
    rep = pd.DataFrame(rows, columns=["step", "file", "committed", "ok", "detail"])
    out = ROOT / REPRO / "comparison.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    rep.to_csv(out, index=False, lineterminator="\n")
    summary = {"encoders": args.encoders, "steps": args.steps, "levels": args.levels, "rtol": args.rtol,
               "atol": args.atol, "cmc_compared": multi_model, "files": len(rep), "failed": int((~rep.ok).sum()),
               "minutes": round((time.time() - t0) / 60, 1), "runs": log}
    vcfg = ROOT / REPRO / "configs" / "vault_scores.yaml"
    if "vault" in steps and vcfg.is_file():       # the vault rerun's record of frozen-code changes (derived_config)
        summary["vault_replication"] = yaml.safe_load(vcfg.read_text(encoding="utf-8")).get("replication")
    (ROOT / REPRO / "comparison.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    for step, g in rep.groupby("step", sort=False):
        print(f"{step:12s} {int(g.ok.sum())}/{len(g)} files equal within tolerance")
    for r in rep[~rep.ok].itertuples():
        print(f"FAIL {r.file}: {r.detail}")
    ok = len(rep) > 0 and bool(rep.ok.all())
    print(f"{'PASS' if ok else 'FAIL'}: {int(rep.ok.sum())}/{len(rep)} files ({out.relative_to(ROOT).as_posix()})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
