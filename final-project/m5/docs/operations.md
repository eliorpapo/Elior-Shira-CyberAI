# Reproduction and failure guide

Run commands from `final-project/m5`. Keep the complete folder together. Use a UTF-8 console and CPython 3.12 with SQLite. The full verifier is independent of the browser. It opens ephemeral loopback ports to exercise the actual HTTP handler.

## Clean-room check

```sh
python3.12 -m venv --without-pip .venv
.venv/bin/python -B -S run.py demo
.venv/bin/python -B -S verify.py --full
```

The two flags disable bytecode writes and third-party site packages. No activation or package installation is needed. On Windows use `py -3.12 -m venv --without-pip .venv` and `.venv\Scripts\python.exe`. A fresh build should match [the eight demo artifacts](../evidence/demo/). The verifier runs two independent copies, checks an identical rerun, validates the count-only example and reconstructs the metrics table. Actual live timestamps and database bytes vary. Fixed scripted timestamps make the demo replay deterministic.

## Input contract

Use synthetic or explicitly authorized, sanitized records only. The review tool deliberately accepts an **evaluation batch**. Keep future training and calibration data outside this directory. Neither inference nor the UI reads a label file. The exercise uses the supplied simulated records exclusively.

| File | Required header and semantics |
|---|---|
| `events.csv` | `event_id,scenario_run_id,timestamp,source_id,account_id,outcome,failure_reason`. Unique event IDs, explicit UTC offset or Z, and success or failure. Successful events must have an empty reason. |
| `scenario-splits.csv` | `scenario_run_id,partition`. Exactly one assignment per run, all marked `test`. No orphan runs or events. |

CSV must use UTF-8 with one header, no extra columns and printable identifiers of at most 128 characters. The known failure codes are `invalid_credentials`, `service_error` and `account_locked`. An empty or unknown failure reason preserves the record and prevents attribution. Two different runs cannot own the same physical source and five-minute UTC interval. A record exactly at 10:05:00 belongs in the next interval. The input order does not determine the result.

## Failure and recovery cases

| Condition | Observable response | Recovery |
|---|---|---|
| Invalid input, missing run, duplicate ID, inconsistent outcome or missing timezone | Exit 2 with a diagnostic. No partial result is published. | Check the reported record or header and rerun with valid input. |
| Model or frozen code differs from the manifest | Startup stops before inference. | Restore the exact packaged files. Keep older outputs separate. |
| No flags | Successful scan with zero cases and an empty queue | Inspect the scores for quiet windows. |
| Missing evidence | Alert retained, no technique, cited reason gap, acceptance unavailable | Request the missing evidence or explain a challenge. |
| Unknown case, invalid action, missing reason or foreign event | HTTP 400 without inserting a row | Inspect a cited event and provide a valid decision. |
| Two browser tabs edit the same case | First save commits. Second save returns HTTP 409. | Reload, read the saved revision and submit an intentional revision. |
| Wrong session, host or origin | HTTP 403 | Use the printed loopback address. Refresh after restarting. |
| Empty or oversized request, wrong content type | HTTP 413 or 415 | Send only the small JSON decision from this dashboard. |
| Database unavailable | Failed save returns HTTP 500. A corrupt history prevents normal loading. | Preserve the database, check storage, then reopen a known good copy. After connection loss, check saved history before retrying. |
| Output path contains different files | Exit 2. Previous contents are preserved. | Choose a new output path. |

## Decision and storage boundaries

The server accepts the batch, window, expected revision, alias, action, checked event IDs and reason. It looks up the actual case and creates the timestamp itself. A reviewer must select at least one cited event. Acceptance requires all citations and a proposed technique. A reason must contain 12–1,000 printable characters after trimming. These checks establish an auditable record, not the quality of the reasoning.

SQLite serializes competing writes with `BEGIN IMMEDIATE`. The ledger records the prior revision digest, original decision inputs and a checksum. Update and delete triggers prevent accidental changes through the application. The verifier checks the current batch against the stored snapshots before use. An input, model or policy change creates a different batch identity. The digest is a consistency check. A local administrator who controls the database and code could rewrite them. Aliases are self-declared. This teaching tool is intended for a trusted local machine, with no remote authentication, encrypted storage or multi-user deployment.

The live export contains the records loaded in the current tab plus its own new saves. Refresh before export to include other tabs. The checkboxes are reviewer attestations. They do not prove that an analyst examined an event. The live console shows alert evidence without disclosing a simulated ground truth. Source material and scripts remain available to anyone with filesystem access.

## Optional browser automation

This separate test is the only component that uses Playwright. Use an isolated environment with network access for installation, or an existing Playwright setup with a local Chromium binary.

```sh
python3.12 -m venv .browser
.browser/bin/python -m pip install playwright==1.62.0
.browser/bin/python -m playwright install chromium
.browser/bin/python tests/browser_check.py --screenshots build/screens
```

To choose an installed browser, add `--chromium /absolute/path/to/chromium`. The recorded run used Chromium 149.0.7827.0 via that option. It starts an ephemeral server and a temporary database. It exercises all three actions, a missing citation, stale tabs, revisions, export, restart, search, replay and four viewport widths. It never accesses the persistent review file. See [the transcript](../evidence/browser.txt) and the actual [live](../evidence/screens/live.png), [challenge](../evidence/screens/challenge.png) and [evidence gap](../evidence/screens/gap.png) screenshots.

## Boundaries for M6

Use new cases for human evaluation and keep reference files away from reviewers. Define how to rate evidence verification, appropriate challenges, reasoning quality and escalation before collecting responses. Keep requests pending until genuinely new information arrives. The local prototype records requests and revisions. It cannot acquire new evidence from external systems or merge different batches automatically.
