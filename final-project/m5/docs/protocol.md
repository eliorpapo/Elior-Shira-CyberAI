# Fixed evaluation protocol

Record this plan before inspecting the new samples. The purpose is to examine the 27 December follow-up and the cost of adopting M4's documented alternative. Keep the frozen export, eight-decimal rounding, inclusive comparison, UTC window builder and mapper unchanged. No training or cutoff selection occurs in M5.

| Evaluation | Seed | Focal retry share | Windows scored | Role |
|---|---:|---:|---:|---|
| M4 test | 20270103 | 16% | 2,000 | Historical reference, only the test partition |
| December replay | 20261222 | 16% | 10,000 | Reproduce the validation already seen before adoption |
| New M5 sample | 20270110 | 16% | 10,000 | Fixed-model check on new runs |
| More legitimate retries | 20270111 | 32% | 10,000 | Sensitivity to a shifted mix |

Each seed generates 5,000 runs with two windows per run. In the last sample only, move 16 percentage points from routine to legitimate retry focal cases. Preserve the 20% suspicious share. Use every window in the last three samples for evaluation only. Their generator partitions are pooled, with no training or calibration. Check run, source and event identities against earlier samples. Use no M6 data. Check the M4 test reconstruction against the committed input digests.

For each sample retain both M4 calibration policies for both methods. Use the stricter score cutoff 0.28734624 and count cutoff 9 for the M5 workflow. Keep 0.18123528 and 8 as historical controls. Evaluate each detector separately. The analyst queue is the union of their flagged windows, so also measure the union as an operational workload. Report errors, confusion counts, precision, recall, F1 and FPR. Compare recall ≥ 80% and FPR ≤ 5% using counts before rounding. Report every miss. Mapping suggestions and human decisions cannot change the detector metrics.

This is synthetic sensitivity analysis under one simulator. A scenario shift changes the mix and the random draws. No causal or deployment guarantee follows. These data are now development evidence. Reserve unseen data for M6.

## Routing decision after the comparison

The four evaluations above measured the union originally envisaged for the review queue. That union produced a 7.525% FPR on the new M5 sample, versus 3.8% for the fixed ML detector. We therefore keep every flagged window accessible, but route count-only cases to a separate comparison view. The main queue contains the previously specified logistic alerts. We do not present the union as meeting the target. This change concerns routing, with no change to scores, mapping, model or thresholds.

To check the final routing choice on different records, run a fifth replay at seed 20270112 with the ordinary M4 mix (5,000 whole runs, 10,000 windows). Reconstruct a label-free test batch, run the actual review pipeline and compare its queues with the independently counted metrics. Keep this check separate from the four preceding rows. The retry-shift concern remains open for M6.
