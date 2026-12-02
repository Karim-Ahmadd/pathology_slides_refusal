#!/usr/bin/env bash
# Machine setup for M5 (runs ON the rented machine, image = the study Dockerfile's base image, pinned by digest).
# Mirrors the Dockerfile (vast.ai machines cannot build images) and adds the pinned M5 tools:
#   - study environment: requirements.txt + requirements-nodeps.txt into the system Python (as the Dockerfile);
#   - /opt/trident: TRIDENT v0.3.2 (f3eb7f3) venv from cloud/jobs/trident.lock.txt (--no-deps; torch from the image),
#     plus the TRIDENT repo at the same commit for run_batch_of_slides.py;
#   - /opt/titan: TITAN venv from cloud/jobs/titan.lock.txt (transformers 4.46.0, as the TITAN model card);
#   - gdc-client 2.3 (SHA-256 pinned);
#   - pinned weights (study encoders via their configs; TITAN; HEST tissue segmenter) into $M5/cache/hf.
# Idempotent (a marker file per step). Never prints the token. Timings go to out/setup_timing.csv.
set -euo pipefail
M5=/workspace/m5
CACHE=$M5/cache
mkdir -p "$CACHE" "$M5/out"
export HF_HOME=$CACHE/hf TORCH_HOME=$CACHE/torch PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 DEBIAN_FRONTEND=noninteractive
TRIDENT_COMMIT=f3eb7f301ce34f875306b545e6cfefc5d3335a5c
GDC_URL=https://gdc.cancer.gov/system/files/public/file/gdc-client_2.3_Ubuntu_x64-py3.8-ubuntu-20.04.zip
GDC_SHA=5805635e5551962280589f5a59d047bde93b380c653de2b9b62460e7336c8189
HEST_REV=4d24a57afbc450cac404d5e0b409adb480b1b7e0
cd "$M5"

step() {   # step NAME CMD...: run once, record seconds
  local name=$1; shift
  [ -f "$CACHE/.done_$name" ] && return 0
  local t0=$SECONDS
  "$@"
  echo "$name,$((SECONDS - t0))" >> "$M5/out/setup_timing.csv"
  touch "$CACHE/.done_$name"
}

apt_deps() {
  apt-get update -qq
  apt-get install -y -qq --no-install-recommends openslide-tools libopenslide0 git ca-certificates unzip rsync \
    libgl1 libglib2.0-0 libvips42 >/dev/null
}
study_env() {
  pip install -q -r requirements.txt
  pip install -q einops==0.8.0
  pip install -q --no-deps -r requirements-nodeps.txt
  pip freeze > "$M5/out/study_env_freeze.txt"
}
trident_env() {
  python -m venv --system-site-packages /opt/trident
  /opt/trident/bin/pip install -q --no-deps -r cloud/jobs/trident.lock.txt
  rm -rf /opt/TRIDENT && git clone -q https://github.com/mahmoodlab/TRIDENT.git /opt/TRIDENT
  git -C /opt/TRIDENT checkout -q "$TRIDENT_COMMIT"
  /opt/trident/bin/python -c "import trident, transformers, cv2; print('trident env ok', transformers.__version__)"
}
titan_env() {
  python -m venv --system-site-packages /opt/titan
  /opt/titan/bin/pip install -q --no-deps -r cloud/jobs/titan.lock.txt
  /opt/titan/bin/python -c "import transformers, timm, h5py; print('titan env ok', transformers.__version__, timm.__version__)"
}
gdc_client() {
  local d=$CACHE/gdc
  mkdir -p "$d" && cd "$d"
  curl -sSfLo gdc.zip "$GDC_URL"
  echo "$GDC_SHA  gdc.zip" | sha256sum -c --quiet
  unzip -oq gdc.zip && unzip -oq gdc-client_2.3_Ubuntu_x64.zip && chmod +x gdc-client
  ./gdc-client --version
  cd "$M5"
}
weights() {   # gated downloads need HF_TOKEN (set by run_job.sh from the token file; never printed)
  [ -n "${HF_TOKEN:-}" ] || { echo "HF_TOKEN not set" >&2; return 1; }
  PYTHONPATH=$M5/src python - <<'PY'
import yaml
from pathlib import Path
from refusal.encoders import _download_weights
files = {"conch_v15": "pytorch_model_vision.bin", "resnet50": "model.safetensors", "uni2_h": "pytorch_model.bin",
         "virchow2": "model.safetensors"}
for e, f in files.items():
    cfg = yaml.safe_load(Path(f"configs/encoders/{e}.yaml").read_text(encoding="utf-8"))
    p = _download_weights(cfg, f)                      # pinned revision + SHA-256 check
    print(e, "ok")
    if e == "conch_v15":
        Path("/workspace/m5/cache/conch_v15_ckpt.txt").write_text(p)
PY
  /opt/titan/bin/python - <<'PY'
from huggingface_hub import hf_hub_download, snapshot_download
import hashlib
rev = "dac6773d9961cfc75503440676ff157a2c6e8d2e"
snapshot_download("MahmoodLab/TITAN", revision=rev, allow_patterns=["*.py", "*.json", "model.safetensors",
                  "conch_v1_5_pytorch_model.bin", "TCGA_TITAN_features.pkl"])
p = hf_hub_download("MahmoodLab/TITAN", "TCGA_TITAN_features.pkl", revision=rev)
assert hashlib.sha256(open(p, "rb").read()).hexdigest() == \
    "af92e22a324cf164d4d1a57d1df27b2046fd57be64e1fc4788182d87bcfe6256"
open("/workspace/m5/cache/titan_pkl.txt", "w").write(p)
print("titan ok")
PY
}
hest_weights() {   # public repo, pinned revision; registered in TRIDENT's local checkpoint registry
  /opt/trident/bin/python - <<PY
import json, trident
from pathlib import Path
from huggingface_hub import hf_hub_download
p = hf_hub_download("MahmoodLab/hest-tissue-seg", "deeplabv3_seg_v4.ckpt", revision="$HEST_REV")
reg = Path(trident.__file__).parent / "segmentation_models" / "local_ckpts.json"
d = json.loads(reg.read_text()); d["hest"] = p; reg.write_text(json.dumps(d, indent=4))
print("hest ok")
PY
}

step apt apt_deps
step study_env study_env
step trident_env trident_env
step titan_env titan_env
step gdc_client gdc_client
step weights weights
step hest hest_weights
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader > "$M5/out/gpu.txt"
echo "setup done"
