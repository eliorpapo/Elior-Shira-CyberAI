"""Audit recorded decisions without external packages. Add --full for all evaluation streams."""

import argparse
import csv
import math
import subprocess
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from common import EVIDENCE, METHOD, ML, MODELS, OLD, ROOT, read_json
from experiment import ARMS, METHOD_NAMES, evaluate, validate_lock
from fit import deployment
from oversight import KEY, STUDY, adversarial_checks, pack
from release import check
from replicate import repeat
from route_audit import summarize


def require(cond, what):
    if not cond:
        raise ValueError("Mismatch: " + what)


def ratio(a, b):
    return a / b if b else None


def close(a, b):
    if b is None:
        return a == "" or a is None
    return math.isclose(float(a), b, abs_tol=1e-12, rel_tol=1e-12)


def recount(rows, method):
    c = Counter((int(r["truth"]), int(r[method])) for r in rows)
    tn, fp, fn, tp = (c[0, 0], c[0, 1], c[1, 0], c[1, 1])
    retries = [r for r in rows if r["case"] == "retry"]
    bad = sum(int(r[method]) for r in retries)
    return dict(
        windows=len(rows),
        alerts=tp + fp,
        tn=tn,
        tp=tp,
        fn=fn,
        fp=fp,
        precision=ratio(tp, tp + fp),
        fpr=ratio(fp, fp + tn),
        recall=ratio(tp, tp + fn),
        f1=ratio(2 * tp, 2 * tp + fp + fn),
        retry_fp=bad,
        retry_count=len(retries),
        retry_fpr=ratio(bad, len(retries)),
    )


def read_table(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def check_metrics(actual, expected):
    for k, v in expected.items():
        require(close(actual[k], v), k)
    for metric, goal in (("recall", 0.80), ("fpr", 0.05)):
        if expected[metric] is not None:
            correct = expected[metric] >= goal if metric == "recall" else expected[metric] <= goal
            require(str(actual[f"meets_{metric}_target"]) == str(correct), metric + " goal")


def audit(folder):
    d = validate_lock()
    require(deployment(d) == read_json(MODELS / "model.json"), "selection and deployment")
    report = read_json(folder / "results.json")
    raw = read_table(folder / "windows.csv")
    met = read_table(folder / "metrics.csv")
    scenarios = read_table(folder / "scenarios.csv")
    require(len(raw) == 40000 and len({(r["source"], r["start"]) for r in raw}) == 40000, "test keys")
    require(
        len(met) == len(ARMS) * len(METHOD_NAMES) == len({(r["arm"], r["method"]) for r in met}),
        "metric grid",
    )
    require(
        len(scenarios)
        == 336
        == len({(r["arm"], r["method"], r["group"], r["name"]) for r in scenarios}),
        "strata",
    )
    for arm in ARMS:
        rows = [r for r in raw if r["arm"] == arm]
        require(len(rows) == 10000 and sum(int(r["truth"]) for r in rows) == 2000, "window denominator")
        require(set(Counter(r["run"] for r in rows).values()) == {2}, "run size")
        D = d["limits"]
        for r in rows:
            require(int(r["truth"]) == int(r["case"] in ("repeated", "incomplete", "subtle")), "truth")
            for name, col, cut in [
                ("count", "failures", D["count"]),
                ("m5", "old_score", OLD[ML]),
                ("m5_recut", "old_score", D["m5_recut"]),
                ("refit9", "refit_score", D["refit9"]),
                ("extended", "extended_score", D["extended"]),
                ("m6", "new_score", D[d["selected"]]),
            ]:
                require(int(r[name]) == int(float(r[col]) >= cut), name + " cutoff")
            require(int(r["union"]) == max(int(r["m6"]), int(r["count"])), "union")
        for method in METHOD_NAMES:
            counts = recount(rows, method)
            (rec,) = [r for r in met if (r["arm"], r["method"]) == (arm, method)]
            check_metrics(rec, counts)
            check_metrics(report[arm]["metrics"][method], counts)
        for g in scenarios:
            if g["arm"] == arm:
                cohort = [r for r in rows if r[g["group"]] == g["name"]]
                require(bool(cohort), "empty scenario")
                check_metrics(g, recount(cohort, g["method"]))
        for key in ["count", "m5", "m6", "union"]:
            flagged = [r for r in rows if r[key] == "1"]
            prop = [r for r in flagged if r["technique"]]
            ref = [r for r in prop if r["reference"]]
            gaps = [r for r in flagged if r["suff"] == "insufficient"]
            vals = dict(
                alerts=len(flagged),
                proposed=len(prop),
                proposals_benign=sum(r["truth"] == "0" for r in prop),
                proposals_labeled=len(ref),
                matches=sum(r["reference"] == r["technique"] for r in ref),
                insufficient=len(gaps),
                withheld_on_gap=sum(not r["technique"] for r in gaps),
            )
            for k, v in vals.items():
                require(report[arm]["mapping"][key][k] == v, k)
        for attr, rule in [
            ("fpr", lambda r: r["truth"] == "0"),
            ("recall", lambda r: r["truth"] == "1"),
            ("retry", lambda r: r["case"] == "retry"),
        ]:
            sub = [r for r in rows if rule(r)]
            diff = sum(int(r["m6"]) - int(r["m5"]) for r in sub)
            p = report[arm]["paired"][attr]
            require(
                p["added"] - p["removed"] == diff
                and p["n"] == len(sub)
                and close(p["delta"]["pct"], 100 * diff / len(sub)),
                attr,
            )
    print(
        "PASS  40,000 windows, 28 aggregate rows, 336 strata, 16 mapping summaries and 12 paired changes",
        flush=True,
    )


def equal_files(left, right):
    require({p.name for p in left.iterdir()} == {p.name for p in right.iterdir()}, "directory contents")
    for file in left.iterdir():
        require(file.read_bytes() == (right / file.name).read_bytes(), file.name)


def verify(full=False, refit=False):
    check()
    validate_lock()
    print("PASS  Frozen M5 source, M6 protocol, features, models and cutoffs", flush=True)
    subprocess.run(
        [sys.executable, "-B", "-S", "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=ROOT,
        check=True,
    )
    audit(EVIDENCE / "measures")
    require(
        summarize(read_table(EVIDENCE / "measures" / "windows.csv"))
        == (EVIDENCE / "routes.csv").read_bytes(),
        "deployment routing",
    )
    print(
        "PASS  Recomputed all initial routes, detector overlaps, evidence and label counts", flush=True
    )
    from explorer import render

    require(render() == (ROOT / "M6-Results.html").read_bytes(), "results explorer data")
    page, key = pack()
    require(
        page == (STUDY / "M6-Analyst-Review.html").read_bytes() and key == read_json(KEY), "exercise"
    )
    require(
        adversarial_checks(key) == read_json(EVIDENCE / "oversight-controls.json"), "quality controls"
    )
    print("PASS  Separate 24-case exercise and scoring controls", flush=True)
    with TemporaryDirectory() as tmp:
        dest = Path(tmp)
        subprocess.run(
            [sys.executable, "-B", "-S", str(ROOT / "run.py"), "demo", "--out", str(dest / "demo")],
            check=True,
            capture_output=True,
        )
        equal_files(dest / "demo", EVIDENCE / "demo")
        print("PASS  Ten live-engine demo files with scripted SQLite decisions", flush=True)
        if full:
            evaluate(dest / "rebuilt")
            equal_files(dest / "rebuilt", EVIDENCE / "measures")
            print(
                "PASS  Four fresh evaluations and historical M5 replay match all measurement files",
                flush=True,
            )
            repeat(dest / "replication.csv")
            require(
                (dest / "replication.csv").read_bytes() == (EVIDENCE / "replication.csv").read_bytes(),
                "replication",
            )
            print("PASS  All eight additional seed replays matched", flush=True)
        if refit:
            subprocess.run(
                [sys.executable, "-B", str(ROOT / "fit.py"), "--out", str(dest / "fit")],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            alt = read_json(dest / "fit" / "model.json")
            main = read_json(MODELS / "model.json")
            require(
                alt["name"] == main["name"] and alt["feature_order"] == main["feature_order"],
                "refit choice",
            )
            require(
                alt["thresholds"][METHOD] == main["thresholds"][METHOD]
                and abs(alt["thresholds"][ML] - main["thresholds"][ML]) <= 1e-6,
                "refit limit",
            )
            for k in ["mean", "scale", "coefficients", "intercept"]:
                for a, b in zip(
                    *[(m[k] if k != "intercept" else [m[k]]) for m in [alt, main]], strict=True
                ):
                    require(math.isclose(a, b, rel_tol=2e-5, abs_tol=2e-5), "refit " + k)
            exact = all(
                (dest / "fit" / n).read_bytes() == (MODELS / n).read_bytes()
                for n in ["model.json", "development.json"]
            )
            print("PASS  Refit within numerical tolerance. Exact files:", exact)
    print("VERIFIED |", "FULL" if full else "QUICK", "+ REFIT" if refit else "")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--full", action="store_true", help="Regenerate 120,000 evaluation windows and replay M5"
    )
    parser.add_argument(
        "--refit", action="store_true", help="Also refit with the optional pinned packages"
    )
    args = parser.parse_args()
    verify(args.full, args.refit)
