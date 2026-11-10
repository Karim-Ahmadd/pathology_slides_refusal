# How to reproduce this work

Every command below runs inside the project's Docker image. You never need a local Python.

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
make build        # docker build --build-arg GIT_COMMIT=<commit> -t pathorefusal:0.2.0 .
make test         # pytest inside the container
make gpu-check    # nvidia-smi + torch.cuda inside the container (needs a GPU)
```

Without make (Git Bash on Windows: prefix with `MSYS_NO_PATHCONV=1`, and use `$(pwd -W)` instead of `$(pwd)`):

```bash
docker build --build-arg GIT_COMMIT=$(git rev-parse HEAD) -t pathorefusal:0.2.0 .
docker run --rm -v "$(pwd):/workspace" -w /workspace pathorefusal:0.2.0 python -m pytest -q
docker run --rm --gpus all -v "$(pwd):/workspace" -w /workspace pathorefusal:0.2.0   bash -c "nvidia-smi && python -c 'import torch; print(torch.__version__, torch.cuda.is_available())'"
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
