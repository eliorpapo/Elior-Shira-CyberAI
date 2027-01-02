# Instructor feedback and release review

**Group 11 · Shira Rivlin and Elior Papo · Instructor Andrei Kojukhov**  
M6 approved, 98/100. This file records the team's response to the feedback supplied with the approvals. The M7 candidate is ready for review. No M7 approval, grade or instructor response has been recorded.

## M7 acceptance evidence

| Course milestone item | Where to inspect | Acceptance check |
|---|---|---|
| Code freeze candidate | [Release notes](release.md), [manifest](../release-manifest.json) | `python3 release.py` checks the candidate against its inventory. |
| Draft report | [Final report draft](../M7-Final-Report-Draft.pdf) | Problem, architecture, experiment, results, demonstration, human oversight, limitations and next steps. |
| Documentation | [Quick start](../README.md), [demo](demo.md), [reproduction guide](reproduce.md) | An independent reviewer can inspect offline evidence and make local decisions. |
| Reproducibility check | [Full replay](../evidence/verification.txt), [refit](../evidence/refit.txt), [live browser](../evidence/live-browser.txt) | Reconstruct recorded metrics, regenerate the cohorts and reopen persisted reviews. |
| Instructor feedback | Prior feedback below and the three questions for review | Earlier feedback implemented. M7 feedback is pending the instructor's review of RC1. |

## Response to M6

1. **Prepare a final system candidate.** RC1 contains the scoring pipeline, local review service, example inputs, expected results, configuration and tests. It preserves the M6 detector. The M7 inventory guards the wider application.
2. **Demonstrate the complete workflow.** The [guided replay](../evidence/demo/review.html) follows five scripted actions. The [live run](demo.md) covers CSV ingestion, scoring, event inspection, escalation, review, persistence and export. The [browser test](../tests/browser_check.py) restarts the service with the same database.
3. **Make human intervention distinct from monitoring.** [Routing](../routing.py) separates review, passive monitoring and no alert. Requests for evidence remain open. The ledger refuses a direct disposition on a monitored case. The [workload audit](../evidence/routes.csv) preserves both detector counts and the overlap, including windows that received no alert.

## Continuity with earlier reviews

| Instructor concern | Implementation retained or extended |
|---|---|
| M1 and M2 · data, baseline, split integrity and evaluation | [Protocol](protocol.md), [simulator](../samples.py), [protected model](../models/lock.json) and [all-window evidence](../evidence/measures/windows.csv). |
| M2 · five-minute boundaries and explicit evidence | [Pipeline tests](../tests/test_pipeline.py) and [routing tests](../tests/test_routing.py). A success at the upper boundary enters a new window. |
| M3 · compare logistic regression with the baseline, track false alarms, preserve unique alert IDs | [Metrics](../evidence/measures/metrics.csv) and [window joins](../workflow.py). The retry-heavy overlap contains 1,056 windows with two distinct detector IDs. |
| M4 · follow up on the earlier 5.1875% false positive rate | M5 used a calibration alternative. M6 compared that frozen M5 policy on new cohorts. The M4 figure and subsequent stress tests used different data. |
| M5 · reduce false positives on repeated legitimate attempts without hiding lost recall | [Paired comparison](../evidence/measures/paired.csv) and [repeat seeds](../evidence/replication.csv). In the primary retry-heavy sample, all false positives fell from 497 to 262. Retry-only false positives fell from 380 to 254. |
| Meta-AI · verify evidence, challenge recommendations and explain decisions | [Review rules](../review.py), [oversight protocol](oversight.md) and [independent exercise](../study/M6-Analyst-Review.html). Scripted control checks are distinguished from human measurements. |

## Questions for Andrei before M8

1. Does the separation between mandatory review and count-only monitoring make the expected action clear, including when an analyst escalates a case?
2. Does the live demonstration with a restart and an exported history provide sufficient evidence of human oversight?
3. For the final presentation, should we emphasize the interleaved FPR uncertainty or the remaining misses in sparse activity?

When feedback arrives, record the date, decision, affected file or test and disposition in the M8 change log. Keep this RC1 snapshot intact. The target dates in the course schedule are 24 January 2027 for M7 and 31 January 2027 for M8.
