"""Operational routing for the RC. Only the two detector bits choose a route."""

from __future__ import annotations

from collections import Counter

from common import METHOD, ML

REVIEW, MONITOR, QUIET = "review_required", "monitor_only", "quiet"
WAIT, DONE = "awaiting_evidence", "resolved"
STATES = (REVIEW, MONITOR, QUIET, WAIT, DONE)
POLICY = "rc1-review-v1"
RULES = {
    (True, True): (REVIEW, "both", "Both thresholds were met. Review once and retain both alert IDs."),
    (True, False): (
        REVIEW,
        "model_only",
        "The model reached its cutoff. A reviewer must examine the evidence.",
    ),
    (False, True): (
        MONITOR,
        "count_only",
        "Only the failure count reached its cutoff. Keep visible without assigning a review.",
    ),
    (False, False): (
        QUIET,
        "neither",
        "Neither threshold was reached. Retain this window without opening a case.",
    ),
}


def route(model, count):
    if type(model) is not bool or type(count) is not bool:
        raise ValueError("Two boolean detector flags are required")
    return RULES[model, count]


def initial(row):
    return route(row["flags"][ML], row["flags"][METHOD])[0]


def transition(case, previous_state, decision):
    """Call under the write lock and again on every replay."""
    start = initial(case)
    if start == QUIET:
        raise ValueError("A quiet window has no review case")
    before = previous_state if previous_state is not None else start
    if before == MONITOR:
        if decision != "escalate":
            raise ValueError("Escalate this monitoring case before a review decision")
        after = REVIEW
    elif decision == "escalate":
        raise ValueError("Only a monitoring case can be escalated")
    elif decision == "request_evidence":
        after = WAIT
    elif decision in ("accept", "reject"):
        after = DONE
    else:
        raise ValueError("Unknown transition")
    return dict(policy=POLICY, original_route=start, from_state=before, to_state=after)


def routes(packet):
    cases = {c["window_id"]: c for c in packet["cases"]}
    result = []
    for w in packet["windows"]:
        flags = w["flags"]
        if any(flags[m] != (w["scores"][m] >= t) for m, t in packet["summary"]["thresholds"].items()):
            raise ValueError("Score and detector flag disagree")
        start, rule, explanation = route(flags[ML], flags[METHOD])
        c = cases.pop(w["window_id"], None)
        ids = c["alert_ids"] if c else []
        if len(ids) != sum(flags.values()) or (
            c and (c["flags"] != flags or c["lane"] != ("priority" if start == REVIEW else "comparison"))
        ):
            raise ValueError("Alert lineage and routing disagree")
        result.append(
            {
                **{k: v for k, v in w.items() if k != "features"},
                "alert_ids": ids,
                "original_route": start,
                "rule": rule,
                "reason": explanation,
                "policy": POLICY,
            }
        )
    if cases or len(result) != len({r["window_id"] for r in result}):
        raise ValueError("Incomplete window join")
    linked = [x for row in result for x in row["alert_ids"]]
    if sorted(linked) != sorted(a["alert_id"] for a in packet["alerts"]) or len(linked) != len(
        set(linked)
    ):
        raise ValueError("Missing or duplicate alert ID")
    return result


def worklist(rows, history):
    by_key = {
        row["window_id"]: dict(
            window_id=row["window_id"],
            original_route=row["original_route"],
            current_state=row["original_route"],
            revision=0,
        )
        for row in rows
    }
    for rev in history:
        item = by_key[rev["window_id"]]
        if (
            item["current_state"] != rev["from_state"]
            or item["revision"] + 1 != rev["revision"]
            or item["original_route"] != rev["original_route"]
        ):
            raise ValueError("Out-of-order decision history")
        item.update(current_state=rev["to_state"], revision=rev["revision"])
    counts = Counter(row["current_state"] for row in by_key.values())
    return dict(
        policy=POLICY,
        counts={key: counts[key] for key in STATES},
        outstanding=counts[REVIEW] + counts[WAIT],
        windows=list(by_key.values()),
    )
