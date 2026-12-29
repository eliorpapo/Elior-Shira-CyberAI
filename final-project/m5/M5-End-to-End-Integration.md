# M5 · From authentication logs to a recorded analyst decision

**Elior Papo and Shira Rivlin · Group 11 · HIT**  
AI in Cybersecurity based on NVIDIA Morpheus · Type 2 integrated project  
Prepared 29 December 2026 · Milestone due 10 January 2027

[Run instructions](README.md) · [PDF](M5-End-to-End-Integration.pdf) · [Evaluation protocol](docs/protocol.md) · [Raw metrics](evidence/metrics.csv)

## 1. What the system delivers

The workflow takes fictional authentication events and ends with a review that can be retrieved after a restart. In the supplied example, 56 records form eight windows. The frozen logistic model flags three and the count rule flags one of those three. Four alert IDs therefore lead to three review cases and five quiet windows. The mapper proposes T1110 twice and withholds it once. The review script demonstrates acceptance, a challenge and a pending evidence request. All three decisions have a rationale and checked evidence. These examples illustrate software behavior. They cannot establish how accurately a person would review these cases.

```mermaid
flowchart TD
    A["Two input CSVs"] --> B["Validate records and group by five-minute UTC window"]
    B --> C["Frozen logistic model"]
    B --> D["Failure count"]
    C --> E["Keep detector decisions and alert IDs"]
    D --> E
    E --> F["Map each alert from source evidence"]
    F --> G["Model flag goes to priority review"]
    F --> H["Count-only flag goes to comparison"]
    G --> I["Analyst checks records and explains decision"]
    H --> I
    I --> J["Append revision in SQLite and export history"]
```

Each source belongs to one scenario run within an interval. A window includes its start and excludes its end. Each alert ID carries the method, run, source and UTC start. [The workflow](workflow.py) uses escaped fields, checks that event references stay within the alert, and combines overlapping alerts only if their evidence decisions match. The two detector outputs remain independently measurable.

The [M4 source revision](https://github.com/eliorpapo/Elior-Shira-CyberAI/tree/721a3afc23c156f5cb46be54d91d59d8b9594ba1/final-project/m4) supplies five Python files, two demo CSVs and the model export. The standalone M5 folder retains the original bytes. The training scaler, weights, intercept and score rounding remain fixed. The logistic explanation is additive in log-odds. Each term equals the model coefficient times the standardized feature. The UI displays all nine terms, including the failure rate, failure count and timing information. These are associations with the simulator labels. They do not prove intent.

## 2. Response to M4 instructor feedback

On 27 December the instructor approved M4 and requested follow-up on an FPR of 5.1875% against the 5% goal. The test set allowed 80 false alerts. The primary model raised 83, including 52 legitimate retries. A calibration constraint controls performance on calibration data and cannot guarantee a test-set rate.

M5 adopts the alternative already recorded in [M4 section 5](https://github.com/eliorpapo/Elior-Shira-CyberAI/blob/721a3afc23c156f5cb46be54d91d59d8b9594ba1/final-project/m4/M4-AI-Integration.md#5-sensitivity-and-development-history). The 4% calibration budget produced a logistic cutoff of **0.28734624** and a count cutoff of **9**. The logistic cutoff is a score on the classifier scale. The operational target remains **FPR ≤ 5%** with **recall ≥ 80%**. All comparisons are inclusive. We score first and read reference labels afterward. There is no M5 model fitting or threshold search.

### Same 2,000 test windows, including 1,600 benign and 400 suspicious

| Policy | TP | FP | TN | FN | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 count ≥ 8 | 250 | 67 | 1,533 | 150 | 78.86% | 62.50% | 69.74% | 4.1875% |
| M4 logistic ≥ 0.18123528 | 382 | 83 | 1,517 | 18 | 82.15% | 95.50% | 88.32% | 5.1875% |
| M5 count ≥ 9 | 199 | 58 | 1,542 | 201 | 77.43% | 49.75% | 60.58% | 3.6250% |
| **M5 logistic ≥ 0.28734624** | **376** | **66** | **1,534** | **24** | **85.07%** | **94.00%** | **89.31%** | **4.1250%** |

The stricter model removed 17 false alerts at the cost of six additional missed suspicious windows. It met both targets on the historical test set. Since these results informed adoption, this replay is historical evidence. A separate check below tests the final decision on fresh records.

### How the traffic mix affects performance

| Sample | Benign / suspicious | M4 logistic FPR | M5 logistic FPR | M5 recall | M5 false alerts |
|---|---:|---:|---:|---:|---:|
| Historical M4 test | 1,600 / 400 | 5.1875% | 4.1250% | 94.00% | 66 |
| December replay | 8,000 / 2,000 | 5.0500% | 3.5125% | 94.80% | 281 |
| New M5 sample | 8,000 / 2,000 | 5.7750% | 3.8000% | 94.70% | 304 |
| More retries | 8,000 / 2,000 | 8.6375% | **6.3625%** | 94.45% | 509 |

The last sample raised legitimate retries from 16% to 32% of focal cases and reduced routine cases by 16 percentage points. It used a different seed. Retries contributed 400 of 509 false alerts, compared with 208 of 304 in the ordinary new sample. The stress run exceeded the allowance by 109. The classifier cannot reliably separate an unsuccessful legitimate retry from a suspicious attempt in every five-minute window. We retained this failure and left the cutoff unchanged.

FPR = FP / (FP + TN). Recall = TP / (TP + FN). Precision = TP / (TP + FP). F1 = 2TP / (2TP + FP + FN). TP and TN are correct positive and negative decisions. FP means a benign window was flagged. FN means a suspicious window was missed. A window is counted once per detector. The combined queue counts each distinct flagged window once. No reviewer decision enters a metric.

## 3. Why the count-only lane is separate

On the new M5 sample, combining both detectors raised the queue FPR from 3.8000% to 7.5250%. It added 298 benign windows and no detections. After observing that comparison, we routed model alerts to the default queue and preserved count-only cases in a separate filter. This was a routing decision after inspection. We then exercised the complete route on another synthetic sample, seed 20270112, with no reference files in the input directory.

| Confirmation view | TP | FP | TN | FN | Recall | FPR |
|---|---:|---:|---:|---:|---:|---:|
| Priority model | 1,881 | 281 | 7,719 | 119 | 94.05% | 3.5125% |
| Count detector, including overlaps | 1,066 | 305 | 7,695 | 934 | 53.30% | 3.8125% |
| All flagged windows | 1,882 | 553 | 7,447 | 118 | 94.10% | 6.9125% |

The final [confirmation](evidence/confirmation.json) used 66,843 events from 5,000 runs. The 3,533 detector alerts became 2,162 priority cases and 273 count-only cases. The latter contained one additional true detection and 272 false alerts. Reviewing every case would exceed the false positive target. Reviewers can still inspect the additional detection. An isolated [count-only example](evidence/comparison/cases.jsonl) shows why 13 failures with service errors warrant a different response.

## 4. Traceable evidence and Meta-AI

The mapper receives window records only. The endpoint, interface and stored record keep detection and attribution separate. For a T1110 hypothesis the mapper requires at least three explicit invalid-credential failures without a competing lock, service error, unknown reason or later success on the same sole affected account. Uncertainty preserves the alert and cites the relevant records.

| Example source suffix | Model score | Source evidence | Scripted review |
|---|---:|---|---|
| 00011 | 0.92074818 | Six invalid-credential failures across three accounts, events 139–144 | Accept the proposal for further investigation |
| 00074 | 0.41831199 | A single account has three failures in 10.228 seconds, events 926–928 | Challenge the proposal because an ordinary retry is plausible |
| 00009 | 0.99592595 | Thirteen failures include event 121 with no recorded failure reason | Request the missing record. T1110 remains withheld. |

Event numbers above abbreviate the IDs in the [original log](examples/events.csv). The default reviewer sees no ground-truth field. On the new M5 sample the mapper withheld the technique in all 510 flagged ML cases whose reference evidence was insufficient. Yet 194 of 1,578 proposals involved benign windows. The synthetic annotation rule shares assumptions with the mapper. A proposal requires scrutiny even when its supporting records are complete.

The reviewer checks cited rows and supplies a decision and rationale. Acceptance requires every cited row. A challenge or evidence request requires at least one. [SQLite history](review.py) preserves the alert IDs, scores, original mapping, full evidence snapshot, checked rows, UTC decision time and previous revision checksum. A request remains open. Each tab submits the revision it saw. A stale write receives a conflict response. The [scripted history](evidence/demo/decisions.jsonl) has exactly one accepted proposal, one rejection and one evidence request. These are demonstration outcomes. No human performance score is assigned.

## 5. Verification, limitations and next step

The [47 automated checks](evidence/verification.txt) cover input contracts, five-minute boundaries, order invariance, feature explanations, mapping, traceability, decision validity, concurrent writes, persistence and local HTTP behavior. Two fresh CLI runs reproduced all eight reference artifacts byte for byte. A duplicate event produced exit code 2 and no output. Valid input then succeeded at the same destination. [Browser automation](evidence/browser.txt) exercised 18 checks including a real process restart, revision conflict, export and four viewport widths. The [failure guide](docs/operations.md) records recovery steps.

The system is a local teaching prototype with a frozen synthetic model and one mapping technique. Replaying the same simulator does not establish generalization to a new organization. The stricter policy still missed 119 suspicious windows in the final confirmation. Human evidence verification, well-founded challenges and reasoning quality remain to be measured. M6 should use new label-hidden cases, evaluate those outcomes separately and investigate legitimate retries without tuning on the samples in this report.

[Reproduction instructions](README.md) · [Verification code](verify.py) · [Model provenance](provenance.json) · [Replay source](followup.py) · [Final confirmation source](confirmation.py)
