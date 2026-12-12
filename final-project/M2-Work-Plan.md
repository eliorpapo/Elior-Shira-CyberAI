# M2 — Architecture and Data Plan

| Item | Details |
|---|---|
| **Project** | Suspicious Login Detection and Evidence-Based MITRE ATT&CK Mapping |
| **Course** | AI in Cybersecurity based on NVIDIA Morpheus |
| **Team** | Shira Rivlin and Elior Papo |
| **Milestone due** | 13 December 2026 |
| **Project category** | Type 2 — Integrated Project |

## Scope

The prototype will identify suspicious authentication activity, map supported findings to MITRE ATT&CK, and give a security analyst the log evidence needed to review each recommendation. The initial mapping scope is **T1110 — Brute Force**, at the parent-technique level. M2 specifies the design, data, threat model, and evaluation plan. The milestone schedule below sets out when the implementation, demonstration, and evaluation results are due. [MITRE ATT&CK T1110](https://attack.mitre.org/techniques/T1110/)

## 1. Data sources and test scenarios

### Data source and schema

The primary source will be **synthetic authentication logs** generated as CSV files. Each record will contain an event ID, timestamp, simulated source ID, simulated account ID, and outcome. A failure reason will be included when available. If the team adds logs from an authorized source, it will document the source, permission, and labeling method and report those results separately.

The unit of analysis will be a **single source ID in a fixed, non-overlapping five-minute window**. Each window will have a reference label for detection, and cases relevant to ATT&CK mapping will also carry a reference technique and an evidence-sufficiency label. The detector will receive only observable features derived from the logs. Scenario IDs, reference labels, and raw identifiers used to join records will be kept out of model features.

### Test scenarios

| Scenario | Observable evidence | Expected review outcome |
|---|---|---|
| Routine sign-in activity | Mostly successful sign-ins and occasional login errors | Benign reference label |
| Legitimate user error or service disruption | Repeated failures from a legitimate user or a shared outage affecting several accounts | Benign reference label. These cases test whether frequent failures lead to false alerts. |
| Suspected credential guessing with supporting evidence | Related records show repeated invalid-credential outcomes in a shared time window | Suspicious reference label. Propose T1110 where the linked records support it. |
| Suspicious pattern with incomplete or conflicting evidence | A window contains repeated failures, but the reasons are missing or some records point to a service disruption | The detector may alert. The mapping reports insufficient evidence when the available records cannot support a technique proposal. |

Different scenario runs will vary event counts, timing, and background activity so that benign and suspicious cases can overlap in observable features. Window labels will come from the scenario design. Evidence-sufficiency labels will describe what an analyst can determine from the available records, even when the scenario's underlying cause is known.

## 2. Threat model

| Element | Project scope |
|---|---|
| **Assets** | User accounts and access to an authenticated service |
| **Threat** | Attempts to gain unauthorized access through repeated credential guessing |
| **Observation point** | The detector reads authentication events recorded by the service, including outcomes, timestamps, and failure reasons when available. |
| **Competing explanations** | Repeated failures can also come from legitimate typing errors, shared infrastructure, or a service disruption. |
| **Evidence and uncertainty** | A technique proposal requires traceable log evidence. Missing reasons, contradictory records, or plausible benign explanations trigger an insufficient-evidence outcome when the evidence cannot support a mapping. |
| **Coverage** | The prototype covers online authentication activity visible in the available logs. A supported mapping remains an analyst recommendation. |

## 3. Architecture and component interfaces

```mermaid
flowchart TD
    Logs["Authentication logs"] --> Prep["Validation, windows, and features"]
    Prep --> Detect["Baseline and ML detector"]
    Detect -->|"Flagged window"| Map["Evidence-based ATT&CK mapping"]
    Map -->|"Evidence supports mapping"| Propose["T1110 proposal and evidence"]
    Map -->|"Evidence is insufficient"| Abstain["Insufficient evidence and reason"]
    Propose --> Review["Analyst review and decision record"]
    Abstain --> Review
```

Both detection methods consume the same feature windows. During evaluation, their outputs are compared independently. The evidence mapper and analyst review consume the alert format below.

| Interface | Data passed |
|---|---|
| **Feature window → detector** | Window ID, time range, computed features, and references to source records |
| **Detector → ATT&CK mapper** | Alert ID, window ID, time range, detection method, score, threshold, and references to available log records |
| **Mapper → analyst review** | Mapping status, proposed technique when supported, IDs of the records used as evidence, concise rationale, and any material evidence gaps |
| **Analyst review → decision record** | Alert ID, decision, analyst rationale, and decision time. The original recommendation is preserved alongside the decision. |

## 4. Detection methods and evaluation plan

### Baseline and proposed model

| Method | Planned implementation |
|---|---|
| **Baseline** | Count failed sign-ins in each window and flag windows at or above a threshold selected on the calibration set. |
| **ML model** | Train logistic regression in Python using scikit-learn. Initial features include failure count, failure rate, distinct account count, and timing summaries within the window. Select the alert threshold on the calibration set. |

### Training, calibration, and testing

| Partition | Planned share | Purpose |
|---|---:|---|
| **Training** | 60% | Fit preprocessing and the ML model. |
| **Calibration** | 20% | Choose the alert threshold for each method. Aim for the highest recall that meets the 5% false positive rate target. If the only qualifying operating point produces zero alerts, report that result and the recall–false-positive trade-off on the calibration set. |
| **Held-out test** | 20% | Apply the fixed configuration and evaluate both methods on the same windows. |

The split will be assigned by **complete scenario run** before building windows. All records from the same run will stay together, and each partition will include benign and suspicious activity. The team will record the split seed and the scenario and class counts. If performance falls short of the M1 targets on the test set, the report will show the observed result and its limitations.

### What will be reported

| Area | Planned evidence |
|---|---|
| **Detection** | Report precision, recall, F1, false positive rate, and a confusion matrix for each method. The M1 targets are **at least 80% recall** on suspicious windows and **at most 5% false positives** among benign windows. |
| **ATT&CK mapping** | Report agreement with the reference technique among proposals where a reference label is available, the share of reviewed alerts that receive a technique proposal, and how often the mapper withholds a proposal when evidence is insufficient. Include counts and review incorrect mappings and abstentions. |
| **Human oversight** | Review cases with supported, contested, and insufficient evidence. Verify that an analyst can open the cited records, record a decision with a reason, and retrieve the saved decision. |
| **Limitations and reproducibility** | Record data-generation settings, split and threshold settings, and the evaluation command. Explain how synthetic scenarios and the single-technique scope limit the conclusions. |

Precision is the share of flagged windows that are truly suspicious. Recall is the share of suspicious windows that the method flags. F1 combines precision and recall. The false positive rate is the share of benign windows that are flagged. The confusion matrix will show the counts behind these measures.

## 5. Meta-AI and analyst review

The review step shows the detection score, the proposed ATT&CK technique or insufficient-evidence status, the rationale, and links to the underlying log records. The analyst can **accept**, **reject**, or **request more evidence** and save a reason. The demonstration will show an accepted proposal, a challenged proposal, and a case in which the available logs leave the mapping uncertain.

## 6. Responsibilities and repository

| Owner | Work |
|---|---|
| **Elior Papo** | Prepare the data and splits, implement the baseline and ML detector, and measure detection performance. |
| **Shira Rivlin** | Define evidence and uncertainty rules, implement ATT&CK mapping and analyst review, and prepare the demonstration. |
| **Both** | Agree on the log and alert interfaces, review the end-to-end behavior, write the report, and be prepared to explain every component. |

For M2, place the approved M1 record and this plan in the repository's `docs/` directory and link them from the README. Track implementation and testing tasks in GitHub Issues. [Elior-Shira-CyberAI](https://github.com/eliorpapo/Elior-Shira-CyberAI)

## 7. Milestone schedule

| Milestone | Target date | Expected output |
|---|---|---|
| **M1 — Scope and Kickoff** | 6 December 2026 | Approved topic, roles, use case, success criteria, and repository plan |
| **M2 — Architecture and Data** | 13 December 2026 | Architecture diagram, synthetic or authorized data sources, threat model, and evaluation plan |
| **M3 — Working Baseline** | 20 December 2026 | Runnable baseline or prototype, sample inputs and outputs, and setup instructions |
| **M4 — AI Integration** | 3 January 2027 | Implement the AI detection component, integrate it with the baseline workflow, and record the outputs |
| **M5 — End-to-End Integration** | 10 January 2027 | Demonstrate the full workflow, error handling, and a reproducible run |
| **M6 — Testing and Evaluation** | 17 January 2027 | Test benign and suspicious scenarios. Report metrics, evidence, limitations, and human oversight. |
| **M7 — Release Candidate** | 24 January 2027 | Candidate for code freeze, draft report, documentation, reproducibility check, and instructor feedback |
| **M8 — Final Submission** | 31 January 2027 | Final code, README, report, evaluation evidence, and demonstration materials |
