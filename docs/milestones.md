# Milestones

Each milestone ends with: tests passing, reviewer subagent run, `REPRODUCE.md` and `data/MANIFEST.yaml` updated, a report in `reports/`, a commit, and a stop for review.

**Replication acceptance check (every milestone):** a fresh clone + `make build` + the milestone's `REPRODUCE.md` commands reproduce its outputs within the stated tolerance, with no undocumented manual step.

**Order:** M0 → M1 → M2 → M2b → M4a (Stage 2) → M3 (UNI2-h, Virchow2) → M4b (Stage 3 repairs) → **M7 (new score)** → M5 (TCGA slide track, also confirms M7) → M6 (final statistics, figures, reproduction).

| ID | Name | Where | Deliverables | Acceptance checks |
|---|---|---|---|---|
| **M0** | Environment | Laptop | Repo skeleton (`src/`, `scripts/`, `configs/`, `tests/`, `results/`), Dockerfile (CUDA base, PyTorch, timm, openslide, faiss, scikit-learn, scipy, statsmodels, pyComBat), `Makefile`, `.gitignore`, metric module + unit tests | `docker build` works; `nvidia-smi` visible inside the container; `pytest` passes the hand-computed tests in CLAUDE.md; `make test` passes in a fresh clone; `REPRODUCE.md` started |
| **M1** | PathoROB data + features (small) | Laptop | Download script for PathoROB (sizes reported first), dataset loader with centre and label metadata, feature extraction script (fp16, batch size configurable, resumable), features for **ResNet-50 and CONCH** on a **small subset** | Throughput (tiles/s) and VRAM per model measured; features saved with tile IDs, centre, label; a full-scale time/disk estimate for all 4 encoders; `data/MANIFEST.yaml` with source, licence, checksums; models pinned to HF commit hashes |
| **M2** | Splits + Stage 1 | Laptop CPU | Split generator (leave-diagnosis-out, far/near/very-near, Group A/B by centre, 10 seeds, saved as files), search (FAISS cosine), r₁/r₂/r₃, hand-set and risk-controlled thresholds, baselines, Stage 1 metrics | Split assertions pass; Stage 1 table (AUROC, FNIR@FPIR, risk–coverage, risk vs α) for the subset |
| **M3** | Full feature extraction | vast.ai | All 4 tile encoders on full PathoROB; embeddings copied out and checksummed | Same features as laptop on a 100-tile overlap (cosine ≈ 1); embeddings checksummed and packaged for release (Zenodo/HF) |
| **M4** | Stage 2 + Stage 3 (tile track) | Laptop CPU | Cross-site evaluation; repairs: centring, ComBat (reference = archive), Z-norm, local recalibration; gap closed; closed-set check | Results for all encoders × scores × rules × repairs, 10 splits, CIs, Wilcoxon |
| **M5** | TCGA slide track | vast.ai + laptop | TCGA subset or pre-extracted features; mosaics; TITAN; same three stages | Closed-set sanity vs Lei 2026 / Alfasly 2025 |
| **M6** | Statistics, figures, reproduction package | Laptop | Final tables/figures, per-query result files, `make reproduce-figures`, `make reproduce-experiments`, README | A clean clone reproduces all figures from released files |
| **M7** | New refusal score (exploratory, methodology §15b) | Laptop CPU | Literature check; ≤ 3 training-free candidates (tile consensus, class-normalised closeness, r₄ site-diverse agreement, two-gate rule) developed on seeds 100–109; frozen in a pre-registration commit; evaluated once on fresh seeds 200–209 (seen + unseen sites), then on M5 | New score vs each encoder's primary score: AURC and certified seeds at α = 10%, Wilcoxon + CI, seen and unseen sites; reported as exploratory |
