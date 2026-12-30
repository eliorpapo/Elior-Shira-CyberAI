# Evaluation protocol and decision log

The course goals remain recall ≥ 80% and an overall false positive rate (FPR) ≤ 5%. The instructor asked for fewer false alerts on legitimate retries while retaining high detection. We track an additional engineering benchmark of roughly 94% recall and a paired comparison with the fixed M5 detector. A point difference does not establish equivalence. Assess both the numerator and denominator for retries separately. Results describe synthetic windows.

## Before testing

1. Reproduce M5's known diagnostic sample at seed 20270111. Use it only to diagnose the previous error. Exclude it from M6 fitting, calibration, evaluation and review.
2. Keep the original simulator, M5 model and evidence mapper. Define two independent cohorts. In each, assign 25,000 runs to 15,000 training, 5,000 calibration and 5,000 test runs using the existing stratified schedule. A run includes one background and one focal window in random order. Each source, account and event namespace belongs to one stream. Fit on pooled training rows only.
3. In development we examined nine-feature and expanded logistic regressions. We tried the M2 5% calibration allowance, a 4% buffer, then retry caps of 15%, 17.5% and 20%. We also tested reordering the outcomes of training retries to reduce dependence on the simulator's success-last convention. We inspected calibration results while designing these alternatives. This phase was exploratory.
4. For selection, use the middle retry cap, 17.5%, with the 4% overall buffer in each calibration cohort. Sweep scores from high to low, moving equal scores together. Take the lowest feasible inclusive cutoff, maximizing recall for the two fixed constraints. Apply the same rule to the count detector and to each fitted alternative. Screen out candidates exceeding 4.5% FPR on a shuffled copy of the retry-heavy calibration set. Choose the eligible logistic candidate with highest minimum recall across the two unmodified calibration sets. The perturbed calibration copy is a sensitivity check, never an independent sample.
5. Fix the model, features, thresholds, mapping and routing before creating test observations. The original M5 cutoff remains 0.28734624. Keep count-only windows for inspection. Measure the union separately. No filtering by label, mapping or reviewer decision. No test-driven adjustment, even on failure.

## Independent test runs

| Set | Schedule seed | Event stream | Focal change |
|---|---:|---:|---|
| Standard | 611000 | 611012 | M5 proportions, 16% retries |
| Retry heavy | 622000 | 622012 | 32% retries, routine share reduced to 8% |
| Interleaved | 633000 | 633012 | Same mix as retry heavy, shuffle each retry's outcomes with RNG 633112 |
| Sparse | 644000 | 644012 | Standard mix with subtle cases raised from 4% to 16%, repeated reduced to 14% |
| Review exercise | 655000 | 655012 | Separate 500-run pool, excluded from metrics |

Training and calibration event streams add 10 and 11 to the two primary schedule seeds. The transformation stream adds another 100. In each evaluation-only set we generate only its test stratum. The review schedule has 2,500 planned runs, all other schedules 25,000. No development stream is reused. Equal absolute timestamps across independent fictional sources do not join them. The focal mixes preserve 40% suspicious focal windows and hence 20% suspicious windows overall. Each arm uses a different seed, so comparisons across arms are descriptive.

## Checks and interpretation

Use the deployed CSV loader on an input directory with only events and the split manifest. Build model scores and mapping evidence before opening the separate key. Keep every test window in the denominator. For each arm report the count rule, M5 as approved, M5 with a new cutoff, a nine-feature refit, the unaugmented expanded model, the selected M6 model and the union with count alerts. The last two comparison models isolate representation and the cost of robustness. Report mapping coverage, agreement among labeled proposals, proposals on benign windows and withholding when evidence is incomplete.

Each test set has fixed label counts within focal strata. Compute paired M6 minus M5 changes in percentage points, retaining both windows of each run. Within each stratum estimate variance of the total as the number of runs times the sample variance of run-level differences. Add the stratum variances and divide by the squared fixed denominator. Approximate pointwise 95% intervals use 1.96 standard errors. They condition on the simulator, fixed stratum sizes and trained model. No multiple-comparison correction or real-world guarantee is implied. For empty denominators, leave the ratio blank. Use identical methods for absolute rates. Report score reliability separately with ten equal-width bins and the Brier score.

The oversight exercise hides scenario identifiers and ground truth. Measure whether cited records can be checked, unsupported suggestions challenged, reasons stored and decisions retrieved. Separate software test outcomes from genuine reviewer observations. Do not infer analyst skill from generated decisions.


## Frozen specification

The selected 30-feature logistic regression uses the original 60,000 training windows plus two copies of 7,200 transformed retry rows. Duplicating the same transformed row is weighting. It adds no independent windows. The inclusive operating threshold is 0.11258893. The comparison count threshold is 9. These settings precede materialization of all four evaluation streams. The M5 example remains a regression fixture and is excluded from estimates.
