# CLAUDE.md — rules for Claude Code in this repo

## Project
Archive-aware refusal and cross-site robustness in pathology case retrieval (CSC689 research project, Karim Ahmad; supervisor Dr. Mohamad Watfa).
**The methodology is defined in `docs/methodology.md`. It is the single source of truth.** Read it before any task. If the methodology is unclear, contradicts itself, or seems wrong for a step, STOP and write the question into the milestone report instead of improvising.

## Hard rules (never break)
1. **No leakage.** Archive, calibration and test sets are disjoint by patient; for cross-site conditions calibration and test are disjoint by hospital. Every split must be checked by an assertion in code.
2. **Nothing is fitted on test data.** Thresholds, ComBat/centring/Z-norm statistics and any weights come only from archive or calibration data (or unlabelled query statistics where the methodology says so). Recalibration cases are removed from Hospital B's test set.
3. **Encoders stay frozen.** No training or fine-tuning of foundation models.
4. **The archive is never modified by a repair.** Repairs map Hospital B onto the archive (reference); local recalibration only changes B's threshold.
5. **Never use the query's own label to compute a refusal score.** Labels are used only for evaluation and calibration counts.
6. **Reproducibility.** Every run is driven by a config file in `configs/`, uses fixed seeds, and writes outputs under `results/<run_id>/` together with the exact config and git commit hash.
7. **Data, weights and features are never committed.** They live under `data/`, `weights/`, `features/` (git-ignored, except `data/MANIFEST.yaml`). Never print or commit access tokens (Hugging Face, GDC); read them from environment variables (`HF_TOKEN`), passed into Docker via the git-ignored `.env` file (`--env-file .env`) or `-e HF_TOKEN`. **Never open, print, echo or copy `.env` or the token** (no `cat .env`, `printenv`, `echo $HF_TOKEN`); to check it is set, test only `[ -n "$HF_TOKEN" ]` or that `.env` exists.
8. **Cost control.** Do not start long GPU jobs or downloads larger than ~5 GB without the user's explicit OK in the chat. Estimate time and disk first.

## Replication is a deliverable, not an afterthought
The professor or another student may be asked to reproduce this work without talking to us. Build for that from M0 onward:
- **Everything runs in the Docker image.** All commands in docs and reports are written as `make …` targets or `docker run` commands. Pin every version (`requirements.txt`, base image tag). Hugging Face models are pinned to a commit hash.
- **`REPRODUCE.md` is updated every milestone.** For each milestone it gives copy-paste commands, expected runtime and hardware, expected outputs, and the key numbers to compare against (with a tolerance).
- **`data/MANIFEST.yaml` (committed) records every external file:** source URL, version or revision, licence, size and SHA-256. A `scripts/download_*.py` script re-downloads each source and verifies checksums. Gated sources (CONCH, UNI, Virchow2, TITAN, any controlled TCGA data) are documented with the steps a replicator must take to request access; never redistribute gated weights.
- **Three replication levels** (see `README.md`): (1) regenerate all tables and figures from released per-query result files (CPU, minutes); (2) rerun all experiments from released embeddings (CPU, hours); (3) re-extract features for a 10–20-slide / few-hundred-tile sample and check cosine ≈ 1 against the released embeddings (GPU). Keep the files each level needs small, documented and releasable (results CSVs in the repo; embeddings for upload to Zenodo/Hugging Face later).
- **No hidden state.** No absolute paths, no reliance on files outside the repo or the documented download folders, no manual steps that are not written down. Determinism: seeds fixed; note any nondeterministic GPU operations and their tolerance.
- **Tests double as replication checks.** `make test` must pass in a fresh clone inside the container.

## Code standards
- Python 3.11, type hints, small pure functions for metrics.
- `src/` package layout; CLI entry points in `scripts/`.
- **Unit tests (pytest) are required for every metric and selection rule**, checked on tiny hand-computed examples:
  - Clopper–Pearson bound: 0 errors in 50 → 0.0582; 8 in 200 → 0.0710; 1 in 120 → 0.0389 (δ = 0.05).
  - AUROC: match [0.9, 0.8, 0.6] vs no-match [0.7, 0.5, 0.4] → 8/9.
  - Risk-controlled selection picks the loosest τ with U ≤ α, scanning strict → loose and stopping at the first failure.
  - r₁ / r₂ / r₃ on the worked example in `docs/concepts.md` (§17): M1 → (0.88, 0.08, 0.8), N1 → (0.84, 0.01, 0.4).
  - Split assertions: no patient overlap; no unseen-hospital case in the archive.
- Prefer clarity over cleverness; comment the link to the methodology section (e.g. `# methodology §6 step 5`).

## Workflow per milestone (see `docs/milestones.md`)
1. Read `prompts/next.md` for the current instructions.
2. Plan briefly, then implement.
3. Run tests (`pytest`) and the milestone's acceptance checks.
4. **Call the `methodology-reviewer` subagent** (`.claude/agents/methodology-reviewer.md`) on your changes and fix what it finds.
5. Update `REPRODUCE.md` and `data/MANIFEST.yaml` for this milestone.
6. Write `reports/M<k>_<short-name>.md` using `reports/TEMPLATE.md` (what was done, numbers, deviations, open questions).
7. Commit with a clear message (`M1: PathoROB feature extraction for ResNet-50 and CONCH`) and push.
8. Stop and wait for the next instructions. Do not start the next milestone on your own.

## Hardware
- Laptop: NVIDIA RTX 3050 Ti, 4 GB VRAM. Use fp16 and small batches (8–32). Good for development, ResNet-50, CONCH, UNI on small samples.
- Bulk feature extraction: rented GPU (vast.ai) using the repo's Docker image; copy embeddings out after every batch.
- Everything after feature extraction must run on CPU from cached embeddings.
