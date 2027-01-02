"""Score window decisions separately from evidence decisions."""

from __future__ import annotations

from collections import Counter
from datetime import timedelta

from features import METHODS, alert_id, window_id
from m3_core import WINDOW_MINUTES, map_t1110, utc_text


def decide(windows, values, thresholds):
    """No reference labels enter this function. Emit one alert per method and flagged window."""
    alerts = []
    for method in METHODS:
        for window, score in zip(windows, values[method], strict=True):
            if score >= thresholds[method]:
                alerts.append(
                    {
                        "alert_id": alert_id(method, window),
                        "window_id": window_id(window),
                        "scenario_run_id": window.run_id,
                        "source_id": window.source_id,
                        "window_start_utc": utc_text(window.start),
                        "window_end_utc_exclusive": utc_text(
                            window.start + timedelta(minutes=WINDOW_MINUTES)
                        ),
                        "detection_method": method,
                        "score": score,
                        "threshold": thresholds[method],
                        "event_ids": [e.event_id for e in window.events],
                    }
                )
    if len({a["alert_id"] for a in alerts}) != len(alerts):
        raise ValueError("duplicate alert ID")
    return alerts


def explain(windows, alerts):
    """The mapper gets only the source records. It cannot change a detection."""
    by_id = {window_id(w): w for w in windows}
    return [{"alert_id": a["alert_id"], **map_t1110(by_id[a["window_id"]])} for a in alerts]


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def metrics(truth, flags):
    n = Counter(zip(truth, flags, strict=True))
    tp, fp = n[True, True], n[False, True]
    tn, fn = n[False, False], n[True, False]
    return {
        "windows": tp + fp + tn + fn,
        "alerts": tp + fp,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "fpr": ratio(fp, tn + fp),
        "meets_recall_target": tp + fn > 0 and 100 * tp >= 80 * (tp + fn),
        "meets_fpr_target": fp + tn > 0 and 100 * fp <= 5 * (fp + tn),
    }


def evaluate_detection(windows, labels, alerts):
    ids = {a["alert_id"] for a in alerts}
    return {
        method: metrics(
            [labels[w.key].label == "suspicious" for w in windows],
            [alert_id(method, w) in ids for w in windows],
        )
        for method in METHODS
    }


def evaluate_mapping(windows, labels, alerts, mappings):
    refs = {window_id(w): labels[w.key] for w in windows}
    decisions = {m["alert_id"]: m for m in mappings}
    if len(decisions) != len(mappings) or set(decisions) != {a["alert_id"] for a in alerts}:
        raise ValueError("expected one mapping decision per alert")
    summary = {}
    for method in METHODS:
        pairs = [
            (refs[a["window_id"]], decisions[a["alert_id"]])
            for a in alerts
            if a["detection_method"] == method
        ]
        proposals = [(r, m) for r, m in pairs if m["status"] == "proposed"]
        annotated = [(r, m) for r, m in proposals if r.technique]
        incomplete = [m for r, m in pairs if r.sufficiency == "insufficient"]
        withheld = sum(m["status"] == "insufficient_evidence" for m in incomplete)
        match = sum(m["technique_id"] == r.technique for r, m in annotated)
        summary[method] = {
            "alerts": len(pairs),
            "proposed": len(proposals),
            "abstained": len(pairs) - len(proposals),
            "coverage": ratio(len(proposals), len(pairs)),
            "proposed_on_benign": sum(r.label == "benign" for r, _ in proposals),
            "proposals_with_reference": len(annotated),
            "matching_technique": match,
            "technique_agreement": ratio(match, len(annotated)),
            "insufficient_reference_alerts": len(incomplete),
            "withheld_on_insufficient": withheld,
            "withholding_rate": ratio(withheld, len(incomplete)),
            "decision_reasons": dict(sorted(Counter(m["reason_code"] for _, m in pairs).items())),
        }
    return summary
