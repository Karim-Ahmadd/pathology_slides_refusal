# Next instructions: M0 + M1

Read `CLAUDE.md`, `docs/methodology.md` and `docs/milestones.md` first.

## M0 — Environment
1. Create the repo skeleton: `src/refusal/` (package), `scripts/`, `configs/`, `tests/`, `results/` (git-ignored except `.gitkeep`), `data/`, `weights/`, `features/` (all git-ignored).
2. Write a `Dockerfile` (CUDA runtime base image compatible with an RTX 3050 Ti laptop and with rented NVIDIA GPUs; PyTorch with CUDA, timm, huggingface_hub, openslide-python + system openslide, faiss-cpu, numpy, pandas, scikit-learn, scipy, statsmodels, pyComBat or neuroCombat, pytest, pyyaml). Pin versions in `requirements.txt`.
3. Write a `Makefile` with targets: `build`, `shell`, `test`.
4. Implement `src/refusal/metrics.py` with pure functions: `clopper_pearson_upper(e, n, delta)`, `auroc(match_scores, nomatch_scores)`, `risk_coverage(...)`, `select_threshold_risk_controlled(scores, errors, alpha, delta)`, `select_threshold_handset(...)`, `fnir_at_fpir(...)`.
5. Write `tests/test_metrics.py` with the hand-computed values listed in `CLAUDE.md` (Clopper–Pearson, AUROC, selection rule).
6. Report how to run Docker with GPU on my laptop (Windows + WSL2 or Linux — ask me which if unknown) and verify `nvidia-smi` inside the container.

## M1 — PathoROB, small subset first
1. Find the official PathoROB data source from Kömen et al. 2026 (Nature Communications, https://doi.org/10.1038/s41467-026-73923-2) and its code/data repository. **Before downloading anything, report the dataset sizes and licence to me and wait for my OK.**
2. Write a dataset loader that keeps for each tile: tile ID, centre (hospital), diagnosis/label, patient ID if available.
3. Write `scripts/extract_features.py`: frozen encoder, fp16, configurable batch size, resumable (skips tiles already done), saves features + metadata (parquet or npz) under `features/<encoder>/`.
4. Encoders for M1: **ResNet-50 (ImageNet)** and **CONCH** (gated on Hugging Face: read the token from the `HF_TOKEN` environment variable; tell me if I must accept terms first).
5. Run on a small subset (e.g. 2,000 tiles across several centres). Measure tiles/second and peak VRAM for each encoder.
6. Estimate total time and disk for all 4 encoders (ResNet-50, CONCH, UNI, Virchow2) on full PathoROB, on the laptop vs a rented RTX 4090.
7. Run the reviewer subagent, write `reports/M0_environment.md` and `reports/M1_pathorob_subset.md`, commit, push, and stop.
