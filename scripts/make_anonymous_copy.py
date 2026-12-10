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

Git commit hashes (M6b): every hex token of 7-40 characters that is a prefix of a commit in `git rev-list --all`
(full and short forms; whole tokens only) is replaced by `anonymised-commit`, in text files and inside gzip files
(recompressed with a fixed timestamp). A binary file that contains a hash cannot be edited cleanly; it is dropped and
listed (provenance records only; any other kind fails). The leftover search then requires 0 hashes of length >= 7,
and no e-mail address or GitHub URL (other than the third-party ones allowed below). The real repository keeps its
hashes. File checksums recorded inside the copy (sidecars, run records) refer to the original files, not to the
edited copies.

The repository name is replaced by [repository]. Kept from .claude/: only the methodology reviewer agent definition
(.claude/agents/methodology-reviewer.md; no identifying text), so reviewers can check the AI-use statement.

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
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GIT = ["git", "-c", "safe.directory=*"]
DROP_DIRS = (".claude/",)
KEEP_FILES = (".claude/agents/methodology-reviewer.md",)     # cited in the AI-use statement
# longest first; each maps to its placeholder (already public in the repository's CLAUDE.md)
PUBLIC_IDENTIFIERS = {
    # the supervisor's name in both spellings: "Mohamed" (his publications; M6f) and "Mohamad" (used before M6f)
    "Watfa, Mohamed K.": "[supervisor]", "Watfa, Mohamad K.": "[supervisor]",
    "Ahmad, Karim": "[author]",                                            # "Surname, Given" (Zenodo creators)
    "Dr. Mohamed K. Watfa": "[supervisor]", "Mohamed K. Watfa": "[supervisor]",
    "Dr. Mohamad K. Watfa": "[supervisor]", "Mohamad K. Watfa": "[supervisor]",
    "Dr. Mohamed Watfa": "[supervisor]", "Mohamed Watfa": "[supervisor]",
    "Dr. Mohamad Watfa": "[supervisor]", "Mohamad Watfa": "[supervisor]", "Watfa": "[supervisor]",
    "Karim Ahmad": "[author]", "Karim-Ahmadd": "[anonymous]",
    "Lebanese American University": "[institution]",
    "Beirut, Lebanon": "[location]", "Beirut": "[location]",
    "CSC689": "[course]",
    # the reserved Zenodo DOI identifies the authors (P2): the URL form first, then the bare DOI and record id
    "https://doi.org/10.5281/zenodo.25027591": "[DOI]", "10.5281/zenodo.25027591": "[DOI]",
    "zenodo.25027591": "[DOI]",           # not the bare record number: as a substring it could match a data decimal
    # last: any remaining given name or surname, in any order or form (M6d: "Surname, Given" lines had slipped through);
    # the leftover search then also looks for each of them on its own
    "Mohamed": "[supervisor]", "Mohamad": "[supervisor]", "Karim": "[author]", "Ahmad": "[author]",
}
AUTHOR_LINE = re.compile(r"^\s*(Co-Authored-By|Signed-off-by|Author):.*$\n?", re.IGNORECASE | re.MULTILINE)
SHORT_TOKENS_WORD_ONLY = {"LAU"}            # replaced only as whole words (CLAUDE.md contains "LAU" as a substring)
HASH_PLACEHOLDER = "anonymised-commit"
# whole tokens; never the digits of a decimal number (after "." or before ".<digit>": e.g. a per-query value 0.NNNNNNNxx is a
# float even when a commit hash starts with the digits NNNNNNN; four commits of this repository start with 7 digits)
HEX_TOKEN = re.compile(r"(?<![0-9A-Za-z.])[0-9a-fA-F]{7,40}(?![0-9A-Za-z]|\.\d)")
HEX_TOKEN_B = re.compile(rb"(?<![0-9A-Za-z.])[0-9a-fA-F]{7,40}(?![0-9A-Za-z]|\.\d)")
# leftover search, stricter and independent of the replacement rule: every maximal hex run that starts after a
# non-hex character (a letter g-z, "_", punctuation; not ".") is checked, so "g1a2b3c4" or "x0123456" are caught too
HEX_RUN_B = re.compile(rb"(?<![0-9A-Fa-f.])[0-9a-fA-F]{7,}+(?!\.\d)")    # possessive: a decimal stays whole
EMAIL_B = re.compile(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
GITHUB_B = re.compile(rb"github\.com[/:]([A-Za-z0-9_.-]+)", re.IGNORECASE)
# third-party GitHub owners cited in the docs (model code, benchmarks, tools); any other owner fails the check
GITHUB_ALLOWED = {"bifold-pathomics", "mahmoodlab", "pytorch"}     # PathoROB, TRIDENT, torchvision
# no-reply addresses named in this script's own filter rules; they identify no person
EMAIL_ALLOWED = {"noreply@anthropic.com", "noreply@github.com"}


class CommitHashes:
    """Prefix lookup for the repository's commit hashes (full hashes from `git rev-list --all`)."""

    def __init__(self, full: list[str]):
        self.full = sorted({h.lower() for h in full if h})
        self.prefixes = {h[:7] for h in self.full}

    def is_commit(self, token: str) -> bool:
        t = token.lower()
        return t[:7] in self.prefixes and any(h.startswith(t) for h in self.full)

    def replace(self, text: str) -> tuple[str, int]:
        n = 0

        def sub(m: re.Match) -> str:
            nonlocal n
            if self.is_commit(m.group(0)):
                n += 1
                return HASH_PLACEHOLDER
            return m.group(0)
        return HEX_TOKEN.sub(sub, text), n

    def find(self, blob: bytes) -> list[str]:
        """Whole tokens that are commit hashes (the replacement rule)."""
        return [m.group(0).decode() for m in HEX_TOKEN_B.finditer(blob) if self.is_commit(m.group(0).decode())]

    def find_strict(self, blob: bytes) -> list[str]:
        """Hex runs that start with the first 7 characters of a commit, whatever follows them (the leftover check).
        Runs longer than 40 characters (SHA-256 digests) count only when they start with a full commit hash."""
        out = []
        for m in HEX_RUN_B.finditer(blob):
            run = m.group(0).decode().lower()
            if run[:7] in self.prefixes and (len(run) <= 40 or any(run.startswith(h) for h in self.full)):
                out.append(run[:40])
        return out


def commit_hashes() -> CommitHashes:
    return CommitHashes(git("rev-list", "--all").split())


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
        if len(m.group(2)) >= 8:                              # the repository name (searchable on GitHub)
            rep.setdefault(m.group(2), "[repository]")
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


def foreign_contacts(blob: bytes) -> list[str]:
    """E-mail addresses and GitHub owners that are not on the third-party allow lists."""
    out = [m.group(0).decode(errors="replace") for m in EMAIL_B.finditer(blob)
           if m.group(0).decode(errors="replace").lower() not in EMAIL_ALLOWED]
    out += [f"github.com/{m.group(1).decode(errors='replace')}" for m in GITHUB_B.finditer(blob)
            if m.group(1).decode(errors="replace").lower().rstrip(".") not in GITHUB_ALLOWED]
    return out


def leftovers(folder: Path, rep: dict[str, str], hashes: CommitHashes | None = None) -> list[str]:
    hits = []
    for f in sorted(p for p in folder.rglob("*") if p.is_file()):
        rel = f.relative_to(folder).as_posix()
        if any(rel.startswith(d) for d in DROP_DIRS) and rel not in KEEP_FILES:
            hits.append(f"{rel}: dropped folder present")
        raw = searchable(f)
        for b in raw:
            if hashes is not None:
                hits += [f"{rel}: commit hash {h[:7]}…" for h in sorted(set(hashes.find_strict(b)))]
            if is_text(b):
                hits += [f"{rel}: {mask(c)}" for c in sorted(set(foreign_contacts(b)))]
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
    hashes = commit_hashes()
    counts: dict[str, int] = {}
    hash_files: Counter = Counter()          # kind of file -> files whose commit hashes were replaced
    n_hash = 0
    dropped: list[str] = []
    archive = subprocess.run(GIT + ["archive", "--format=tar", "HEAD"], cwd=ROOT, capture_output=True, check=True).stdout
    n_files = n_text = 0
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for m in tar.getmembers():
            if not m.isfile() or (any(m.name.startswith(d) for d in DROP_DIRS) and m.name not in KEEP_FILES):
                continue
            data = tar.extractfile(m).read()
            dst = out / m.name
            kind = file_kind(m.name)
            gz = m.name.endswith(".gz")
            if gz:
                try:
                    data = gzip.decompress(data)
                except OSError:
                    gz = False
            try:
                text = data.decode("utf-8")
                text_file = "\x00" not in text
            except UnicodeDecodeError:
                text_file = False
            if not text_file and hashes.find(data):
                tag = "provenance record" if kind.startswith(("run record", "figure/table sidecar")) else kind
                dropped.append(f"{m.name} ({tag}; binary with a commit hash)")
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            n_files += 1
            if text_file:
                n_text += 1
                new = replace_text(text, rep, counts)
                new, k = hashes.replace(new)
                if k:
                    n_hash += k
                    hash_files[kind] += 1
                data = new.encode("utf-8")
            dst.write_bytes(gzip.compress(data, mtime=0) if gz else data)
    print(f"{n_files} files copied from HEAD ({n_text} text, gzip files decompressed), .claude/ dropped")
    for s, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        if n:
            print(f"replaced {n:5d} x  {mask(s)!r} -> {rep.get(s, '(removed)')!r}")
    print(f"replaced {n_hash:5d} x  git commit hashes ({len(hashes.full)} commits, full and short forms) -> "
          f"{HASH_PLACEHOLDER!r}; files touched by kind: "
          + (", ".join(f"{k} {v}" for k, v in sorted(hash_files.items())) or "none"))
    for d in dropped:
        print(f"dropped: {d}")
    bad_drops = [d for d in dropped if "provenance" not in d]
    hits = leftovers(out, rep, hashes)
    for h in hits + [f"cannot drop (not a provenance record): {d}" for d in bad_drops]:
        print(f"LEFT: {h}")
    n_hash_left = sum("commit hash" in h for h in hits)
    ok = not hits and not bad_drops
    print(f"{'PASS' if ok else 'FAIL'}: {len(rep)} identifying strings searched (case-insensitive, also inside "
          f"gzip files); {len(hits) - n_hash_left} left in {out.relative_to(ROOT).as_posix()}")
    print(f"{'PASS' if n_hash_left == 0 and not bad_drops else 'FAIL'}: commit hashes (length >= 7, "
          f"{len(hashes.full)} commits of git rev-list --all): {n_hash_left} left")
    return 0 if ok else 1


def file_kind(name: str) -> str:
    """Kind of file for the report: sidecar, run record, per-query result, table, document, code, other."""
    p = Path(name)
    suffix = "".join(p.suffixes[-2:]) if p.suffix == ".gz" else p.suffix
    if name.startswith("figures/out/") and suffix == ".json":
        return "figure/table sidecar (.json)"
    if p.name == "run.json" or p.name.startswith("config_"):
        return "run record (run.json / config copy)"
    if "/per_query/" in name:
        return f"per-query result ({suffix})"
    if name.startswith(("results/", "figures/out/")):
        return f"result/table file ({suffix})"
    if suffix in (".md", ".txt"):
        return f"document ({suffix})"
    if suffix in (".py", ".yaml", ".yml", ".toml", ".mplstyle", ".sh") or p.name in ("Makefile", "Dockerfile"):
        return "code/config"
    return f"other ({suffix or p.name})"


if __name__ == "__main__":
    sys.exit(main())
