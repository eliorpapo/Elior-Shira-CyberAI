#!/usr/bin/env bash
# Custom experiment: how many workers survive two attack waves? Only --workers changes.
# Trials are interleaved so slow drift of the laptop does not favour one setting.
set -euo pipefail
cd "$(dirname "$0")"
for trial in "$@"; do
  for w in 2 3 4; do
    ./run_stage.sh "custom_w${w}_${trial}" double_surge secops.raw.4p 5 treelite 16 "$w" 2
  done
done
