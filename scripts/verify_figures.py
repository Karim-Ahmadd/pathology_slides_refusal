"""Replication level 1 check (M6): are the regenerated figures and tables identical to the committed ones?

After `make figures` (figures/make_all.py), every file under figures/out/ that is committed at HEAD is compared with
its committed version:
- figures (.pdf, .png), tables (.csv, .md, .tex), paper_numbers*.json(.gz): byte-identical;
- sidecars (<name>.json): identical except `git_commit` and `code_dirty` (they record the commit that ran the
  script); the input hashes must be identical, so the same result files were read.
Prints one line per difference and PASS / FAIL; writes nothing.

    python scripts/verify_figures.py [--dir figures/out] [--ref HEAD]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GIT = ["git", "-c", "safe.directory=*"]
RUN_FIELDS = {"git_commit", "code_dirty"}


def committed_files(folder: str, ref: str) -> list[str]:
    out = subprocess.run(GIT + ["ls-tree", "-r", "--name-only", ref, "--", folder], cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout
    return [p for p in out.split("\n") if p]


def committed_bytes(path: str, ref: str) -> bytes:
    return subprocess.run(GIT + ["show", f"{ref}:{path}"], cwd=ROOT, capture_output=True, check=True).stdout


def is_sidecar(path: str, data: bytes) -> bool:
    if not path.endswith(".json") or Path(path).name.startswith("paper_numbers"):
        return False
    try:
        meta = json.loads(data)
    except ValueError:
        return False
    return isinstance(meta, dict) and {"script", "inputs", "outputs"} <= set(meta)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default="figures/out")
    ap.add_argument("--ref", default="HEAD")
    args = ap.parse_args(argv)
    files = committed_files(args.dir, args.ref)
    bad, n_side = [], 0
    for p in files:
        local = ROOT / p
        if not local.is_file():
            bad.append(f"missing: {p}")
            continue
        old, new = committed_bytes(p, args.ref), local.read_bytes()
        if is_sidecar(p, old):
            n_side += 1
            a, b = json.loads(old), json.loads(new)
            for d in (a, b):
                for k in RUN_FIELDS:
                    d.pop(k, None)
            if a != b:
                keys = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
                bad.append(f"sidecar differs ({', '.join(keys)}): {p}")
        elif old != new:
            bad.append(f"content differs: {p}")
    extra = sorted({q.relative_to(ROOT).as_posix() for q in (ROOT / args.dir).rglob("*") if q.is_file()} - set(files))
    for p in bad:
        print(p)
    for p in extra:
        print(f"not committed (ignored): {p}")
    print(f"{'PASS' if not bad else 'FAIL'}: {len(files) - len(bad)}/{len(files)} committed files reproduced "
          f"({len(files) - n_side} outputs byte-identical, {n_side} sidecars with identical inputs)")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
