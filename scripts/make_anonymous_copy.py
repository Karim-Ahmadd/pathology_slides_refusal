"""Anonymised copy of the repository for double-blind review (M6). Builds release/anonymous/ (git-ignored); it is
never pushed or uploaded by this script.

Source: the committed tree at HEAD (`git archive`), so untracked local files never leak in. Removed: the `.claude/`
folder (agent configuration). Replaced in every text file:
- author, supervisor, institution and course names (PUBLIC_IDENTIFIERS below: they are already in the public
  repository's CLAUDE.md, so listing them here reveals nothing new);
- every author / committer name and email of the git history, and the git user (read at run time from git, never
  written into the repository);
- the GitHub owner and repository URL, and the user name of the home folder when run on the host (inside Docker the
  home folder is /tmp, so it is not added; the leftover search below still covers the other strings);
Commit author lines (Co-Authored-By, Signed-off-by) are removed. Every replaced string is printed (emails masked),
then every file of the copy - text, binary and gzip-decompressed content - is searched for every string, case-
insensitive; any hit fails the build.

Not anonymised (listed for the reviewer of this copy): the git commit hashes recorded in result and figure sidecars
(they identify the public repository's history if looked up); the repository's own name.

    python scripts/make_anonymous_copy.py [--out release/anonymous]
"""

from __future__ import annotations

import argparse
import gzip
import io
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GIT = ["git", "-c", "safe.directory=*"]
DROP_DIRS = (".claude/",)
# longest first; each maps to its placeholder (already public in the repository's CLAUDE.md)
PUBLIC_IDENTIFIERS = {
    "Dr. Mohamad Watfa": "[supervisor]", "Mohamad Watfa": "[supervisor]", "Watfa": "[supervisor]",
    "Karim Ahmad": "[author]", "Karim-Ahmadd": "[anonymous]",
    "Lebanese American University": "[institution]",
    "CSC689": "[course]",
}
AUTHOR_LINE = re.compile(r"^\s*(Co-Authored-By|Signed-off-by|Author):.*$\n?", re.IGNORECASE | re.MULTILINE)
SHORT_TOKENS_WORD_ONLY = {"LAU"}            # replaced only as whole words (CLAUDE.md contains "LAU" as a substring)


def git(*args: str, check: bool = True) -> str:
    r = subprocess.run(GIT + list(args), cwd=ROOT, capture_output=True, text=True)
    if check and r.returncode:
        raise subprocess.CalledProcessError(r.returncode, args)
    return r.stdout


def identities() -> dict[str, str]:
    """Strings to replace -> placeholder, from the public list, the git history and the remote URL."""
    rep = dict(PUBLIC_IDENTIFIERS)
    people = set(git("log", "--format=%an%n%cn").split("\n")) | {git("config", "user.name", check=False).strip()}
    mails = set(git("log", "--format=%ae%n%ce").split("\n")) | {git("config", "user.email", check=False).strip()}
    for p in people:
        if p and p != "GitHub" and "Claude" not in p:
            rep.setdefault(p, "[author]")
            for part in re.split(r"[\s\-_.]+", p):
                if len(part) >= 4 and part.lower() not in {"github", "claude"}:
                    rep.setdefault(part, "[author]")
    for m in mails:
        if m and "noreply@anthropic.com" not in m and "noreply@github.com" not in m:
            rep.setdefault(m, "[email]")
            if len(m.split("@")[0]) >= 4:                     # short local parts would damage ordinary text
                rep.setdefault(m.split("@")[0], "[author]")
    try:
        url = git("remote", "get-url", "origin").strip()
    except subprocess.CalledProcessError:
        url = ""
    m = re.search(r"github\.com[:/]([^/]+)/([^/.]+)", url)
    if m:
        rep.setdefault(f"https://github.com/{m.group(1)}/{m.group(2)}.git", "[repository URL]")
        rep.setdefault(f"https://github.com/{m.group(1)}/{m.group(2)}", "[repository URL]")
        rep.setdefault(m.group(1), "[anonymous]")
    home = Path.home().name
    if home and home not in {"root", "tmp", "workspace"} and len(home) >= 4:
        rep.setdefault(home, "[user]")
    for t in SHORT_TOKENS_WORD_ONLY:
        rep.setdefault(t, "[institution]")
    return dict(sorted(rep.items(), key=lambda kv: -len(kv[0])))


def mask(s: str) -> str:
    return re.sub(r"([^@\s]{1,2})[^@\s]*@", r"\1***@", s)


def replace_text(text: str, rep: dict[str, str], counts: dict[str, int]) -> str:
    text, n = AUTHOR_LINE.subn("", text)
    counts["<commit author line>"] = counts.get("<commit author line>", 0) + n
    for s, r in rep.items():
        pat = re.compile(rf"\b{re.escape(s)}\b" if s in SHORT_TOKENS_WORD_ONLY else re.escape(s),
                         0 if s in SHORT_TOKENS_WORD_ONLY else re.IGNORECASE)
        text, n = pat.subn(r, text)
        if n:
            counts[s] = counts.get(s, 0) + n
    return text


def searchable(path: Path) -> list[bytes]:
    """The file's bytes; for gzip files the decompressed content (compressed bytes match short strings by chance)."""
    data = path.read_bytes()
    if path.suffix == ".gz":
        try:
            return [gzip.decompress(data)]
        except OSError:
            pass
    return [data]


def is_text(blob: bytes) -> bool:
    try:
        return "\x00" not in blob.decode("utf-8")
    except UnicodeDecodeError:
        return False


def leftovers(folder: Path, rep: dict[str, str]) -> list[str]:
    hits = []
    for f in sorted(p for p in folder.rglob("*") if p.is_file()):
        rel = f.relative_to(folder).as_posix()
        if any(rel.startswith(d) for d in DROP_DIRS):
            hits.append(f"{rel}: dropped folder present")
        raw = searchable(f)
        blobs = [b.lower() for b in raw]
        for s in rep:
            if s in SHORT_TOKENS_WORD_ONLY:     # a 3-letter word: searched in text only (binary bytes match by chance)
                pat = re.compile(rb"\b" + re.escape(s.encode()) + rb"\b")
                if any(is_text(b) and pat.search(b) for b in raw):
                    hits.append(f"{rel}: {mask(s)}")
            elif any(s.lower().encode() in b for b in blobs):
                hits.append(f"{rel}: {mask(s)}")
    return hits


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="release/anonymous")
    args = ap.parse_args(argv)
    out = ROOT / args.out
    assert out.resolve().is_relative_to((ROOT / "release").resolve()), "the copy goes under the git-ignored release/"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    rep = identities()
    counts: dict[str, int] = {}
    archive = subprocess.run(GIT + ["archive", "--format=tar", "HEAD"], cwd=ROOT, capture_output=True, check=True).stdout
    n_files = n_text = 0
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for m in tar.getmembers():
            if not m.isfile() or any(m.name.startswith(d) for d in DROP_DIRS):
                continue
            data = tar.extractfile(m).read()
            dst = out / m.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            n_files += 1
            try:
                text = data.decode("utf-8")
                is_text = "\x00" not in text
            except UnicodeDecodeError:
                is_text = False
            if is_text:
                n_text += 1
                new = replace_text(text, rep, counts)
                dst.write_bytes(new.encode("utf-8"))
            else:
                dst.write_bytes(data)
    print(f"{n_files} files copied from HEAD ({n_text} text), .claude/ dropped")
    for s, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        if n:
            print(f"replaced {n:5d} x  {mask(s)!r} -> {rep.get(s, '(removed)')!r}")
    hits = leftovers(out, rep)
    for h in hits:
        print(f"LEFT: {h}")
    print(f"{'PASS' if not hits else 'FAIL'}: {len(rep)} identifying strings searched (case-insensitive, also inside "
          f"gzip files); {len(hits)} left in {out.relative_to(ROOT).as_posix()}")
    return 0 if not hits else 1


if __name__ == "__main__":
    sys.exit(main())
