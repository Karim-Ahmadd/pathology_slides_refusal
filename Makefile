# All targets run inside the Docker image. Works from Linux, WSL2 and Git Bash.
# Large folders are mounted as volumes; override e.g. `make shell FEATURES_DIR=/mnt/big/features`.

IMAGE        ?= pathorefusal:0.3.1
DATA_DIR     ?= $(REPO)/data
WEIGHTS_DIR  ?= $(REPO)/weights
FEATURES_DIR ?= $(REPO)/features
RESULTS_DIR  ?= $(REPO)/results

# Git Bash: stop MSYS rewriting /workspace paths, and give Docker a D:/... style path.
export MSYS_NO_PATHCONV := 1
REPO := $(shell pwd -W 2>/dev/null || pwd)
# Windows Docker Desktop: put the docker CLI on PATH if Git Bash does not see it (scripts/docker_path.sh).
export PATH := $(shell bash scripts/docker_path.sh)

# On Linux/WSL write files as the calling user (Docker Desktop on Windows maps ownership itself).
USER_FLAGS := $(if $(filter Linux,$(shell uname -s)),--user $(shell id -u):$(shell id -g),)
# Secrets: never printed; passed through from .env (git-ignored) and/or the host's HF_TOKEN.
ENV_FLAGS := $(if $(wildcard .env),--env-file .env,) -e HF_TOKEN

VOLUMES := -v "$(REPO):/workspace" \
           -v "$(DATA_DIR):/workspace/data" \
           -v "$(WEIGHTS_DIR):/workspace/weights" \
           -v "$(FEATURES_DIR):/workspace/features" \
           -v "$(RESULTS_DIR):/workspace/results"

RUN     := docker run --rm $(USER_FLAGS) $(VOLUMES) -w /workspace
RUN_GPU := $(RUN) --gpus all --ipc=host $(ENV_FLAGS)

.PHONY: paper-assets check-paper late-metrics build shell test gpu-check lock dirs download-pathorob subset extract-subset check-features benchmark \
        extract-full check-full simulate splits stage1 splits-v23 stage1-patient figures paper-numbers \
        stage1-counts splits-4x4 stage2-patient stage2-posthoc \
        reinhard-encode stage3-patient oracle-centring m3-weights m3-extract m3-stage1 m3-stage23 h6-pairs cluster-pooled \
        m7-dev m7-eval vault-layers vault-layers-adopt vault-layers-check vault-check vault-eval \
        m5-collect m5-compute m5-feasibility m5-splits m5-eval m5-stats m5-figures \
        reproduce-figures verify-figures reproduce-experiments reproduce-statistics release release-unpack figures-journal anonymous-copy check-sample \
        download-clinical verify-clinical demographics

dirs:
	@mkdir -p data weights features results

build:
	docker build --build-arg GIT_COMMIT=$(shell git rev-parse HEAD 2>/dev/null || echo unknown) -t $(IMAGE) .

shell: dirs
	$(RUN_GPU) -it $(IMAGE) bash

test: dirs
	$(RUN) $(IMAGE) python -m pytest -q

# M0 acceptance: GPU visible inside the container
gpu-check: dirs
	$(RUN_GPU) $(IMAGE) bash -c "nvidia-smi && python -c 'import torch; print(\"torch\", torch.__version__, \"cuda\", torch.version.cuda, \"available\", torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else \"\")'"

# M1: PathoROB tiles (~1.9 GB) + metadata; reruns only verify checksums
download-pathorob: dirs
	$(RUN) $(IMAGE) python scripts/download_pathorob.py --config configs/data_pathorob.yaml

# M1: reproducible ~2,000-tile TCGA subset -> results/m1_pathorob_subset/subset_tiles.csv
subset: dirs
	$(RUN) $(IMAGE) python scripts/make_subset.py --config configs/m1_subset.yaml

# M1: features for the subset (GPU). ENCODER=resnet50 | conch_v15
ENCODER ?= resnet50
extract-subset: dirs
	$(RUN_GPU) $(IMAGE) python scripts/extract_features.py --encoder configs/encoders/$(ENCODER).yaml \
	    --tiles results/m1_pathorob_subset/subset_tiles.csv --run-id m1_extract_$(ENCODER)

# M1: 10-tile replication check (fresh re-extraction vs stored features, cosine >= 0.999)
check-features: dirs
	$(RUN_GPU) $(IMAGE) python scripts/check_features.py --encoder configs/encoders/$(ENCODER).yaml \
	    --tiles results/m1_pathorob_subset/subset_tiles.csv --n 10 --run-id m1_check_$(ENCODER)

# M1 full data: every tile of DATASET (tcga | camelyon); resumable, rerun after an interruption
DATASET ?= tcga
extract-full: dirs
	$(RUN_GPU) $(IMAGE) python scripts/extract_features.py --encoder configs/encoders/$(ENCODER).yaml \
	    --dataset $(DATASET) --num-workers 4 --run-id m1_extract_$(ENCODER)_$(DATASET)_full

# M1 full data: 10 random tiles of DATASET re-extracted and compared with the stored features
check-full: dirs
	$(RUN_GPU) $(IMAGE) python scripts/check_features.py --encoder configs/encoders/$(ENCODER).yaml \
	    --dataset $(DATASET) --n 10 --seed 0 --run-id m1_check_$(ENCODER)_$(DATASET)

# M2 (methodology §6 required check): guarantee simulation table, CPU
simulate: dirs
	$(RUN) $(IMAGE) python scripts/simulate_thresholds.py --run-id m2_threshold_simulation

# M2: 10 seeds x {far, very_near} leave-diagnosis-out splits -> results/splits/ (CPU)
splits: dirs
	$(RUN) $(IMAGE) python scripts/make_splits.py --config configs/m2_splits.yaml

# M2 Stage 1 (CPU, cached features): per encoder, then the summary tables -> results/m2_stage1/
STAGE1_ENCODERS ?= resnet50 conch_v15
stage1: dirs
	for e in $(STAGE1_ENCODERS); do \
	    $(RUN) $(IMAGE) python scripts/run_stage1.py --config configs/m2_stage1.yaml --encoder $$e || exit 1; \
	done
	$(RUN) $(IMAGE) python scripts/summarise_stage1.py --config configs/m2_stage1.yaml

# M2b: v2.3 splits, 10 seeds x {far, near, very_near} -> results/splits_v23/ (CPU, ~10 s)
splits-v23: dirs
	$(RUN) $(IMAGE) python scripts/make_splits.py --config configs/m2b_splits.yaml

# M2b Stage 1 at patient level (CPU, cached features, ~25 min): main run on the v2.3 splits and the
# same-split check on the v2.2 splits, then their summary tables -> results/m2b_stage1{,_v22splits}/
stage1-patient: dirs
	for c in m2b_stage1 m2b_stage1_v22splits; do \
	    for e in $(STAGE1_ENCODERS); do \
	        $(RUN) $(IMAGE) python scripts/run_stage1_patient.py --config configs/$$c.yaml --encoder $$e || exit 1; \
	    done; \
	    $(RUN) $(IMAGE) python scripts/summarise_stage1.py --config configs/$$c.yaml || exit 1; \
	done

# M4a (v2.4): add the stored test counts to the Stage 1 results (recomputed from the committed per-query files,
# every existing metric checked unchanged), then rebuild their summaries (CPU, ~10 min)
stage1-counts: dirs
	$(RUN) $(IMAGE) python scripts/recompute_split_metrics.py results/m2_stage1 results/m2b_stage1 results/m2b_stage1_v22splits
	for c in m2_stage1 m2b_stage1 m2b_stage1_v22splits; do \
	    $(RUN) $(IMAGE) python scripts/summarise_stage1.py --config configs/$$c.yaml || exit 1; \
	done

# M4a: splits of PathoROB's TCGA 4x4 design (4 held-out diagnoses x 10 seeds) -> results/splits_4x4/ (CPU, seconds)
splits-4x4: dirs
	$(RUN) $(IMAGE) python scripts/make_splits_4x4.py --config configs/m4a_tcga4x4.yaml

# M4a Stage 2 at patient level (CPU, cached features, ~20 min): unseen-site queries with the frozen Stage 1
# thresholds (v2.3 splits; TCGA 4x4 design), their summaries, then RQ2 / H6 -> results/m4a_stage2/, m4a_tcga4x4/
stage2-patient: dirs
	for c in m4a_stage2 m4a_tcga4x4; do \
	    for e in $(STAGE1_ENCODERS); do \
	        $(RUN) $(IMAGE) python scripts/run_stage2_patient.py --config configs/$$c.yaml --encoder $$e || exit 1; \
	    done; \
	done
	$(RUN) $(IMAGE) python scripts/summarise_stage1.py --config configs/m4a_stage2.yaml
	for d in seen unseen unseen_gpcc_jhu; do \
	    $(RUN) $(IMAGE) python scripts/summarise_stage1.py --config configs/m4a_tcga4x4.yaml --out-dir results/m4a_tcga4x4/$$d || exit 1; \
	done
	$(RUN) $(IMAGE) python scripts/rq2_stage2.py --config configs/m4a_stage2.yaml

# M4a follow-up (v2.5 post hoc): RQ2 sensitivity checks (hospital-cluster bootstrap, without Barretos, leave-one-
# hospital-out, diagnosis-standardised ΔAUROC) from the committed per-query files -> results/m4a_stage2/rq2_posthoc/ (CPU)
stage2-posthoc: dirs
	$(RUN) $(IMAGE) python scripts/rq2_posthoc.py --config configs/m4a_posthoc.yaml

# M4b Stage 3, image-level repair (GPU, ~85 min on an RTX 3050 Ti; resumable): Reinhard-normalise every Group B tile to
# its seed's archive lαβ statistics and re-encode it with CONCHv1.5 -> features/conch_v15_reinhard/tcga_seed<k>/,
# statistics -> results/m4b_stage3/reinhard/. HF_HUB_OFFLINE uses the cached, pinned CONCHv1.5 weights.
# v2.7: all four encoders, the same per-seed targets (ResNet-50 ~3 min, UNI2-h / Virchow2 ~50 min each)
# -> features/<encoder>_reinhard/; then the identity-mapping control per encoder (~1 min each).
REINHARD_ENCODERS ?= conch_v15 resnet50 uni2_h virchow2
reinhard-encode: dirs
	for e in $(REINHARD_ENCODERS); do \
	    $(RUN_GPU) -e HF_HUB_OFFLINE=1 $(IMAGE) python scripts/reinhard_encode.py --config configs/m4b_stage3.yaml \
	        --encoder-config configs/encoders/$$e.yaml || exit 1; \
	    $(RUN_GPU) -e HF_HUB_OFFLINE=1 $(IMAGE) python scripts/reinhard_identity_check.py --config configs/m4b_stage3.yaml \
	        --n 200 --encoder-config configs/encoders/$$e.yaml || exit 1; \
	done

# M4b Stage 3 at patient level (CPU, cached features, ~1 h; needs reinhard-encode): every repair on the Group B queries
# of the v2.3 splits, then the RQ3 analysis -> results/m4b_stage3/
stage3-patient: dirs
	for e in $(STAGE1_ENCODERS); do \
	    $(RUN) $(IMAGE) python scripts/run_stage3_patient.py --config configs/m4b_stage3.yaml --encoder $$e || exit 1; \
	done
	$(RUN) $(IMAGE) python scripts/rq3_stage3.py --config configs/m4b_stage3.yaml

# M4b follow-up (v2.6 §9, supplement): ORACLE diagnosis-balanced centring (uses Group B labels; not a repair), CPU ~25 min
oracle-centring: dirs
	$(RUN) $(IMAGE) python scripts/oracle_centring.py --config configs/m4b_stage3.yaml --out-dir results/m4b_stage3_oracle
	$(RUN) $(IMAGE) python scripts/oracle_centring.py --config configs/m4b_stage3.yaml --out-dir results/m4b_stage3_oracle --norm-diagnostic

# M3 (GPU): UNI2-h and Virchow2 weights (pinned, SHA-256 checked; ~5.2 GB, resumable), full PathoROB-TCGA extraction
# (~30-50 min each on an RTX 3050 Ti), the 10-tile re-extraction check, Reinhard re-encoding + identity control
M3_ENCODERS ?= uni2_h virchow2
m3-weights: dirs
	$(RUN) $(ENV_FLAGS) $(IMAGE) python scripts/download_weights.py $(foreach e,$(M3_ENCODERS),configs/encoders/$(e).yaml)
m3-extract: dirs
	for e in $(M3_ENCODERS); do \
	    $(RUN_GPU) -e HF_HUB_OFFLINE=1 $(IMAGE) python scripts/extract_features.py --encoder configs/encoders/$$e.yaml \
	        --dataset tcga --num-workers 4 --run-id m3_extract_$${e}_tcga_full || exit 1; \
	    $(RUN_GPU) -e HF_HUB_OFFLINE=1 $(IMAGE) python scripts/check_features.py --encoder configs/encoders/$$e.yaml \
	        --dataset tcga --n 10 --seed 0 --run-id m3_check_$${e}_tcga || exit 1; \
	done
	$(MAKE) reinhard-encode REINHARD_ENCODERS="$(M3_ENCODERS)"

# M3 (CPU, cached features): Stage 1 for the new encoders and the 4-encoder summary, then the primary score (§5; must
# be added to configs/m4b_stage3.yaml primary_score before m3-stage23), then Stage 2 / 4x4 / RQ2 / post hoc,
# Stage 3 (all repairs incl. Reinhard), RQ3 (patient + cluster bootstrap) and the oracle check for all four encoders.
m3-stage1: dirs
	for e in $(M3_ENCODERS); do \
	    $(RUN) $(IMAGE) python scripts/run_stage1_patient.py --config configs/m2b_stage1.yaml --encoder $$e || exit 1; \
	done
	$(RUN) $(IMAGE) python scripts/summarise_stage1.py --config configs/m2b_stage1.yaml
	$(RUN) $(IMAGE) python figures/primary_score.py
m3-stage23: dirs
	for e in $(M3_ENCODERS); do \
	    for c in m4a_stage2 m4a_tcga4x4; do \
	        $(RUN) $(IMAGE) python scripts/run_stage2_patient.py --config configs/$$c.yaml --encoder $$e || exit 1; \
	    done; \
	done
	$(RUN) $(IMAGE) python scripts/summarise_stage1.py --config configs/m4a_stage2.yaml
	for d in seen unseen unseen_gpcc_jhu; do \
	    $(RUN) $(IMAGE) python scripts/summarise_stage1.py --config configs/m4a_tcga4x4.yaml --out-dir results/m4a_tcga4x4/$$d || exit 1; \
	done
	$(RUN) $(IMAGE) python scripts/rq2_stage2.py --config configs/m4a_stage2.yaml
	$(RUN) $(IMAGE) python scripts/rq2_posthoc.py --config configs/m4a_posthoc.yaml
	for e in $(M3_ENCODERS); do \
	    $(RUN) $(IMAGE) python scripts/run_stage3_patient.py --config configs/m4b_stage3.yaml --encoder $$e || exit 1; \
	done
	$(RUN) $(IMAGE) python scripts/rq3_stage3.py --config configs/m4b_stage3.yaml
	$(MAKE) oracle-centring

# M3 addendum (v2.8, post hoc): H6 paired encoder differences, hospital-cluster bootstrap (CPU, ~10 min)
h6-pairs: dirs
	$(RUN) $(IMAGE) python scripts/h6_pairs.py --config configs/m3_h6_pairs.yaml

# v2.9 (post hoc): hospital-cluster bootstrap with pooled-over-seeds AUROC, RQ2 / H6 / RQ3 (CPU, < 1 min)
cluster-pooled: dirs
	$(RUN) $(IMAGE) python scripts/cluster_pooled.py --config configs/cluster_pooled.yaml

# M7 (v2.10 §15b, exploratory) development: splits with seeds 100-109 (same v2.3 generator), the candidates tc / r4 /
# cn and r1-r3 at seen and unseen sites for all four encoders (CPU, cached features, ~25 min), the development tables
M7_ENCODERS ?= conch_v15 resnet50 uni2_h virchow2
m7-dev: dirs
	$(RUN) $(IMAGE) python scripts/make_splits.py --config configs/m7_dev_splits.yaml
	for e in $(M7_ENCODERS); do \
	    $(RUN) $(IMAGE) python scripts/run_m7.py --config configs/m7_dev.yaml --encoder $$e || exit 1; \
	done
	$(RUN) $(IMAGE) python figures/table_m7_dev.py

# M7 evaluation, run once after the pre-registration commit (configs/m7_scores.yaml): splits with seeds 200-209, the
# same run, the decision rule (bootstrap, CPU, ~10 min) and the evaluation tables / figures (CPU, ~40 min in total)
m7-eval: dirs
	$(RUN) $(IMAGE) python scripts/make_splits.py --config configs/m7_eval_splits.yaml
	for e in $(M7_ENCODERS); do \
	    $(RUN) $(IMAGE) python scripts/run_m7.py --config configs/m7_scores.yaml --encoder $$e || exit 1; \
	done
	$(RUN) $(IMAGE) python scripts/m7_decide.py --config configs/m7_scores.yaml
	$(RUN) $(IMAGE) python figures/table_m7.py

# Vault (v2.14 §15c, post-study addition). Layer embeddings of c_r1r3_lcs (GPU, ~2 h 20 min on an RTX 3050 Ti in
# total, 3.0 GB under features/layers/; or vault-layers-adopt: reuse the exploration X2 files if their fingerprint
# matches, CPU) and their replication check (200 random tiles re-extracted per encoder, cosine >= 0.999, GPU, minutes)
vault-layers: dirs
	for e in $(M7_ENCODERS); do \
	    $(RUN_GPU) -e HF_HUB_OFFLINE=1 $(IMAGE) python scripts/extract_layers.py --encoder $$e --run-id vault_layers_$$e || exit 1; \
	done
vault-layers-adopt: dirs
	for e in $(M7_ENCODERS); do \
	    $(RUN) $(IMAGE) python scripts/extract_layers.py --encoder $$e --adopt explore/results/lcs --run-id vault_layers_$$e || exit 1; \
	done
vault-layers-check: dirs
	for e in $(M7_ENCODERS); do \
	    $(RUN_GPU) -e HF_HUB_OFFLINE=1 $(IMAGE) python scripts/extract_layers.py --encoder $$e --check 200 --run-id vault_layers_check_$$e || exit 1; \
	done

# Implementation check: the study code reproduces the exploration values of the three candidates on 2 sandbox splits
# (needs the git-ignored sandbox base tables / columns of explore/; CPU, ~15 min) -> results/vault/sandbox_check/
vault-check: dirs
	$(RUN) $(IMAGE) python scripts/vault_sandbox_check.py --config configs/vault_scores.yaml

# Vault evaluation, ONCE, after the pre-registration commit (configs/vault_scores.yaml, configs/vault_splits.yaml), from a
# clean tree: draw seeds 400-409, run all four encoders (CPU, ~40 min), the decision rule (CPU, ~10 min), the tables
vault-eval: dirs
	$(RUN) $(IMAGE) python scripts/vault_splits.py --config configs/vault_splits.yaml
	$(RUN) $(IMAGE) python scripts/run_vault.py --config configs/vault_scores.yaml
	$(RUN) $(IMAGE) python scripts/vault_decide.py --config configs/vault_scores.yaml
	$(RUN) $(IMAGE) python figures/table_vault.py

# M5 Phase 4 (methodology §17, v2.17-v2.19), CPU, from the Phase 3 features (results/m5/remote/<instance>/, npz
# git-ignored; or the released embeddings under features/m5/). Splits and the TITAN primary score are committed results:
# m5-collect rebuilds features/m5/ and the analysis set; m5-eval reruns retrieval + thresholds (~20 min); m5-stats the
# statistics (~2 h); the draw of new splits (m5-splits) refuses to overwrite the committed ones.
M5_SETS_M := main track_m_all
M5_SETS_T := main track_t_all track_t_release
m5-collect: dirs
	$(RUN) $(IMAGE) python scripts/m5_collect.py --config configs/m5_run.yaml
m5-compute: dirs          # original machine only (reads the git-ignored cloud/state); a fresh clone keeps the committed record
	$(RUN) $(IMAGE) python scripts/m5_compute_record.py --update
m5-feasibility: dirs
	$(RUN) $(IMAGE) python scripts/m5_split_feasibility.py --mode v2.18 --set main
	$(RUN) $(IMAGE) python scripts/m5_split_feasibility.py --mode v2.19 --set main
m5-splits: dirs
	@for s in main track_m_all track_t_all track_t_release; do \
	    $(RUN) $(IMAGE) python scripts/m5_splits.py --set $$s || exit 1; done
m5-eval: dirs
	@for s in $(M5_SETS_M); do $(RUN) $(IMAGE) python scripts/run_m5.py --set $$s --track m || exit 1; done
	@for s in $(M5_SETS_T); do $(RUN) $(IMAGE) python scripts/run_m5.py --set $$s --track t --stage 2 || exit 1; done
	$(RUN) $(IMAGE) python scripts/run_m5.py --set main --track tl    # v2.20 TITAN layer-consensus extension
m5-stats: dirs
	@for s in $(M5_SETS_M); do $(RUN) $(IMAGE) python scripts/m5_stats.py --set $$s --track m || exit 1; done
	@for s in $(M5_SETS_T); do $(RUN) $(IMAGE) python scripts/m5_stats.py --set $$s --track t || exit 1; done
	$(RUN) $(IMAGE) python scripts/m5_stats.py --set main --track tl --steps stage1 decide
	$(RUN) $(IMAGE) python scripts/m5_left_out_sensitivity.py
m5-figures: dirs
	$(RUN) $(IMAGE) python figures/table_m5.py
	$(RUN) $(IMAGE) python figures/fig_m5.py

# Every figure and table from the committed result files -> figures/out/ (CPU, ~1 min)
figures: dirs
	$(RUN) $(IMAGE) python figures/make_all.py

# Every number quoted in the text -> figures/out/paper_numbers.json
paper-numbers: dirs
	$(RUN) $(IMAGE) python figures/paper_numbers.py

# M1/M3: speed + VRAM of all 4 architectures with random weights (no gated access needed)
benchmark: dirs
	$(RUN_GPU) $(IMAGE) python scripts/benchmark_encoders.py --run-id benchmark_$(shell hostname)
	$(RUN_GPU) $(IMAGE) python scripts/benchmark_encoders.py --encoders conch_v15 uni2_h virchow2 --half-weights --run-id benchmark_$(shell hostname)_half

# Refresh requirements.lock.txt (name==version for every package in the image, usable with pip -c)
lock:
	docker run --rm $(IMAGE) pip list --format=freeze > requirements.lock.txt

# --- M6 replication (REPRODUCE.md "Quick start") ----------------------------------------------------------------------
# Level 1: rebuild every figure / table (and the journal versions) from the committed results, then compare with the
# committed versions (PASS/FAIL)
reproduce-figures: figures figures-journal verify-figures
verify-figures: dirs
	$(RUN) $(IMAGE) python scripts/verify_figures.py

# Level 2: rerun the experiments from embeddings into repro/ (git-ignored) and compare with the committed results.
# ENCODERS: those whose embeddings are under features/ (resnet50 from the release; gated ones after re-extraction);
# LEVELS (optional, e.g. far) limits the split-wise steps; STEPS (optional) a subset (scripts/reproduce_experiments.py).
ENCODERS ?= resnet50
LEVELS   ?=
STEPS    ?=
reproduce-experiments: dirs
	$(RUN) $(IMAGE) python scripts/reproduce_experiments.py --encoders $(ENCODERS) \
	    $(if $(LEVELS),--levels $(LEVELS),) $(if $(STEPS),--steps $(STEPS),)

# Level 2, statistics: rerun the Stage 1 summary, the M7 and the vault decisions (bootstrap CIs, Wilcoxon / Holm,
# decision rules) from the committed per-query files into repro/stats/ and compare (no embeddings needed; clean tree)
reproduce-statistics: dirs
	$(RUN) $(IMAGE) python scripts/reproduce_experiments.py --stats-only

# Release archive (ResNet-50 embeddings) -> release/ (git-ignored; uploaded by hand, never by a script), and its unpacking
RELEASE_DIR ?= release
release: dirs
	$(RUN) $(IMAGE) python scripts/make_release.py build --out $(RELEASE_DIR)
release-unpack: dirs
	$(RUN) $(IMAGE) python scripts/make_release.py unpack --from $(RELEASE_DIR)

# Journal figures (EPS + 600-dpi TIFF, Liberation Sans, 84/174 mm) -> figures/out/journal/ (needs `make figures` first)
figures-journal: dirs
	$(RUN) $(IMAGE) python figures/make_journal.py

# Anonymised copy for double-blind review -> release/anonymous/ (git-ignored; never pushed or uploaded)
anonymous-copy: dirs
	$(RUN) $(IMAGE) python scripts/make_anonymous_copy.py

# Level 3: re-extract CHECK_N random PathoROB-TCGA tiles (seed 0) with ENCODER on the GPU and compare with the stored
# (released or re-extracted) embeddings: cosine >= 0.999 -> results/m6_check_<encoder>_n<N>/check.json
CHECK_N ?= 300
check-sample: dirs
	$(RUN_GPU) $(IMAGE) python scripts/check_features.py --encoder configs/encoders/$(ENCODER).yaml \
	    --dataset tcga --n $(CHECK_N) --seed 0 --run-id m6_check_$(ENCODER)_n$(CHECK_N)

# M6b: TCGA clinical data (GDC open access, ~0.3 MB) for the descriptive demographics table (CLAIM item 36)
download-clinical: dirs
	$(RUN) $(IMAGE) python scripts/download_clinical.py

verify-clinical: dirs
	$(RUN) $(IMAGE) python scripts/download_clinical.py --verify-only

paper-assets: dirs
	$(RUN) $(IMAGE) sh -c "python paper/make_assets.py && python paper/check_assets.py"
check-paper: dirs
	$(RUN) $(IMAGE) python paper/check_assets.py

late-metrics: dirs
	$(RUN) $(IMAGE) python scripts/late_metrics.py --config configs/m6e_late_metrics.yaml

demographics: dirs
	$(RUN) $(IMAGE) sh -c "python scripts/download_clinical.py --verify-only && python scripts/demographics.py --config configs/demographics.yaml"
