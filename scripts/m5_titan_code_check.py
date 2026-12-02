"""M5 Track T validity, code check and input-difference evidence (methodology §17 Track T, v2.18). CPU, no rental.

Code check (pass/fail): our Track T code (scripts/m5_track_t.titan_outputs, the exact function the job runs) on the
OFFICIAL patch features the TITAN authors released for TCGA slides (TCGA_demo_features/*.h5 in MahmoodLab/TITAN at
the pinned revision) must reproduce their entries in TCGA_TITAN_features.pkl: cosine >= 0.99 on every demo slide.

Input difference (descriptive): for the same slides, the official patch set vs the public CONCHv1.5 release
(sofieneb/conch_v15_features, pinned revision): patch counts, patch size at level 0, magnification attributes,
grid offset (coords mod patch size), exact coordinate matches, nearest-patch displacement, and the TITAN cosine of
each source with the official embedding.

    python scripts/m5_titan_code_check.py --release-dir DIR --out results/m5/titan_check [--device cpu]

Gated downloads use HF_TOKEN from the environment (never printed).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import pickle
import subprocess
import sys
from pathlib import Path

import h5py
import numpy as np
import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("m5_track_t", HERE / "m5_track_t.py")
tt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tt)

THRESHOLD = 0.99                                       # methodology §17 v2.18 code check


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def h5_attrs(p: Path) -> dict:
    """File and dataset attributes that describe the extraction (magnification, patch size, ...)."""
    out = {}
    with h5py.File(p, "r") as f:
        for k, v in f.attrs.items():
            out[f"file.{k}"] = v
        for name in f:
            for k, v in f[name].attrs.items():
                out[f"{name}.{k}"] = v
    return {k: (v.item() if hasattr(v, "item") and np.ndim(v) == 0 else
                (v.decode() if isinstance(v, bytes) else str(v))) for k, v in out.items()}


def grid_offset(coords: np.ndarray, step: int) -> tuple[str, float]:
    """Most common (x mod step, y mod step) and the share of patches on it."""
    m = coords % step
    keys, counts = np.unique(m, axis=0, return_counts=True)
    i = int(np.argmax(counts))
    return f"({int(keys[i, 0])}, {int(keys[i, 1])})", float(counts[i] / len(coords))


def nearest_displacement(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """For each coordinate in a, the Euclidean distance (level-0 px) to the nearest coordinate in b."""
    from scipy.spatial import cKDTree
    return cKDTree(b.astype(np.float64)).query(a.astype(np.float64))[0]


def compare(off: tuple, rel: tuple) -> dict:
    (fo, co, po), (fr, cr, pr) = off, rel
    eq = tt.patch_equivalence(off, rel)                # exact-coordinate overlap (same function as the job)
    d = nearest_displacement(co, cr)
    go, so = grid_offset(co, po)
    gr, sr = grid_offset(cr, pr)
    m = co % po
    _, cnt = np.unique(m, axis=0, return_counts=True)
    return {"n_grid_offsets_official": int((cnt >= 0.01 * len(co)).sum()), "n_official": len(co), "n_release": len(cr), "count_ratio_official_to_release": len(co) / len(cr),
            "ps0_official": po, "ps0_release": pr, "grid_offset_official": go, "grid_share_official": so,
            "grid_offset_release": gr, "grid_share_release": sr,
            "exact_coord_matches": eq["n_matched"],
            "nearest_dist_median_px": float(np.median(d)), "nearest_dist_max_px": float(d.max()),
            "bbox_official": f"{co.min(0).tolist()}-{co.max(0).tolist()}",
            "bbox_release": f"{cr.min(0).tolist()}-{cr.max(0).tolist()}"}


def md_table(t: pd.DataFrame) -> str:
    fmt = lambda v: f"{v:.0f}" if isinstance(v, float) else str(v)
    lines = ["| " + " | ".join(t.columns) + " |", "|" + "---|" * len(t.columns)]
    lines += ["| " + " | ".join(fmt(v) for v in row) + " |" for row in t.itertuples(index=False)]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--release-dir", required=True)
    ap.add_argument("--out", default="results/m5/titan_check")
    ap.add_argument("--device", default="cpu")
    a = ap.parse_args()
    from huggingface_hub import hf_hub_download, snapshot_download
    cfg = yaml.safe_load(Path("configs/m5.yaml").read_text(encoding="utf-8"))
    rel_repo, rel_rev = cfg["track_t"]["features"]["repo"], cfg["track_t"]["features"]["revision"]
    assert cfg["track_t"]["titan"]["revision"] == tt.TITAN_REV
    snap = Path(snapshot_download(tt.TITAN_REPO, revision=tt.TITAN_REV,
                                  allow_patterns=["TCGA_demo_features/*.h5", "TCGA_TITAN_features.pkl"]))
    pkl = snap / "TCGA_TITAN_features.pkl"
    demo = sorted((snap / "TCGA_demo_features").glob("*.h5"))
    assert demo, "no official TITAN demo patch features at the pinned revision: stop and report (v2.18)"
    ref = pickle.load(open(pkl, "rb"))
    ref_idx = {n.lower(): i for i, n in enumerate(ref["filenames"])}
    files = Path("results/m5/selection/trident_files.txt").read_text(encoding="utf-8").split()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    model = tt.build_titan(a.device)
    rows, diff, inputs = [], [], {str(pkl.relative_to(snap)): sha256(pkl)}
    for p in demo:
        stem = p.stem
        k = ref_idx.get(stem.lower())
        assert k is not None, f"{stem} is not in TCGA_TITAN_features.pkl"
        off = tt.load_h5(p)
        fin_off, _ = tt.titan_outputs(model, *off, a.device)
        row = {"slide": stem, "n_patches_official": len(off[1]), "ps0_official": off[2],
               "cos_official_features_vs_pkl": tt.cosine(fin_off, ref["embeddings"][k])}
        inputs[f"TCGA_demo_features/{p.name}"] = sha256(p)
        hit = [f for f in files if Path(f).stem.lower() == stem.lower()]
        if hit:
            rp = Path(hf_hub_download(rel_repo, hit[0], repo_type="dataset", revision=rel_rev,
                                      local_dir=a.release_dir))
            rel = tt.load_h5(rp)
            fin_rel, _ = tt.titan_outputs(model, *rel, a.device)
            row["cos_release_features_vs_pkl"] = tt.cosine(fin_rel, ref["embeddings"][k])
            row["cos_official_vs_release_titan"] = tt.cosine(fin_off, fin_rel)
            inputs[f"release/{hit[0]}"] = sha256(rp)
            ao, ar = h5_attrs(p), h5_attrs(rp)
            seg_off = "CLAM contours" if "coords.contour_fn" in ao else "unknown"
            if "mask.sthresh" in ao:
                seg_off += (f" (sthresh {ao['mask.sthresh']}, mthresh {ao['mask.mthresh']}, seg_level "
                            f"{ao['mask.seg_level']}, otsu {ao['mask.use_otsu']})")
            seg_rel = "TRIDENT" if "coords.target_magnification" in ar else "unknown"
            diff.append({"slide": stem, **compare(off, rel), "patching_official": seg_off,
                         "patching_release": seg_rel, "mag_level0_release": ar.get("coords.level0_magnification"),
                         "patch_px_official": ao.get("coords.patch_size"), "patch_px_release": ar.get("coords.patch_size"),
                         "attrs_official": json.dumps(ao, sort_keys=True, default=str),
                         "attrs_release": json.dumps(ar, sort_keys=True, default=str)})
        rows.append(row)
    r = pd.DataFrame(rows)
    r.to_csv(out / "code_check.csv", index=False)
    d = pd.DataFrame(diff)
    d.to_csv(out / "input_difference.csv", index=False)
    show = ["slide", "n_official", "n_release", "ps0_official", "ps0_release", "grid_offset_official",
            "n_grid_offsets_official", "grid_offset_release", "exact_coord_matches", "nearest_dist_median_px"]
    md = md_table(d[show].assign(slide=d.slide.str[:12])) if len(d) else ""
    if len(d):
        md += (f"\n\nPatching: official = {d.patching_official.iloc[0]}, read at level 0 with "
               f"{d.patch_px_official.iloc[0]} px patches; release = {d.patching_release.iloc[0]}, "
               f"{d.patch_px_release.iloc[0]} px at 20x from a {d.mag_level0_release.iloc[0]}x level 0.")
    (out / "input_difference.md").write_text(md + "\n", encoding="utf-8")
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    summary = {"methodology": "§17 Track T validity (v2.18)", "titan_revision": tt.TITAN_REV,
               "release": {"repo": rel_repo, "revision": rel_rev}, "threshold": THRESHOLD,
               "n_demo_slides": len(r), "code_check_min_cosine": float(r.cos_official_features_vs_pkl.min()),
               "code_check_pass": bool((r.cos_official_features_vs_pkl >= THRESHOLD).all()),
               "release_vs_pkl_cosines": r.get("cos_release_features_vs_pkl", pd.Series(dtype=float)).tolist(),
               "device": a.device, "git_commit": commit, "inputs_sha256": inputs}
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(r.to_string(index=False))
    print(md)
    print(json.dumps({k: summary[k] for k in ("code_check_min_cosine", "code_check_pass")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
