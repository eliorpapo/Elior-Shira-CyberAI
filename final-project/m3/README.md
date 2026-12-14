# M3 — Working Baseline

| Item | Details |
|---|---|
| Course | AI in Cybersecurity based on NVIDIA Morpheus |
| Project | Suspicious Login Detection and Evidence-Based MITRE ATT&CK Mapping |
| Team | Shira Rivlin and Elior Papo |
| Milestone due | 20 December 2026 |

A security analyst needs to know which authentication activity to review and what evidence is available. This baseline reads offline authentication logs, groups related events, and alerts on repeated failures. Each alert includes the originating record IDs and either a proposed ATT&CK technique or a reason the evidence is insufficient.

## Setup and run

Use Python 3.10 or later. The baseline uses the Python standard library. Run these commands from the repository root.

```sh
cd final-project/m3
python3 baseline.py \
  --events examples/events.csv \
  --splits examples/scenario-splits.csv \
  --calibration-labels examples/labels-calibration.csv > actual-test-alerts.json
diff -u examples/expected-test-alerts.json actual-test-alerts.json
python3 -m unittest discover -s tests -v
```

The test suite contains 28 automated tests. The `diff` command exits successfully with no output when the run matches the checked-in example. The detector writes JSON to standard output and sends input errors to standard error with a nonzero exit code. Use `--help` for options, including `--partition` and a manual `--threshold` for exploratory runs. The command above uses the held-out test partition and calibrates automatically.

## Data and interfaces

| File | Contents |
|---|---|
| [events.csv](examples/events.csv) | Synthetic authentication events with stable IDs, scenario run, timestamp, source, account, outcome, and failure reason when known |
| [scenario-splits.csv](examples/scenario-splits.csv) | Explicit partition assignment for each complete scenario run |
| [Training labels](examples/labels-train.csv), [calibration labels](examples/labels-calibration.csv), and [test labels](examples/labels-test.csv) | Reference labels for each window. The automatic threshold selection reads only the calibration labels. |
| [expected-test-alerts.json](examples/expected-test-alerts.json) | Expected run summary, calibration operating points, and alerts for the held-out sample |

The CSV headers specify the schema. Use ISO 8601 timestamps such as `2026-12-09T10:04:59.9Z` or `2026-12-09T12:04:59.9+02:00`. Include the date, hours, minutes, seconds and a zone (`Z` or `±HH:MM`). Fractional seconds are optional and may have one to six digits. Both UTC window boundaries must fall within years 1–9999. Outcomes are `success` or `failure`. The sample uses `invalid_credentials`, `service_error`, and `account_locked` as failure reasons. Leave the field blank when the reason is unavailable. Other failure-reason values leave the mapping uncertain. Window labels use `benign` or `suspicious` and recording fields for a reference technique and evidence sufficiency. All identifiers and log rows in the sample are fictional.

### From log to alert

1. **Validate inputs and resolve the split.** Each event references exactly one assigned scenario run. The pipeline rejects duplicate run assignments, duplicate event IDs, unknown runs, and any source/time window shared by different runs.
2. **Normalize and group in UTC.** The window key is a single source and the start of a fixed five-minute interval. The start is inclusive and the end is exclusive. An event at `10:04:59.999999Z` belongs to `[10:00, 10:05)`. An event at exactly `10:05:00Z` starts the next window. Input row order has no effect on bucket assignment.
3. **Score and alert.** The score is the failure count. A score equal to or above the selected threshold triggers an alert. The scoring feature comes only from the event outcomes within the window. Scenario IDs, raw IDs, and labels serve as keys or review evidence.
4. **Map the evidence.** The mapper inspects the cited events in a flagged window. The output records its decision, the reason, and the IDs of the records that informed it.

An alert includes its ID, window ID, run and source, UTC boundaries, detection method, score, threshold, and event IDs. The nested `mapping` object includes its status, technique ID or null, a reason code, a rationale, and the specific evidence IDs. These records provide the interface for the later analyst review.

### Partition and calibration choices

The fixture has six training runs, two calibration runs, and two held-out test runs. Each partition includes examples of both reference classes. Splits are assigned explicitly for this fixture, so no random seed is needed. All windows from one scenario run stay in the same partition.

Calibration selects the threshold with the highest recall while limiting false positives to **5% of benign calibration windows**. Ties go to fewer false positives, then to the lowest equivalent integer threshold. The report records the observed operating points and indicates when the selected threshold yields zero alerts. The CLI rejects labels that do not belong to an existing calibration window. The test labels are available for independent review of the sample.

### T1110 decision rule

Apply the rules in this order to a flagged window. A suggestion is a review candidate. [MITRE ATT&CK T1110 — Brute Force](https://attack.mitre.org/techniques/T1110/)

| Evidence in the flagged window | Mapping result |
|---|---|
| A service error or account lock provides a competing explanation | `insufficient_evidence` with `alternative_failure_reason` |
| At least one failure has a missing or unrecognized reason | `insufficient_evidence` with `failure_reason_unavailable` |
| Fewer than three failures explicitly record invalid credentials | `insufficient_evidence` with `too_few_invalid_credential_failures` |
| All invalid-credential failures affect one account and that account has a success after the final failure | `insufficient_evidence` with `possible_user_retry` |
| At least three explicit invalid-credential failures, with the preceding cases ruled out | `proposed` with `T1110` and the IDs of the supporting failures |

The three-record mapping rule is a conservative prototype choice independent of the calibrated alert threshold. Every mapping outcome retains its alert and evidence references for review.

## Demonstration results

The fixture contains **68 events across 10 scenario runs**. The calibration partition contains two benign windows and two suspicious windows. The selected alert threshold is **four failed logins**. The held-out sample contains eight windows and produces five alerts.

| Held-out example | Failures | Expected result |
|---|---:|---|
| Explicit invalid-credential records | 5 | Alert with proposed T1110 and five supporting record IDs |
| Failure reason missing | 4 | Alert with insufficient evidence |
| Service errors | 4 | Alert with insufficient evidence |
| Single-account failures followed by a success | 4 | Alert with insufficient evidence due to a possible user retry |
| Account lock | 4 | Alert with insufficient evidence |
| Activity around the five-minute cutover | 3 and 2 | Two windows, each below the alert threshold |
| Routine activity | 1 | Below the alert threshold |

Against the separate held-out reference labels, this example produces two true positives, three false positives, three true negatives, and zero false negatives. That is 40% precision, 100% recall, 57.1% F1, and a 50% false positive rate on the eight illustrative windows. The sample deliberately includes hard benign cases. Its false positive rate exceeds the M1 target of 5%, even though the small calibration sample meets that target. These figures document the demonstration. M6 will assess performance on a larger evaluation set.

## Milestone verification

| Requirement | Where it is demonstrated |
|---|---|
| Runnable baseline with setup instructions, sample input, and sample output | Commands and linked files above |
| Five-minute window behavior and boundary cases | `WindowTests` and the held-out cutover example |
| Scenario-level separation and protection against test-to-calibration leakage | Explicit run manifest, split validation, and tests that attempt to pass test labels or alter held-out events |
| T1110 evidence and insufficient-evidence conditions | Mapping rule table, `MappingTests`, and sample JSON |
| Automatic tests with expected results | `python3 -m unittest discover -s tests -v` and the CLI snapshot comparison |

M4 will implement and integrate the planned logistic regression detector alongside the failure-count baseline. In the later Meta-AI evaluation, measure whether reviewers can verify cited evidence, challenge a recommendation, and save a reason for their decision. The M3 alert schema carries the evidence and rationale for those tasks.

## Team responsibilities

Elior Papo leads event ingestion, windowing, split validation, and calibration. Shira Rivlin leads the mapping criteria, evidence checks, and the demonstration. Both review the alert interface and reproduce the checked-in example.
