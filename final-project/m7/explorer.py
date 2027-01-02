"""Build an offline, read-only results viewer from the archived experiment."""

import csv

from common import EVIDENCE, ROOT, encode, read_json


def render():
    base = EVIDENCE / "measures"
    results = read_json(base / "results.json")
    data = {}
    for k, v in results.items():
        data[k] = {"metrics": v["metrics"], "paired": v["paired"], "scenarios": {}}
    with (base / "scenarios.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["group"] == "case":
                data[r["arm"]]["scenarios"].setdefault(r["method"], {})[r["name"]] = {
                    k: int(r[k]) for k in ("windows", "fp", "tp", "fn")
                }
    template = (ROOT / "web" / "results.html").read_text(encoding="utf-8")
    return template.replace("/* MEASUREMENTS */", encode(data).replace("<", "\\u003c")).encode()


if __name__ == "__main__":
    (ROOT / "build").mkdir(exist_ok=True)
    (ROOT / "build" / "M6-Results.html").write_bytes(render())
