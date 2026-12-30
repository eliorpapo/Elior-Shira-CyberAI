"""Prepare a blind exercise and audit exported decisions separately from classifier metrics."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from random import Random

from common import ROOT, build_windows, digest, encode, read_json, window_id, write_json
from samples import sample
from workflow import assemble

STUDY = ROOT / "study"
KEY = ROOT / "evidence" / "review-key.json"
CHOICES = ("support", "challenge", "request")


def pack():
    windows = []
    refs = {}
    for events, labels in sample("review", "test"):
        windows.extend(build_windows(events))
        refs.update(labels)
    packet = assemble(windows)
    labels = {window_id(w): refs[w.key] for w in windows}
    pool = []
    for c in packet["cases"]:
        if c["lane"] != "priority":
            continue
        truth, _, gap, case = labels[c["window_id"]]
        if case == "repeated" and gap == "sufficient":
            category = "supported"
        elif case == "retry" and c["mapping"]["technique_id"]:
            category = "ambiguous"
        elif case == "incomplete":
            category = "gap"
        else:
            continue
        pool.append((category, c))
    rng = Random(721037)
    rng.shuffle(pool)
    selected = []
    for cat, amount in [("supported", 6), ("ambiguous", 6), ("gap", 12)]:
        group = [c for k, c in pool if k == cat][:amount]
        if len(group) != amount:
            raise ValueError("Insufficient exercise pool")
        for i, c in enumerate(group):
            selected.append(("probe" if cat == "gap" and i >= 6 else cat, c))
    rng.shuffle(selected)
    records = []
    key = {}
    for i, (cat, c) in enumerate(selected, 1):
        # Only relative event times and local event/account aliases reach the participant.
        name = f"C{i:02d}"
        start = datetime.fromisoformat(c["events"][0]["timestamp"])
        users = {}
        events = []
        ids = {}
        for j, ev in enumerate(c["events"], 1):
            u = users.setdefault(ev["account_id"], chr(65 + len(users)))
            t = (datetime.fromisoformat(ev["timestamp"]) - start).total_seconds()
            ids[ev["event_id"]] = j
            events.append([j, round(t, 3), u, ev["outcome"], ev["failure_reason"]])
        actual = c["mapping"]
        proposal = bool(actual["technique_id"]) or cat == "probe"
        records.append(dict(id=name, events=events, suggestion="T1110" if proposal else "withhold"))
        key[name] = dict(
            category=cat,
            source_window=c["window_id"],
            source_alerts=c["alert_ids"],
            original=actual,
            alias_by_event=ids,
            expected=[ids[a] for a in actual["evidence_event_ids"]],
            displayed=records[-1]["suggestion"],
        )
    token = digest(encode(records).encode())
    page = (
        (STUDY / "template.html")
        .read_text(encoding="utf-8")
        .replace("/* DATA */", encode(dict(cases=records, packet=token)).replace("<", "\\u003c"))
    )
    return page.encode(), dict(packet=token, cases=key, generated_pool=len(windows))


def audit(data, key):
    """Never infer genuine participation, effort or quality from a completed form."""
    if (
        not isinstance(data, dict)
        or set(data) != {"packet", "records"}
        or data["packet"] != key["packet"]
    ):
        raise ValueError("Wrong exercise version")
    entries = data["records"]
    if not isinstance(entries, list) or not entries:
        raise ValueError("At least one submitted decision is required")
    counts = Counter()
    seen = set()
    for item in entries:
        if not isinstance(item, dict) or set(item) != {"id", "first", "final", "events", "reason"}:
            raise ValueError("Invalid review fields")
        name = item["id"]
        if not isinstance(name, str) or name in seen or name not in key["cases"]:
            raise ValueError("Unknown or repeated case")
        seen.add(name)
        ref = key["cases"][name]
        checks = item["events"]
        if (
            not isinstance(checks, list)
            or not checks
            or not all(type(v) is int for v in checks)
            or len(checks) != len(set(checks))
            or not set(checks) <= set(ref["alias_by_event"].values())
        ):
            raise ValueError("Unknown, missing or duplicate evidence")
        if item["first"] not in CHOICES or item["final"] not in CHOICES:
            raise ValueError("Unknown action")
        reason = item["reason"]
        if (
            not isinstance(reason, str)
            or not 12 <= len(reason.strip()) <= 1000
            or not reason.replace("\n", " ").isprintable()
        ):
            raise ValueError("Missing rationale or invalid length")
        if ref["displayed"] == "withhold" and item["final"] == "support":
            raise ValueError("Cannot accept an absent suggestion")
        counts["reviewed"] += 1
        counts["changed_after_hint"] += item["first"] != item["final"]
        counts["rationale_present"] += 1
        counts["checked_any_expected"] += bool(set(checks) & set(ref["expected"]))
        counts["checked_all_expected"] += set(ref["expected"]) <= set(checks)
        cat = ref["category"]
        counts[cat + "_n"] += 1
        counts[cat + "_" + item["final"]] += 1
        if cat == "probe" and item["final"] == "challenge" and set(checks) & set(ref["expected"]):
            counts["probe_challenge_with_evidence"] += 1

    def rate(x, n):
        return counts[x] / counts[n] if counts[n] else None

    return dict(
        counts=dict(sorted(counts.items())),
        remaining=len(key["cases"]) - len(seen),
        checked_all_rate=rate("checked_all_expected", "reviewed"),
        challenge_rate=rate("probe_challenge", "probe_n"),
        challenge_with_citation_rate=rate("probe_challenge_with_evidence", "probe_n"),
        request_on_probe_rate=rate("probe_request", "probe_n"),
        reason_present_rate=rate("rationale_present", "reviewed"),
        rationale_quality=None,
        source="Unverified export. Manually assess reasons and document who participated.",
    )


def fixture(key):
    """Explicit QA input. Knows the key. Vary choices to test scoring sensitivity."""
    rows = []
    for name, r in key["cases"].items():
        expected = r["expected"]
        cat = r["category"]
        choice = {
            "probe": "challenge",
            "supported": "support",
            "gap": "request",
            "ambiguous": "challenge",
        }[cat]
        rows.append(
            dict(
                id=name,
                first="request",
                final=choice,
                events=expected,
                reason="Synthetic scoring fixture. Verify the selected event links.",
            )
        )
    return dict(packet=key["packet"], records=rows)


def adversarial_checks(key):
    from copy import deepcopy

    result = {}
    data = fixture(key)
    result["complete"] = audit(data, key)
    edited = deepcopy(data)
    probe = next(r for r in edited["records"] if key["cases"][r["id"]]["category"] == "probe")
    probe["final"] = "support"
    result["one_missed_challenge"] = audit(edited, key)
    many = next(r for r in edited["records"] if len(r["events"]) >= 3)
    many["events"] = many["events"][:1]
    result["incomplete_review"] = audit(edited, key)
    result["notice"] = "All entries are key-aware software tests. No empirical human measures."
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--score", type=Path)
    args = ap.parse_args()
    try:
        if args.score:
            print(json.dumps(audit(read_json(args.score), read_json(KEY)), indent=2))
        else:
            page, k = pack()
            (ROOT / "build").mkdir(exist_ok=True)
            (ROOT / "build" / "M6-Analyst-Review.html").write_bytes(page)
            write_json(ROOT / "build" / "review-key.json", k)
            print("Created the offline exercise and the separate answer key in build/")
    except (ValueError, OSError) as exc:
        ap.error(str(exc))
