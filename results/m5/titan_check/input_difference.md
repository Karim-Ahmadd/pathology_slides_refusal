| slide | n_official | n_release | ps0_official | ps0_release | grid_offset_official | n_grid_offsets_official | grid_offset_release | exact_coord_matches | nearest_dist_median_px |
|---|---|---|---|---|---|---|---|---|---|
| TCGA-PC-A5DK | 3190 | 3289 | 1024 | 1024 | (710, 288) | 2 | (0, 0) | 0 | 426 |
| TCGA-QR-A6H0 | 2323 | 2411 | 1024 | 1024 | (448, 1) | 1 | (0, 0) | 0 | 448 |
| TCGA-RM-A68W | 1244 | 1374 | 1024 | 1024 | (704, 416) | 1 | (0, 0) | 0 | 525 |
| TCGA-WB-A81G | 5878 | 6144 | 1024 | 1024 | (352, 992) | 1 | (0, 0) | 0 | 353 |

Patching: official = CLAM contours (sthresh 8, mthresh 7, seg_level 3, otsu False), read at level 0 with 1024 px patches; release = TRIDENT, 512 px at 20x from a 40x level 0.
