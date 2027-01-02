"""Evaluate the locked detectors. Evaluation never writes a model or chooses a threshold."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from common import (
    M5,
    METHOD,
    ML,
    MODELS,
    OLD,
    ROOT,
    check_files,
    digest,
    encode,
    map_t1110,
    probability,
    read_json,
    references,
    sha,
    window_id,
    write_csv,
    write_json,
)
from historical import replay, retry_group
from routing import routes, worklist
from samples import SEEDS, export, stream_seed
from signals import FEATURES
from stats import attribution, paired, reliability, summary
from workflow import assemble, read_input

ARMS = ("standard", "retry_heavy", "interleaved", "sparse")
METHOD_NAMES = ("count", "m5", "m5_recut", "refit9", "extended", "m6", "union")
FIELDS = [
    "arm",
    "run",
    "source",
    "start",
    "case",
    "truth",
    "suff",
    "reference",
    "technique",
    "reason",
    "retry_group",
    "failures",
    "old_score",
    "refit_score",
    "extended_score",
    "new_score",
    *METHOD_NAMES,
]


def validate_lock():
    check_files(ROOT, read_json(MODELS / "lock.json"))
    d = read_json(MODELS / "development.json")
    if d["selected"] != "double" or d["limits"]["double"] != 0.11258893:
        raise ValueError("Decision lock changed")
    return d


def scores(windows, packet, d):
    """Use live M6 output and counterfactual controls without any annotations."""
    models = {
        "old_score": M5,
        "refit_score": d["logistic"]["refit9"],
        "extended_score": d["logistic"]["extended"],
    }
    checks = d["limits"]
    out = []
    cases = {c["window_id"]: c for c in packet["cases"]}
    for w, r in zip(windows, packet["windows"], strict=True):
        key = window_id(w)
        if r["window_id"] != key:
            raise ValueError("Window order mismatch")
        f = r["features"]
        probs = {k: probability(m, [f[name] for name in m["feature_order"]]) for k, m in models.items()}
        flags = dict(
            count=r["flags"][METHOD],
            m5=probs["old_score"] >= OLD[ML],
            m5_recut=probs["old_score"] >= checks["m5_recut"],
            refit9=probs["refit_score"] >= checks["refit9"],
            extended=probs["extended_score"] >= checks["extended"],
            m6=r["flags"][ML],
        )
        flags["union"] = flags["count"] or flags["m6"]
        if flags["count"] != (w.failure_count >= 9) or flags["union"] != (key in cases):
            raise ValueError("Routing does not match flags")
        if flags["union"] and (cases[key]["lane"] == "priority") != flags["m6"]:
            raise ValueError("Priority mismatch")
        # Independently call the evidence rule on all windows for the controls.
        # A counterfactual attribution stays outside the live packet.
        m = map_t1110(w)
        if key in cases and cases[key]["mapping"] != m:
            raise ValueError("Attribution differs from deployed mapper")
        out.append(
            dict(
                run=w.run_id,
                source=w.source_id,
                start=r["start_utc"],
                failures=w.failure_count,
                reason=m["reason_code"],
                technique=m["technique_id"] or "",
                new_score=r["scores"][ML],
                **probs,
                **{k: int(v) for k, v in flags.items()},
            )
        )
    return out


def summarize(arm, rows, report):
    rates = {m: summary(rows, m) for m in METHOD_NAMES}
    changes = paired(rows)
    groups = []
    for field in ("case", "retry_group"):
        for case in sorted({r[field] for r in rows if r[field]}):
            cohort = [r for r in rows if r[field] == case]
            for m in METHOD_NAMES:
                met = summary(cohort, m)
                if met["recall"] is None:
                    met["meets_recall_target"] = None
                if met["fpr"] is None:
                    met["meets_fpr_target"] = None
                groups.append({"arm": arm, "group": field, "name": case, "method": m, **met})
    mapping = {m: attribution(rows, m) for m in ("count", "m5", "m6", "union")}
    diagnostics = {key: reliability(rows, key) for key in ("old_score", "new_score")}
    report.update(metrics=rates, paired=changes, mapping=mapping, reliability=diagnostics)
    return groups


def example(w, r, kind, record):
    return dict(
        kind=kind,
        observation=r,
        events=[
            {
                "id": e.event_id,
                "time": e.timestamp.isoformat(),
                "account": e.account_id,
                "outcome": e.outcome,
                "reason": e.failure_reason,
            }
            for e in w.events
        ],
        evidence=map_t1110(w),
        contributions=record,
    )


def run_arm(arm, path, d, seen):
    data = export(arm, path)
    if {f.name for f in data.iterdir()} != {"scenario-splits.csv", "events.csv"}:
        raise ValueError("Answers or unexpected input present")
    windows = read_input(data)
    if len(windows) != 10000:
        raise ValueError("Unexpected cohort size")
    source_seed = stream_seed(arm, "test")
    current = dict(
        run={w.run_id for w in windows},
        source={w.source_id for w in windows},
        event={e.event_id for w in windows for e in w.events},
        account={e.account_id for w in windows for e in w.events},
    )
    for k, v in current.items():
        if any(
            not key.startswith(
                ("r" if k == "run" else "e" if k == "event" else "s") + str(source_seed) + "-"
            )
            for key in v
        ):
            raise ValueError("Identity crosses namespaces")
        if seen[k] & v:
            raise ValueError("Evaluation identity collision")
        seen[k].update(v)
    packet = assemble(windows)
    # Validate RC joins and dispatch before the test answer key is read.
    dispatch = routes(packet)
    if worklist(dispatch, [])["outstanding"] != packet["summary"]["priority_cases"]:
        raise ValueError("Operational workload does not match detector output")
    rows = scores(windows, packet, d)
    prejoin = digest(encode(rows).encode())
    # Only now open the answer key in the parent directory.
    labels = references(path, "test", windows)
    for w, r in zip(windows, rows, strict=True):
        ref = labels[w.key]
        r.update(
            arm=arm,
            case=ref.case,
            truth=int(ref.label == "suspicious"),
            suff=ref.sufficiency,
            reference=ref.technique,
            retry_group=retry_group(w) if ref.case == "retry" else "",
        )
    if sum(r["truth"] for r in rows) != 2000:
        raise ValueError("Label distribution mismatch")
    example_cases = []
    if arm == "retry_heavy":
        examples = {
            "retry_corrected": lambda r: r["case"] == "retry" and r["m5"] and not r["m6"],
            "retry_persists": lambda r: r["case"] == "retry" and r["m6"] and r["m5"],
            "benign_proposal": lambda r: r["m6"] and not r["truth"] and r["technique"],
            "lost_detection": lambda r: r["truth"] and r["m5"] and not r["m6"],
            "recovered_detection": lambda r: r["truth"] and r["m6"] and not r["m5"],
            "evidence_gap": lambda r: r["truth"] and r["m6"] and r["suff"] == "insufficient",
            "supported": lambda r: r["truth"] and r["m6"] and r["technique"],
            "missed_by_both": lambda r: r["truth"] and not r["m6"] and not r["m5"],
        }
        from workflow import explain_score

        chosen = set()
        for kind, match in examples.items():
            for w, r, raw in zip(windows, rows, packet["windows"], strict=True):
                if r["run"] not in chosen and match(r):
                    example_cases.append(
                        example(w, r, kind, explain_score([raw["features"][f] for f in FEATURES]))
                    )
                    chosen.add(r["run"])
                    break
    report = dict(
        schedule=SEEDS[arm],
        event_seed=source_seed,
        key_counts={k: len(v) for k, v in current.items()},
        input_sha256={
            f.name: sha(f)
            for f in [data / "events.csv", data / "scenario-splits.csv", path / "labels-test.csv"]
        },
        prejoin_sha256=prejoin,
        summary=packet["summary"],
    )
    groups = summarize(arm, rows, report)
    counts = report["metrics"]["m6"]
    print(
        f"{arm:15s} FP {counts['fp']:3d} TP {counts['tp']:4d} FPR {counts['fpr']:.4%} Recall {counts['recall']:.3%} retry {counts['retry_fp']} / {counts['retry_count']}",
        flush=True,
    )
    return rows, report, groups, example_cases


def evaluate(dest):
    d = validate_lock()
    dest.mkdir(parents=True, exist_ok=True)
    reports = {}
    all_groups = []
    all_examples = []
    seen = {k: set() for k in ("run", "event", "account", "source")}
    with (dest / "windows.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        for arm in ARMS:
            with TemporaryDirectory() as tmp:
                rows, rep, groups, examples = run_arm(arm, Path(tmp), d, seen)
            writer.writerows(rows)
            reports[arm] = rep
            all_groups.extend(groups)
            all_examples.extend(examples)
    write_json(dest / "results.json", reports)
    write_json(dest / "examples.json", all_examples)
    write_json(dest / "historical.json", replay())
    write_csv(
        dest / "metrics.csv",
        [dict(arm=k, method=m, **v) for k, rep in reports.items() for m, v in rep["metrics"].items()],
    )
    write_csv(dest / "scenarios.csv", all_groups)
    write_csv(
        dest / "mapping.csv",
        [
            dict(arm=k, method=m, **{a: b for a, b in v.items() if a != "reasons"})
            for k, rep in reports.items()
            for m, v in rep["mapping"].items()
        ],
    )
    write_csv(
        dest / "paired.csv",
        [
            dict(
                arm=k,
                measure=name,
                denominator=item["n"],
                removed=item["removed"],
                added=item["added"],
                old_pct=item["old"]["pct"],
                new_pct=item["new"]["pct"],
                delta_pp=item["delta"]["pct"],
                lo=item["delta"]["lo"],
                hi=item["delta"]["hi"],
            )
            for k, rep in reports.items()
            for name, item in rep["paired"].items()
        ],
    )
    write_csv(
        dest / "calibration.csv",
        [
            dict(candidate=key, cohort=a, **met)
            for key, values in d["calibration"].items()
            for a, met in list(values.items())
            + (
                [("permuted_copy", d["perturbed_calibration"][key])]
                if key in d["perturbed_calibration"]
                else []
            )
        ],
    )
    return reports


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=ROOT / "build" / "experiment")
    args = ap.parse_args()
    if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        ap.error("Use a fresh output directory to preserve earlier evidence")
    evaluate(args.out)
