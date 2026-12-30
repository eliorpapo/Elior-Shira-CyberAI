# M6 · Testing and evaluation

**Suspicious login detection and evidence-based MITRE ATT&CK mapping**  
Shira Rivlin and Elior Papo · Group 11 · Holon Institute of Technology  
AI in Cybersecurity based on NVIDIA Morpheus · Type 2 · Due 17 January 2027

[Evaluation report](M6-Testing-and-Evaluation.pdf) · [Results explorer](M6-Results.html) · [Protocol](docs/protocol.md) · [Raw metrics](evidence/measures/metrics.csv) · [Verification log](evidence/verification.txt)

## Response to the M5 review

On the same 10,000 new retry-heavy windows, M6 raised **262 false alerts**, down from **497** with M5. Recall was **95.05%** compared with **94.40%**. The model flagged 254 of 1,600 legitimate retries, down from 380. Across four additional retry-heavy seeds M6 averaged 94.34% recall and 3.18% overall FPR. M5 averaged 95.05% recall and 6.07% FPR on those repeats. The reduction in false alerts came with a small average loss in sensitivity.

| Held-out mix | M5 overall FPR | M6 overall FPR | M5 recall | M6 recall | M6 false alerts on retries only |
|---|---:|---:|---:|---:|---:|
| Standard | 3.8625% | 1.8250% | 95.05% | 93.45% | 132 / 800 |
| Twice as many retries | 6.2125% | 3.2750% | 94.40% | 95.05% | 254 / 1,600 |
| Interleaved retry outcomes | 12.3250% | 4.8250% | 94.80% | 94.85% | 377 / 1,600 |
| More sparse suspicious activity | 3.5375% | 1.6625% | 87.55% | 86.05% | 122 / 800 |

The 5% FPR target concerns **all benign windows**. The retry subset has a much higher error rate. In the retry-heavy sample, it fell from 23.750% to 15.875%. All four priority-queue point estimates meet the original goals of FPR ≤ 5% and recall ≥ 80%. The 95% interval for the interleaved FPR reaches 5.25%. Pooling count-only alerts with the priority queue misses the FPR goal in every mix. The report keeps these results separate.

## Reproduce on a clean machine

Use CPython 3.12 with its standard SQLite module. Extract the archive first. From the repository root on macOS or Linux, run the following commands. Windows users can substitute `py -3.12` for `python3`.

```sh
cd final-project/m6
python3 verify.py
python3 verify.py --full
```

The first command inside the folder runs 91 automated tests, verifies the locked inputs, independently counts 40,000 archived decisions and regenerates the exercise and demo. The full run also reconstructs M5’s historical stress set, the four primary sets and eight additional samples. Allow a few minutes. Expect `VERIFIED | FULL`. Neither command uses the network, pip, a GPU or neighboring milestone folders. The test suite uses temporary loopback ports.

From this point, run commands inside `final-project/m6`. See [Reproduction details](docs/reproduce.md) for the optional training, browser checks, timing measurement, file formats and error recovery.

## Demonstrate in class

1. Open [M6-Results.html](M6-Results.html) locally. Compare M5 with M6 on the identical retry-heavy records. Switch to the sparse mix to see the remaining weakness. Download HTML files before viewing. GitHub displays their source.
2. Run `python3 run.py demo`. Reopen [the reference replay](evidence/demo/review.html) or `build/demo/review.html`. Expect 56 fictional log events, eight five-minute windows, four alerts and three distinct cases. These old examples exercise integration only.
3. Run `python3 run.py serve` and open [the local console](http://127.0.0.1:8765/). Choose `--port 0` for an available port. For source 00009 the model flags the window, but a missing failure reason blocks attribution. For 00011 inspect the evidence before accepting. For 00074 consider a legitimate explanation. Save a reason and reload. Stop the server with Ctrl+C. View the [saved demo decisions](evidence/demo/decisions.jsonl) separately from live entries.
4. For an independent review, give the reviewer **only** [the 24-case exercise](study/M6-Analyst-Review.html). It hides labels and source metadata. Follow [the review protocol](docs/oversight.md). Export before closing the tab. Real responses stay private. The shipped scoring fixtures are automated checks.

## Evidence index

| Question | Evidence |
|---|---|
| Can the original 509 false positives be reproduced? | [M5 reconstruction](evidence/measures/historical.json) and [code](historical.py) |
| Did we separate fitting, calibration and testing? | [Frozen protocol](docs/protocol.md), [splits and candidate results](models/development.json), [all calibration rows](evidence/measures/calibration.csv) |
| Which features and thresholds were used? | [Features](signals.py), [fitting](fit.py), [deployed export](models/model.json), [lock](models/lock.json) |
| Can every confusion matrix be recounted? | [40,000 window decisions](evidence/measures/windows.csv), [28 aggregate rows](evidence/measures/metrics.csv), [336 subgroup rows](evidence/measures/scenarios.csv) |
| Are the changes stable? | [Paired uncertainty intervals](evidence/measures/paired.csv), [eight extra seeds](evidence/replication.csv) |
| Where does the model fail? | [Window examples with log records](evidence/measures/examples.json) and [interpretation](docs/findings.md) |
| Does attribution use source records independently? | [Mapping outcomes](evidence/measures/mapping.csv), [all counts, confidence intervals and reliability bins](evidence/measures/results.json) |
| Can the analyst verify and challenge? | [Review process](docs/oversight.md), [automated controls](evidence/oversight-controls.json), [console checks](evidence/live-browser.txt), [exercise checks](evidence/exercise-browser.txt), [results explorer checks](evidence/explorer-browser.txt) |
| How do we reproduce the full run? | [Verifier](verify.py), [refit log](evidence/refit.txt), [training log](evidence/fit-log.txt), [model refit](docs/reproduce.md), [timing](evidence/benchmark.json) |

**Scope.** All events are simulated. No external accounts or credentials are used. Only T1110 at the parent-technique level is considered. No enforcement action is taken. The frozen components come from the [approved M5 tree](https://github.com/eliorpapo/Elior-Shira-CyberAI/tree/b767423052ed13d16bffb75fba366049ac9ef20d/final-project/m5). File identities are listed in [provenance.json](provenance.json). The earlier milestones remain unchanged.

**Responsibilities.** Elior Papo leads dataset construction, modeling and quantitative evaluation. Shira Rivlin leads evidence assessment, analyst review and oversight evaluation. Both are responsible for interpreting the results, reproducing the workflow and explaining its limits.
