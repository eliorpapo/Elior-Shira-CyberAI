"""Shared, pinned M5 dependencies. Never load a fitted M6 model during fitting."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FROZEN = ROOT / "frozen"
EVIDENCE = ROOT / "evidence"
MODELS = ROOT / "models"


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8", newline="\n"
    )


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def digest(content):
    return hashlib.sha256(content).hexdigest()


def sha(path):
    return digest(path.read_bytes().replace(b"\r\n", b"\n"))


def check_files(directory, expected):
    for name, want in expected.items():
        if sha(directory / name) != want:
            raise ValueError(f"Reference mismatch for {name}. Restore the original file.")


PROVENANCE = read_json(ROOT / "provenance.json")
check_files(FROZEN, PROVENANCE["frozen"])
sys.path.insert(0, str(FROZEN))
import generate_data as gen
from evaluate import decide, explain, metrics
from features import FEATURES as BASE
from features import METHODS, ML, load_windows, references, window_id
from features import alert_id as alert_id
from features import vector as vector9
from m3_core import EVENT_FIELDS, METHOD, WINDOW_MINUTES, Event, build_windows, map_t1110, utc_text
from predict import probability

sys.path.remove(str(FROZEN))
M5 = read_json(FROZEN / "model.json")
OLD = M5["diagnostic_4pct_thresholds"]
if M5["feature_order"] != list(BASE):
    raise ValueError("Invalid M5 weights")

__all__ = [
    "gen",
    "decide",
    "explain",
    "metrics",
    "BASE",
    "METHODS",
    "ML",
    "load_windows",
    "vector9",
    "window_id",
    "references",
    "EVENT_FIELDS",
    "METHOD",
    "WINDOW_MINUTES",
    "utc_text",
    "build_windows",
    "Event",
    "map_t1110",
    "probability",
    "M5",
    "OLD",
    "ROOT",
    "MODELS",
    "FROZEN",
    "EVIDENCE",
    "encode",
    "digest",
    "check_files",
    "PROVENANCE",
    "sha",
    "read_json",
    "write_json",
    "write_csv",
]
