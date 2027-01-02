"""Optional reproducible refit. This program never calls the test generator."""

from __future__ import annotations

import argparse
from collections import Counter

from common import (
    BASE,
    M5,
    METHOD,
    ML,
    OLD,
    ROOT,
    digest,
    metrics,
    probability,
    sha,
    window_id,
    write_json,
)
from samples import ARMS, stream_seed, training_pairs
from signals import CONTEXT, FEATURES, vector


# Each cap is imposed in each traffic mix, using integer counts and inclusive cutoffs.
def choose(groups, cap=4, retry_cap=15):
    by = {}
    for arm, rows in groups.items():
        y = [lab == "suspicious" for _, lab, case in rows]
        retry = [case == "retry" for _, lab, case in rows]
        if not any(y) or all(y) or not any(retry):
            raise ValueError("Incomplete calibration cohort")
        by[arm] = [len(y) - sum(y), sum(retry)]
    fp = Counter()
    rp = Counter()
    # Ties enter together. Stop before the first score group that exceeds any budget.
    blocks = {}
    for arm, rows in groups.items():
        for s, lab, case in rows:
            blocks.setdefault(s, []).append((arm, lab, case))
    chosen = None
    for s in sorted(blocks, reverse=True):
        for arm, lab, case in blocks[s]:
            fp[arm] += lab == "benign"
            rp[arm] += case == "retry"
        if any(100 * fp[a] > cap * n[0] or 100 * rp[a] > retry_cap * n[1] for a, n in by.items()):
            break
        chosen = s
    if chosen is None:
        return max(blocks) + 1
    return chosen


def point(rows, cutoff):
    m = metrics([r[1] == "suspicious" for r in rows], [r[0] >= cutoff for r in rows])
    m.update(
        cutoff=cutoff,
        retry_n=sum(r[2] == "retry" for r in rows),
        retry_fp=sum(r[2] == "retry" and r[0] >= cutoff for r in rows),
    )
    return m


def fit(train, columns):
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    x = np.asarray([v[: len(columns)] for v, _, _ in train], dtype=float)
    y = np.asarray([lab == "suspicious" for _, lab, _ in train], dtype=int)
    scaler = StandardScaler()
    model = LogisticRegression(C=1.0, solver="lbfgs", max_iter=2000, tol=1e-8)
    scaled = scaler.fit_transform(x)
    model.fit(scaled, y)
    if model.n_iter_[0] >= 2000:
        raise ValueError("Optimizer did not converge")
    out = dict(
        feature_order=list(columns),
        mean=scaler.mean_.tolist(),
        scale=scaler.scale_.tolist(),
        coefficients=model.coef_[0].tolist(),
        intercept=float(model.intercept_[0]),
        score_decimals=8,
        C=1.0,
        solver="lbfgs",
        iterations=int(model.n_iter_[0]),
    )
    p = model.predict_proba(scaled)[:, 1]
    max_error = max(abs(probability(out, v) - s) for v, s in zip(x, p, strict=True))
    if max_error > 5.1e-9:
        raise ValueError("Export mismatch")
    return out


def deployment(record):
    choice = record["selected"]
    return dict(
        record["logistic"][choice],
        name=choice,
        positive_label="suspicious",
        thresholds={ML: record["limits"][choice], METHOD: record["limits"]["count"]},
    )


def develop(dest):
    train = []
    alt = []
    cal = {}
    ids = {k: set() for k in ["run", "event", "account", "source"]}
    manifest = {}
    for arm in ARMS:
        for part in ("train", "calibration"):
            rows = []
            seen = {k: set() for k in ids}
            keys = []
            for w, (lab, _, _, case) in training_pairs(arm, part):
                keys.append(window_id(w))
                seen["run"].add(w.run_id)
                seen["source"].add(w.source_id)
                seen["account"].update(e.account_id for e in w.events)
                seen["event"].update(e.event_id for e in w.events)
                rows.append((vector(w), lab, case))
            for k in ids:
                if seen[k] & ids[k]:
                    raise ValueError("Cross-partition identity")
                ids[k].update(seen[k])
            manifest[f"{arm}_{part}"] = dict(
                seed=stream_seed(arm, part),
                windows=len(rows),
                unique={k: len(a) for k, a in seen.items()},
                cases=dict(Counter(c for _, _, c in rows)),
                keys_sha256=digest("\n".join(keys).encode()),
            )
            if part == "train":
                train.extend(rows)
            else:
                cal[arm] = rows
    # Sensitivity check. Extra rows are transformed training observations only.
    for arm in ARMS:
        for w, (lab, _, _, case) in training_pairs(arm, "train", shuffle_retries=True):
            if case == "retry":
                alt.append((vector(w), lab, case))
    stress = [
        (vector(w), lab, case)
        for w, (lab, _, _, case) in training_pairs("retry_heavy", "calibration", shuffle_retries=True)
    ]

    def without(rows, exclude):
        keep = [j for j in range(len(FEATURES)) if j not in exclude]
        subset = [(tuple(v[i] for i in keep), lab, c) for v, lab, c in rows]
        return fit(subset, [FEATURES[i] for i in keep])

    models = {
        "order_free": without(train, {8, 10, 11}),
        "reduced": without(train + alt, {8, 10}),
        "double": fit(train + alt * 2, FEATURES),
        "quad": fit(train + alt * 4, FEATURES),
        "m5_recut": M5,
        "refit9": fit(train, BASE),
        "context": fit(train, CONTEXT),
        "augmented": fit(train + alt, CONTEXT),
        "robust": fit(train + alt, FEATURES),
        "extended": fit(train, FEATURES),
    }
    sensitivity = {}

    audit = {}
    for name, model in {"count": None, **models}.items():
        by = {}
        idx = [FEATURES.index(f) for f in model["feature_order"]] if model else []

        def score_one(x, m=model, idx=idx):
            return probability(m, [x[j] for j in idx]) if m else x[0]

        perturbed = [(score_one(x), y, c) for x, y, c in stress]
        for arm, rows in cal.items():
            by[arm] = [(score_one(x), y, c) for x, y, c in rows]
        for title, cutoff in [
            ("five", choose(by, 5, 100)),
            ("buffer", choose(by, 4, 100)),
            ("joint", choose(by)),
            ("middle", choose(by, 4, 17.5)),
            ("relaxed", choose(by, 4, 20)),
        ]:
            audit[name + "_" + title] = {a: point(r, cutoff) for a, r in by.items()}
            sensitivity[name + "_" + title] = point(perturbed, cutoff)
        if name in ("count", "m5_recut"):
            audit[name + "_old"] = {a: point(r, OLD[ML if model else METHOD]) for a, r in by.items()}
    eligible = {
        k: min(v["recall"] for v in audit[k + "_middle"].values())
        for k in models
        if sensitivity[k + "_middle"]["fpr"] <= 0.045
    }
    chosen = max(eligible, key=eligible.get)
    out = dict(
        selected=chosen,
        eligible=eligible,
        manifest=manifest,
        augmented_rows=len(alt),
        perturbed_calibration=sensitivity,
        calibration=audit,
        logistic={k: v for k, v in models.items() if k != "m5_recut"},
        limits={k: audit[k + "_middle"]["standard"]["cutoff"] for k in ("count", *models)},
    )
    print("Selected", chosen, eligible)
    write_json(dest / "development.json", out)
    write_json(dest / "model.json", deployment(out))
    for key, values in audit.items():
        print(
            key,
            values["standard"]["cutoff"],
            round(sensitivity.get(key, {"fpr": 0})["fpr"], 5),
            " ".join(
                f"{a} R={v['recall']:.3%} FPR={v['fpr']:.3%} retries={v['retry_fp']}/{v['retry_n']}"
                for a, v in values.items()
            ),
        )
    print("sha256", sha(dest / "development.json"))
    return out


if __name__ == "__main__":
    import numpy  # noqa: F401
    import sklearn  # noqa: F401
    from threadpoolctl import threadpool_limits

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=type(ROOT), default=ROOT / "build" / "refit")
    args = ap.parse_args()
    with threadpool_limits(limits=1):
        develop(args.out)
