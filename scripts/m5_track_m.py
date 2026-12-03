"""M5 Track M on the rented machine (methodology §17 Track M; configs/m5.yaml track_m; v2.17 own TRIDENT extraction).

For every slide in --slides, in order:
  1. download from the GDC by file ID with gdc-client 2.3.0 (pinned), md5 checked against the committed selection
     (a background pool keeps up to --ahead slides on disk);
  2. tissue mask, 256 px / 0.5 µm/px tile grid, colour histograms at 2.0 µm/px, Yottixel mosaic (src/refusal/wsi.py);
  3. the mosaic tiles through the four frozen study encoders, study embedding + the vault's three layers each
     (refusal.layer_features.build_layer_runner, unchanged);
  4. slides that need TRIDENT CONCHv1.5 features (feature_source own, or an equivalence-check slide) are moved to a
     TRIDENT batch folder, and TRIDENT v0.3.2 runs on each full batch (pinned settings, configs/m5.yaml
     track_t.own_extraction); every raw slide is deleted as soon as it is no longer needed (track_m.delete_raw_slides).
Outputs (all small, copied home): out/track_m/<stem>.npz (mosaic coordinates, colour clusters, embeddings, float16),
out/track_m_slides.csv (one row per slide: geometry, counts, timings, status), out/trident_slides.csv.
Raw slides, TRIDENT h5 files and weights stay in --cache on the machine.
"""
from __future__ import annotations

import argparse
import hashlib
import multiprocessing
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from refusal import wsi  # noqa: E402

ENCODERS = ["conch_v15", "resnet50", "uni2_h", "virchow2"]
SLIDE_COLUMNS = ["file_name", "file_id", "label", "bytes", "sha256", "feature_source", "needs_trident", "t_download",
                 "t_encode", "mpp0", "w0", "h0", "n_levels", "tile_level", "tile_read_px", "hist_level", "hist_read_px",
                 "grid_tiles", "tissue_tiles", "mosaic_tiles", "colour_clusters", "t_mask", "t_hist", "t_mosaic",
                 "t_read", "status"]


# --- download -------------------------------------------------------------------------------------------------------
def digests(path: Path) -> tuple[str, str]:
    """(md5, sha256) in one read: md5 is checked against the GDC, sha256 goes into the manifest (Phase 3)."""
    m, s = hashlib.md5(), hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            m.update(b)
            s.update(b)
    return m.hexdigest(), s.hexdigest()


def download(row, dest: Path, gdc_client: str, n_conn: int) -> tuple[Path, float, str]:
    """(path, seconds, sha256) after the md5 matches the committed selection."""
    t0 = time.time()
    d = dest / row.file_id
    path = d / row.file_name
    for attempt in range(4):
        if path.is_file():
            m, sha = digests(path)
            if m == row.md5sum:
                return path, time.time() - t0, sha
        if attempt == 3:
            break
        shutil.rmtree(d, ignore_errors=True)
        subprocess.run([gdc_client, "download", row.file_id, "-d", str(dest), "-n", str(n_conn),
                        "--no-related-files", "--no-annotations", "--retry-amount", "5"],
                       check=False, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    raise RuntimeError(f"download failed or md5 mismatch: {row.file_name}")


def allotted_cpus(cap: int = 16) -> int:
    """CPUs this container may use: the cgroup v2 quota (cpu.max) or the affinity mask, never the host's count."""
    n = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 4)
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        if quota != "max":
            n = min(n, max(1, int(float(quota) / float(period))))
    except (OSError, ValueError):
        pass
    return max(1, min(n, cap))


def rss_gb() -> float:
    """Current resident memory of this process (GB), from /proc (Linux); nan elsewhere."""
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024 ** 2
    except OSError:
        pass
    return float("nan")


def stale_trident_rows(done: pd.DataFrame, out: Path, tri_out: Path) -> set[str]:
    """Slides recorded as done that need TRIDENT but whose TRIDENT batch never ran to the end: no features file and
    no row in trident_slides.csv (a TRIDENT failure IS recorded there and is not redone)."""
    if "needs_trident" not in done:
        return set()
    need = done[(done.needs_trident.astype(str) == "True") & (done.status == "ok")]
    tri_csv = out / "trident_slides.csv"
    recorded = set(pd.read_csv(tri_csv).file_name) if tri_csv.exists() else set()
    feat = tri_out / "20x_512px_0px_overlap" / "features_conch_v15"
    return {f for f in need.file_name if f not in recorded and not (feat / f"{f[:-4]}.h5").is_file()}


def trident_too_large(level_dimensions, max_pixels: float = 8e9) -> bool:
    """True when even the slide's smallest level exceeds max_pixels (no usable pyramid). TRIDENT's tissue segmentation
    reads a whole level into memory: on TCGA-5P-A9KC (one JPEG-2000 level of 190k x 252k px) the cgroup OOM-killed the
    TRIDENT process and with it the whole batch (full run, 2026-12-03 00:5x UTC). Same budget as wsi.thumbnail."""
    return min(w * h for w, h in level_dimensions) > max_pixels


# --- tiles ----------------------------------------------------------------------------------------------------------
def _read(slide, x0: int, y0: int, level: int, size_px: int):
    from PIL import Image
    im = slide.read_region((x0, y0), level, (size_px, size_px))
    bg = Image.new("RGB", im.size, (255, 255, 255))
    bg.paste(im, mask=im.split()[3])                 # transparent outside the scanned area -> white
    return bg


def _hist_worker(args) -> np.ndarray:
    path, origins, level, size_px, out_px, bins = args
    import openslide
    from PIL import Image
    s = openslide.OpenSlide(path)
    out = np.zeros((len(origins), 3 * bins), np.float32)
    for k, (x0, y0) in enumerate(origins):
        im = _read(s, int(x0), int(y0), level, size_px)
        if im.size != (out_px, out_px):
            im = im.resize((out_px, out_px), Image.LANCZOS)
        out[k] = wsi.rgb_histogram(np.asarray(im), bins)
    s.close()
    return out


def mosaic_for_slide(path: Path, cfg: dict, pool: ProcessPoolExecutor, n_workers: int) -> dict:
    import openslide
    tm = cfg["track_m"]
    mz = tm["mosaic"]
    s = openslide.OpenSlide(str(path))
    mpp0 = wsi.slide_mpp(dict(s.properties))
    w0, h0 = s.dimensions
    ds = [float(x) for x in s.level_downsamples]
    tile_um = tm["tiles"]["size_px"] * tm["tiles"]["um_per_px"]                  # 128 µm
    t0 = time.time()
    tw = max(1, int(round(w0 * mpp0 / tm["tissue_mask"]["thumbnail_um_per_px"])))
    th = max(1, int(round(h0 * mpp0 / tm["tissue_mask"]["thumbnail_um_per_px"])))
    thumb_img, streamed = wsi.thumbnail(s, (tw, th), path=str(path), pool=pool)   # streamed: no usable pyramid
    thumb = np.asarray(thumb_img)
    if streamed:
        print(json.dumps({"file_name": path.name, "thumbnail": "streamed", "levels": len(ds)}), flush=True)
    mask = wsi.tissue_mask(thumb)
    g = wsi.tile_grid(w0, h0, mpp0, tile_um)
    ij = wsi.tissue_tiles(mask, g, w0, h0, tm["tiles"]["min_tissue_fraction"])
    origins = np.array([wsi.tile_origin(g, int(i), int(j)) for i, j in ij], dtype=np.int64).reshape(-1, 2)
    t_mask = time.time() - t0
    if len(origins) == 0:
        raise RuntimeError("no tissue tiles")
    # colour histograms at 2.0 µm/px (tile footprint -> 64 px)
    t0 = time.time()
    hmpp = mz["colour_histogram"]["read_um_per_px"]
    hl = wsi.pick_level(mpp0, ds, hmpp)
    h_size = max(1, int(round(tile_um / (mpp0 * ds[hl]))))
    h_out = int(round(tile_um / hmpp))
    chunks = np.array_split(np.arange(len(origins)), max(1, min(len(origins), n_workers * 4)))
    jobs = [(str(path), origins[c].tolist(), hl, h_size, h_out, mz["colour_histogram"]["bins_per_channel"])
            for c in chunks if len(c)]
    hists = np.concatenate(list(pool.map(_hist_worker, jobs)))
    t_hist = time.time() - t0
    # mosaic (tile centres in µm for the spatial k-means)
    t0 = time.time()
    centres = (origins + g.step0 / 2) * mpp0
    sel, colour = wsi.select_mosaic(hists, centres, n_colour=mz["colour_clusters"], fraction=mz["spatial_fraction"],
                                    cap=mz["max_tiles"], n_init=mz["kmeans"]["n_init"],
                                    seed=mz["kmeans"]["random_state"])
    t_mosaic = time.time() - t0
    # mosaic tiles at 0.5 µm/px, 256 px, Lanczos
    t0 = time.time()
    tl = wsi.pick_level(mpp0, ds, tm["tiles"]["um_per_px"])
    t_size = max(1, int(round(tile_um / (mpp0 * ds[tl]))))
    from PIL import Image
    tiles = []
    for k in sel:
        im = _read(s, int(origins[k, 0]), int(origins[k, 1]), tl, t_size)
        if im.size != (tm["tiles"]["size_px"],) * 2:
            im = im.resize((tm["tiles"]["size_px"],) * 2, Image.LANCZOS)
        tiles.append(im)
    t_read = time.time() - t0
    s.close()
    return {"mpp0": mpp0, "w0": w0, "h0": h0, "n_levels": len(ds), "tile_level": tl, "tile_read_px": t_size,
            "hist_level": hl, "hist_read_px": h_size, "grid_tiles": g.nx * g.ny, "tissue_tiles": len(origins),
            "mosaic_tiles": len(sel), "colour_clusters": int(len(np.unique(colour))),
            "t_mask": t_mask, "t_hist": t_hist, "t_mosaic": t_mosaic, "t_read": t_read,
            "_origins": origins[sel], "_colour": colour[sel], "_tiles": tiles}


# --- encoders -------------------------------------------------------------------------------------------------------
def load_runners(device: str) -> dict:
    import torch  # noqa: F401
    from refusal.layer_features import build_layer_runner, check_layer_spec
    check_layer_spec(yaml.safe_load(Path("configs/vault_scores.yaml").read_text(encoding="utf-8"))["layers"])
    runners = {}
    for e in ENCODERS:
        cfg = yaml.safe_load(Path(f"configs/encoders/{e}.yaml").read_text(encoding="utf-8"))
        enc, run = build_layer_runner(e, cfg, device)
        runners[e] = (enc, run, int(cfg.get("batch_size", 16)) * 2)
    return runners


def encode(tiles: list, runners: dict, device: str) -> dict[str, np.ndarray]:
    import torch
    out: dict[str, np.ndarray] = {}
    for e, (enc, run, bs) in runners.items():
        parts: dict[str, list] = {}
        for b in range(0, len(tiles), bs):
            x = torch.stack([enc.transform(t) for t in tiles[b:b + bs]]).to(device)
            study, layers = run(x)
            parts.setdefault("study", []).append(study.float().cpu().numpy())
            for k, v in layers.items():
                parts.setdefault(k, []).append(v.float().cpu().numpy())
        for k, v in parts.items():
            out[f"{e}/{k}"] = np.concatenate(v).astype(np.float16)
    return out


# --- TRIDENT --------------------------------------------------------------------------------------------------------
def run_trident(batch_dir: Path, job_dir: Path, cfg: dict, python: str, script: str, ckpt: str, log: Path) -> float:
    st = cfg["track_t"]["own_extraction"]["settings"]
    cmd = [python, script, "--task", st["task"], "--wsi_dir", str(batch_dir), "--job_dir", str(job_dir),
           "--patch_encoder", st["patch_encoder"], "--patch_encoder_ckpt_path", ckpt, "--mag", str(st["mag"]),
           "--patch_size", str(st["patch_size"]), "--overlap", str(st["overlap"]), "--segmenter", st["segmenter"],
           "--seg_conf_thresh", str(st["seg_conf_thresh"]), "--min_tissue_proportion",
           str(st["min_tissue_proportion"]), "--gpus", "0"]
    rt = cfg["track_t"]["own_extraction"].get("runtime", {})
    if "max_workers" in rt:              # reading parallelism only; the extracted features do not depend on it
        cmd += ["--max_workers", str(rt["max_workers"])]
    if st["skip_errors"]:
        cmd.append("--skip_errors")
    t0 = time.time()
    with open(log, "a", encoding="utf-8") as f:
        subprocess.run(cmd, check=True, stdout=f, stderr=subprocess.STDOUT, cwd=str(Path(script).parent))
    return time.time() - t0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/m5.yaml")
    ap.add_argument("--slides", required=True, help="CSV with file_id, file_name, md5sum, file_size, feature_source")
    ap.add_argument("--coverage", default="results/m5/selection/trident_coverage.csv")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--gdc-client", required=True)
    ap.add_argument("--trident-python", required=True)
    ap.add_argument("--trident-script", required=True)
    ap.add_argument("--conch-ckpt", required=True)
    ap.add_argument("--ahead", type=int, default=6)
    ap.add_argument("--connections", type=int, default=8)
    ap.add_argument("--trident-batch", type=int, default=16)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--max-slides", type=int, default=0, help="process at most N slides, then exit (0 = all)")
    a = ap.parse_args()
    cfg = yaml.safe_load(Path(a.config).read_text(encoding="utf-8"))
    out, cache = Path(a.out), Path(a.cache)
    (out / "track_m").mkdir(parents=True, exist_ok=True)
    slides_dir, tri_in, tri_out = cache / "slides", cache / "trident_in", cache / "trident_out"
    for d in (slides_dir, tri_in, tri_out):
        d.mkdir(parents=True, exist_ok=True)

    s = pd.read_csv(a.slides)
    cov = pd.read_csv(a.coverage)[["file_name", "feature_source", "status"]].rename(columns={"status": "coverage"})
    s = s.drop(columns=[c for c in ("feature_source",) if c in s]).merge(cov, on="file_name", how="left")
    assert s.feature_source.notna().all()
    s["stem"] = s.file_name.str.replace(r"\.svs$", "", regex=True)
    s["needs_trident"] = (s.feature_source == "own") | (s.get("role", pd.Series("", index=s.index))
                                                        == "equivalence_check")
    done_csv = out / "track_m_slides.csv"
    if done_csv.exists():
        stale = stale_trident_rows(pd.read_csv(done_csv), out, tri_out)
        if stale:                       # their TRIDENT batch never finished (process killed): redo the whole slide
            t = pd.read_csv(done_csv)
            t[~t.file_name.isin(stale)].to_csv(done_csv, index=False)
            print(f"redoing {len(stale)} slides whose TRIDENT batch did not finish: {sorted(stale)}", flush=True)
    done = set(pd.read_csv(done_csv).file_name) if done_csv.exists() else set()
    todo = s[~s.file_name.isin(done)].reset_index(drop=True)
    remaining_after = max(0, len(todo) - a.max_slides) if a.max_slides else 0
    if a.max_slides:                    # chunked runs: a fresh process per chunk bounds memory (full run: OOM at ~5 h)
        todo = todo.iloc[: a.max_slides].reset_index(drop=True)
    print(f"{len(s)} slides, {len(done)} done, {len(todo)} to do, {int(s.needs_trident.sum())} need TRIDENT",
          flush=True)

    n_workers = max(1, allotted_cpus() - 2)
    print(f"{n_workers} histogram workers (allotted CPUs {allotted_cpus()}, host {os.cpu_count()})", flush=True)
    runners = load_runners(a.device)
    sem = threading.Semaphore(a.ahead)
    dl = ThreadPoolExecutor(max_workers=max(1, min(4, a.ahead)))

    def fetch(r):
        sem.acquire()
        return download(r, slides_dir, a.gdc_client, a.connections)

    futures = [dl.submit(fetch, r) for r in todo.itertuples()]
    batch: list[str] = []
    tri_csv = out / "trident_slides.csv"           # rows of earlier chunks/runs are kept (this file is rewritten)
    tri_rows = pd.read_csv(tri_csv).to_dict("records") if tri_csv.exists() else []

    def flush_trident(final: bool = False):
        nonlocal batch
        if not batch or (len(batch) < a.trident_batch and not final):
            return
        bdir = tri_in / f"batch_{int(time.time())}"
        bdir.mkdir()
        for p in batch:
            shutil.move(p, bdir / Path(p).name)
        secs = run_trident(bdir, tri_out, cfg, a.trident_python, a.trident_script, a.conch_ckpt,
                           out / "trident.log")
        feat_dir = tri_out / "20x_512px_0px_overlap" / "features_conch_v15"
        for p in sorted(bdir.iterdir()):
            stem = p.name[:-4]
            tri_rows.append({"file_name": p.name, "batch": bdir.name, "batch_slides": len(batch),
                             "batch_seconds": round(secs, 1), "status": "ok" if (feat_dir / f"{stem}.h5").is_file()
                             else "failed"})
        pd.DataFrame(tri_rows).to_csv(out / "trident_slides.csv", index=False)
        shutil.rmtree(bdir)
        batch = []

    # spawn, not fork: workers start from a fresh interpreter instead of copying the parent with four encoders loaded
    # (full run 2026-12-02: 62 forked workers of ~2 GB each drifted to the container's 194 GB limit -> OOM kill)
    # no max_tasks_per_child: on Python 3.11 the pool deadlocks once retired workers are not replaced (full run
    # 2026-12-02 18:28 UTC: all workers gone, parent waiting forever for 5.5 h); chunks of 150 slides already bound
    # each pool's lifetime (a fresh process per chunk, run_job.sh)
    with ProcessPoolExecutor(max_workers=n_workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        for r, fut in zip(todo.itertuples(), futures):
            row = {"file_name": r.file_name, "file_id": r.file_id, "label": r.label, "bytes": int(r.file_size),
                   "feature_source": r.feature_source, "needs_trident": bool(r.needs_trident)}
            path = None
            try:
                path, t_dl, row["sha256"] = fut.result()
                row["t_download"] = t_dl
                m = mosaic_for_slide(path, cfg, pool, n_workers)
                t0 = time.time()
                emb = encode(m.pop("_tiles"), runners, a.device)
                row["t_encode"] = time.time() - t0
                np.savez(out / "track_m" / f"{r.stem}.npz", origins=m.pop("_origins"), colour=m.pop("_colour"), **emb)
                row.update({k: (round(v, 3) if isinstance(v, float) else v) for k, v in m.items()})
                row["status"] = "ok"
            except Exception as ex:  # noqa: BLE001 - one bad slide must not stop the run; recorded
                row["status"] = f"failed: {type(ex).__name__}: {str(ex)[:200]}"
            too_large = False
            if path is not None and r.needs_trident:
                import openslide
                try:
                    with openslide.OpenSlide(str(path)) as sl:
                        too_large = trident_too_large(sl.level_dimensions)
                except Exception:  # noqa: BLE001 - unreadable here: let TRIDENT try (its --skip_errors records it)
                    too_large = False
            if too_large:                   # recorded TRIDENT failure (not retried); Track M row stays as computed
                tri_rows.append({"file_name": r.file_name, "batch": "", "batch_slides": 0, "batch_seconds": 0.0,
                                 "status": "skipped: no pyramid, smallest level > 8e9 px (TRIDENT OOM)"})
                pd.DataFrame(tri_rows).to_csv(out / "trident_slides.csv", index=False)
                shutil.rmtree(path.parent, ignore_errors=True)
                print(json.dumps({"trident_skipped": r.file_name}), flush=True)
            elif path is not None and r.needs_trident:
                batch.append(str(path))
            elif path is not None:
                shutil.rmtree(path.parent, ignore_errors=True)          # raw slide deleted (track_m.delete_raw_slides)
            sem.release()
            # fixed column order: a failed slide's shorter row must not shift the columns of the appended CSV
            pd.DataFrame([row]).reindex(columns=SLIDE_COLUMNS).to_csv(done_csv, mode="a",
                                                                      header=not done_csv.exists(), index=False)
            print(json.dumps({**{k: row.get(k) for k in ("file_name", "status", "tissue_tiles", "mosaic_tiles",
                                                         "t_download", "t_hist", "t_encode")},
                              "rss_gb": round(rss_gb(), 2)}), flush=True)
            flush_trident()
        flush_trident(final=True)
    dl.shutdown()
    shutil.rmtree(slides_dir, ignore_errors=True)
    t = pd.read_csv(done_csv)
    print(f"Track M: {int((t.status == 'ok').sum())} ok, {int((t.status != 'ok').sum())} failed", flush=True)
    (out / "track_m_remaining.txt").write_text(str(remaining_after), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
