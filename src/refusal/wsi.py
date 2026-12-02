"""Whole-slide tiling and Yottixel-style mosaics for M5 Track M (methodology §17; configs/m5.yaml ``track_m``).

Pure functions (geometry, Otsu, histograms, mosaic counts and selection) are separated from the OpenSlide I/O so that
every rule is unit-tested on small hand-made inputs (tests/test_wsi.py). The parameters come from configs/m5.yaml:
- tissue mask: Otsu threshold on the HSV saturation of a thumbnail at 8 µm/px;
- tiles: 256 x 256 px at 0.5 µm/px (128 µm footprint), non-overlapping grid from the slide origin, kept when the
  mask covers >= 50 % of the footprint; read at the pyramid level with the largest µm/px <= 0.5 (level 0 when no
  level qualifies, e.g. a 20x slide at 0.504 µm/px), resized to 256 px with Lanczos;
- mosaic: 9 colour clusters (k-means on per-tile RGB histograms, 8 bins per channel, read at 2.0 µm/px),
  k_c = max(1, round(0.05 n_c)) per cluster, capped to 50 in total by largest remainders with >= 1 per cluster;
  spatial k-means with k_c centroids per cluster, the tile nearest each centroid kept; k-means n_init 10,
  random_state 5000.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

OBJECTIVE_MPP = {40: 0.25, 20: 0.5}            # configs/m5.yaml: fallback when openslide.mpp-x is missing


# --- resolution -----------------------------------------------------------------------------------------------------
def slide_mpp(props: dict) -> float:
    """Level-0 µm/px from openslide.mpp-x; else from the objective power (40x -> 0.25, 20x -> 0.5)."""
    try:
        mpp = float(props.get("openslide.mpp-x", "nan"))
    except ValueError:
        mpp = float("nan")
    if math.isfinite(mpp) and mpp > 0:
        return mpp
    try:
        obj = int(round(float(props.get("openslide.objective-power", "nan"))))
    except ValueError:
        obj = -1
    if obj in OBJECTIVE_MPP:
        return OBJECTIVE_MPP[obj]
    raise ValueError("slide has neither openslide.mpp-x nor a 20x/40x objective power")


def pick_level(mpp0: float, downsamples: list[float], target_um_per_px: float) -> int:
    """The pyramid level with the largest µm/px <= target (level 0 when none qualifies)."""
    ok = [lv for lv, ds in enumerate(downsamples) if mpp0 * ds <= target_um_per_px * (1 + 1e-9)]
    return max(ok, key=lambda lv: downsamples[lv]) if ok else 0


def round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


# --- tissue mask ----------------------------------------------------------------------------------------------------
def saturation(rgb: np.ndarray) -> np.ndarray:
    """HSV saturation in [0, 255] (uint8): (max - min) / max, 0 where max = 0."""
    rgb = rgb[..., :3].astype(np.float32)
    mx, mn = rgb.max(-1), rgb.min(-1)
    s = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-9), 0.0)
    return np.round(s * 255).astype(np.uint8)


def otsu_threshold(values: np.ndarray) -> int:
    """Otsu's threshold on uint8 values: the t maximising the between-class variance of {v <= t} vs {v > t}
    (ties: the smallest t)."""
    hist = np.bincount(values.ravel(), minlength=256).astype(np.float64)
    p = hist / hist.sum()
    w0 = np.cumsum(p)
    mu = np.cumsum(p * np.arange(256))
    mu_t = mu[-1]
    w1 = 1 - w0
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mu_t * w0 - mu) ** 2 / (w0 * w1)
    between[~np.isfinite(between)] = -1
    return int(np.argmax(between))


def tissue_mask(thumb_rgb: np.ndarray) -> np.ndarray:
    s = saturation(thumb_rgb)
    return s > otsu_threshold(s)


# --- tile grid ------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Grid:
    step0: float           # tile footprint in level-0 px (float)
    nx: int
    ny: int


def tile_grid(w0: int, h0: int, mpp0: float, tile_um: float) -> Grid:
    """Non-overlapping grid from the origin; only tiles fully inside the slide."""
    step = tile_um / mpp0
    return Grid(step, int(math.floor(w0 / step)), int(math.floor(h0 / step)))


def tile_origin(g: Grid, i: int, j: int) -> tuple[int, int]:
    """Level-0 top-left of grid cell (column i, row j)."""
    return int(round(i * g.step0)), int(round(j * g.step0))


def tissue_fractions(mask: np.ndarray, g: Grid, w0: int, h0: int) -> np.ndarray:
    """(ny, nx) share of mask pixels inside each tile footprint (mask scaled to the slide by its own size)."""
    mh, mw = mask.shape
    sx, sy = mw / w0, mh / h0
    ii = np.cumsum(np.cumsum(np.pad(mask.astype(np.float64), ((1, 0), (1, 0))), 0), 1)   # integral image
    out = np.zeros((g.ny, g.nx))
    for j in range(g.ny):
        y0 = int(math.floor(j * g.step0 * sy)); y1 = max(y0 + 1, int(math.ceil((j + 1) * g.step0 * sy)))
        y1 = min(y1, mh)
        for i in range(g.nx):
            x0 = int(math.floor(i * g.step0 * sx)); x1 = min(max(x0 + 1, int(math.ceil((i + 1) * g.step0 * sx))), mw)
            area = (y1 - y0) * (x1 - x0)
            if area > 0:
                out[j, i] = (ii[y1, x1] - ii[y0, x1] - ii[y1, x0] + ii[y0, x0]) / area
    return out


def tissue_tiles(mask: np.ndarray, g: Grid, w0: int, h0: int, min_fraction: float) -> np.ndarray:
    """(n, 2) grid indices (i, j) of the kept tiles, in row-major order."""
    f = tissue_fractions(mask, g, w0, h0)
    jj, ii = np.nonzero(f >= min_fraction)
    return np.stack([ii, jj], 1).astype(np.int64)


# --- colour histograms ----------------------------------------------------------------------------------------------
def rgb_histogram(rgb: np.ndarray, bins: int = 8) -> np.ndarray:
    """Per-channel histogram (bins per channel over 0..255), each channel normalised to sum 1; concatenated R, G, B."""
    px = rgb[..., :3].reshape(-1, 3)
    edges = np.linspace(0, 256, bins + 1)
    h = [np.histogram(px[:, c], bins=edges)[0] for c in range(3)]
    return np.concatenate([x / max(1, x.sum()) for x in h]).astype(np.float32)


# --- mosaic ---------------------------------------------------------------------------------------------------------
def cluster_quota(n_c: np.ndarray, fraction: float, cap: int, min_per_cluster: int = 1) -> np.ndarray:
    """k_c = max(1, round(fraction n_c)) (round half up); if sum k_c > cap, scaled to sum to cap by largest
    remainders (ties: lower cluster index), at least ``min_per_cluster`` each; never more than n_c."""
    n_c = np.asarray(n_c, dtype=np.int64)
    k = np.array([max(min_per_cluster, round_half_up(fraction * n)) for n in n_c], dtype=np.int64)
    k = np.minimum(k, n_c)
    if k.sum() <= cap:
        return k
    exact = k * cap / k.sum()
    q = np.maximum(np.floor(exact).astype(np.int64), min_per_cluster)
    rem = exact - q                  # after the minimum: a cluster raised to 1 has a negative remainder
    order_add = sorted(range(len(k)), key=lambda c: (-rem[c], c))            # largest remainder first
    order_sub = sorted(range(len(k)), key=lambda c: (rem[c], -c))            # smallest remainder first
    d = int(cap - q.sum())
    for c in order_add:
        if d <= 0:
            break
        if q[c] < n_c[c]:
            q[c] += 1; d -= 1
    for c in order_sub:
        if d >= 0:
            break
        if q[c] > min_per_cluster:
            q[c] -= 1; d += 1
    assert q.sum() == cap and (q >= min_per_cluster).all() and (q <= n_c).all(), (q, cap)
    return q


def nearest_unique(points: np.ndarray, centroids: np.ndarray) -> list[int]:
    """For each centroid (in order) the nearest point not yet taken (ties: lowest point index)."""
    taken: set[int] = set()
    out = []
    for c in centroids:
        d = ((points - c) ** 2).sum(1)
        for idx in np.lexsort((np.arange(len(points)), d)):
            if int(idx) not in taken:
                taken.add(int(idx)); out.append(int(idx)); break
    return out


def select_mosaic(hists: np.ndarray, centres_um: np.ndarray, n_colour: int = 9, fraction: float = 0.05,
                  cap: int = 50, n_init: int = 10, seed: int = 5000) -> tuple[np.ndarray, np.ndarray]:
    """(selected tile indices sorted, colour cluster of each tile). Yottixel-style (Kalra 2020)."""
    from sklearn.cluster import KMeans
    n = len(hists)
    if n == 0:
        raise ValueError("no tissue tiles")
    k_col = min(n_colour, n)
    colour = KMeans(n_clusters=k_col, n_init=n_init, random_state=seed).fit_predict(hists) if k_col > 1 \
        else np.zeros(n, dtype=np.int64)
    clusters = sorted(np.unique(colour))
    n_c = np.array([(colour == c).sum() for c in clusters])
    quota = cluster_quota(n_c, fraction, cap)
    picked: list[int] = []
    for c, k in zip(clusters, quota):
        idx = np.nonzero(colour == c)[0]
        if k >= len(idx):
            picked += idx.tolist(); continue
        km = KMeans(n_clusters=int(k), n_init=n_init, random_state=seed).fit(centres_um[idx])
        picked += idx[nearest_unique(centres_um[idx], km.cluster_centers_)].tolist()
    return np.array(sorted(picked), dtype=np.int64), colour


def _thumb_block(args) -> tuple[int, int, "np.ndarray"]:
    """One block of a streamed thumbnail (top level so a process pool can run it): read, composite on white, resize."""
    import openslide
    from PIL import Image
    path, lv, f, x, y, bw, bh, tx0, ty0, tx1, ty1 = args
    with openslide.OpenSlide(path) as s:
        reg = s.read_region((int(x * f), int(y * f)), lv, (bw, bh))
    rgb = Image.composite(reg, Image.new("RGBA", reg.size, (255, 255, 255, 255)), reg).convert("RGB")
    return tx0, ty0, np.asarray(rgb.resize((tx1 - tx0, ty1 - ty0), Image.LANCZOS))


def thumbnail(slide, size: tuple[int, int], max_pixels: float = 8e9, block: int = 8192, path: str | None = None,
              pool=None):
    """(RGB PIL thumbnail, streamed?). OpenSlide's get_thumbnail reads its whole best level into memory; that is kept
    whenever that level has <= max_pixels pixels (every slide processed before 2026-12-02 17:00 UTC, so their results
    are unchanged). A slide without a usable pyramid (M5 full run: TCGA-5P-A9KC, one JPEG-2000 level of 190k x 252k
    px, a 191 GB read -> OOM kill) is read in blocks of the same level, composited on white like get_thumbnail, and
    each block is resized (Lanczos) into its share of a size-exact thumbnail. With path and pool, the blocks are
    decoded in parallel (JPEG 2000 decodes slowly)."""
    from PIL import Image
    w0, h0 = slide.dimensions
    lv = slide.get_best_level_for_downsample(max(w0 / size[0], h0 / size[1]))
    lw, lh = slide.level_dimensions[lv]
    if lw * lh <= max_pixels:
        return slide.get_thumbnail(size).convert("RGB"), False
    f = slide.level_downsamples[lv]
    tw, th = size
    jobs = []
    for y in range(0, lh, block):
        for x in range(0, lw, block):
            bw, bh = min(block, lw - x), min(block, lh - y)
            tx0, ty0 = x * tw // lw, y * th // lh
            tx1, ty1 = (x + bw) * tw // lw, (y + bh) * th // lh
            if tx1 > tx0 and ty1 > ty0:
                jobs.append((path, lv, f, x, y, bw, bh, tx0, ty0, tx1, ty1))
    out = Image.new("RGB", (tw, th), (255, 255, 255))
    if path is not None and pool is not None:
        results = pool.map(_thumb_block, jobs)
    else:                                                     # in-process (tests, or no pool)
        def one(j):
            reg = slide.read_region((int(j[3] * f), int(j[4] * f)), lv, (j[5], j[6]))
            rgb = Image.composite(reg, Image.new("RGBA", reg.size, (255, 255, 255, 255)), reg).convert("RGB")
            return j[7], j[8], np.asarray(rgb.resize((j[9] - j[7], j[10] - j[8]), Image.LANCZOS))
        results = map(one, jobs)
    for tx0, ty0, arr in results:
        out.paste(Image.fromarray(arr), (tx0, ty0))
    return out, True
