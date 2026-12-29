"""Post-routing check using a new synthetic batch passed through the actual M5 loader."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from workflow import METHOD, ML, build, generator, load_windows, references, window_id

SEED = 20270112


def confirm():
    with TemporaryDirectory() as tmp:
        path = Path(tmp)
        source = path / "source"
        generator.generate(source, SEED, 5000)
        # Only these two files cross the review boundary.
        (path / "events.csv").write_bytes((source / "events.csv").read_bytes())
        lines = (source / "scenario-splits.csv").read_text(encoding="utf-8").splitlines()
        (path / "scenario-splits.csv").write_text(
            lines[0] + "\n" + "".join(line.split(",")[0] + ",test\n" for line in lines[1:]),
            encoding="utf-8",
        )
        packet = build(path)
        groups = load_windows(source)
        truth = {
            window_id(w): ref[w.key].label == "suspicious"
            for part, windows in groups.items()
            for ref in [references(source, part, windows)]
            for w in windows
        }
        cases = packet["cases"]
        main = {c["window_id"] for c in cases if c["lane"] == "priority"}
        other = {c["window_id"] for c in cases if c["lane"] == "comparison"}
        by_count = {a["window_id"] for a in packet["alerts"] if a["detection_method"] == METHOD}
        by_ml = {a["window_id"] for a in packet["alerts"] if a["detection_method"] == ML}
        if main != by_ml or other != by_count - by_ml or len(main | other) != len(cases):
            raise ValueError("Review routing and detector alerts differ")
        if {w["window_id"] for w in packet["windows"]} != set(truth) or len(truth) != 10000:
            raise ValueError("Incomplete confirmation batch")
        result = {"seed": SEED, "summary": packet["summary"]}
        for name, ids in [("priority", main), ("count", by_count), ("union", main | other)]:
            n = Counter((actual, w in ids) for w, actual in truth.items())
            tn, fp, fn, tp = n[False, False], n[False, True], n[True, False], n[True, True]
            result[name] = dict(
                tn=tn,
                fp=fp,
                fn=fn,
                tp=tp,
                fpr=fp / (fp + tn),
                recall=tp / (tp + fn),
                precision=tp / (tp + fp),
                f1=2 * tp / (2 * tp + fp + fn),
            )
        return result


if __name__ == "__main__":
    print(json.dumps(confirm(), sort_keys=True, indent=2))
