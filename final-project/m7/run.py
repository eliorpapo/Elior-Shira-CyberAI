"""M7 release candidate. Examples, live review and deterministic outputs use the same engine."""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

if sys.version_info < (3, 11):
    raise SystemExit("Use Python 3.12 (minimum 3.11).")

try:
    from dashboard import LocalServer, render
    from review import Ledger, summary
    from routing import routes, worklist
    from workflow import EXAMPLES, ROOT, build, digest, encode
except (OSError, ValueError, ImportError, KeyError, TypeError) as exc:
    raise SystemExit(f"Cannot load the M6 engine. Restore the packaged files. {exc}") from None


def replay(packet, folder):
    actions = json.loads((EXAMPLES / "actions.json").read_text(encoding="utf-8"))
    clock = iter([a["time"] for a in actions])
    db = folder / "scripted.sqlite"
    ledger = Ledger(db, packet, clock=lambda: next(clock), scripted=True)
    for action in actions:
        (case,) = [c for c in packet["cases"] if c["scenario_run_id"] == action["run"]]
        ledger.record(
            {
                "batch_id": packet["summary"]["batch_id"],
                "window_id": case["window_id"],
                "revision": len(ledger.history(case["window_id"])),
                "analyst": "Scripted example",
                **{k: action[k] for k in ["decision", "checked_event_ids", "reason"]},
            }
        )
    return Ledger(db, packet, scripted=True).history()


def artifacts(packet, reviews=None):
    info = dict(packet["summary"])
    rows = routes(packet)
    current = worklist(rows, reviews or [])
    info["initial_counts"] = worklist(rows, [])["counts"]
    info["current_counts"] = current["counts"]
    info["outstanding"] = current["outstanding"]
    output = {
        "routes.jsonl": "".join(encode(row) + "\n" for row in rows),
        "worklist.json": json.dumps(current, indent=2, sort_keys=True) + "\n",
    }
    for key in ("windows", "alerts", "mappings", "cases"):
        output[key + ".jsonl"] = "".join(encode(row) + "\n" for row in packet[key])
    if reviews is not None:
        info["scripted_review"] = summary(reviews)
        output["decisions.jsonl"] = "".join(encode(r) + "\n" for r in reviews)
    output["summary.json"] = json.dumps(info, indent=2, sort_keys=True, allow_nan=False) + "\n"
    output["review.html"] = render(packet, reviews or [])
    files = {file: text.encode("utf-8") for file, text in output.items()}
    files["checksums.json"] = (
        json.dumps({k: digest(v) for k, v in files.items()}, sort_keys=True, indent=2) + "\n"
    ).encode()
    return files


def publish(path, files):
    """Publish only a complete new bundle. An identical rerun is a no-op."""
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if (
            path.is_dir()
            and {p.name for p in path.iterdir()} == set(files)
            and all((path / k).is_file() and (path / k).read_bytes() == v for k, v in files.items())
        ):
            return "Matched existing output"
        raise ValueError("Output already exists with different content. Use a new --out directory.")
    with TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp) / "complete"
        stage.mkdir()
        for name, raw in files.items():
            (stage / name).write_bytes(raw)
        stage.rename(path)
    return "Wrote complete output"


def execute(args):
    packet = build(getattr(args, "data", EXAMPLES))
    s = packet["summary"]
    print(
        f"Events {s['events']} | Windows {s['windows']} | Alerts {s['alerts']} | "
        f"Human review {s['priority_cases']} | Monitor only {s['comparison_only']}"
    )
    if args.command == "serve":
        if not 0 <= args.port <= 65535:
            raise ValueError("Port must be between 0 and 65535. Use 0 for a free port.")
        ledger = Ledger(args.db, packet)
        with LocalServer(packet, ledger, args.port) as server:
            print(f"Review at {server.url}/  |  Press Ctrl+C to stop.", flush=True)
            server.serve_forever()
        return
    reviews = None
    if args.command == "demo":
        with TemporaryDirectory() as tmp:
            reviews = replay(packet, Path(tmp))
        print("Scripted decisions saved and reopened:", summary(reviews))
    message = publish(args.out, artifacts(packet, reviews))
    print(f"{message} in {args.out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, desc in [
        ("demo", "Replay five scripted actions offline"),
        ("scan", "Score a label-free batch and export its evidence"),
        ("serve", "Start an interactive local review with persistent history"),
    ]:
        cmd = commands.add_parser(name, help=desc)
        if name != "demo":
            cmd.add_argument(
                "--data",
                type=Path,
                default=EXAMPLES,
                help="Directory with events.csv and scenario-splits.csv",
            )
        if name == "serve":
            cmd.add_argument("--db", type=Path, default=ROOT / "build" / "reviews.sqlite")
            cmd.add_argument("--port", type=int, default=8765)
        else:
            cmd.add_argument("--out", type=Path, default=ROOT / "build" / name)
    try:
        execute(parser.parse_args())
    except KeyboardInterrupt:
        print("\nServer stopped. Saved decisions remain available.")
    except (OSError, ValueError, KeyError, csv.Error, sqlite3.Error, OverflowError) as exc:
        print(f"ERROR | {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
