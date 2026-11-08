# Milestones

Each milestone ends with: tests passing, reviewer subagent run, a report in `reports/`, a commit, and a stop for review.

| ID | Name | Where | Deliverables | Acceptance checks |
|---|---|---|---|---|
| **M0** | Environment | Laptop | Repo skeleton (`src/`, `scripts/`, `configs/`, `tests/`, `results/`), Dockerfile (CUDA base, PyTorch, timm, openslide, faiss, scikit-learn, scipy, statsmodels, pyComBat), `Makefile`, `.gitignore`, metric module + unit tests | `docker build` works; `nvidia-smi` visible inside the container; `pytest` passes the hand-computed tests in CLAUDE.md |
| **M1** | PathoROB data + features (small) | Laptop | Download script for PathoROB (sizes reported first), dataset loader with centre and label metadata, feature extraction script (fp16, batch size configurable, resumable), features for **ResNet-50 and CONCH** on a **small subset** | Throughput (tiles/s) and VRAM per model measured; features saved with tile IDs, centre, label; a full-scale time/disk estimate for all 4 encoders |
| **M2** | Splits + Stage 1 | Laptop CPU | Split generator (leave-diagnosis-out, far/near/very-near, Group A/B by centre, 10 seeds, saved as files), search (FAISS cosine), r₁/r₂/r₃, hand-set and risk-controlled thresholds, baselines, Stage 1 metrics | Split assertions pass; Stage 1 table (AUROC, FNIR@FPIR, risk–coverage, risk vs α) for the subset |
| **M3** | Full feature extraction | vast.ai | All 4 tile encoders on full PathoROB; embeddings copied out and checksummed | Same features as laptop on a 100-tile overlap (cosine ≈ 1) |
| **M4** | Stage 2 + Stage 3 (tile track) | Laptop CPU | Cross-site evaluation; repairs: centring, ComBat (reference = archive), Z-norm, local recalibration; gap closed; closed-set check | Results for all encoders × scores × rules × repairs, 10 splits, CIs, Wilcoxon |
| **M5** | TCGA slide track | vast.ai + laptop | TCGA subset or pre-extracted features; mosaics; TITAN; same three stages | Closed-set sanity vs Lei 2026 / Alfasly 2025 |
| **M6** | Statistics, figures, reproduction package | Laptop | Final tables/figures, per-query result files, `make reproduce-figures`, `make reproduce-experiments`, README | A clean clone reproduces all figures from released files |
| (M7) | Optional novelty | — | r₄ site-diverse agreement and/or shift-aware risk control (after literature check) | Compared against Stage 3 repairs |
