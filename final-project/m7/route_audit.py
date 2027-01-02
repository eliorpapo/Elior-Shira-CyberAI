"""Reconstruct each initial route from unrounded counts and frozen exported scores."""

import csv
from io import StringIO

from common import EVIDENCE, METHOD, ML
from routing import MONITOR, QUIET, REVIEW, route
from workflow import LIMITS


def summarize(raw):
    buf = StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        (
            "arm",
            "initial_route",
            "windows",
            "benign",
            "suspicious",
            "both",
            "model_only",
            "count_only",
            "no_alert",
            "alert_ids",
            "proposals",
            "insufficient",
            "legitimate_retries",
        )
    )
    for arm in sorted({r["arm"] for r in raw}):
        buckets = {name: [] for name in (REVIEW, MONITOR, QUIET)}
        for row in raw:
            if row["arm"] != arm:
                continue
            ml = float(row["new_score"]) >= LIMITS[ML]
            count = int(row["failures"]) >= LIMITS[METHOD]
            target, code, _ = route(ml, count)
            # Compare against the independent exported detector columns before reading truth.
            expected = REVIEW if row["m6"] == "1" else MONITOR if row["union"] == "1" else QUIET
            if target != expected or (int(ml), int(count)) != (int(row["m6"]), int(row["count"])):
                raise ValueError("Exported flags do not explain route")
            buckets[target].append((code, row))
        for name, items in buckets.items():
            n = len(items)
            hits = sum(int(row["truth"]) for _, row in items)
            both, model, count, none = (
                sum(c == kind for c, r in items)
                for kind in ("both", "model_only", "count_only", "neither")
            )
            proposals = sum(bool(r["technique"]) for _, r in items) if name != QUIET else 0
            withheld = n - proposals if name != QUIET else 0
            writer.writerow(
                (
                    arm,
                    name,
                    n,
                    n - hits,
                    hits,
                    both,
                    model,
                    count,
                    none,
                    2 * both + model + count,
                    proposals,
                    withheld,
                    sum(r["case"] == "retry" for _, r in items),
                )
            )
    return buf.getvalue().encode()


if __name__ == "__main__":
    import sys

    with (EVIDENCE / "measures" / "windows.csv").open(encoding="utf-8", newline="") as f:
        sys.stdout.buffer.write(summarize(list(csv.DictReader(f))))
