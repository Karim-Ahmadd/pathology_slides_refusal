#!/usr/bin/env bash
# Shared by cloud/vast.sh, cloud/ssh.sh and cloud/guard.sh (host side, Git Bash / Linux / WSL).
set -euo pipefail
export MSYS_NO_PATHCONV=1
CLOUD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$CLOUD_DIR/.." && pwd)"
# Docker Desktop on Windows (not always on PATH in Git Bash): the one shared helper, also used by the Makefile
PATH="$(bash "$REPO_DIR/scripts/docker_path.sh")"
REPO_HOST="$(cd "$REPO_DIR" && (pwd -W 2>/dev/null || pwd))"
VAST_IMAGE="${VAST_IMAGE:-pathorefusal-vast:1.10.0}"
# .secrets/ must be git-ignored before any key is used
git -C "$REPO_HOST" check-ignore -q .secrets/vast_api_key || { echo ".secrets/ is not git-ignored" >&2; exit 1; }
if ! docker image inspect "$VAST_IMAGE" >/dev/null 2>&1; then
  docker build -q -f "$CLOUD_DIR/Dockerfile.vast" -t "$VAST_IMAGE" "$CLOUD_DIR" >/dev/null
fi
vrun() {   # vrun ARGS... -> python /repo/cloud/vastctl.py ARGS... inside the container
  docker run --rm -i \
    -v "$REPO_HOST:/repo" \
    -v "$REPO_HOST/.secrets:/secrets:ro" \
    --mount type=tmpfs,destination=/repo/.secrets \
    -w /repo "$VAST_IMAGE" /repo/cloud/in_container.sh python /repo/cloud/vastctl.py "$@"
}
