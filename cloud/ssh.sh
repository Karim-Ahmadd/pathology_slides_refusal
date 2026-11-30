#!/usr/bin/env bash
# The recorded instance over its DIRECT IP/port (not the vast relay):
#   cloud/ssh.sh push            code + job list in (src, scripts, configs, cloud/jobs, requirements)
#   cloud/ssh.sh token           the read-only HF token (.secrets/hf_token_m5) to /root/.m5/hf_token, mode 600
#   cloud/ssh.sh run JOB         start cloud/jobs/run_job.sh JOB detached (nohup), status RUNNING
#   cloud/ssh.sh pull            results out: /workspace/m5/out/ -> results/m5/remote/
#   cloud/ssh.sh status | sshinfo | ssh CMD...
source "$(dirname "$0")/common.sh"
case "${1:-}" in
  push|token|run|pull|status|sshinfo|ssh) vrun "$@" ;;
  *) echo "usage: cloud/ssh.sh push|token|run JOB|pull|status|sshinfo|ssh CMD" >&2; exit 2 ;;
esac
