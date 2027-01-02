"""Post-test stability analysis. Additional seeds were fixed together after the primary results.
Only detection is repeated. No parameter changes, selection, or pooling with primary results.
"""

from pathlib import Path
from tempfile import TemporaryDirectory

from common import M5, ML, OLD, ROOT, gen, load_windows, probability, references, vector9, write_csv
from experiment import validate_lock
from samples import profile
from signals import vector
from stats import summary
from workflow import LIMITS, MODEL

# Four fresh pairs. Each generation call uses the seed and seed+1.
EXTRA = {
    arm: [base + 10 * i for i in range(4)]
    for arm, base in [("standard", 811000), ("retry_heavy", 822000)]
}


def repeat(path):
    validate_lock()
    results = []
    for arm, seeds in EXTRA.items():
        for seed in seeds:
            with TemporaryDirectory() as temp, profile(16 if arm == "standard" else 32):
                d = Path(temp)
                gen.generate(d, seed, 5000)
                groups = load_windows(d)
                windows = [w for ws in groups.values() for w in ws]
                # These complete seeds are evaluation-only. We never fit on any of their partitions.
                scores = [
                    (probability(M5, vector9(w)) >= OLD[ML], probability(MODEL, vector(w)) >= LIMITS[ML])
                    for w in windows
                ]
                answers = {key: r for p, ws in groups.items() for key, r in references(d, p, ws).items()}
                rows = [
                    dict(
                        case=answers[w.key].case,
                        truth=answers[w.key].label == "suspicious",
                        m5=f1,
                        m6=f2,
                    )
                    for w, (f1, f2) in zip(windows, scores, strict=True)
                ]
                for m in ("m5", "m6"):
                    met = summary(rows, m)
                    results.append(dict(arm=arm, seed=seed, method=m, **met))
                    print(
                        f"{arm:12s} {seed} {m} recall {met['recall']:.2%} FPR {met['fpr']:.4%}",
                        flush=True,
                    )
    path.parent.mkdir(parents=True, exist_ok=True)
    write_csv(path, results)
    return results


if __name__ == "__main__":
    repeat(ROOT / "build" / "replication.csv")
