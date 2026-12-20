"""Predefined checks of sampling variability and a tighter calibration budget.

These are diagnostic experiments. Their results never select the main model,
the main seed or either primary threshold.
"""

import argparse
import tempfile
from pathlib import Path

from evaluate import metrics
from features import load_windows, references
from generate_data import RUN_COUNT, SEED, generate
from pipeline import ROOT, save_table
from train import METHODS, fit_and_calibrate, scores

REPEAT_SEEDS = (20300103, 20310103, 20320103, 20330103, 20340103)


def experiment(data, seed):
    split = load_windows(data)
    tr, cal, test = split["train"], split["calibration"], split["test"]
    model, _ = fit_and_calibrate(
        tr, references(data, "train", tr), cal, references(data, "calibration", cal)
    )
    thresholds = {5: model.thresholds(), 4: model.stricter_thresholds()}
    values = scores(model.model, test)
    truth = references(data, "test", test)
    rows = []
    for budget, cutoffs in thresholds.items():
        for method in METHODS:
            flags = [s >= cutoffs[method] for s in values[method]]
            results = metrics([truth[w.key].label == "suspicious" for w in test], flags)
            rows.append(
                {
                    "seed": seed,
                    "calibration_cap_pct": budget,
                    "method": method,
                    "threshold": cutoffs[method],
                    **results,
                }
            )
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "build")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    results = experiment(ROOT / "data", SEED)
    for seed in REPEAT_SEEDS:
        with tempfile.TemporaryDirectory() as tmp:
            generate(Path(tmp), seed, RUN_COUNT)
            results.extend(experiment(Path(tmp), seed))
    save_table(args.out / "sensitivity.csv", results)
    print(f"Wrote {len(results)} records to {args.out / 'sensitivity.csv'}")


if __name__ == "__main__":
    main()
