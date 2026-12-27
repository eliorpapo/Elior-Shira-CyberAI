#!/usr/bin/env bash
# The six reference stages, strictly one after another (they share the CPU).
set -euo pipefail
cd "$(dirname "$0")"
s=${1:-}   # optional suffix for a repeat, e.g. _v2
./run_stage.sh "exp0_baseline$s"   burst        secops.raw.1p 1 sklearn-single 1  1 0
./run_stage.sh "exp1_batch$s"      burst        secops.raw.1p 1 sklearn-batch  64 1 0
./run_stage.sh "exp2_treelite$s"   burst        secops.raw.1p 1 treelite       64 1 0
./run_stage.sh "exp3_one_worker$s" attack_surge secops.raw.4p 5 treelite       16 1 2
./run_stage.sh "exp4_scaled$s"     attack_surge secops.raw.4p 5 treelite       16 4 2
# Stage 5: sample the model server's /health until it shuts down
( while sleep 1; do curl -s -m 1 http://127.0.0.1:8095/health && echo; done ) > "../reports/exp5_dynbatch$s.health.jsonl" 2>/dev/null &
poll=$!; trap 'kill $poll 2>/dev/null || true' EXIT
./run_stage.sh "exp5_dynbatch$s"   attack_surge secops.raw.4p 5 remote         16 4 2
