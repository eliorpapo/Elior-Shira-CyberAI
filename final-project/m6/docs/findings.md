# Interpretation and model card

## What improved

The instructor asked whether ordinary users who retry a login could receive fewer alerts without a large loss of detection. We used the approved M5 rule as the comparator and passed each new batch to both methods. The stress replay from M5 is a historical reference. It contained 509 false positives among 8,000 benign windows, of which 400 were retries. The remaining 109 came from outages (55), background activity (30), locks (21) and routine activity (3). A new seed changes the exact counts.

On the new retry-heavy test there were 1,600 legitimate retry windows. Their false alerts fell by **126**, from 380 to 254. Other benign false alerts fell by **109**, from 117 to 8. The 235 net reduction therefore comes partly from better handling of other traffic. Relative to M5 this represents 47.28% fewer total false alerts and 33.16% fewer false alerts in retries. A 3.275% overall FPR does not mean the retry-only error rate is below 5%.

| Legitimate retry records in the new stress set | Windows | M5 false positives | M6 false positives |
|---|---:|---:|---:|
| One failed account, no success | 262 | 229 | 183 |
| One failed account, at least one success | 1,110 | 0 | 0 |
| Multiple failed accounts, no success | 56 | 56 | 56 |
| Multiple failed accounts, at least one success | 172 | 95 | 15 |

The hardest subset remains unresolved. Both models flagged all 56 legitimate multi-account windows without success. The simulator can produce indistinguishable causes. More context would be necessary to dismiss these confidently.

## Which changes matter

The model predicts whether a five-minute source window merits review. The first nine features retain the M5 contract. We added 21 observed features covering order of outcomes, timing between failures, number and concentration of failed accounts, outcome and reason composition, and nonlinear failure-count terms. Piecewise terms above three and seven failures can assign different slopes to different volumes. These breakpoints, and especially the simulator's upper bound on legitimate retry counts, limit transferability. A feature may be a strong correlate of the synthetic scenario without being a reliable indicator in an organization. Raw IDs, run numbers, labels and mapper outputs never enter the feature vector.

We trained standardized logistic regressions using pooled training data. The simulator normally places successes at the end of legitimate retry sequences. To check dependence on that convention, we used a deterministic shuffled-outcome copy of each training retry and varied its weight. The selected model gives each transformed copy weight two by including it twice. The 74,400 training rows contain 60,000 original windows and 14,400 additional rows derived from 7,200 training retries. The scaler is also fitted on those weighted rows. Calibration uses the original distributions and a separate transformed copy for stress screening. See [all calibration operating points](../evidence/measures/calibration.csv) and [the fixed design](protocol.md).

| Method in the new retry-heavy set | FPR | Recall | Interpretation |
|---|---:|---:|---|
| Count ≥ 9 | 3.6375% | 52.80% | Few retries exceed the count threshold. Too many suspicious cases are missed. |
| M5 as approved | 6.2125% | 94.40% | Original operating point |
| M5 with a stricter cutoff | 3.7625% | 89.90% | Cost of changing the threshold alone |
| Refit with just the nine M5 features | 4.0750% | 90.85% | Same development data and calibration constraints |
| 30 features with original training rows | 3.3750% | 97.15% | Strong on this mix. Its FPR rises to 14.65% with interleaved outcomes. |
| Selected 30-feature M6 model | 3.2750% | 95.05% | FPR is 4.825% on the interleaved test. |
| M6 plus every count flag | 6.9125% | 95.05% | All 291 additional count-only cases were benign. |

The unaugmented model scored well on ordinary data but failed the perturbed calibration screen at 14.2375% FPR. That result excluded it before testing. Each comparator has a separate calibrated threshold, so these are comparisons between complete policies. The effect cannot be attributed to one feature. M6's lower numerical cutoff reflects a different fitted score distribution.

## Paired evidence

For the retry-heavy test, M6 dropped 261 previous false positives and introduced 26 new ones. The FPR change was −2.9375 percentage points with an approximate 95% interval from −3.34 to −2.53. The retry-only change was −7.875 points with an interval from −9.42 to −6.33. M6 recovered 66 suspicious windows and lost 53, a net 13. The recall change of +0.65 points has an interval from −0.40 to +1.70, so the data do not establish a recall improvement. On the standard test recall fell by 1.60 points, with an interval from −2.64 to −0.56. The sparse shift exposed an additional limitation. Only 550 of 800 subtle suspicious windows were detected. These 250 misses explain most of the 279 false negatives there.

After seeing the primary results, we ran four additional paired seeds per main mix without changing the selected policy. The [additional runs](../evidence/replication.csv) are reported separately. Each uses the original M5 generator and pools its partitions strictly for scoring. Across 32,000 benign and 8,000 suspicious windows per mix, M6 reduced standard false positives from 1,202 to 544 while detecting 53 fewer suspicious windows. In retry-heavy traffic it reduced false positives from 1,941 to 1,018 while detecting 57 fewer suspicious windows. False alerts on legitimate retries alone fell from 1,497 to 977 out of 6,400. The evidence supports a substantial reduction in false alarms with a modest average cost in detection.

## Evidence, claims and limits

The mapper considers explicit invalid-credential failures and competing explanations. On the retry-heavy test, 1,604 of 2,163 M6 alerts received a T1110 hypothesis. All 1,371 proposals with a reference technique matched, but another 233 concerned benign windows. Attribution was withheld on all 530 suspicious alerts with insufficient evidence, plus 29 benign windows. This evaluation has only one technique, the annotation rule shares assumptions with the mapper and proposals on benign windows have no reference technique. The 100% conditional agreement does not imply perfect threat identification.

[Selected source records](../evidence/measures/examples.json) are the first distinct runs satisfying each stated example condition. In run 00215, seven failures on one account over about 172 seconds scored just under the M6 threshold. Run 01083 shows the opposite cost, a suspicious three-failure pattern also fell below the threshold. In 00110, six invalid-credential failures across two accounts supported an investigation even though the underlying cause was benign. In 00062, a very high detector score coexisted with an unknown failure reason on event 91, correctly preventing a technique proposal. The counterfactual mapper in the audit table is evaluated for all rows, including quiet windows. Live proposals are only produced for flags.

The Brier score is mean squared error between a numerical score and its binary outcome. Expected calibration error (ECE) is the weighted absolute difference between average score and observed positive fraction in each bin. On the retry-heavy set the Brier score improved from 0.0363 to 0.0229, but ten-bin ECE moved from 0.0129 to 0.0157. Both worsened on the sparse mix. The score is suitable for ranking within this exercise. It is not a verified probability of compromise. Findings are conditional on simulated class balance, synthetic timing and reason codes, and the fixed five-minute boundary.

For M7 preserve this version for reproducibility, keep the count-only comparison separate, and investigate the sparse misses, the 56 unresolved retries and the uncertainty near the interleaved 5% boundary. Any future detector change needs independent validation. Do not use reviewer decisions as ground truth without separate adjudication.
