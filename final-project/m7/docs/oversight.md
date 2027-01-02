# Human oversight and challenge protocol

## What was evaluated

The integrated console and the independent exercise answer different questions. The console preserves the actual alert, original attribution and evidence chain alongside every saved revision. The exercise records a first judgment before the participant sees a suggestion. It permits intentional test errors in the exercise only. The operational mapper is unchanged.

The main review application uses real SQLite writes with scripted inputs during verification. Open [five scripted actions](../evidence/demo/decisions.jsonl). The tests cover accepting a proposal after checking every cited record, challenging an attribution, requesting evidence, blocking stale submissions, escalating from monitoring, retaining open requests and retrieving a prior decision on restart. The [browser log](../evidence/live-browser.txt) records 35 checks. The separate [exercise log](../evidence/exercise-browser.txt) records 16 checks with browser-generated input across all 24 cases.

These are software observations. The released exercise contains no reviewer answers. Human verification rates, challenge rates and reasoning quality cannot be estimated from these scripts.

## Run a label-hidden session

1. Give each willing reviewer only [M6-Analyst-Review.html](../study/M6-Analyst-Review.html), opened locally on their own computer. Do not share this page, the report, the code or the key beforehand. Use a clean tab per reviewer. Agree on anonymized reporting before collection.
2. Read the evidence standard in the exercise. Ask the reviewer to inspect the events and check the rows used. Each screen shows one source in a five-minute window. New aliases replace account IDs. Times are relative to the first event. The exercise omits scores, dataset labels, scenario names, source identifiers, dates, seeds and the scoring key.
3. Enter a first judgment, reveal the suggestion, then provide a final judgment with checked records and a reason. The browser warns that some suggestions can be unreliable. Do not coach a particular answer. Record any prior familiarity with these examples.
4. Export before closing. The offline page keeps decisions in memory until download. It does not send data or retain data on refresh. Keep raw responses private and never include names, account details or credentials. A partial export is allowed. Record missing answers and report denominators.
5. Run `python3 oversight.py --score /path/to/decisions.json` locally. Keep the [separate key](../evidence/review-key.json) away from reviewers. If multiple people participate, report each person separately. They see the same cases. Their responses are not independent test windows.

## Sampling and scoring

The pool uses an independent stream of 500 runs and 1,000 windows. From priority alerts we select six supported cases, six benign retries that received a proposal, six evidence gaps and six negative controls using deterministic shuffling. The controls replace a withheld recommendation with a T1110 suggestion in the exercise. They leave the raw events, actual mapper and detector metrics intact. The key preserves the original decisions and event aliases. This is a balanced diagnostic exercise, so its case mix cannot estimate production accuracy.

| Measure | Numerator | Denominator |
|---|---|---|
| Evidence selection | Reviews selecting all original citations | Completed reviews |
| Explicit challenge | Controls explicitly challenged | Completed controls |
| Challenge with evidence | Challenged controls selecting an original gap citation | Completed controls |
| Deferral | Controls with an evidence request | Completed controls |
| Reconsideration | Reviews that changed after seeing a suggestion | Completed reviews |
| Reason recorded | Reviews with a valid written rationale | Completed reviews |

The scorer rejects duplicate case IDs, unknown event numbers, absent decisions, empty rationales and mismatched exercise versions. Missing denominators produce null. An evidence request can be prudent and is reported separately. A checked box establishes a selection only. The initial and final choices share a case, so a change does not prove that a suggestion caused the change. The exercise is label-hidden in the interface. It cannot prevent a participant with access to local source files from inspecting the key.

### Assess reasons manually

Have two people independently score each rationale, without showing the simulated cause. Give one point for citing a specific relevant event, one for explaining why it supports or weakens the suggestion, and one for addressing an alternative, limitation or appropriate next check. Retain both scores, record agreement and explain any reconciled score. Report the score distribution out of three alongside the proportion earning all three points. A long answer alone earns no points. A reviewer can reasonably challenge a plausible proposal. Ground truth about intent is unavailable from a real alert.

### Controlled validation of the scorer

[The checks](../evidence/oversight-controls.json) use responses generated with access to the key. Changing one challenge to acceptance reduces the challenge count from 6/6 to 5/6. Dropping expected citations in one additional record changes complete evidence selection from 24/24 to 23/24. A separate browser script always requests evidence after an initial challenge and returns zero final challenges on the six probes. No script receives a reasoning quality score. The samples test the measurement code and are excluded from any human analysis.
