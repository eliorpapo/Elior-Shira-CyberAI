#!/usr/bin/env bash
# Follow-up experiment: Stage 5 with an uneven (host) and an even (event_id) partition key.
set -euo pipefail
cd "$(dirname "$0")"
for trial in "$@"; do
  for key in host event_id; do
    ./run_stage.sh "custom_key_${key}_${trial}" attack_surge secops.raw.4p 5 remote 16 4 2 --partition-key "$key"
  done
done
# Question 6: four workers on a topic with a single partition
./run_stage.sh q6_4workers_1p attack_surge secops.raw.1p 5 treelite 16 4 2
