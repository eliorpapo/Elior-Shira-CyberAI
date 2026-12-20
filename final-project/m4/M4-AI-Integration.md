# M4 · Suspicious login detection and evidence-based ATT&CK mapping

**Shira Rivlin and Elior Papo** · Group 11 · AI in Cybersecurity based on NVIDIA Morpheus · 3 January 2027

[Run instructions](README.md) · [Report PDF](M4-AI-Integration.pdf) · [Machine-readable results](outputs/results.json) · [Verification record](verification.txt)

## 1. Decision and scope

A count rule treats every unsuccessful sign-in alike. We tested whether logistic regression can detect more suspicious windows while keeping false alerts within the M1 limit. Each method flags a **source in a five-minute window**. All metrics use windows as the unit of analysis, consistent with M2.

The primary model found **132 more suspicious windows** than the count rule, at the cost of 16 additional false alerts. Recall reached 95.50%. Its false positive rate (FPR) of 5.1875% exceeded the 5% target by three alerts. We recommend validating the tighter alternative in M5 before adoption. The primary result remains the comparison specified in M2.

## 2. Design and data

We retained the approved [M3 implementation](https://github.com/eliorpapo/Elior-Shira-CyberAI/blob/46d0df2da1ca5f6bbc1a0dc9d810419d09d9581b/final-project/m3/baseline.py) for parsing, UTC windowing, count calibration and evidence rules. The portable [M3 core](m3_core.py) contains those functions. M4 supplies a common alert interface and a separate mapping output. The original milestone remains unchanged.

The [generator](generate_data.py) creates offline, fictional log records. Each scenario run has an independent source and two adjacent windows, one background window and one focal case in random order. Focal cases are routine sign-ins (24%), retries (16%), outages (12%), locks (8%), repeated invalid credentials (26%), incomplete or conflicting evidence (10%) and weaker suspicious activity (4%). The last three categories carry a suspicious reference label. The simulated cause sets the label before either detector runs. Evidence sufficiency is annotated separately from the visible records.

For the final dataset we used seed `20270103` for run allocation and the next integer for event draws. Within each category we allocated whole runs to training, calibration and testing in a 60/20/20 ratio before creating windows. Each partition contains both classes. No real identities, credentials or external log services were involved.

| Partition | Runs | Records | Windows | Benign | Suspicious |
|---|---:|---:|---:|---:|---:|
| Train | 3,000 | 40,338 | 6,000 | 4,800 | 1,200 |
| Calibration | 1,000 | 13,499 | 2,000 | 1,600 | 400 |
| Test | 1,000 | 13,140 | 2,000 | 1,600 | 400 |
| Total | 5,000 | 66,977 | 10,000 | 8,000 | 2,000 |

We normalize timestamps to UTC. Each nonempty interval includes its start and excludes its end. A record at 10:05 UTC enters the next interval. Duplicate event IDs, unknown or repeated run assignments, conflicting ownership of a physical source/time window, and wrong or missing reference rows fail validation. The [manifest](data/scenario-splits.csv) connects each complete run to one partition.

## 3. Training and calibration

Both methods consume the same sorted windows. The baseline counts failures and alerts at or above its calibrated integer cutoff. The ML path fits a standard scaler and an L2-regularized scikit-learn logistic regression on training windows alone. We used LBFGS, C = 1, tolerance 1e−8, and at most 2,000 iterations. The positive class is suspicious. The model exports its means, scales, weights and intercept in [model.json](outputs/model.json). The sigmoid output is a ranking score. Its real-world probability calibration has not been established.

| Numerical feature | Measurement |
|---|---|
| Failure count and rate | Unsuccessful events and their share of all events |
| Distinct accounts | Number of accounts with any outcome |
| Timing | First-to-last span, mean consecutive gap and population standard deviation of gaps in seconds. Singletons use zero. |
| Service or lock fraction | Share of failures with a logged service error or account lock, zero if there are no failures |
| Multiple failed accounts | One if failures affect more than one account |
| Last attempt success | One if every event at the final timestamp is successful |

No raw identifier, case name, reference, mapping decision or partition is a model feature. The last three rows supplement the planned count, rate, account and timing features. The service and lock signals come directly from observed events.

Each detector maximizes calibration recall under a 5% calibration FPR cap. Ties favor fewer false positives. The M3 rule then uses the lowest equivalent positive integer. The ML sweep groups equal scores at eight decimals and uses the observed score as an inclusive cutoff. A cutoff above all scores permits zero alerts. A 4% cap was also defined for the sensitivity analysis before inspecting the final test results. The pipeline freezes both primary cutoffs before scoring the test set. It reads test references only after creating the alerts and evidence decisions.

| Method | Primary threshold | Calibration recall | Calibration FPR |
|---|---:|---:|---:|
| Failure count | 8 | 62.00% | 4.375% |
| Logistic regression | 0.18123528 | 96.50% | 5.000% |

[Threshold sweep](outputs/operating_points.csv) · [Calibration scores](outputs/calibration_scores.csv)

## 4. Held-out comparison

| Method | Alerts | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|
| Failure count | 317 | 78.86% | 62.50% | 69.74% | 4.1875% |
| Logistic regression | 465 | 82.15% | 95.50% | 88.32% | 5.1875% |

### Confusion matrices

Rows are the reference class. Columns under each method are its decision.

| Actual class | Count alert | Count silent | ML alert | ML silent |
|---|---:|---:|---:|---:|
| Suspicious | 250 TP | 150 FN | 382 TP | 18 FN |
| Benign | 67 FP | 1,533 TN | 83 FP | 1,517 TN |

Precision = TP / (TP + FP). Recall = TP / (TP + FN). F1 = 2TP / (2TP + FP + FN). FPR = FP / (FP + TN). Undefined values appear as JSON null. The M1 targets are recall ≥ 80% and FPR ≤ 5%.

The detectors agreed on 248 true alerts and both missed 16 suspicious windows. The model found 134 suspicious windows missed by the count rule and missed two the count rule found. Of its 18 misses, ten came from the 40 weaker suspicious windows. Both methods flagged eight benign windows in common.

| False alerts by benign case | Count | ML |
|---|---:|---:|
| Outage | 67 | 11 |
| Retry | 0 | 52 |
| Lock | 0 | 14 |
| Background and routine | 0 | 6 |

The model reduced outage alerts substantially, but legitimate retries accounted for 52 of its 83 false alarms. A user who stops after several errors can resemble the positive class. The test budget allowed 80 false alerts. The model produced 83, so neither primary method met both goals.

[All paired predictions](outputs/test_predictions.csv) · [Counts by case](outputs/by_case.csv)

## 5. Sensitivity and development history

With the tighter 4% calibration rule, the same fitted model used threshold **0.28734624**. Test results were 376 TP, 24 FN, 66 FP and 1,534 TN. Recall was **94.00%**, FPR **4.125%**, precision 85.07% and F1 89.31%. This removed 17 false alerts and lost six true alerts relative to the primary model. The count rule at the same tighter cap used nine failures and produced 49.75% recall and 3.625% FPR.

We reran generation, training, calibration and evaluation on five additional seeds with the same case mix. Each row below summarizes the main run and the five repeats with equal weight. All 24 combinations are in [sensitivity.csv](outputs/sensitivity.csv).

| Calibration cap | Method | Mean recall | Mean FPR | Runs meeting both M1 goals |
|---|---|---:|---:|---:|
| 5% | Count | 64.96% | 4.41% | 0 of 6 |
| 5% | Logistic regression | 95.96% | 4.55% | 4 of 6 |
| 4% | Count | 55.17% | 3.67% | 0 of 6 |
| 4% | Logistic regression | 94.96% | 3.85% | 6 of 6 |

The earlier [development pilot](development/results.json) used 2,500 runs and seed `20261220`. Its seven-feature model identified 195 of 200 positive windows but flagged 37 benign retries. It also missed both suspicious windows in the [M3 replay](development/m3_replay.csv). We added the last two features, widened the timing distribution and introduced ambiguous benign observations. We then generated the new 5,000-run benchmark with separate IDs. These changes occurred together, so the study cannot attribute the difference to one feature.

The [eight original M3 windows](outputs/m3_replay.csv) serve as a regression example. The original count cutoff of four triggered two true and three false alerts. The M4 count cutoff of eight triggered no alerts. The revised ML model found both suspicious windows and flagged none of the six benign ones. This small example informed development and is excluded from the main test results.

## 6. Evidence and analyst review

A stable alert key joins method, scenario run, source and UTC window start. Fields are escaped individually to prevent delimiter collisions. Each of the **782 distinct alerts** links to exactly one decision in a separate file. A single physical window can produce an alert from each method. Repeating the same window under the same detector preserves its logical ID.

[MITRE ATT&CK T1110](https://attack.mitre.org/techniques/T1110/) describes brute force. The M3 mapper proposes it for at least three explicit invalid-credential failures, provided there is no competing service or lock reason, unknown reason or later success on the same sole affected account. Abstention includes a reason and the relevant event IDs. Scores and labels never enter the mapper.

| Mapping measure on flagged windows | Count | ML |
|---|---:|---:|
| T1110 proposals / alerts | 172 / 317 | 320 / 465 |
| Abstentions | 145 | 145 |
| Withheld where reference evidence was insufficient | 78 / 78 | 105 / 105 |
| Technique matches among proposals with a technique reference | 172 / 172 | 277 / 277 |
| Proposals on benign windows | 0 | 43 |

The agreement metric excludes benign cases with no reference technique. The 43 benign proposals are therefore important. Only one technique is in scope and the synthetic annotation policy parallels the mapper. The high agreement does not demonstrate independent attribution accuracy.

In run `r20270103-00009` the ML score is 0.99592595. Event `e20270103-0000121` lacks a reason, so the mapper withholds T1110. In `r20270103-00074` three explicit failures support a proposal even though the synthetic case is a legitimate retry. A reviewer should challenge that recommendation. [Four worked cases](outputs/review_examples.json) include the original records, scores, reference labels and decisions.

## 7. Limits and next milestone

Generator assumptions, repeated templates, artificially fixed class balance and reliance on available failure reasons restrict generalization. A fresh seed changes records within this simulator. It does not represent a new organization. Recheck with a shifted mix of benign traffic and an untouched evaluation set before choosing a deployment threshold.

M5 should connect these records to an analyst workflow that preserves each recommendation and stores acceptance, rejection or a request for evidence with the analyst’s reason and timestamp. M6 should evaluate evidence verification, challenges and decision quality separately from detection. This milestone measures offline detection and evidence mapping. No human review study has been conducted.
