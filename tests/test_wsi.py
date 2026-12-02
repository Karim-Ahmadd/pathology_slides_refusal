"""M5 Track M tiling and mosaic rules (src/refusal/wsi.py; configs/m5.yaml track_m), on hand-computed examples."""

from __future__ import annotations

import numpy as np
import pytest

from refusal import wsi


def test_slide_mpp_and_level():
    assert wsi.slide_mpp({"openslide.mpp-x": "0.2527"}) == pytest.approx(0.2527)
    assert wsi.slide_mpp({"openslide.objective-power": "40"}) == 0.25          # fallback
    assert wsi.slide_mpp({"openslide.mpp-x": "", "openslide.objective-power": "20"}) == 0.5
    with pytest.raises(ValueError):
        wsi.slide_mpp({"openslide.objective-power": "10"})
    # 40x SVS: levels 0.25, 1.0, 4.0 µm/px -> tiles from level 0 (0.25 <= 0.5), histograms from level 1 (1.0 <= 2.0)
    assert wsi.pick_level(0.25, [1, 4, 16], 0.5) == 0
    assert wsi.pick_level(0.25, [1, 4, 16], 2.0) == 1
    # 20x at 0.504 µm/px: no level <= 0.5 -> level 0
    assert wsi.pick_level(0.504, [1, 4, 16], 0.5) == 0
    assert wsi.pick_level(0.5, [1, 2, 4], 2.0) == 2


def test_otsu_and_mask():
    # two clusters of saturation values 10 and 200: any t in [10, 199] separates; the smallest maximiser is 10
    v = np.array([10] * 50 + [200] * 50, dtype=np.uint8)
    assert wsi.otsu_threshold(v) == 10
    img = np.zeros((2, 2, 3), dtype=np.uint8)
    img[0, 0] = (255, 255, 255)      # white: saturation 0
    img[0, 1] = (200, 100, 100)      # pink: (200-100)/200 = 0.5 -> 128
    img[1, 0] = (240, 240, 240)      # grey: 0
    img[1, 1] = (100, 50, 150)       # purple: 100/150 -> 170
    assert wsi.saturation(img).tolist() == [[0, 128], [0, 170]]
    assert wsi.tissue_mask(img).tolist() == [[False, True], [False, True]]


def test_grid_and_tissue_tiles():
    # slide 1000 x 600 level-0 px at 0.5 µm/px, 128 µm tiles -> step 256 px, 3 x 2 full tiles
    g = wsi.tile_grid(1000, 600, 0.5, 128.0)
    assert (g.step0, g.nx, g.ny) == (256.0, 3, 2)
    assert wsi.tile_origin(g, 2, 1) == (512, 256)
    # mask at 1/32 scale (8 µm/px relative to 0.25? here: 1000/32 -> 31 x 18 px): tissue in the left half only
    mask = np.zeros((600 // 32, 1000 // 32), dtype=bool)
    mask[:, : mask.shape[1] // 2] = True
    t = wsi.tissue_tiles(mask, g, 1000, 600, 0.5)
    # column 0 (0..256 px) fully tissue; column 1 (256..512 px) covers 15/16 of mask cols 8..16 -> fraction 7/9 >= 0.5
    assert t.tolist() == [[0, 0], [1, 0], [0, 1], [1, 1]]


def test_rgb_histogram():
    rgb = np.zeros((2, 2, 3), dtype=np.uint8)
    rgb[..., 0] = [[0, 31], [32, 255]]        # R: bins 0, 0, 1, 7
    h = wsi.rgb_histogram(rgb, bins=8)
    assert h.shape == (24,)
    assert h[:8].tolist() == [0.5, 0.25, 0, 0, 0, 0, 0, 0.25]
    assert h[8] == 1.0 and h[16] == 1.0     # G and B all zero


def test_cluster_quota():
    # no cap: round half up of 5 %, at least 1
    assert wsi.cluster_quota(np.array([10, 30, 50]), 0.05, 50).tolist() == [1, 2, 3]            # 0.5->1, 1.5->2, 2.5->3
    # cap: k = [1, 2, 3, 50] (sum 56); exact = k * 50/56 = 0.89, 1.79, 2.68, 44.64 -> floors (>=1) 1, 1, 2, 44 (48);
    # remainders exact - q = -0.11, 0.79, 0.68, 0.64; 2 slots by largest remainder: c1, c2 -> [1, 2, 3, 44]
    q = wsi.cluster_quota(np.array([10, 30, 50, 1000]), 0.05, 50)
    assert q.tolist() == [1, 2, 3, 44] and q.sum() == 50
    # tiny cluster never gets more than its tiles
    assert wsi.cluster_quota(np.array([1, 3]), 0.05, 50).tolist() == [1, 1]


def test_nearest_unique_and_mosaic():
    pts = np.array([[0.0, 0.0], [1.0, 0.0], [10.0, 0.0]])
    assert wsi.nearest_unique(pts, np.array([[0.4, 0.0], [0.1, 0.0]])) == [0, 1]   # second centroid: 0 taken -> 1
    rng = np.random.default_rng(0)
    hists = np.concatenate([rng.normal(0, 0.01, (200, 24)), rng.normal(1, 0.01, (100, 24))]).astype(np.float32)
    xy = rng.uniform(0, 1000, (300, 2))
    sel, colour = wsi.select_mosaic(hists, xy, n_colour=2, fraction=0.05, cap=50, seed=5000)
    assert len(sel) == 15 and len(set(sel.tolist())) == 15          # 10 + 5 (5 % of 200 and 100)
    sizes = sorted(np.bincount(colour[sel]).tolist())
    assert sizes == [5, 10]
    again, _ = wsi.select_mosaic(hists, xy, n_colour=2, fraction=0.05, cap=50, seed=5000)
    assert again.tolist() == sel.tolist()                           # fixed seed: same mosaic


class _FakeSlide:
    """One-level 'slide': left half dark (tissue-like), right half white; RGBA reads like OpenSlide."""
    def __init__(self, w=1000, h=600):
        import numpy as np
        a = np.full((h, w, 4), 255, np.uint8)
        a[:, : w // 2, :3] = 60
        self.a, self.dimensions = a, (w, h)
        self.level_dimensions, self.level_downsamples = [(w, h)], [1.0]
        self.reads = 0

    def get_best_level_for_downsample(self, d):
        return 0

    def read_region(self, xy, level, size):
        from PIL import Image
        self.reads += 1
        x, y = xy
        return Image.fromarray(self.a[y: y + size[1], x: x + size[0]], "RGBA")

    def get_thumbnail(self, size):
        from PIL import Image
        im = Image.fromarray(self.a, "RGBA").convert("RGB")
        im.thumbnail(size, Image.LANCZOS)
        return im


def test_thumbnail_streams_only_above_budget_and_matches():
    import numpy as np
    s = _FakeSlide()
    im, streamed = wsi.thumbnail(s, (100, 60))
    assert not streamed and s.reads == 0                      # small level: OpenSlide's own get_thumbnail
    im2, streamed2 = wsi.thumbnail(s, (100, 60), max_pixels=1000, block=128)
    assert streamed2 and im2.size == (100, 60) and s.reads > 1
    a, b = np.asarray(im, float), np.asarray(im2, float)
    assert a.shape == b.shape and np.abs(a - b)[:, 5:45].max() < 1 and np.abs(a - b)[:, 55:].max() < 1
