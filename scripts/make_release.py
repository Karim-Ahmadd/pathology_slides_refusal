"""Build (or unpack and verify) the release archive for Zenodo (M6; replication level 2). Nothing is uploaded.

Only embeddings whose licence allows redistribution are packed: ResNet-50 (ImageNet weights, BSD-3-Clause) applied to
TCGA-derived images, so the embeddings are CC-BY-NC-SA-4.0 (README "Licences and attribution"). Embeddings of the gated
models (CONCHv1.5, UNI2-h, Virchow2, TITAN; CC-BY-NC-ND-4.0) are never packed: a replicator requests access and
re-extracts them.

Each archive is an uncompressed tar whose member paths are the repository paths (features/...), written in sorted
order with fixed metadata (mtime 0, uid/gid 0, mode 0644), so the same files always give the same archive SHA-256.
Unpacking it at the repository root puts every file where the experiment scripts read it.

    python scripts/make_release.py build  [--out release]          # -> release/*.tar, MANIFEST.sha256, README.md, ...
    python scripts/make_release.py unpack [--from release]         # verify MANIFEST.sha256, extract into features/
    python scripts/make_release.py verify [--from release]         # checksums only
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# archive name -> (description, replication use, repository paths (files or folders), licence)
ARCHIVES: dict[str, dict] = {
    "pathorob_resnet50_tiles": {
        "paths": ["features/resnet50/tcga"],
        "what": "ResNet-50 tile embeddings of all 60,690 PathoROB-TCGA tiles (truncated after layer3 + average pool, 1024-d, float16 chunks + fingerprint)",
        "used_by": "Stages 1-3 (M2b, M4a, M4b), M7 development and evaluation, vault (study embedding)",
    },
    "pathorob_resnet50_reinhard": {
        "paths": ["features/resnet50_reinhard"],
        "what": "ResNet-50 embeddings of the Reinhard-normalised Group B tiles, one store per seed 0-9 (Stage 3)",
        "used_by": "Stage 3 Reinhard repair (M4b / M3)",
    },
    "pathorob_resnet50_layers": {
        "paths": ["features/layers/resnet50/tcga"],
        "what": "ResNet-50 layer embeddings (layer1, layer2, layer4: the vault's fixed layers) of all PathoROB-TCGA tiles",
        "used_by": "vault candidate c_r1r3_lcs (layer consensus)",
    },
    "m5_resnet50_mosaics": {
        "paths": ["features/m5/track_m/resnet50", "features/m5/track_m/tiles.csv"],
        "what": "M5 Track M: ResNet-50 study and layer embeddings of the Yottixel mosaic tiles of 1,245 TCGA slides, "
                "and the tile table (slide, tile coordinates)",
        "used_by": "M5 Phase 4 Track M (run_m5.py --track m)",
    },
}
LICENCE = "CC-BY-NC-SA-4.0 (derived from TCGA via PathoROB / GDC; attribution: PathoROB, Koemen et al. 2026; TCGA)"
NOT_RELEASED = ["conch_v15", "uni2_h", "virchow2", "titan"]
DOC_SOURCES = {"README.md": ROOT / "docs" / "release" / "README.md",
               "zenodo_metadata.md": ROOT / "docs" / "release" / "zenodo_metadata.md"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def members(paths: list[str]) -> list[Path]:
    files: list[Path] = []
    for p in paths:
        q = ROOT / p
        assert q.exists(), f"{p} missing: extract or unpack it first"
        files += [q] if q.is_file() else sorted(f for f in q.rglob("*") if f.is_file())
    for f in files:   # allow-list: ResNet-50 stores and the M5 tile table only; never a gated model's embeddings
        rel = f.relative_to(ROOT).as_posix()
        assert allowed(rel), f"not releasable: {rel}"
    return sorted(files, key=lambda f: f.relative_to(ROOT).as_posix())


def allowed(rel: str) -> bool:
    parts = rel.split("/")
    resnet = any(p in ("resnet50", "resnet50_reinhard") for p in parts)
    gated = any(e in p for p in parts for e in NOT_RELEASED)
    return rel.startswith("features/") and not gated and (resnet or rel == "features/m5/track_m/tiles.csv")


def write_tar(out: Path, files: list[Path]) -> None:
    with tarfile.open(out, "w", format=tarfile.PAX_FORMAT) as tar:
        for f in files:
            info = tarfile.TarInfo(f.relative_to(ROOT).as_posix())
            info.size = f.stat().st_size
            info.mtime, info.uid, info.gid, info.uname, info.gname, info.mode = 0, 0, 0, "", "", 0o644
            with open(f, "rb") as fh:
                tar.addfile(info, fh)


def build(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    lines, inner, sizes = [], [], {}
    for name, a in ARCHIVES.items():
        files = members(a["paths"])
        tar = out / f"{name}.tar"
        write_tar(tar, files)
        sizes[name] = (tar.stat().st_size, len(files))
        lines.append(f"{sha256(tar)}  {tar.name}")
        inner += [f"{sha256(f)}  {f.relative_to(ROOT).as_posix()}" for f in files]
        print(f"{tar.name}: {len(files)} files, {tar.stat().st_size / 1e6:.1f} MB", flush=True)
    for dst, src in DOC_SOURCES.items():
        shutil.copyfile(src, out / dst)
    (out / "CONTENTS.sha256").write_text("\n".join(inner) + "\n", encoding="utf-8", newline="\n")
    total = sum(s for s, _ in sizes.values())
    rows = ["| Archive | Files | Size (MB) | What | Used by |", "|---|---|---|---|---|"]
    rows += [f"| {n}.tar | {sizes[n][1]} | {sizes[n][0] / 1e6:.1f} | {a['what']} | {a['used_by']} |"
             for n, a in ARCHIVES.items()]
    rows.append(f"| **total** | {sum(c for _, c in sizes.values())} | {total / 1e6:.1f} | | |")
    (out / "SIZES.md").write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    for extra in ["CONTENTS.sha256", "SIZES.md", *DOC_SOURCES]:       # every other file of the record, too
        lines.append(f"{sha256(out / extra)}  {extra}")
    (out / "MANIFEST.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"total {total / 1e9:.2f} GB in {out}")
    return 0


def verify(src: Path) -> bool:
    ok = True
    for line in (src / "MANIFEST.sha256").read_text(encoding="utf-8").split("\n"):
        if not line.strip():
            continue
        h, name = line.split("  ", 1)
        f = src / name
        good = f.is_file() and sha256(f) == h
        ok &= good
        print(f"{'OK  ' if good else 'FAIL'} {name}")
    return ok


def unpack(src: Path) -> int:
    assert verify(src), "checksum mismatch: re-download the release archive"
    expected = {}
    if (src / "CONTENTS.sha256").is_file():
        for line in (src / "CONTENTS.sha256").read_text(encoding="utf-8").split("\n"):
            if line.strip():
                h, p = line.split("  ", 1)
                expected[p] = h
    for line in (src / "MANIFEST.sha256").read_text(encoding="utf-8").split("\n"):
        if not line.strip() or not line.endswith(".tar"):
            continue
        with tarfile.open(src / line.split("  ", 1)[1]) as tar:
            for m in tar.getmembers():
                assert m.isfile() and m.name.startswith("features/") and ".." not in m.name, f"unsafe member {m.name}"
            tar.extractall(ROOT, filter="data")
    bad = [p for p, h in expected.items() if sha256(ROOT / p) != h]
    assert not bad, f"{len(bad)} unpacked files differ from CONTENTS.sha256, e.g. {bad[:3]}"
    print(f"unpacked and verified {len(expected)} files under features/")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["build", "unpack", "verify"])
    ap.add_argument("--out", default="release", help="build: output folder (git-ignored)")
    ap.add_argument("--from", dest="src", default="release", help="unpack / verify: folder with the downloaded files")
    args = ap.parse_args(argv)
    if args.action == "build":
        return build(ROOT / args.out)
    if args.action == "verify":
        return 0 if verify(Path(args.src)) else 1
    return unpack(Path(args.src))


if __name__ == "__main__":
    sys.exit(main())
