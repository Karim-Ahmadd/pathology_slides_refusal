# All targets run inside the Docker image. Works from Linux, WSL2 and Git Bash.
# Large folders are mounted as volumes; override e.g. `make shell FEATURES_DIR=/mnt/big/features`.

IMAGE        ?= pathorefusal:0.1.0
DATA_DIR     ?= $(REPO)/data
WEIGHTS_DIR  ?= $(REPO)/weights
FEATURES_DIR ?= $(REPO)/features
RESULTS_DIR  ?= $(REPO)/results

# Git Bash: stop MSYS rewriting /workspace paths, and give Docker a D:/... style path.
export MSYS_NO_PATHCONV := 1
REPO := $(shell pwd -W 2>/dev/null || pwd)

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

.PHONY: build shell test gpu-check lock dirs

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

# Refresh requirements.lock.txt (name==version for every package in the image, usable with pip -c)
lock:
	docker run --rm $(IMAGE) pip list --format=freeze > requirements.lock.txt
