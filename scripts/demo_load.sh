#!/usr/bin/env bash
# Live-demo load test. Stops any running sale (the load generator refuses to start
# while another sale runs), then runs loadgen/scenarios/demo.yaml.
# Keep /admin open: it always shows the newest sale, so it follows this run live.
# Usage: bash scripts/demo_load.sh [scenario.yaml]
set -euo pipefail
cd "$(dirname "$0")/.."

BASE=${BASE:-http://localhost:8080}
TOKEN=${ADMIN_TOKEN:-admin}
SCENARIO=${1:-loadgen/scenarios/demo.yaml}

read -r sale_id status < <(curl -sf "$BASE/api/sale" \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("sale_id",""), d.get("status",""))' \
  || echo "- none")
if [[ "$status" == "running" ]]; then
  echo "stopping running sale $sale_id"
  curl -sf -X POST -H "X-Admin-Token: $TOKEN" "$BASE/api/admin/sales/$sale_id/stop" > /dev/null
fi

PYTHONPATH=loadgen .venv/bin/python -m loadgen.run "$SCENARIO"
