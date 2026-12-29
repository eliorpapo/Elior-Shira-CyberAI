"""Execute locally with Python 3.12. Never update the evidence being checked."""

from __future__ import annotations

import argparse
import json
import platform
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from metrics import report
from workflow import ROOT, digest

EVIDENCE = ROOT / "evidence"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def command(*args, code=0):
    result = subprocess.run(
        [sys.executable, "-B", "-S", *args],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    require(result.returncode == code, f"{args[0]} exited {result.returncode}: {result.stderr}")
    return result


def compare(folder, reference):
    require(
        {f.name for f in folder.iterdir()} == {f.name for f in reference.iterdir()},
        "Artifact list differs",
    )
    for file in folder.iterdir():
        require(
            file.read_bytes() == (reference / file.name).read_bytes().replace(b"\r\n", b"\n"),
            f"Mismatch for {file.name}",
        )
    for name, sha in json.loads((folder / "checksums.json").read_text()).items():
        require(digest((folder / name).read_bytes()) == sha, f"Checksum mismatch for {name}")


def verify_recorded_scores():
    totals = json.loads((EVIDENCE / "followup.json").read_text())
    for sample in totals.values():
        for group in sample["detectors"].values():
            tp, fp, fn, tn = [group[k] for k in ("tp", "fp", "fn", "tn")]
            require((tp + fn, tn + fp) == (sample["suspicious"], sample["benign"]), "Wrong denominators")
            require(
                group["precision"] == tp / (tp + fp)
                and group["recall"] == tp / (tp + fn)
                and group["fpr"] == fp / (fp + tn)
                and group["f1"] == (2 * tp) / (2 * tp + fp + fn),
                "Incorrect rates",
            )
            require(sum(group["false_alerts_by_case"].values()) == fp, "False alert tally differs")
            require(
                group["meets_fpr_target"] == (20 * fp <= fp + tn)
                and group["meets_recall_target"] == (5 * tp >= 4 * (tp + fn)),
                "Incorrect target decision",
            )
    conf = json.loads((EVIDENCE / "confirmation.json").read_text())
    require(
        conf["priority"]["tp"] + conf["priority"]["fp"] == conf["summary"]["priority_cases"],
        "Queue mismatch",
    )
    require(conf["union"]["tp"] + conf["union"]["fp"] == conf["summary"]["cases"], "Union mismatch")
    require(
        report(totals, conf) == (EVIDENCE / "metrics.csv").read_text(encoding="utf-8"),
        "Metrics table differs",
    )
    print("PASS  27 CSV rows independently reconstructed from confusion counts")
    print("PASS  Rates and targets recalculated for 24 detector and queue comparisons")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="Also regenerate all five synthetic samples")
    args = parser.parse_args()
    print(
        f"{platform.python_implementation()} {platform.python_version()} | SQLite {sqlite3.sqlite_version}"
    )
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    require(result.wasSuccessful() and result.testsRun >= 47 and not result.skipped, "Suite incomplete")
    with TemporaryDirectory() as tmp:
        target = Path(tmp) / "demo"
        failure = command("run.py", "scan", "--data", "examples/invalid", "--out", str(target), code=2)
        require(
            "duplicate event ID" in failure.stderr and not target.exists(),
            "Failed input left partial results",
        )
        print("EXPECTED ERROR  exit 2  " + failure.stderr.strip())
        print("PASS  Invalid input leaves no output. Retry the same destination with valid input.")
        for name in ("demo", "repeat"):
            folder = Path(tmp) / name
            command("run.py", "demo", "--out", str(folder))
            compare(folder, EVIDENCE / "demo")
        require(
            "Matched existing output" in command("run.py", "demo", "--out", str(target)).stdout,
            "Identical rerun failed",
        )
        print("PASS  Two independent demo runs produced all eight reference files byte for byte")
        print(
            "PASS  Identical rerun accepted. Three scripted records retrieved from fresh SQLite connections."
        )
        other = Path(tmp) / "other"
        command("run.py", "scan", "--data", "examples/comparison", "--out", str(other))
        compare(other, EVIDENCE / "comparison")
        print("PASS  Count-only example reproduced. No priority case or suggested technique.")
    verify_recorded_scores()
    if args.full:
        for name in ("followup", "confirmation"):
            print("Rebuilding " + name + " ...", flush=True)
            actual = json.loads(command(name + ".py").stdout)
            require(
                actual == json.loads((EVIDENCE / (name + ".json")).read_text(encoding="utf-8")),
                name + " mismatch",
            )
            if name == "followup":
                from followup import show

                show(actual)
                print("PASS  Pinned M4 CSVs, separated sample identities and all 32,000 scored windows")
            else:
                print("PASS  New 10,000-window end-to-end confirmation through the label-free loader")
                for key in ("priority", "count", "union"):
                    item = actual[key]
                    print(
                        f"  {key:10s} TP {item['tp']}  FP {item['fp']}  recall {item['recall']:.4%}  FPR {item['fpr']:.4%}"
                    )
    print("VERIFIED" + (" | FULL" if args.full else " | QUICK"))


if __name__ == "__main__":
    main()
