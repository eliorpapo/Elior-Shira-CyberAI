#!/usr/bin/env bash
# Run one experiment headless and keep its Locust log.
# usage: scripts/run_stage.sh RUN_ID SHAPE TOPIC PRODUCE_BATCH ENGINE BATCH_SIZE WORKERS ENRICH_MS [extra locust flags]
set -euo pipefail
cd "$(dirname "$0")/.."
run_id=$1 shape=$2 topic=$3 pb=$4 engine=$5 bs=$6 workers=$7 enrich=$8; shift 8
mkdir -p reports
uv run locust -f src/lab5/locustfile.py --headless --only-summary \
  --run-id "$run_id" --shape "$shape" --target-topic "$topic" --produce-batch "$pb" \
  --engine "$engine" --batch-size "$bs" --workers "$workers" --enrich-ms "$enrich" --threads 1 \
  --csv "reports/$run_id" "$@" > "reports/$run_id.log" 2>&1
grep -E "Queue drained|Drain limit" "reports/$run_id.log" | sed "s/^.*pipeline: /$run_id: /"
