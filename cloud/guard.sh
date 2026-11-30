#!/usr/bin/env bash
# Guard (run on the PI's PC every 5 min while a machine is up): hourly copy home; destroy the machine when its job is
# DONE or FAILED and the copied result counts match, or at the approved time limit / cost cap / credit floor.
#   cloud/guard.sh          one tick (e.g. from Windows Task Scheduler every 5 min)
#   cloud/guard.sh --loop   tick every 5 min until no instance is recorded
source "$(dirname "$0")/common.sh"
if [ "${1:-}" = "--loop" ]; then
  while [ -f "$REPO_DIR/cloud/state/instance.json" ]; do
    vrun guard-tick || echo "guard tick failed $(date -u +%FT%TZ)" >> "$REPO_DIR/cloud/state/guard.log"
    sleep 300
  done
else
  vrun guard-tick
fi
