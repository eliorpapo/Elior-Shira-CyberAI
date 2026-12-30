"""Score an offline CSV with the saved model, without fitting or reading any labels."""

from __future__ import annotations

import argparse
import csv
import json
from math import exp, fsum
from pathlib import Path

from evaluate import decide, explain
from features import FEATURES, ML, load_windows, vector
from m3_core import METHOD, PARTITIONS

ROOT = Path(__file__).resolve().parent


def probability(record, features):
    linear = record["intercept"] + fsum(
        beta * ((value - mean) / scale)
        for value, mean, scale, beta in zip(
            features, record["mean"], record["scale"], record["coefficients"], strict=True
        )
    )
    # Stable sigmoid for both large positive and large negative inputs.
    z = exp(-abs(linear))
    p = 1 / (1 + z) if linear >= 0 else z / (1 + z)
    return round(p, record["score_decimals"])


def predict(directory, model_file, partition="test", stricter=False):
    model = json.loads(model_file.read_text(encoding="utf-8"))
    if model["feature_order"] != list(FEATURES):
        raise ValueError("unexpected model feature order")
    windows = load_windows(directory, require_all=False)[partition]
    if not windows:
        raise ValueError(f"no windows in {partition}")
    cutoffs = model["diagnostic_4pct_thresholds" if stricter else "thresholds"]
    values = {
        METHOD: [w.failure_count for w in windows],
        ML: [probability(model, vector(w)) for w in windows],
    }
    alerts = decide(windows, values, cutoffs)
    return {
        "partition": partition,
        "windows": len(windows),
        "thresholds": cutoffs,
        "alerts": alerts,
        "mappings": explain(windows, alerts),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--model", type=Path, default=ROOT / "outputs" / "model.json")
    parser.add_argument("--partition", choices=PARTITIONS, default="test")
    parser.add_argument("--stricter", action="store_true", help="use the secondary 4 percent cap")
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "scored.json")
    args = parser.parse_args()
    try:
        result = predict(args.data, args.model, args.partition, args.stricter)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    except (OSError, KeyError, ValueError, csv.Error, ZeroDivisionError) as exc:
        parser.error(str(exc))
    print(f"{result['windows']} windows, {len(result['alerts'])} alerts across both methods. {args.out}")


if __name__ == "__main__":
    main()
