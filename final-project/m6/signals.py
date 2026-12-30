"""M6 observation contract. All predictors are available when the five-minute window closes."""

from collections import Counter
from math import log1p

from common import BASE, vector9

ADDED = (
    "unresolved_single_account",
    "success_before_final_failure",
    "success_after_final_failure",
    "distinct_failed_accounts",
    "log_seconds_per_failure",
    "invalid_only",
    "has_lock",
    "has_unexplained_failure",
    "repeat_volume",
    "high_volume",
    "single_account_log_gap",
)
CONTEXT = BASE + ADDED
ROBUST = (
    "failure_breadth_above_two",
    "invalid_share",
    "other_reason_count",
    "multiple_alternatives",
    "log_successes",
    "single_account_volume",
    "failed_account_concentration",
    "early_failure_volume",
    "all_failed_volume",
    "two_account_log_gap",
)
FEATURES = CONTEXT + ROBUST


def extra(w):
    failed = [e for e in w.events if e.outcome == "failure"]
    successes = [e for e in w.events if e.outcome == "success"]
    users = {e.account_id for e in failed}
    count = len(failed)
    other = sum(e.failure_reason != "invalid_credentials" for e in failed)
    reasons = {e.failure_reason for e in failed}
    last = failed[-1].timestamp if failed else None
    # Use strict times. A tie must never be resolved by sorting identifiers.
    before = bool(failed) and any(e.timestamp < last for e in successes)
    after = bool(failed) and any(e.timestamp > last and e.account_id in users for e in successes)
    gap = (last - failed[0].timestamp).total_seconds() / (count - 1) if count > 1 else 0
    return (
        int(len(users) == 1 and not successes),
        int(before),
        int(after),
        len(users),
        log1p(gap),
        int(reasons == {"invalid_credentials"}),
        int("account_locked" in reasons),
        int(bool(reasons - {"invalid_credentials", "account_locked", "service_error"})),
        max(0, count - 3),
        max(0, count - 7),
        log1p(gap) if len(users) == 1 else 0.0,
        max(0, len(users) - 2),
        1 - other / count if count else 0.0,
        other,
        int(other > 1),
        log1p(len(successes)),
        count if len(users) == 1 else 0,
        max(Counter(e.account_id for e in failed).values(), default=0) / max(1, count),
        min(count, 2),
        count if not successes else 0,
        log1p(gap) if len(users) == 2 else 0.0,
    )


def vector(w):
    return vector9(w) + extra(w)
