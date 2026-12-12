# M1 — Scope and Kickoff

| Item | Details |
|---|---|
| **Project** | Suspicious Login Detection and Evidence-Based MITRE ATT&CK Mapping |
| **Course** | AI in Cybersecurity based on NVIDIA Morpheus |
| **Team** | Shira Rivlin and Elior Papo |
| **Project category** | Type 2 — Integrated Project |
| **Milestone due** | 6 December 2026 |
| **Approval** | Andrei Kojukhov approved the project topic and M1 on 7 December 2026. |

## Project scope and use case

A security analyst reviews authentication logs for suspicious login activity. The proposed system applies a machine-learning model to identify suspicious patterns, such as repeated login failures. For a flagged event, the system shows the relevant log entries and proposes a MITRE ATT&CK technique when the evidence supports a mapping. The analyst can use those entries to assess the proposal.

## Team roles

| Team member | Responsibility |
|---|---|
| **Elior Papo** | Prepare the data, develop the detection model, and evaluate its performance. |
| **Shira Rivlin** | Develop the evidence-based ATT&CK mapping, validate the mappings, and prepare the demonstration. |
| **Both** | Write the report and make sure each team member can explain the full workflow. |

## Success criteria

- Detect at least **80% of labeled suspicious events** in a held-out test set.
- Keep the **false positive rate at or below 5%** among labeled benign events in the same set.
- Evaluate ATT&CK mapping separately by measuring agreement between proposed mappings and the reference labels.

## Repository plan

The shared repository is already in place. The team will document the project scope and setup in the README and track work through GitHub Issues. [Elior-Shira-CyberAI](https://github.com/eliorpapo/Elior-Shira-CyberAI)
