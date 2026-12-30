"""Independent reconstruction of the approved M5 stress result. For diagnosis only."""

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from common import M5, ML, OLD, gen, load_windows, metrics, probability, references, vector9
from samples import profile


def retry_group(w):
    breadth = len({e.account_id for e in w.events if e.outcome == "failure"})
    return ("one" if breadth == 1 else "several") + (
        "_no_success" if w.failure_count == len(w.events) else "_success"
    )


def replay():
    with TemporaryDirectory() as tmp, profile(32):
        path = Path(tmp)
        gen.generate(path, 20270111, 5000)
        groups = load_windows(path)
        windows = [w for arr in groups.values() for w in arr]
        flags = [probability(M5, vector9(w)) >= OLD[ML] for w in windows]
        labels = {k: v for p, a in groups.items() for k, v in references(path, p, a).items()}
        counts = metrics([labels[w.key].label == "suspicious" for w in windows], flags)
        retry = Counter()
        by = Counter()
        for w, flag in zip(windows, flags, strict=True):
            case = labels[w.key].case
            if case == "retry":
                retry[(retry_group(w), flag)] += 1
            if labels[w.key].label == "benign" and flag:
                by[case] += 1
        if (counts["fp"], counts["tp"], by["retry"]) != (509, 1889, 400):
            raise ValueError("M5 reproduction failed")
        return dict(
            seed=20270111,
            metrics=counts,
            false_positives=by,
            retry={
                g: dict(n=retry[g, True] + retry[g, False], fp=retry[g, True])
                for g in sorted(set(k for k, _ in retry))
            },
        )
