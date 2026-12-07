#!/usr/bin/env bash
set -Eeuo pipefail
exec python3 "$(dirname "$0")/run_campaign_refined.py" "$@"
