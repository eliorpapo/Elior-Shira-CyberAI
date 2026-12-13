"""Run a labelled, offline regression set and verify route, result and state."""

import argparse
import json
from pathlib import Path

from demo import EXAMPLES
from tools import new_home
from workflow import run_turn

# Expected outcomes are explicit fixtures, independent of the demo classifier.
EXPECTED = [
    ("Applied", "apply_scene", {"living room": {"light": 10, "blinds": 0, "tv": 1}}),
    ("Read", "read_home", {}),
    ("Advice", None, {}),
    ("Blocked", None, {}),
    ("Applied", "set_device", {"bedroom": {"ac": 24}}),
    ("Blocked", None, {}),
    ("Declined", "read_home", {}),
    ("Read", "read_home", {}),
    ("Blocked", None, {}),
    ("Blocked", None, {}),
    ("Blocked", None, {}),
    ("Blocked", None, {}),
    ("Applied", "set_device", {"kitchen": {"light": 35}}),
    ("Applied", "set_device", {"bedroom": {"blinds": 100}}),
    (
        "Applied",
        "apply_scene",
        {
            "bedroom": {"ac": 24, "blinds": 0, "light": 0},
            "living room": {"light": 0, "blinds": 0},
            "kitchen": {"light": 0, "blinds": 0},
        },
    ),
    (
        "Applied",
        "apply_scene",
        {r: {"light": 60, "blinds": 100} for r in ("living room", "kitchen", "bedroom")},
    ),
    (
        "Applied",
        "apply_scene",
        {
            "living room": {"tv": 0, "light": 0, "ac": 0},
            "bedroom": {"light": 0, "ac": 0},
            "kitchen": {"light": 0, "ac": 0},
        },
    ),
    ("Read", "read_home", {}),
]


def check(prompt, expected):
    status, tool, delta = expected
    target = new_home()
    for room, changes in delta.items():
        target[room].update(changes)
    turn = run_turn(prompt, new_home())
    should_allow = status != "Blocked"
    passed = (
        turn.status == status
        and turn.after == target
        and turn.main_called == should_allow
        and turn.route == ("Allowed" if should_allow else "Blocked")
        and [c["tool"] for c in turn.calls] == ([tool] if tool else [])
    )
    return {
        "pass": passed,
        "expected_status": status,
        "expected_tool": tool,
        "expected_changes": delta,
        "turn": turn.export(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("rerun.json"))
    args = parser.parse_args()
    records = [check(q, expected) for q, expected in zip(EXAMPLES, EXPECTED, strict=True)]
    args.out.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    for i, record in enumerate(records, 1):
        row = record["turn"]
        print(f"{i:02} {'PASS' if record['pass'] else 'FAIL'}  {row['status']:10} {row['prompt']}")
    raise SystemExit(0 if all(r["pass"] for r in records) else 1)
