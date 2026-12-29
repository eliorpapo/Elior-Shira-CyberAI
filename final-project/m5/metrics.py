"""Create the compact metrics table from raw counts for all published M5 batches."""

import csv
from io import StringIO


def report(samples, confirmation):
    output = StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            "batch",
            "seed",
            "policy",
            "detector_or_queue",
            "TP",
            "FP",
            "TN",
            "FN",
            "precision_pct",
            "recall_pct",
            "f1_pct",
            "fpr_pct",
            "meets_both_goals",
        ]
    )

    def row(name, seed, policy, method, counts):
        tp, fp, tn, fn = (counts[key] for key in ("tp", "fp", "tn", "fn"))
        metrics = (tp / (tp + fp), tp / (tp + fn), 2 * tp / (2 * tp + fp + fn), fp / (fp + tn))
        goals = 20 * fp <= fp + tn and 5 * tp >= 4 * (tp + fn)
        writer.writerow(
            [
                name,
                seed,
                policy,
                method,
                tp,
                fp,
                tn,
                fn,
                *[f"{100 * x:.4f}" for x in metrics],
                "yes" if goals else "no",
            ]
        )

    for name in ["m4_test", "december", "m5_new", "retry_shift"]:
        for key, counts in sorted(samples[name]["detectors"].items()):
            policy, method = key.split("_", 1)
            row(name, samples[name]["seed"], policy, method, counts)
    for key in ["priority", "count", "union"]:
        row("confirmation", confirmation["seed"], "m5", key, confirmation[key])
    return output.getvalue()
