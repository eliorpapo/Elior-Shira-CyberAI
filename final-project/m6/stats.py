"""Detector metrics, paired changes and fixed-mix run-level uncertainty. No model fitting."""

from collections import Counter, defaultdict
from math import fsum, sqrt
from statistics import variance

from common import metrics


def summary(rows, method):
    y = [r["truth"] for r in rows]
    pred = [r[method] for r in rows]
    m = metrics(y, pred)
    retries = [r for r in rows if r["case"] == "retry"]
    bad = sum(r[method] for r in retries)
    return {
        **m,
        "retry_count": len(retries),
        "retry_fp": bad,
        "retry_fpr": bad / len(retries) if retries else None,
    }


def paired(rows, method="m6"):
    """Each run has one ordinary background window and one random focal observation.
    Given the fixed stratum sizes, all rate denominators are constants. In each
    stratum, estimate variance of the total as n times the run-level sample variance.
    Sum across independent strata, then scale to percentage points.
    """
    runs = defaultdict(list)
    for row in rows:
        runs[row["run"]].append(row)
    if any(len(v) != 2 or sum(x["case"] == "background" for x in v) != 1 for v in runs.values()):
        raise ValueError("Incomplete pair of windows")
    out = {}
    for name, include in [
        ("fpr", lambda r: not r["truth"]),
        ("recall", lambda r: r["truth"]),
        ("retry", lambda r: r["case"] == "retry"),
    ]:
        bins = defaultdict(list)
        moves = Counter()
        for pair in runs.values():
            case = next(x["case"] for x in pair if x["case"] != "background")
            subset = [r for r in pair if include(r)]
            moves.update((int(r["m5"]), int(r[method])) for r in subset)
            bins[case].append([sum(r[k] for r in subset) for k in ("m5", method)])
        n = sum(moves.values())
        if not n:
            raise ValueError("Empty comparison")
        result = dict(
            n=n, added=moves[(0, 1)], removed=moves[(1, 0)], both=moves[(1, 1)], neither=moves[(0, 0)]
        )
        for label, fun in [
            ("old", lambda x, y: x),
            ("new", lambda x, y: y),
            ("delta", lambda x, y: y - x),
        ]:
            sums = [[fun(*t) for t in v] for v in bins.values()]
            if any(len(a) < 2 for a in sums):
                raise ValueError("Cannot estimate run-level variance")
            mid = 100 * sum(map(sum, sums)) / n
            se = 100 * sqrt(fsum(len(a) * variance(a) for a in sums)) / n
            result[label] = dict(pct=mid, se=se, lo=mid - 1.96 * se, hi=mid + 1.96 * se)
        out[name] = result
    return out


def attribution(rows, method):
    flagged = [r for r in rows if r[method]]
    suggested = [r for r in flagged if r["technique"]]
    match = [r for r in suggested if r["reference"]]
    gaps = [r for r in flagged if r["suff"] == "insufficient"]
    enough = [r for r in flagged if r["suff"] == "sufficient"]
    same = sum(r["technique"] == r["reference"] for r in match)
    withheld = sum(not r["technique"] for r in gaps)
    return dict(
        alerts=len(flagged),
        proposed=len(suggested),
        abstained=len(flagged) - len(suggested),
        proposals_benign=sum(not r["truth"] for r in suggested),
        proposals_labeled=len(match),
        matches=same,
        coverage=len(suggested) / len(flagged) if flagged else None,
        agreement=same / len(match) if match else None,
        insufficient=len(gaps),
        withheld_on_gap=withheld,
        gap_rate=withheld / len(gaps) if gaps else None,
        sufficient=len(enough),
        withheld_despite_sufficient=sum(not r["technique"] for r in enough),
        abstained_benign=sum(not r["truth"] and not r["technique"] for r in flagged),
        reasons=dict(Counter(r["reason"] for r in flagged)),
    )


def reliability(rows, key):
    bins = []
    for b in range(10):
        group = [r for r in rows if min(9, int(10 * r[key])) == b]
        if group:
            bins.append(
                dict(
                    lower=b / 10,
                    n=len(group),
                    mean_score=fsum(r[key] for r in group) / len(group),
                    observed=sum(r["truth"] for r in group) / len(group),
                )
            )
    return dict(
        bins=bins,
        brier=fsum((r[key] - r["truth"]) ** 2 for r in rows) / len(rows),
        ece=fsum(a["n"] * abs(a["observed"] - a["mean_score"]) for a in bins) / len(rows),
    )
