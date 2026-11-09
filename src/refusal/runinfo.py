"""Run bookkeeping (CLAUDE.md rule 6): results/<run_id>/ gets the exact config, seed and git commit."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import yaml

# everything that determines what a run computes; untracked files here also make the tree "dirty"
CODE_PATHS = ("src", "scripts", "configs", "tests", "Dockerfile", "Makefile", "requirements.txt",
              "requirements-nodeps.txt")


def git_commit() -> tuple[str | None, bool | None]:
    """(commit, dirty) of the mounted repo; (None, None) when no repo is available.

    ``dirty`` counts modified *and untracked* files under CODE_PATHS, so code that is not in the
    recorded commit is never reported as clean.
    """
    try:
        run = lambda *a: subprocess.run(  # noqa: E731
            ["git", "-c", "safe.directory=*", *a], capture_output=True, text=True, check=True
        ).stdout.strip()
        commit = run("rev-parse", "HEAD")
        dirty = bool(run("status", "--porcelain", "--untracked-files=all", "--", *CODE_PATHS))
        return commit, dirty
    except (OSError, subprocess.CalledProcessError):
        return None, None


def code_hash(root: str | Path = ".") -> str:
    """SHA-256 over the files under CODE_PATHS (path + content), independent of git."""
    h = hashlib.sha256()
    root = Path(root)
    files = []
    for p in CODE_PATHS:
        q = root / p
        files += [q] if q.is_file() else sorted(f for f in q.rglob("*") if f.is_file() and "__pycache__" not in f.parts)
    for f in sorted(files):
        h.update(f.relative_to(root).as_posix().encode())
        h.update(f.read_bytes())
    return h.hexdigest()


def start_run(run_id: str, configs: dict[str, dict], results_root: str | Path = "results") -> Path:
    """Create results/<run_id>/, write every config used plus run metadata; return the folder."""
    out = Path(results_root) / run_id
    out.mkdir(parents=True, exist_ok=True)
    for name, cfg in configs.items():
        (out / f"config_{name}.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    commit, dirty = git_commit()
    write_json(out / "run.json", {
        "run_id": run_id,
        "git_commit": commit,             # commit of the mounted repo (None: no repo available)
        "git_dirty": dirty,               # True if code differs from that commit (incl. untracked files)
        "code_sha256": code_hash(),       # hash of src/, scripts/, configs/, ... as actually run
        "image_git_commit": os.environ.get("GIT_COMMIT"),  # commit baked into the Docker image
        "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "host": platform.node(),
        "python": platform.python_version(),
    })
    return out


def write_json(path: str | Path, obj: dict) -> None:
    Path(path).write_text(json.dumps(obj, indent=2, default=str) + "\n", encoding="utf-8")


def config_fingerprint(cfg: dict, ignore: tuple[str, ...] = ("batch_size",)) -> str:
    """Stable hash of the settings that change the output (batch size does not)."""
    keep = {k: v for k, v in cfg.items() if k not in ignore}
    return hashlib.sha256(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest()[:16]
