#!/usr/bin/env bash
# Prints $PATH with the Docker CLI folder prepended when Docker Desktop is installed but not on Git Bash's PATH
# (Windows per-user or machine-wide install). Used by the Makefile and cloud/common.sh -- the one place this lives.
# On Linux/WSL/macOS (docker already on PATH) it prints $PATH unchanged.
p="$PATH"
if ! command -v docker >/dev/null 2>&1; then
  for d in "/c/Users/${USERNAME:-$USER}/AppData/Local/Programs/DockerDesktop/resources/bin" \
           "/c/Program Files/Docker/Docker/resources/bin"; do
    if [ -x "$d/docker.exe" ] || [ -x "$d/docker" ]; then p="$d:$p"; break; fi
  done
fi
printf '%s' "$p"
