# How to reproduce this work

Every command below runs inside the project's Docker image. You never need a local Python.

## Quick start (M6)

Three replication levels. Each is one `make` target that ends with **PASS / FAIL**. The per-milestone sections
below stay as the detailed reference. All runtimes were measured in a fresh clone on the author's laptop (Intel Core
i7-11800H, 16 threads, Docker Desktop VM with 7.6 GB RAM, RTX 3050 Ti 4 GB).

**Setup (once).**
```bash
git clone https://github.com/Karim-Ahmadd/pathology_slides_refusal.git && cd pathology_slides_refusal
make build            # image pathorefusal:0.3.1 (base image by digest, every package pinned by requirements.lock.txt)
make test             # all unit tests, < 1 min
```
The first build downloads the ~4 GB base image and the pinned packages (7–21 min measured once the base image was cached;
the packages installed must equal `requirements.lock.txt`: `docker run --rm pathorefusal:0.3.1 pip list
--format=freeze | diff - requirements.lock.txt` prints nothing). No make on Windows: see "Prerequisites".

| Level | What it checks | Prerequisites | Command | Runtime and hardware | Downloads | Expected |
|---|---|---|---|---|---|---|
| **1** Figures and tables | every figure, table and paper number regenerates from the committed result files | the image | `make reproduce-figures` | ~8 min, CPU (figures 6.0 min, journal figures 1.2 min, check 0.5 min) | none | `PASS: 687/687 committed files reproduced` (M6e; 659 at M6c, 653 at M6b, 649 at M6): figures, tables, journal EPS and `paper_numbers*.json` **byte-identical** (503 files), 184 sidecars identical except the commit that ran them |
| **2** Experiments from embeddings | every per-query table, threshold and split metric regenerates from the embeddings | the release archive in `release/`, PathoROB data | `make release-unpack`<br>`make download-pathorob`<br>`make reproduce-experiments ENCODERS=resnet50` | unpack 1.5 min; ResNet-50, all 10 steps: ~70 min, CPU (Stages 1–3 ~57 min, M7 ~7 min, vault + M5 ~6 min; measured in three runs) | release archive 1.5 GB (Zenodo, **https://doi.org/10.5281/zenodo.25027591 (reserved; published on acceptance)**; until then re-extract ResNet-50: `make extract-full ENCODER=resnet50` ~1.5 min, `make reinhard-encode REINHARD_ENCODERS=resnet50` ~8 min, `make vault-layers M7_ENCODERS=resnet50`; the `m5` step needs the M5 cloud run); PathoROB 1.9 GB (Hugging Face, checksums pinned) | `PASS: N/N files` (`repro/comparison.csv`); numbers equal within rtol 1e-6 (measured: 704/704 files, largest absolute difference 0, i.e. bit-identical) |
| **2** Statistics | the bootstrap CIs, Wilcoxon / Holm tests and decision rules regenerate from the per-query files: Stage 1 summary, M7 decision, vault decision | the image, a clean tree | `make reproduce-statistics` | 3.4 min, CPU | none | `PASS: 11/11 files` (measured: largest absolute difference 0). The other statistics scripts write only into `results/`: rerun `make stage2-patient` (its RQ2 line), `make stage2-posthoc`, `make h6-pairs`, `make cluster-pooled`, `make m5-stats` in a clean clone and compare with `git diff` |
| **2** for a gated encoder | the same for CONCHv1.5, UNI2-h or Virchow2 | Hugging Face access, re-extracted embeddings (below) | `make reproduce-experiments ENCODERS=conch_v15` (optionally `LEVELS=far STEPS="stage1 stage2 stage3 m7_dev m7_eval"`) | CONCHv1.5, far level, 5 steps: 8.7 min (146/146 files, largest absolute difference 0) | weights 1.2–2.7 GB per encoder | as above |
| **3** Feature check | re-extracted embeddings equal the released / original ones | NVIDIA GPU; for gated encoders, access + weights | `make check-sample ENCODER=resnet50`<br>`make check-sample ENCODER=conch_v15` | 300 tiles each: ResNet-50 17 s, CONCHv1.5 7 min, RTX 3050 Ti | PathoROB tiles (as level 2); weights | `results/m6_check_<encoder>_n300/check.json`: `passed: true`, min cosine ≥ 0.999 (measured 0.99999988 and 0.99999976) |
| **3** TITAN | TITAN slide embeddings from the official demo patch features | CPU; TITAN access | "Track T code check" in the M5 section | ~10 min, CPU | TITAN weights, demo features | min cosine ≥ 0.99999 vs `TCGA_TITAN_features.pkl` (measured 0.9999993) |
| **2** Demographics (M6b) | the demographics table (CLAIM item 36) regenerates from TCGA clinical data | the image, internet | `make download-clinical`<br>`make demographics`<br>then `git diff results/demographics/` | < 1 min, CPU | GDC clinical data, 0.27 MB (open access, no token) | download prints `PASS` against `data/MANIFEST.yaml` (GDC Data Release 46.0); `partitions_long.csv` and `paper_partitions.csv` unchanged. A later GDC release can change the file checksum; the download prints the release |
| **2** Late metrics (M6e) | selective macro-F1, diagnosis / rarity breakdown, operating-point FPIR / FNIR | the image, the committed per-query files | `make late-metrics`<br>then `git diff results/m6e_late_metrics/` | about 1 min, CPU | none | every CSV unchanged (fixed bootstrap seed 2026); `run.json` and the config copy differ only in run metadata. Late addition (M6e), planned in methodology §12/§13 but not computed before; computed after all other results were known |
| M5 from raw slides (optional) | the whole M5 pipeline including feature extraction | vast.ai account, GDC access (open) | M5 section and `cloud/README.md` | rented GPU (V100 32 GB): 20.1 h, about $6; ~1.3 TB of slides streamed, never stored | slides from the GDC | M5 Phase 3/4 tables in the M5 section |

**Level 2 notes.**
- Each step reruns the study's own script unchanged into `repro/` (git-ignored); the committed `results/` are never
  touched. Steps: `stage1`, `stage1_v22`, `stage1_tile`, `stage2`, `stage2_4x4`, `stage3`, `m7_dev`,
  `m7_eval`, `vault`, `m5` (`scripts/reproduce_experiments.py`). The oracle centring supplement writes only under
  `results/`: rerun it with `make oracle-centring` in a clean clone and compare with `git diff`.
- `vault` and `m5` run all their encoders in one process. With a subset (e.g. ResNet-50 only) the multi-model score
  CMC is left out of the comparison: it needs all four encoders. Every other score is per encoder.
- `vault`: `run_vault.py` refuses to run when its frozen code (`src/`, the vault and split scripts) changed since the
  pre-registered commit `d9e7547`. M5 later changed `src/refusal/splits.py` (an off-by-default option, v2.19) and added
  `src/refusal/wsi.py`, so the replication rerun (derived config in `repro/configs/`) points that check at the current
  commit and records the changed files (also in `repro/comparison.json`); its outputs equal the committed vault run
  (checked for ResNet-50; the other encoders need their layer embeddings).
- Gated encoders: request access on Hugging Face (`MahmoodLab/conchv1_5`, `MahmoodLab/UNI2-h`, `paige-ai/Virchow2`),
  put `HF_TOKEN` in `.env`, then `make extract-full ENCODER=<e>` (~45–50 min each on the laptop GPU),
  `make reinhard-encode REINHARD_ENCODERS=<e>` (Stage 3; 59–85 min) and `make vault-layers` (vault; ~2 h 20 min
  for four encoders). M5 Track M embeddings of the gated encoders need the M5 cloud run.
- Determinism: retrieval, thresholds and statistics are CPU float32/float64 with fixed seeds, so a rerun from the
  same embeddings reproduces the committed files exactly. Re-extracted GPU embeddings (fp16) differ at cosine
  ≈ 0.9999; results from them agree within the tolerances given in the milestone sections (AUROC ± 0.01).

**The M6 measurements themselves** are committed: `results/m6_level2/` (the comparison tables of the ResNet-50 run,
the CONCHv1.5 far-level run and the statistics run) and `results/m6_check_<encoder>_n300/` (level 3).

**Where each figure and table comes from:** `docs/replication_index.md` (generated from the sidecars: output →
script → input files → the level 2 step that regenerates its inputs).

**Other M6 targets:** `make release` (builds the archive from local embeddings; `docs/release/`), `make
figures-journal` (EPS + 600-dpi TIFF in `figures/out/journal/`), `make anonymous-copy` (double-blind copy in
`release/anonymous/`; never pushed; names, institution, repository URL and git commit hashes removed, ends with two
PASS lines).

**Release and review.** The author uploaded the release archive to Zenodo as a draft: https://doi.org/10.5281/zenodo.25027591 (reserved; published on acceptance); the record is
published on acceptance (not before). During
double-blind review, reviewers receive only the anonymised copy (`make anonymous-copy`), not the repository or the
Zenodo record. Licences: code MIT (`LICENSE`); TCGA-derived data files CC-BY-NC-SA-4.0. `make release` was rerun
at M6d (about 1.5 min from local embeddings): the four tar archives are byte-identical to the M6 build (same SHA-256 in
`MANIFEST.sha256`); only `README.md` and `zenodo_metadata.md` changed (and so `MANIFEST.sha256`, which records their hashes), now carrying the final wording (authors, MIT
for code, CC-BY-NC-SA-4.0 for data, DOI pending; the DOI was reserved later and is not in the uploaded files). Upload all nine files of `release/` (not `release/anonymous/`):
`MANIFEST.sha256` lists the other eight, so `make release-unpack` checks them all. If `docs/release/` changes again, rerun
`make release` before uploading.

## M6e: late metrics and the deviations register (CPU, about 1 min)

*Late addition (M6e), planned in methodology §12/§13 but not computed before; computed after all other results were
known.* No existing result changes; only new files are added.

```bash
make late-metrics     # scripts/late_metrics.py --config configs/m6e_late_metrics.yaml -> results/m6e_late_metrics/
make figures          # includes figures/table_late_metrics.py -> figures/out/late_*
```

| Check | Expected |
|---|---|
| `results/m6e_late_metrics/` | `selective_f1.csv` (180 rows), `operating_point.csv` (360), `breakdown_{nomatch,match,rarity}.csv`, `rarity_terciles.csv`, per-seed files |
| CONCHv1.5 r₁, far, seen sites | macro-F1 0.730 with no refusal (= `top5_macro_f1_true_labels` in `results/m2b_stage1/summary.csv`), 0.741 at 80% coverage (±0.001) |
| FPIR at the frozen threshold | equal to `fpir` in the Stage 1 / Stage 2 summaries (all 48 study cells) |
| Register | `docs/deviations.md` (sections A, B, C) |

## P1: paper assets (CPU, about 2 min)

Collects and formats existing outputs for the manuscript: no new analysis, nothing under `results/` or `figures/out/`
changes.

```bash
make figures          # figures/out/ (the assets are built from it)
make paper-assets     # paper/make_assets.py, then paper/check_assets.py
```

| Check | Expected |
|---|---|
| `paper/check_assets.py` | `PASS: 129 asset files match ASSETS.json and their committed sources; 13 figures from committed outputs (same inputs, 600 dpi RGB, PDF identical); 204 table values equal their source` |
| Rebuild | `paper/ASSETS.json` byte-identical (every PNG, EPS, table and supplement file has the same SHA-256) |

## Prerequisites

| Need | Why | Notes |
|---|---|---|
| Docker (Docker Desktop on Windows/macOS, Docker Engine on Linux) | everything runs in the image | tested with Docker Engine 29.9.2 (Docker Desktop, WSL2 backend) |
| NVIDIA GPU + driver ≥ 550 + NVIDIA Container Toolkit | feature extraction only (replication level 3, M1, M3) | Windows: Docker Desktop with the WSL2 backend already includes GPU support; Linux: install `nvidia-container-toolkit` |
| GNU make + a POSIX shell | `make` targets | Linux/macOS: built in. Windows: either install a WSL2 distro (`wsl --install -d Ubuntu-24.04`, then `sudo apt install make` and run from the repo inside WSL), or use Git Bash with make (`winget install ezwinports.make`). If you have no make, every target's `docker` command is listed below. |
| Hugging Face account + accepted model terms | gated encoders (CONCH, UNI, Virchow2, TITAN) | put `HF_TOKEN=<token>` in a git-ignored `.env` file at the repo root, or export `HF_TOKEN`. Never commit it. |
| ~10 GB free disk for the image; data sizes per milestone below | | |

Folders `data/`, `weights/`, `features/`, `results/` are mounted into the container and are never baked into the image. To keep them elsewhere, override them, e.g. `make shell FEATURES_DIR=/mnt/big/features`.

## Replication levels

1. **Tables and figures** from the released per-query result files and split files (CPU, minutes). Available from M6 (`make reproduce-figures`).
2. **All experiments** from released embeddings (CPU, hours). Available from M6 (`make reproduce-experiments`).
3. **Feature-extraction check:** re-extract a small sample (10–20 slides / a few hundred tiles) and compare it with the released embeddings (cosine ≈ 1, GPU). Available from M1/M3.

---

## M0 — Environment

**Hardware:** any x86-64 machine; a GPU only for `gpu-check`. **Time:** first build about 10–20 min (about 4 GB base-image download), tests under 1 min.

```bash
git clone https://github.com/Karim-Ahmadd/pathology_slides_refusal.git
cd pathology_slides_refusal
make build        # docker build --build-arg GIT_COMMIT=<commit> -t pathorefusal:0.3.0 .
make test         # pytest inside the container
make gpu-check    # nvidia-smi + torch.cuda inside the container (needs a GPU)
```

Without make (Git Bash on Windows: prefix with `MSYS_NO_PATHCONV=1`, and use `$(pwd -W)` instead of `$(pwd)`):

```bash
docker build --build-arg GIT_COMMIT=$(git rev-parse HEAD) -t pathorefusal:0.3.0 .
docker run --rm -v "$(pwd):/workspace" -w /workspace pathorefusal:0.3.0 python -m pytest -q
docker run --rm --gpus all -v "$(pwd):/workspace" -w /workspace pathorefusal:0.3.0   bash -c "nvidia-smi && python -c 'import torch; print(torch.__version__, torch.cuda.is_available())'"
```

**Expected `make test` output:** `46 passed` in about 10 s (`tests/test_metrics.py`: the hand-computed checks for Clopper–Pearson, AUROC, risk-controlled / hand-set / SGR selection, risk–coverage/AURC and FNIR@FPIR, plus the methodology §6 simulation of the guarantee with fixed seeds).

**Reference values the tests check** (δ = 0.05, exact to ±5·10⁻⁵):

| Check | Expected |
|---|---|
| Clopper–Pearson upper bound, 0 errors in 50 | 0.0582 |
| Clopper–Pearson upper bound, 8 errors in 200 | 0.0710 |
| Clopper–Pearson upper bound, 1 error in 120 | 0.0389 |
| AUROC, match [0.9, 0.8, 0.6] vs no-match [0.7, 0.5, 0.4] | 8/9 = 0.8889 |
| Risk-controlled τ on the `docs/concepts.md` §4 table (α = 0.10) | 0.85 (the hand-set rule picks 0.80; SGR 0.85) |
| §6 simulation (AUROC 0.95, 300 runs, seed 2026): share of runs with test risk > α | ≤ 0.05 for the risk-controlled rule; > 0.2 for the hand-set rule |

**Expected `make gpu-check`:** `nvidia-smi` lists the GPU, then a line like `torch 2.5.1 cuda 12.4 available True NVIDIA GeForce RTX 3050 Ti Laptop GPU`.

**Environment pins:** base image `pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime` pinned by digest in `Dockerfile` (Python 3.11, PyTorch 2.5.1, CUDA 12.4, cuDNN 9); Python packages in `requirements.txt`; every installed package as `name==version` in `requirements.lock.txt` (`make lock`), usable as `pip install -c requirements.lock.txt`. apt packages (`openslide-tools`, `libopenslide0`) come from the base image's Ubuntu archive and are not version-pinned; OpenSlide 3.4.1 at the time of writing.

**Verified for M0 (2026-11-08, RTX 3050 Ti laptop, Windows 10 + Docker Desktop/WSL2):** the no-make `docker` commands above (tests: 23 passed at the M0 commit, 46 after the v2.1 threshold update; GPU visible, `torch 2.5.1+cu124`, CUDA available, fp16 matmul OK). The `make` targets themselves were not run because `make` is not installed on that machine.

---

## M1 — PathoROB data + features (small subset)

**Hardware:** NVIDIA GPU (tested: RTX 3050 Ti Laptop 4 GB). **Disk:** 1.9 GB data + about 1.4 GB weights (ResNet-50 0.1 GB, CONCHv1.5 1.2 GB) + 9 GB image. **Time:** download about 1.9 GB (≈ 3 h at 0.17 MB/s; minutes on a fast line); subset + ResNet-50 under 5 min including the weight download; CONCHv1.5 about 2 min for the subset.

**Gated access (CONCHv1.5 only):**
- Request access at https://huggingface.co/MahmoodLab/conchv1_5. Approval is manual; the HF account's *primary* email must be institutional (gmail/hotmail/qq are denied).
- Put `HF_TOKEN=<token>` in `.env`.
- ResNet-50 (`timm/resnet50.tv_in1k`) is open.

```bash
make download-pathorob                  # 3 datasets + benchmark metadata, pinned revisions, SHA-256 verified; rerun = verify only
make subset                             # -> results/m1_pathorob_subset/subset_tiles.csv (2,160 tiles)
make extract-subset ENCODER=resnet50    # -> features/resnet50/tcga/chunk_*.npz + results/m1_extract_resnet50/
make extract-subset ENCODER=conch_v15   # needs CONCHv1.5 access
make check-features ENCODER=resnet50    # re-extract 10 tiles, compare with stored (exit 1 if cosine < 0.999)
make benchmark                          # speed/VRAM of all 4 architectures with random weights (no access needed)
```

**Without make** (Git Bash: prefix `MSYS_NO_PATHCONV=1`, use `$(pwd -W)`):
```bash
docker run --rm -v "$(pwd):/workspace" -w /workspace pathorefusal:0.2.0 python scripts/download_pathorob.py
docker run --rm -v "$(pwd):/workspace" -w /workspace pathorefusal:0.2.0 python scripts/make_subset.py --config configs/m1_subset.yaml
docker run --rm --gpus all --ipc=host -v "$(pwd):/workspace" -w /workspace pathorefusal:0.2.0 \
  python scripts/extract_features.py --encoder configs/encoders/resnet50.yaml --tiles results/m1_pathorob_subset/subset_tiles.csv --run-id m1_extract_resnet50
docker run --rm --gpus all --ipc=host -v "$(pwd):/workspace" -w /workspace pathorefusal:0.2.0 \
  python scripts/check_features.py --encoder configs/encoders/resnet50.yaml --tiles results/m1_pathorob_subset/subset_tiles.csv --n 10 --run-id m1_check_resnet50
docker run --rm --gpus all --ipc=host -v "$(pwd):/workspace" -w /workspace pathorefusal:0.2.0 \
  python scripts/benchmark_encoders.py --run-id benchmark_mymachine        # add --half-weights for fp16 weights
# CONCHv1.5 (gated): add  --env-file .env  (or -e HF_TOKEN)  and use configs/encoders/conch_v15.yaml
```

**Expected outputs and numbers**

| Check | Expected |
|---|---|
| `download_pathorob.py` | `verified 11 files` (3 TCGA + 1 Camelyon + 1 Tolkach parquet shards, 6 metadata CSVs); entries in `data/MANIFEST.yaml` |
| Loaded tiles | TCGA 60,690 tiles / 2,023 slides / 2,022 patients / 26 centres / 21 classes; Camelyon 22,402 / 97 / 91 / 5 / 2; Tolkach ESCA 16,300 / 77 / 77 / 4 / 6 (total 99,392) |
| Tiles | 256×256 px RGB JPEG |
| Subset (`subset_summary.json`) | 2,160 tiles, 72 slides, 72 patients, 8 centres × 270 tiles, 16 classes. `subset_tiles.csv` is committed; `make subset` reproduces it byte for byte (SHA-256 `38aa8066…bcb4dd`) |
| ResNet-50 throughput, RTX 3050 Ti Laptop | about 300–600 tiles/s end-to-end (measured 385–538; data-loading bound, depends on CPU and disk cache), about 480 tiles/s model only; peak VRAM about 320 MiB |
| CONCHv1.5 throughput, RTX 3050 Ti Laptop (random-weight benchmark) | about 22 tiles/s at 448 px; peak VRAM about 2.0 GiB at batch 8 |
| ResNet-50 10-tile check (`results/m1_check_resnet50/sanity_resnet50.csv`) | norms 2.141, 2.379, 2.072, 2.079, 2.238, 2.155, 2.158, 2.144, 2.192, 2.216 (±0.01) for the first 10 subset tiles by `tile_id`; cosine to a fresh extraction ≥ 0.999 (measured 1.000000 on GPU and on CPU) |
| `make test` | `57 passed` at the M1 commit (84 after M2) |

The ResNet-50 weights are checked against `weights_sha256` in `configs/encoders/resnet50.yaml` on first download. Each feature folder has a `fingerprint.json` (hash of the encoder config), and extraction refuses to add to a folder made with a different config.

ResNet features are non-negative (post-ReLU), and different tiles already reach cosine 0.995, so the cosine check alone is coarse. Compare the norms and the first three dimensions as well.

**Determinism:** fixed seeds; `cudnn.benchmark = False`. fp16 GPU kernels are not bit-exact across GPU models, so features are compared by cosine (tolerance 1e-3), not by checksum.

---

## M1 (full data): every PathoROB-TCGA and Camelyon tile

**Hardware:** NVIDIA GPU (tested: RTX 3050 Ti Laptop 4 GB).

**Disk:**

| Encoder | Dataset | Size |
|---|---|---|
| ResNet-50 | TCGA | 246 MB |
| ResNet-50 | Camelyon | 90 MB |
| CONCHv1.5 | TCGA | 187 MB |

**Time on the laptop:**

| Encoder | Dataset | Time |
|---|---|---|
| ResNet-50 | TCGA | about 1.5 min |
| ResNet-50 | Camelyon | about 0.6 min |
| CONCHv1.5 | TCGA | about 50 min, plus the 1.2 GB weight download |

Extraction is resumable: rerun the same command after an interruption, and only missing tiles are extracted. Tiles already extracted for the M1 subset are reused (same config fingerprint).

```bash
make extract-full ENCODER=resnet50 DATASET=tcga
make extract-full ENCODER=resnet50 DATASET=camelyon
make extract-full ENCODER=conch_v15 DATASET=tcga      # gated: HF_TOKEN in .env
make check-full ENCODER=resnet50 DATASET=tcga         # 10 random tiles (seed 0): fresh vs stored, cosine >= 0.999
make check-full ENCODER=resnet50 DATASET=camelyon
make check-full ENCODER=conch_v15 DATASET=tcga
```

**Without make** (Git Bash: prefix `MSYS_NO_PATHCONV=1`, use `$(pwd -W)`):
```bash
docker run --rm --gpus all --ipc=host --env-file .env -v "$(pwd):/workspace" -w /workspace pathorefusal:0.2.0   python scripts/extract_features.py --encoder configs/encoders/conch_v15.yaml --dataset tcga --num-workers 4 --run-id m1_extract_conch_v15_tcga_full
docker run --rm --gpus all --ipc=host --env-file .env -v "$(pwd):/workspace" -w /workspace pathorefusal:0.2.0   python scripts/check_features.py --encoder configs/encoders/conch_v15.yaml --dataset tcga --n 10 --seed 0 --run-id m1_check_conch_v15_tcga
```

**Expected:**

| Check | Expected |
|---|---|
| Features | `features/<encoder>/tcga/` holds 60,690 tiles; `features/resnet50/camelyon/` 22,402 |
| Throughput, RTX 3050 Ti Laptop | ResNet-50 about 630 tiles/s (peak VRAM about 320 MiB); CONCHv1.5 about 20 tiles/s at 448 px, batch 8 (peak about 1.5 GiB) |
| `check-full` (`results/m1_check_<enc>_<dataset>/check.json`) | `passed: true`, minimum cosine ≥ 0.999 (measured 1.000000 for all three) |
| ResNet-50 TCGA check tiles (seed 0) | first tile `tcga/TCGA-A3-3370-01Z-00-DX1/0_3_507`, norm 2.306 (±0.01) |
| CONCHv1.5 TCGA check tiles (seed 0) | same tiles; norms 27.80–27.87 (CONCHv1.5 norms are nearly constant, so compare `f0`–`f2`: first tile −0.233, 0.150, −2.464, ±0.01) |
| CONCHv1.5 subset check (`make check-features ENCODER=conch_v15`) | norms 27.81–27.86; first tile `tcga/TCGA-12-1090-01Z-00-DX1/0_0_256` with `f0`–`f2` = −0.736, −0.160, −1.298 |

The CONCHv1.5 weights are verified against `weights_sha256` (`0c2588ce…5520`) on every load.

---

## M2: splits and Stage 1 (seen-site refusal on PathoROB-TCGA, CPU)

**Hardware:** CPU only (tested on 16 cores), about 4 GB RAM, using the cached features from M1 (full data).

**Time on the laptop:**

| Step | Time |
|---|---|
| Splits | about 1 min |
| Stage 1, ResNet-50 | about 43 min (about 2 min per split) |
| Stage 1, CONCHv1.5 | about 20 min |
| Summary (1,000-replicate bootstrap) | about 4 min |

**Releasable outputs (committed, CC-BY-NC-SA-4.0):**
- `results/splits/`: one CSV and one JSON per split, plus `summary.csv`.
- `results/m2_stage1/<encoder>/`: `per_query/*.csv.gz` (about 1.2 MB per split), `thresholds.csv`, `split_metrics.csv`.
- `results/m2_stage1/`: `summary.{csv,md}`, `differences.csv`, `wilcoxon.csv`, `plausibility.json`.

```bash
make simulate                     # §6 guarantee simulation -> results/m2_threshold_simulation/simulation.csv (20 s)
make splits                       # 10 seeds x {far, very_near} -> results/splits/ (asserts no leakage)
make stage1                       # both encoders + summary; STAGE1_ENCODERS=resnet50 to skip CONCHv1.5
```

**Without make** (Git Bash: prefix `MSYS_NO_PATHCONV=1`, use `$(pwd -W)`):
```bash
docker run --rm -v "$(pwd):/workspace" -w /workspace pathorefusal:0.2.0 python scripts/make_splits.py --config configs/m2_splits.yaml
docker run --rm -v "$(pwd):/workspace" -w /workspace pathorefusal:0.2.0 python scripts/run_stage1.py --config configs/m2_stage1.yaml --encoder resnet50
docker run --rm -v "$(pwd):/workspace" -w /workspace pathorefusal:0.2.0 python scripts/run_stage1.py --config configs/m2_stage1.yaml --encoder conch_v15
docker run --rm -v "$(pwd):/workspace" -w /workspace pathorefusal:0.2.0 python scripts/summarise_stage1.py --config configs/m2_stage1.yaml
```

**Level 1 replication** (tables only, minutes, no features needed): run `summarise_stage1.py` on the committed `results/m2_stage1/`. It recomputes every CI from the per-query files.

**Expected:**

Splits are byte-identical across reruns (fixed seeds). The checks:

| Check | Expected |
|---|---|
| Split count | 20 splits: 10 far + 10 very_near |
| Group B | 19 eligible hospitals |
| Held-out sets | `far_seed0`: BLCA, COAD, LIHC, PAAD, PRAD, READ; `very_near_seed0`: GBM, KIRC, KIRP, LUAD, READ |
| Archive size | 735–832 patients |
| Calibration size | 426–502 patients, one tile each |
| Seen-site test size | 400–476 patients, 12,000–14,280 tiles |
| No-match share | 36–50% of seen-site test queries |

Stage 1 results (mean over 10 seeds; same features: exact; re-extracted features: ±0.005):

| Number | Expected |
|---|---|
| CONCHv1.5 r1 AUROC | 0.734 (far), 0.684 (very_near) |
| CONCHv1.5 top-5 macro-F1 | 0.667 (far), 0.666 (very_near) |
| CONCHv1.5 no-refusal risk | 60.5% (far), 58.4% (very_near) |
| ResNet-50 r1 AUROC | 0.572 (far), 0.575 (very_near) |
| ResNet-50 top-5 macro-F1 | 0.429 (far), 0.401 (very_near) |
| ResNet-50 no-refusal risk | 74.0% (far), 74.1% (very_near) |
| Risk-controlled rule, 30% coverage start | not certifiable in any split (both encoders, all 6 scores, α = 5%, 10%, 20%), so coverage 0 (see `reports/M2_stage1.md`) |
| `plausibility.json` | `n_flags: 0` |
| Simulation (`simulation.csv`) | risk-controlled share of runs with risk > α ≤ 0.04 in every cell; hand-set 0.36–0.48 |
| `make test` | `84 passed` |

**Determinism:** search is exact (FAISS flat inner product), and everything downstream is numpy/scipy with fixed seeds. On the same features, reruns give identical numbers. Bootstrap: Poisson patient counts with seed 2026.

---

## M2b: Stage 1 at patient level (methodology v2.3) and generated figures (CPU)

**Image:** `pathorefusal:0.3.0`. It is 0.2.0 plus matplotlib 3.9.2 and its pinned dependencies; rebuild with `make build`. Images 0.2.0 and 0.3.0 give identical numbers for M0–M2.

**Hardware:** CPU only (tested on 16 cores), about 4 GB RAM. It uses the cached full-data features from M1 (`features/{resnet50,conch_v15}/tcga`).

**Time on the laptop:**

| Step | Time |
|---|---|
| v2.3 splits | about 10 s |
| Patient similarity matrix (2,022 patients, 60,690 tiles, exact) | about 30 s per encoder and config |
| Stage 1, per split | 3–7 s |
| Each summary (1,000-replicate bootstrap) | a few minutes |
| Figures and tables | about 1 min |
| **Total** | about 20 min |

**Releasable outputs (committed, CC-BY-NC-SA-4.0):**
- `results/splits_v23/`: 30 split CSV/JSON files and `summary.csv` (6.5 MB).
- `results/m2b_stage1/`: the main run, v2.3 splits (5.1 MB).
- `results/m2b_stage1_v22splits/`: the same-split check on the M2 v2.2 splits (3.4 MB).
- Each of the two results folders has, per encoder, `per_query/*.csv.gz` (one row per test patient), `thresholds.csv` and `split_metrics.csv`, plus `summary.{csv,md}`, `differences.csv`, `wilcoxon.csv` and `plausibility.json`.
- `figures/out/`: every table (`.csv` / `.md` / `.tex`) and figure (`.pdf` / `.png`), each with a sidecar `.json` (script, commit, input SHA-256), plus `paper_numbers.json`.

```bash
make splits-v23        # 10 seeds x {far, near, very_near} -> results/splits_v23/ (asserts no leakage)
make stage1-patient    # both encoders, main run + same-split check, + summaries; STAGE1_ENCODERS=resnet50 to skip CONCHv1.5
make figures           # every figure and table from results/ -> figures/out/ (wipes figures/out first)
make paper-numbers     # figures/out/paper_numbers.json only
```

**Without make** (Git Bash: prefix `MSYS_NO_PATHCONV=1`, use `$(pwd -W)`; `R` = `docker run --rm -v "$(pwd):/workspace" -w /workspace pathorefusal:0.3.0`):
```bash
$R python scripts/make_splits.py --config configs/m2b_splits.yaml
for c in m2b_stage1 m2b_stage1_v22splits; do
  for e in resnet50 conch_v15; do $R python scripts/run_stage1_patient.py --config configs/$c.yaml --encoder $e; done
  $R python scripts/summarise_stage1.py --config configs/$c.yaml
done
$R python figures/make_all.py
```

**Replication level 1** (no features needed): `make figures` on a fresh clone rebuilds every table and figure from the committed `results/`. It should be byte-identical to the committed `figures/out/` apart from the `git_commit` field in the sidecars. Rerunning `summarise_stage1.py` recomputes the CIs from the per-query files. The `.tex` tables contain Unicode (r₁, α), so compile them with xelatex or lualatex.

**Expected:**

| Check | Expected |
|---|---|
| Splits | 30: 10 far + 10 near + 10 very_near; byte-identical on rerun. `results/splits/` (v2.2) is unchanged and still reproduces byte for byte. |
| Held-out sets | `far_seed0`: BLCA, KICH, KIRC, KIRP, LIHC, SKCM, THCA. `near_seed0`: CESC, COAD, PAAD, PRAD, READ, STAD. `very_near_seed0`: GBM, KIRC, KIRP, LUAD, READ. |
| Group B no-match patients | 61–183 per split (≥ 60 by rule); Group B redrawn (`group_b_attempt = 1`) for seeds 3 and 6 only |
| Seen-site test | 400–486 patients per split |

Stage 1, patient level, main run (mean over 10 seeds; same features: exact; re-extracted features: ±0.01):

| Number | Expected |
|---|---|
| CONCHv1.5 r₁ AUROC | 0.787 (far), 0.809 (near), 0.711 (very_near) |
| CONCHv1.5 r₃ AUROC, far | 0.840 |
| CONCHv1.5 top-5 macro-F1 | 0.730 (far), 0.783 (near), 0.779 (very_near) |
| CONCHv1.5 no-refusal risk | 53.0% (far), 54.7% (near), 51.0% (very_near) |
| ResNet-50 r₁ AUROC | 0.535 (far), 0.628 (near), 0.588 (very_near) |
| Risk-controlled, 10% start, CONCHv1.5 r₁, α = 20% | certified in 6/10 (far), 10/10 (near), 9/10 (very_near) splits |
| Risk-controlled, 10% start, CONCHv1.5 r₃, far, α = 20% | 10/10 certified; test risk 9.3%, coverage 33.4% |
| Same-split check, CONCHv1.5 r₁ AUROC | 0.763 (far), 0.691 (very_near), vs 0.734 / 0.684 at tile level |
| `plausibility.json` (both runs) | `n_flags: 0` |
| `make test` | `109 passed` |

**Determinism:** the patient similarity is an exact float32 matrix product (no FAISS, no approximation). Thresholds, bootstrap (seed 2026) and splits are deterministic. Figures strip PDF/PNG creation metadata, and the matplotlib stack is pinned, so reruns are byte-identical.

---

## M4a: Stage 2 (cross-site) at patient level, TCGA 4x4 check (CPU)

**Image:** `pathorefusal:0.3.0` (unchanged since M2b). **Hardware:** CPU only (tested on 16 cores), about 4 GB RAM, using the cached full-data features from M1. **Prerequisites:** the M2b results (`results/splits_v23/`, `results/m2b_stage1/`), which are committed.

**Time on the laptop:**

| Step | Time |
|---|---|
| Stored test counts for the M2 / M2b results + their summaries (`make stage1-counts`) | about 10 min |
| 4x4 splits (`make splits-4x4`) | seconds |
| Stage 2 runs (similarity matrix about 30 s per encoder and run, then about 3 s per split) | about 6 min |
| Four summaries + RQ2 bootstrap (1,000 replicates) | about 8 min |
| Figures and tables (`make figures`) | about 1 min |

**Releasable outputs (committed, CC-BY-NC-SA-4.0):**
- `results/m4a_stage2/<encoder>/`: per-query file per split (one row per Group B patient, with its hospital), `thresholds.csv` (the frozen Stage 1 thresholds), `split_metrics.csv`; plus `summary.{csv,md}`, `wilcoxon.csv`, `differences.csv`, `plausibility.json` (5.4 MB in total).
- `results/m4a_stage2/rq2/`: `delta_auroc.csv`, `frozen_thresholds.csv`, `pooled_fnir.csv`, `h6.csv`.
- `results/splits_4x4/`: 40 splits and `summary.csv` (1.2 MB). `results/m4a_tcga4x4/{seen,unseen,unseen_gpcc_jhu}/`: the same files as above (16 MB).
- In `results/{m2_stage1,m2b_stage1,m2b_stage1_v22splits}/`, `split_metrics.csv` and `summary.csv` gained the stored test counts (n_answered, n_errors_answered, ...), the true-label macro-F1 and top-5 accuracy; `recompute_split_metrics.json` records the run.

Run the targets in this order:
```bash
make stage1-counts     # add stored counts to M2/M2b results (asserts every old value unchanged) + summaries
make splits-4x4        # TCGA 4x4 design: 4 held-out diagnoses x 10 seeds -> results/splits_4x4/
make stage2-patient    # Stage 2 for both encoders (v2.3 splits and 4x4), summaries, RQ2/H6 -> results/m4a_stage2/, m4a_tcga4x4/
make figures           # includes primary_score (fails if it differs from methodology §5) and paper_numbers
```

**Without make** (Git Bash: prefix `MSYS_NO_PATHCONV=1`, use `$(pwd -W)`; `R` = `docker run --rm -v "$(pwd):/workspace" -w /workspace pathorefusal:0.3.0`):
```bash
$R python scripts/recompute_split_metrics.py results/m2_stage1 results/m2b_stage1 results/m2b_stage1_v22splits
for c in m2_stage1 m2b_stage1 m2b_stage1_v22splits; do $R python scripts/summarise_stage1.py --config configs/$c.yaml; done
$R python scripts/make_splits_4x4.py --config configs/m4a_tcga4x4.yaml
for c in m4a_stage2 m4a_tcga4x4; do for e in resnet50 conch_v15; do
  $R python scripts/run_stage2_patient.py --config configs/$c.yaml --encoder $e; done; done
$R python scripts/summarise_stage1.py --config configs/m4a_stage2.yaml
for d in seen unseen unseen_gpcc_jhu; do
  $R python scripts/summarise_stage1.py --config configs/m4a_tcga4x4.yaml --out-dir results/m4a_tcga4x4/$d; done
$R python scripts/rq2_stage2.py --config configs/m4a_stage2.yaml
$R python figures/make_all.py
```

**Replication level 1** (no features needed): `make stage1-counts`, the summaries, `rq2_stage2.py` and `make figures` all run from the committed per-query files.

**Expected:**

| Check | Expected |
|---|---|
| `run_stage2_patient.py` | asserts the recomputed thresholds equal `results/m2b_stage1/*/thresholds.csv` for every split (fails otherwise) |
| `recompute_split_metrics.py` | "… non-missing values unchanged" for all 6 folders; every pre-existing summary mean / CI identical |
| 4x4 splits | 40; each: archive 84, calibration 60 (24 no-match), seen-site test 48 (24 no-match), Group B 80 (20 no-match) |
| Primary score (`figures/out/primary_score.json`) | CONCHv1.5 → r₁ (mean AURC 0.306), ResNet-50 → r₃ (0.514); `matches_methodology: true` |
| CONCHv1.5 ΔAUROC r₁ (seen − unseen) | −0.018 (far), +0.048 (near), +0.059 (very_near) |
| ResNet-50 ΔAUROC r₁ | +0.141 (far), +0.002 (near), +0.067 (very_near) |
| CONCHv1.5 r₁, risk-controlled, α = 20%, near | 10/10 seeds certified; unseen risk 14.6%; standardised to the seen no-match share 21.2%; coverage 26.1% → 33.7% |
| Unseen no-match share (all Group B queries, v2.3 splits) | 25.7% |
| `plausibility.json` (4 Stage 2 folders) | `n_flags: 0` |
| `make test` | `122 passed` |

Tolerance: same features: exact; re-extracted features: ±0.01 on AUROC, ±1 seed on certified counts.

**Determinism:** the same as M2b. The RQ2 bootstrap uses seed 2026, with one Poisson count per patient shared by seen and unseen queries and by both encoders.

### M4a follow-ups (v2.5 post hoc checks, CPU)

**Image:** `pathorefusal:0.3.0`. **Hardware:** CPU only, about 2 GB RAM. **Prerequisites:** the committed M2b and M4a per-query files; no features needed (replication level 1).

**Time:** RQ2 post hoc checks with 1,000 replicates take about 15 min on 8 workers. `make figures` takes about 1 min.

**Releasable outputs (committed):** `results/m4a_stage2/rq2_posthoc/`:
- `sensitivity.csv`: hospital-cluster bootstrap, without Barretos Cancer Hospital, diagnosis-standardised ΔAUROC;
- `loho.csv`: leave-one-Group-B-hospital-out.

```bash
make stage2-posthoc    # = $R python scripts/rq2_posthoc.py --config configs/m4a_posthoc.yaml
make figures           # adds rq1_rule_pooled, stage2_main_rq2_sensitivity, stage2_main_loho, stage2_risk_coverage(_raw)
```

**Expected:**

| Check | Expected |
|---|---|
| Point ΔAUROC of the hospital-cluster variant | equals `results/m4a_stage2/rq2/delta_auroc.csv` (main) exactly (the other variants change the point by design) |
| Cells declared degraded (r-scores, of 9): primary / hospital-cluster / without Barretos / diagnosis-standardised | CONCHv1.5 7 / 0 / 6 / 2; ResNet-50 7 / 4 / 7 / 6 |
| CONCHv1.5 near r₁ ΔAUROC, hospital-cluster bootstrap | +0.048 [−0.025, 0.107] |
| CONCHv1.5 very_near r₁, diagnosis-standardised ΔAUROC | +0.024 [−0.003, 0.054] |
| Pooled RQ1 rule, patient track, CONCHv1.5, α = 20% | risk-controlled 2/56, hand-set 24/71 runs with risk > α |
| `paper_numbers.json` / `paper_numbers_full.json.gz` | 3,264 / 32,272 numbers |
| `make test` | `128 passed` at commit `d9e5c4e` |

Tolerance: exact. Bootstrap seeds: 2026 for patients (as in `rq2_stage2.py`) and 2027 for hospitals.

## M4b: Stage 3 (repairs) at patient level (methodology v2.5 §9)

**Image:** `pathorefusal:0.3.0` (neuroCombat 0.2.12 is already pinned). **Hardware:**
- Reinhard re-encoding: GPU (RTX 3050 Ti 4 GB, fp16, about 1.5 GiB VRAM).
- Everything else: CPU, about 6 GB RAM.

**Prerequisites:**
- The cached M1 features (`features/conch_v15/tcga`, `features/resnet50/tcga`).
- The PathoROB tiles (`data/pathorob`, needed for Reinhard only).
- The cached, pinned CONCHv1.5 weights (`weights/hf`).
- The committed M2b / M4a results.

**Time on the laptop:**

| Step | Time |
|---|---|
| `make reinhard-encode`: lαβ statistics of all 60,690 tiles (1 min), then 101,340 Group B tiles re-encoded (10 seeds; 20 tiles/s) | about 85 min (GPU) |
| `scripts/reinhard_identity_check.py` (200 tiles) | about 1 min (GPU) |
| `make stage3-patient`: per encoder 30 splits (about 15–20 s each on an idle CPU; 65 s while the GPU job ran), then the RQ3 bootstrap (1,000 replicates, 8 workers) | about 10 min per encoder (35 min under load) + about 20 min RQ3 |
| `make figures` | about 2 min |

**Disk:** `features/conch_v15_reinhard/` holds about 320 MB (not committed; regenerate it with `make reinhard-encode`).

**Releasable outputs (committed):** `results/m4b_stage3/`:
- `<repair>/<encoder>/per_query/<split>.csv.gz` and `split_metrics.csv`. Repairs: centring, combat, reinhard (CONCHv1.5 only), znorm, recal30, recal50, recal30_pooled.
- `recalibration/<encoder>.csv`: τ̂_B per hospital, split and α.
- `checks/<encoder>.json`: archive SHA-256 per split, unchanged-archive flag per repair, ComBat estimates, Z-norm statistics.
- `reinhard/`: `stats.csv` (lαβ targets and sources), `encode_log.json`, `identity_check/identity_check.json`.
- `rq3/`: `repair_metrics.csv`, `decisions.csv`.

```bash
make reinhard-encode   # GPU; resumable (rerun after an interruption)
# Git Bash: export MSYS_NO_PATHCONV=1 and use $(pwd -W) instead of $(pwd)
docker run --rm --gpus all -e HF_HUB_OFFLINE=1 -v "$(pwd):/workspace" -w /workspace pathorefusal:0.3.0 \
    python scripts/reinhard_identity_check.py --config configs/m4b_stage3.yaml --n 200
make stage3-patient    # both encoders, then scripts/rq3_stage3.py
make figures
```

**Replication levels:**
- **Level 1:** `rq3_stage3.py` and `make figures` run from the committed per-query files.
- **Level 2:** `run_stage3_patient.py --encoder resnet50` runs from the released ResNet-50 embeddings.
  - CONCHv1.5 is gated (methodology §14): its embeddings and the Reinhard re-encodings are not released unless the licence allows it.
  - To rerun CONCHv1.5, request access to `MahmoodLab/conchv1_5`, re-extract its features (M1), then run `make reinhard-encode`. Both need a GPU.

**Expected:**

| Check | Expected |
|---|---|
| `run_stage3_patient.py` | asserts thresholds = `results/m2b_stage1`, no-repair table = `results/m4a_stage2`, archive SHA-256 unchanged; prints `{"archive_unchanged_everywhere": true}` |
| Reinhard identity control | cosine identity vs original ≥ 0.99999; Reinhard vs stored Reinhard = 1.000; Reinhard vs original mean 0.977 |
| RQ3 verdicts (`figures/out/stage3_rq3_decision.csv`) | no cell "works" for either encoder |
| CONCHv1.5 r₁, near: AUROC seen / none / centring / ComBat / Reinhard | 0.809 / 0.761 / 0.733 / 0.727 / 0.752 |
| CONCHv1.5 closed-set top-5 accuracy change, centring / ComBat / Reinhard, very_near (points) | −9.0 / −9.4 / −0.0 |
| CONCHv1.5 r₁, near, α = 20%: standardised risk seen / none / Z-norm (%) | 12.7 / 21.2 / 20.3 |
| Local recalibration (30), CONCHv1.5: τ̂_B certified at α = 10% / 20% | 0/57, 8/57 |
| `make test` | `145 passed` |

Tolerance:
- Same features: exact.
- Re-encoded Reinhard features: cosine ≥ 0.999 to the released ones (GPU nondeterminism in fp16), AUROC ± 0.005.
- Re-extracted base features: ±0.01 on AUROC.

### M4b follow-up: oracle diagnosis-balanced centring (v2.6, supplement; CPU)

**What it is:** an oracle check that uses Group B labels; it is not a deployable repair. **Prerequisites:** the cached M1 features and the committed M4b results. **Time:** about 12 min (Stage 1 recomputation and the oracle for both encoders), then about 10 min for the bootstrap.

**Releasable outputs (committed):** `results/m4b_stage3_oracle/`:
- `oracle_centring_dx/<encoder>/per_query/*.csv.gz`;
- `oracle_metrics.csv`;
- `norm_diagnostic.csv` (v2.7 follow-up: ‖μ_B,oracle − μ_B,plain‖ / ‖μ_B,plain − μ_A‖ per hospital-split; ~2 min).

```bash
make oracle-centring   # = $R python scripts/oracle_centring.py --config configs/m4b_stage3.yaml --out-dir results/m4b_stage3_oracle
                       #   then the same with --norm-diagnostic
make figures           # oracle_centring and oracle_norm_diagnostic tables, oracle_centring_closed figure
```

**Expected:**

| Check | Expected |
|---|---|
| Thresholds recomputed per split | equal to `results/m2b_stage1` (asserted); archive embeddings unchanged (asserted) |
| CONCHv1.5 top-5 accuracy change, centring / oracle (points): far, near, very_near | −5.6 / −5.4; −6.6 / −6.8; −9.0 / −9.5 |
| ResNet-50 top-5 accuracy change, centring / oracle (points): far, near, very_near | −1.9 / −2.3; −4.2 / −3.6; −4.5 / −4.3 |
| Norm diagnostic, median ratio (all levels): CONCHv1.5 / ResNet-50 | 0.13 / 0.10; ratio 0 in 35% of hospital-splits |
| `make test` | `147 passed` |

Tolerance: exact with the same features.

## M3: UNI2-h and Virchow2 through Stages 1–3; four-encoder comparison, H6 (methodology v2.7)

**Prerequisites:**
- Gated access on Hugging Face for the account that owns `HF_TOKEN`: accept the terms at https://huggingface.co/MahmoodLab/UNI2-h and https://huggingface.co/paige-ai/Virchow2 (automatic approval).
- `HF_TOKEN` in the git-ignored `.env`; check it with `python scripts/check_hf_access.py configs/encoders/uni2_h.yaml configs/encoders/virchow2.yaml`, which never prints the token.
- The M1 features and the committed M2b / M4a / M4b results.
- Never redistribute the weights or their embeddings (CC-BY-NC-ND-4.0).

**Hardware and time (laptop, RTX 3050 Ti 4 GB, Docker VM 7.6 GB RAM):**
- Weights: 5.25 GB, about 2 h on a 0.5 MB/s line; resumable.
- Extraction: about 45 min per encoder.
- Reinhard re-encoding: UNI2-h 59 min, Virchow2 79 min, ResNet-50 8 min (logs in `results/m4b_stage3/reinhard/encode_<enc>/encode_log.json`).
- CPU stages: about 1 h per encoder for Stage 1 + 2, 1–3 h for Stage 3.
- Aggregate analyses: about 70 min.
- Do not run a CPU stage while UNI2-h is loading on the GPU: the 2.7 GB checkpoint needs host RAM.

```bash
make m3-weights                                   # scripts/download_weights.py: pinned revisions, SHA-256 checked
make m3-extract                                   # per encoder: full TCGA extraction, 10-tile check, Reinhard + identity control
make reinhard-encode REINHARD_ENCODERS=resnet50   # v2.7: ResNet-50 Reinhard (+ identity control)
$R python scripts/run_stage3_patient.py --config configs/m4b_stage3.yaml --encoder resnet50 --only reinhard
make m3-stage1                                    # Stage 1 for the new encoders, 4-encoder summary, primary score (§5)
#   -> figures/out/primary_score.json gives uni2_h: r1, virchow2: r3; these are in configs/m4b_stage3.yaml primary_score
make m3-stage23                                   # Stage 2 + TCGA 4x4, summaries, RQ2, RQ2 post hoc, Stage 3, RQ3 (patient +
                                                  # cluster bootstrap), oracle centring + norm diagnostic (all four encoders)
make figures                                      # incl. m3_extraction, m3_rq2, m3_h6, m3_h6_rank, m3_rq3, m3_h6.png
```

**Replication levels for M3:**
- **Level 1** (CPU, minutes; no gated access): regenerate every table and figure from the committed per-query files.
  ```bash
  make figures
  ```
  To recompute the bootstrap analyses from the committed per-query files (CPU, about 1 h, no features needed):
  ```bash
  $R python scripts/rq2_stage2.py --config configs/m4a_stage2.yaml
  $R python scripts/rq2_posthoc.py --config configs/m4a_posthoc.yaml
  $R python scripts/rq3_stage3.py --config configs/m4b_stage3.yaml
  ```
- **Level 2** (CPU, hours): needs the UNI2-h and Virchow2 embeddings.
  - They derive from gated CC-BY-NC-ND weights (as for CONCHv1.5, see above), so they are not redistributed.
  - A replicator with access re-extracts them with `make m3-weights m3-extract`.
- **Level 3** (GPU): the 10-tile check in `make m3-extract` compares re-extracted features with the stored ones (cosine ≥ 0.999).

**Releasable outputs (committed):**
- `results/m3_extract_<enc>_tcga_full/`, `results/m3_check_<enc>_tcga/`;
- `results/m2b_stage1/<enc>/`, `results/m4a_stage2/<enc>/`, `results/m4a_tcga4x4/*/<enc>/`, `results/m4b_stage3/*/<enc>/`;
- `results/m4b_stage3/rq3/*_cluster.csv`;
- `results/m4b_stage3/reinhard/{encode,identity_check}_<enc>/`;
- `results/m4b_stage3_oracle/`;
- external input `configs/pathorob_robustness.yaml` (PathoROB robustness index, cited there).

**Expected:**

| Check | Expected |
|---|---|
| Extraction, UNI2-h / Virchow2 | 60,690 tiles each; 1536-d / 2560-d; 10-tile min cosine ≥ 0.999 (0.999995 / 0.999998) |
| Reinhard statistics per encoder | equal to the committed `results/m4b_stage3/reinhard/stats.csv` (asserted) |
| Reinhard identity control (all encoders) | identity vs original cosine ≥ 0.9999; Reinhard vs original mean 0.949 (UNI2-h), 0.986 (Virchow2), 0.993 (ResNet-50) |
| Primary score (§5) | UNI2-h r₁ (mean AURC 0.257), Virchow2 r₃ (0.331) |
| Old encoders' rows in every rebuilt summary / RQ2 / RQ3 / oracle file | byte-identical to M2b–M4b |
| RQ2, degradation cells (of 12), patient / cluster bootstrap | CONCHv1.5 9 / 0, ResNet-50 8 / 5, UNI2-h 7 / 1, Virchow2 8 / 1 |
| H6, UNI2-h r₁ far ΔAUROC [cluster CI] | 0.010 [−0.033, 0.066] |
| RQ3 | no "works" verdict for any encoder, either bootstrap |
| `make test` | `154 passed` (after the M3 addendum) |

**Tolerance:**
- Analyses: exact with the same features.
- Re-extracted features: cosine ≥ 0.999 (fp16 GPU nondeterminism); AUROC ± 0.01.

### M3 addendum (v2.8, post hoc; CPU, no features needed)
H6 paired encoder test and the RQ1 guarantee check at small answered sets, from the committed per-query files.
```bash
make h6-pairs        # scripts/h6_pairs.py -> results/m3_h6_pairs/{pairs,encoder_drops}.csv (~10 min, 6 workers)
make figures         # incl. m3_h6_pairs and rq1_rule_pooled_errors (figures/table_rq1_guarantee.py, ~1 min)
make paper-numbers   # keys m3.h6_pairs.* and rq1_guarantee.*
```
`h6_pairs.py` rebuilds the cluster-bootstrap replicates of `rq2_posthoc.py` and asserts that each encoder's own ΔAUROC
and cluster CI equal `results/m4a_stage2/rq2_posthoc/sensitivity.csv`; `table_rq1_guarantee.py` asserts its recomputed
answered / error counts equal `split_metrics.csv`. `h6_pairs.py` reads the committed `figures/out/primary_score.json`;
on a rebuild without it, run `figures/primary_score.py` (part of `make figures`) before `make h6-pairs`.

| Check | Expected |
|---|---|
| H6 pairs, smallest Holm-adjusted p | ΔAUROC 0.336 (far, CONCHv1.5 − ResNet-50); share of margin lost 0.072 (far, ResNet-50 − UNI2-h) |
| Guarantee, patient track, risk-controlled, α = 5% UNI2-h | 5 runs, median 65 answered, pooled 14/331 = 0.042, CP [0.023, 0.070], patient-cluster [0.023, 0.065], 0 per-run CP failures |
| Guarantee, risk-controlled, any encoder / α | 0 runs with CP lower bound > α; pooled risk never above α |

Tolerance: exact (fixed seeds 2026 / 2027, 1000 replicates).

### M3 addendum 2 (v2.9, post hoc): cluster bootstrap with pooled-over-seeds AUROC (CPU, < 1 min)
Same shared replicates as the committed hospital-cluster bootstrap, but each AUROC on the pooled queries of all seeds
of a level (no replicate loses a seed). Compared with the committed cluster results for RQ2, H6 and RQ3.
```bash
make cluster-pooled  # scripts/cluster_pooled.py -> results/cluster_pooled/{rq2,h6_drops,h6_pairs,rq3}.csv (~20 s)
make figures         # incl. cluster_bootstrap_variants, cluster_variants_{rq2,h6,rq3,differences}
make paper-numbers   # keys cluster_pooled.*
```

| Check | Expected |
|---|---|
| RQ2 cells declared (of 12), committed / pooled | CONCHv1.5 0 / 1, ResNet-50 5 / 7, UNI2-h 1 / 1, Virchow2 1 / 0 |
| H6 pairs significant after Holm, committed / pooled | 0 / 2 (far, share of margin lost, Holm p 0.048) |
| RQ3 "works", committed / pooled | 0 / 0 |
| `make test` | `156 passed` |

Tolerance: exact (fixed seeds 2026 / 2027, 1000 replicates).

## M7: new refusal scores (methodology v2.10 §15b, exploratory; CPU, cached features)
Candidates TC (tile consensus), r₄ (site-diverse agreement) and CN (class-normalised closeness), `src/refusal/m7_scores.py`,
compared with each encoder's primary score. Needs the four encoders' PathoROB-TCGA features (`features/<encoder>/`, M1/M3).

### Development (seeds 100–109; supplement)
```bash
make m7-dev   # splits -> results/m7/splits_dev/ (~10 s); scripts/run_m7.py per encoder -> results/m7/dev/{seen,unseen}/<encoder>/
              # (~2-17 min per encoder; run in a 7.6 GB Docker VM); figures/table_m7_dev.py -> figures/out/m7_dev_*
```
`run_m7.py` asserts that the development splits differ from `results/splits_v23/` (seeds 0–9; 300 split pairs compared) and
that the tile × patient matrix reproduces the patient similarity.

| Check | Expected |
|---|---|
| `m7_dev_checks` verdict | TC, r₄, CN: works (0 non-finite, 0 out of range, 0 constant splits; smallest grid 27 / 6 / 96 points) |
| `m7_dev_runtime` per split | TC 0.10 s, r₄ 0.14–0.15 s, CN 0.01 s (whole split about 3–32 s, Virchow2 slowest) |
| `m7_dev_signal`, CONCHv1.5 near seen | AURC r₁ 0.289, TC 0.262 |
| `make test` | `169 passed` (at the development commit) |

Tolerance: exact (deterministic CPU computation, fixed seeds); runtimes depend on the machine.

### Evaluation (seeds 200–209, pre-registered in `configs/m7_scores.yaml`, commit `6b1a0d2`; run once)
```bash
make m7-eval        # splits -> results/m7/splits_eval/; scripts/run_m7.py x 4 encoders -> results/m7/eval/{seen,unseen}/;
                    # scripts/m7_decide.py -> results/m7/eval/decision/; figures/table_m7.py -> figures/out/m7_* (~25 min CPU)
make paper-numbers  # keys m7.{scores,comparison,decision,guarantee}.*
```
`run_m7.py` and `m7_decide.py` refuse `phase: eval` unless the tree is clean and committed. To check the decision from the
committed per-query files without overwriting `results/m7/eval/decision/` (whose `run.json` records the pre-registration
commit), write to a scratch copy and compare (level 1/2 replication, < 1 min):
```bash
cp -r results/m7/eval /tmp/m7check && docker run --rm -v "$PWD:/workspace" -v /tmp/m7check:/m7check -w /workspace \
    pathorefusal:0.3.0 python scripts/m7_decide.py --config configs/m7_scores.yaml --out-dir /m7check
diff /tmp/m7check/decision/comparisons.csv results/m7/eval/decision/comparisons.csv   # expected: no difference
make figures        # incl. figures/table_m7.py from the committed decision files
```

| Check | Expected |
|---|---|
| `m7_decisions` | 1 of 36 cells "better": Virchow2, near, TC vs r₃ (better at seen and unseen sites) |
| Virchow2 near, ΔAURC TC − r₃ | seen −0.047 [−0.055, −0.038], unseen −0.027 [−0.054, −0.002]; counted certified seeds at α = 10%: 4 vs 1 |
| `m7_comparisons`, AURC part passes / significantly worse | TC 9 / 3, r₄ 0 / 16, CN 0 / 21 (of 24 each) |
| `m7_guarantee`, risk-controlled | pooled risk below α wherever certified runs exist; 0 runs with CP lower bound > α |
| `make test` | `170 passed` |

Tolerance: exact (deterministic CPU computation; bootstrap seeds 2026 / 2027, 1000 replicates).

## V1: vault evaluation (methodology v2.14 §15c, POST-STUDY ADDITION; CPU after the layer embeddings)
Candidates promoted from the exploration track (45 attempts / 50 scores on sandbox seeds 300–309): `ctrl_r1r3` and
`c_r1r3_lcs` (primary, single encoder) and CMC (secondary, multi-model), `src/refusal/vault_scores.py`. Pre-registered in
`configs/vault_scores.yaml` + `configs/vault_splits.yaml` (commit `a89d857`; `code_commit` moved to the guard fix
`d9e7547` in `a7d2881`, before any split existed). Splits drawn once (`6bd0883`).

### Layer embeddings (needed by `c_r1r3_lcs`; git-ignored, 3.0 GB under `features/layers/`)
```bash
make vault-layers         # GPU: one pass per encoder over every PathoROB-TCGA tile (~2 h 20 min on an RTX 3050 Ti in total)
# or, in a checkout that still has the exploration files (explore/results/lcs/): fingerprint-checked copy, CPU, ~2 min
make vault-layers-adopt
make vault-layers-check   # GPU: 200 random tiles per encoder re-extracted and compared with the stored layers (~10 min)
```
The pre-registration pins every layer file by SHA-256 (`layer_files_sha256`); `run_vault.py` refuses other files. fp16
GPU kernels are not bit-exact, so a fresh `make vault-layers` may give other SHA-256s: then compare at the level of the
re-extraction check (cosine >= 0.999) instead, and expect the vault numbers to agree to the tolerance below.

### Implementation check (needs the git-ignored sandbox base tables of `explore/`, so original machine only)
```bash
make vault-check   # 2 sandbox splits, ~12 min -> results/vault/sandbox_check/check.json
```

### Evaluation (run once) and its replication
```bash
make vault-eval       # draws seeds 400-409 (refuses: dirty tree, earlier seeds, existing splits), run (~15 min),
                      # decision (~1 min), tables -> results/vault/{splits,eval}/, figures/out/vault_*
make paper-numbers    # keys vault.{scores,comparison,decision,guarantee}.*
```
Level 1/2 replication from the committed per-query files, without touching the committed decision folder:
```bash
cp -r results/vault/eval /tmp/vcheck && docker run --rm -v "$PWD:/workspace" -v /tmp/vcheck:/vcheck -w /workspace \
    pathorefusal:0.3.0 python scripts/vault_decide.py --config configs/vault_scores.yaml --out-dir /vcheck
diff /tmp/vcheck/decision/comparisons.csv results/vault/eval/decision/comparisons.csv   # expected: no difference
make figures
```

| Check | Expected |
|---|---|
| `results/vault/sandbox_check/check.json` | `passed: true`; candidates bit-identical to the sandbox (max abs difference 0), r₁ / TC ≤ 1.2e-16 |
| `results/vault_layers_check_<encoder>/layers.json` | `passed: true`, min cosine 1.000000 for every layer |
| `results/vault/splits/vault_check.json` | 1200 split pairs compared, none equal |
| `vault_decisions`, primary family | c_r1r3_lcs better in 9 of 12 encoder × level cells (all CONCHv1.5, UNI2-h, Virchow2 cells; no ResNet-50 cell); ctrl_r1r3 in 7 of 12 |
| `vault_decisions`, secondary | (a) LCS vs ctrl 0 of 12 (better at seen sites in 8, at unseen sites in 0); (b) CMC vs primary 12 of 12; (c) CMC vs LCS 3 of 12 (the 3 ResNet-50 cells) |
| counted certified seed-cells at α = 10% (of 240) | primary 32, ctrl_r1r3 94, c_r1r3_lcs 126, CMC 149 |
| `vault_guarantee`, risk-controlled, seen sites | pooled risk below α wherever ≥ 1 certified run answers (one exception: ResNet-50 c_r1r3_lcs α = 20%, 4 runs, 0.206, CI includes α); 0 runs with CP lower bound > α |
| `make test` | `181 passed` |

Tolerance: exact on the committed per-query files (deterministic CPU computation; bootstrap seeds 2026 / 2027, 1000
replicates). Per-query scores must be read with `float_precision="round_trip"` (pandas' default parser can merge
floats that differ in the last bit and so create ties in the rank-averaged scores).

## M5: TCGA whole-slide track (methodology v2.16 §17, amendments v2.17-v2.19) — Phases 0-4
Pre-registered in `configs/m5.yaml` with the selection list (`results/m5/selection/`), before any slide or feature was
downloaded. Phases 2-3 ran on a rented GPU (approved rule, `cloud/rule.yaml`); Phase 4 runs on CPU.

### Phase 0: cloud tooling (`cloud/`, see `cloud/README.md`)
A replicator uses their own vast.ai account: put `.secrets/vast_api_key`, `.secrets/vast_ssh` (public half in the
vast.ai account) and a read-only fine-grained `.secrets/hf_token_m5` in the repo (git-ignored), then
```bash
cloud/vast.sh search --limit 25 --json results/m5/cost/offers_<date>.json    # read-only price check
docker run --rm -v "$PWD:/workspace" -w /workspace pathorefusal:0.3.0     python cloud/estimate.py --offers results/m5/cost/offers_<date>.json --out results/m5/cost/estimate_phase1.csv
```
Set `approved: true` in `cloud/rule.yaml` only for a rule you accept; `cloud/vast.sh create` refuses otherwise.

### Phase 1: selection (CPU, ~1 min; GDC metadata only)
```bash
docker run --rm -v "$PWD:/workspace" -w /workspace pathorefusal:0.3.0 python scripts/m5_select.py --offline
# live GDC query instead of the committed snapshot: drop --offline (GDC Data Release 46.0 was used)
```

| Check | Expected |
|---|---|
| `results/m5/selection/selection.json` | 9,859 open DX files, 8,483 patients, 2,022 in PathoROB-TCGA (removed), 6,461 new, **1,260 selected** (60 x 21), 94 hospitals (302 patients at brokers), 1,289 GB |
| TRIDENT coverage (v2.17, by slide ID) | 1,177 same path + 20 other folder = **1,197 release**, 31 other slide of the patient + 32 none = **63 own** (`trident_coverage.csv`) |
| Group B pool (v2.17) | 79 hospitals / 958 patients before the network rule; 11 / 142 removed; **68 / 816** eligible (target 189) |
| `smoke_slides.csv` | 10 slides (6 equivalence-check incl. 2 GBM + 1 KICH, seed 5001; 4 own, seed 5002), 4.89 GB |
| `selected_csv_sha256` | `207b9185723b38660158c38f6f450d131a71c10f890221567760f83cc13769d7` (identical offline and at the pre-registration commit) |
| TSS table | `configs/tcga_tss_codes.csv`, 830 codes, SHA-256 pinned in `configs/m5.yaml` |
| `make test` | includes `tests/test_m5_select.py` and `tests/test_wsi.py` |

Tolerance: exact (fixed seed 5000; the GDC response is committed).

Windows / Git Bash: `scripts/docker_path.sh` puts Docker Desktop's CLI on PATH (used by the Makefile and `cloud/`);
without GNU make, run the `docker run` lines shown here directly.

### Phase 2: smoke test (rented GPU, ~0.5 h, ~$0.20)
```bash
cloud/vast.sh search --json results/m5/cost/offers_<date>.json
cloud/vast.sh create <offer or machine id> --job smoke       # rule + on-demand checked
cloud/ssh.sh push && cloud/ssh.sh token && cloud/ssh.sh run smoke
cloud/guard.sh --loop                                        # copies out/ home, destroys (verified) at DONE
```
Reference run (2026-12-02, instance 63598269, V100 32 GB, 16 cores): setup 303 s, Track M 14.1 s/slide processing
(10/10 ok, 50 mosaic tiles each), own TRIDENT 81 s/slide, TITAN 26 s; outputs in `results/m5/remote/63598269/`
(embeddings `.npz` git-ignored). Equivalence (6 slides): coordinate overlap 100 %, median patch cosine 1.0, TITAN
cosine >= 0.9999999 (exact up to GPU nondeterminism). TITAN vs `TCGA_TITAN_features.pkl`: 0.932-0.997 (validity
check as in v2.16 not passed; v2.18 replaces it, below). Measured cost table: `results/m5/cost/estimate_phase2.csv`.

### Track T code check (v2.18; CPU, ~10 min, no rental)
```bash
EF=""; [ -f .env ] && EF="--env-file .env"
docker run --rm $EF -e HF_TOKEN -e HF_HOME=/workspace/weights/hf -v "$PWD:/workspace" -w /workspace pathorefusal:0.3.0   bash -c "python -m venv --system-site-packages /opt/titan && /opt/titan/bin/pip install -q --no-deps   -r cloud/jobs/titan.lock.txt && /opt/titan/bin/python scripts/m5_titan_code_check.py --release-dir /tmp/rel   --out results/m5/titan_check --device cpu"
```
Expected (`results/m5/titan_check/summary.json`): `code_check_pass: true`, min cosine 0.9999993 (tolerance: >= 0.99999)
on the 4 official TITAN demo slides; release-feature TITAN vs pkl 0.993 / 0.960 / 0.976 / 0.994 (± 0.001).
`input_difference.md`: 0 exact coordinate matches; the official patches come from CLAM contour patching (grids anchored
per tissue contour, 3-10 % fewer patches), the release from TRIDENT (grid anchored at (0, 0)); both 1024 px at level 0.


### Phase 3: full extraction (rented GPU, 20.1 h, $5.91; done 2026-12-02/03)
```bash
cloud/vast.sh create <offer id> --job full     # V100 32 GB used (offer 32302952), rule + on-demand checked
cloud/ssh.sh push && cloud/ssh.sh token && cloud/ssh.sh run full
cloud/guard.sh --loop                          # hourly copy home; destroys (verified) at DONE with matching counts
```
The job (`cloud/jobs/run_job.sh full`, then `cloud/jobs/after_main.sh`: two download-retry rounds after the GDC /data
outages and a Track T rerun) writes `results/m5/remote/63685005/` (manifest, logs, incidents; `*.npz` git-ignored).
Expected: Track M 1,245 / 1,260 ok (15 slides without mpp or objective power), own TRIDENT 60 / 62 (+ 1 pyramid-less
slide skipped), Track T 1,257 embeddings; compute record `results/m5/compute/compute_record.json` (20.53 billed GPU-h,
$6.04 with the smoke test). Exact numbers will differ only through GDC availability (retries) and GPU nondeterminism
(TITAN cosine >= 0.9999999 between reruns, smoke test).

### Phase 4: analysis (laptop CPU, ~3 h in total; no rental)
Replication level 2 starts here. Two starting points: (a) on the original machine, from the Phase 3 copies in
`results/m5/remote/63685005/` (git-ignored `*.npz`): run `make m5-collect` first; (b) from the released embeddings
(`features/m5/`, to be uploaded with the other embeddings): skip `make m5-collect`, since `results/m5/analysis/patients.csv`
and `collect.json` are committed, and check the arrays against the SHA-256 in `collect.json`.
```bash
make m5-collect      # (a) only: analysis set (1,243 in both tracks, 17 exclusions) + features/m5/ (git-ignored)
# make m5-compute: original machine only (reads the git-ignored cloud/state); a fresh clone keeps the committed record
make m5-feasibility  # v2.18 diagnostic (far / near 0 of 40,000 draws) and the v2.19 Group B share (0.15)
# m5-splits draws seeds 500-509 for the four sets; it refuses to overwrite the committed results/m5/splits/
# m5-eval refuses to write into an existing run: move the run folders aside first (eval/<set>/track_*; for Track T on the
# main set only eval/main/track_t/unseen, since its seen side is the committed Stage 1), then compare with git diff
make m5-eval         # retrieval, scores, thresholds (Track M ~15 min per set; Track T Stage 2 < 1 min per set)
make m5-stats        # Stage 1/2 summaries, RQ2 (patient and hospital-cluster bootstrap), decisions (~2 h)
make m5-figures      # figures/out/m5_*  (or make figures for everything)
```
Without GNU make (Windows): `docker run --rm -v "$PWD:/workspace" -w /workspace -e PYTHONPATH=/workspace/src
pathorefusal:0.3.0 python scripts/<script>.py ...` with the arguments in the Makefile. TITAN's primary score is a
committed result (`results/m5/eval/titan_primary.json`, set by the §5 rule on its Stage 1 before Stage 2: `python
scripts/run_m5.py --set main --track t --stage 1` refuses to overwrite it).

| Check (main set) | Expected (tolerance) |
|---|---|
| `results/m5/analysis/collect.json` | 1,260 selected; Track M 1,245; Track T 1,257; main 1,243; 17 excluded (exact) |
| `results/m5/splits/main/summary.csv` | 30 splits; Group B no-match >= 60 in each; left out (v2.19): far 26-89, near 14-42, very near 0-11 (exact) |
| `results/m5/eval/titan_primary.json` | r1 (mean AURC 0.261 vs r2 0.346, r3 0.407; ± 0.001) |
| Mean seen-site AUROC of the primary score (decision/scores.csv) | CONCHv1.5 0.802, ResNet-50 0.651, UNI2-h 0.789, Virchow2 0.717, TITAN 0.897 (± 0.001) |
| Confirmatory decisions (`decision/decisions.csv`) | Track M 10 of 36 cells better (ctrl_r1r3 5, c_r1r3_lcs 5, TC 0); Track T 0 of 3 (exact) |
| Secondary | CMC vs primary 8 of 12; CMC vs c_r1r3_lcs 2 of 12 (exact) |
| `make test` | all pass (incl. tests/test_m5_splits.py, tests/test_m5_track_m.py, tests/test_m5_v220.py) |

Retrieval and thresholds are deterministic (CPU float32); bootstrap CIs use fixed seeds (2026 patients, 2027
hospitals), so all numbers reproduce exactly on the same image.

### M5 after the PI review (methodology v2.20; CPU, ~10 min)
Both steps are part of `make m5-eval` and `make m5-stats`. To run them alone, move the existing output folder aside
first, then compare with `git diff`:
```bash
D="docker run --rm -v $PWD:/workspace -w /workspace -e PYTHONPATH=/workspace/src pathorefusal:0.3.0"
# TITAN layer-consensus extension (pre-specified, not a confirmation): blocks 1-3 of 6, final norm,
# concat(CLS, mean of tissue tokens), from the stored features/m5/track_t/titan_layers.npy (no GPU)
$D python scripts/run_m5.py --set main --track tl                    # ~1 min -> results/m5/eval/main/track_tl
$D python scripts/m5_stats.py --set main --track tl --steps stage1 decide   # ~3 min
# left-out (v2.19) sensitivity: committed per-query, threshold and RQ2 files only
$D python scripts/m5_left_out_sensitivity.py                          # ~2 min -> .../left_out_sensitivity
make figures         # or make m5-figures: adds m5_fig_titan_lcs, m5_titan_lcs, m5_left_out_rq1, m5_left_out_rq2
```
| Check | Expected (exact) |
|---|---|
| `results/m5/eval/main/track_tl/decision/decisions.csv` | c_r1r3_lcs better than r₁ at 0 of 3 levels |
| `results/m5/eval/main/left_out_sensitivity/summary.json` | RQ1 rule part met 20 raw, 17 standardised; 8 RQ2 verdicts differ from the hospital-cluster ones, 7 from the patient-bootstrap ones; mean seen-site no-match share 0.4837 observed, 0.5132 pre-rule (324 of the 864 left-out patients allocated to the test) |
