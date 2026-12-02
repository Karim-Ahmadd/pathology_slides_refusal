#!/usr/bin/env bash
# vast.ai instances (M5): search offers (read-only), create (approved rule only), show, credit, destroy.
#   cloud/vast.sh search [--limit 15] [--json results/m5/cost/offers.json]
#   cloud/vast.sh create OFFER_ID --job smoke|full
#   cloud/vast.sh show | instances | credit | destroy --yes
source "$(dirname "$0")/common.sh"
case "${1:-}" in
  search|create|show|instances|credit|destroy) vrun "$@" ;;
  *) echo "usage: cloud/vast.sh search|create|show|instances|credit|destroy ..." >&2; exit 2 ;;
esac
