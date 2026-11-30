#!/usr/bin/env bash
# Runs first inside the pathorefusal-vast container: copies the read-only keys from /secrets into the container's own
# home with mode 600 (the container is removed afterwards, --rm). Never prints a key.
set -euo pipefail
umask 077
mkdir -p "$HOME/.config/vastai" "$HOME/.ssh"
if [ -f /secrets/vast_api_key ]; then
  cp /secrets/vast_api_key "$HOME/.config/vastai/vast_api_key"
  cp /secrets/vast_api_key "$HOME/.vast_api_key"
fi
if [ -f /secrets/vast_ssh ]; then
  cp /secrets/vast_ssh "$HOME/.ssh/id_vast"
  chmod 600 "$HOME/.ssh/id_vast"
fi
exec "$@"
