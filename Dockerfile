# CUDA 12.4 runtime + cuDNN 9 + PyTorch 2.5.1 + Python 3.11.
# Works on the RTX 3050 Ti laptop (driver >= 550) and on rented GPUs (RTX 4090, A100, ...).
# Base image pinned by digest (tag kept for readability).
FROM pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime@sha256:c8268a92a69bd500f8be0e665b2630ee006dadaf7bfbc24249141b15ff622755

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# System OpenSlide (whole-slide images, used from M5) and git (pinned pip installs from GitHub)
RUN apt-get update \
 && apt-get install -y --no-install-recommends openslide-tools libopenslide0 git ca-certificates \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
COPY requirements.txt requirements.lock.txt /tmp/
# `pip check` always flags the base image's conda-installed ninja ("not supported on this
# platform"); ignore only that line and fail on any other dependency conflict.
# M6: the lock constrains the transitive dependencies too (a no-cache rebuild had drifted to cloudpickle 3.1.3).
RUN pip install -r /tmp/requirements.txt -c /tmp/requirements.lock.txt \
 && { pip check | grep -v "^ninja .* is not supported on this platform" || true; } > /tmp/pipcheck.txt \
 && if [ -s /tmp/pipcheck.txt ]; then cat /tmp/pipcheck.txt; exit 1; fi \
 && pip freeze > /opt/requirements.lock.txt

# Encoder model code used without its dependency tree (see requirements-nodeps.txt).
# einops is the only extra import of TRIDENT's conchv1_5.py.
COPY requirements-nodeps.txt /tmp/requirements-nodeps.txt
RUN pip install einops==0.8.0 \
 && pip install --no-deps -r /tmp/requirements-nodeps.txt \
 && pip list --format=freeze > /opt/requirements.lock.txt

# M6 journal figures (figures/style_journal.mplstyle): Liberation Sans, metric-compatible with Arial (SIL OFL).
# A separate late layer so the analysis layers above stay unchanged; the installed version is recorded in each
# journal figure's sidecar (font file SHA-256).
RUN apt-get update \
 && apt-get install -y --no-install-recommends fonts-liberation=1:1.07.4-11 \
 && rm -rf /var/lib/apt/lists/* \
 && dpkg-query -W fonts-liberation > /opt/fonts-liberation.version

# Code is baked in for self-contained runs (vast.ai); `make` mounts the repo over it.
COPY . /workspace

# Model caches go to the mounted weights/ folder, never into the image.
ENV PYTHONPATH=/workspace/src \
    HF_HOME=/workspace/weights/hf \
    TORCH_HOME=/workspace/weights/torch \
    HOME=/tmp

# Commit the baked-in code came from (.git is not copied); runs record it when no repo is mounted.
ARG GIT_COMMIT=unknown
ENV GIT_COMMIT=${GIT_COMMIT}
LABEL org.opencontainers.image.revision=${GIT_COMMIT}

CMD ["bash"]
