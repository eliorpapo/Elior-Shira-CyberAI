# M4 · Login anomaly detection with logistic regression

**Shira Rivlin and Elior Papo** · AI in Cybersecurity based on NVIDIA Morpheus · Integrated project, Type 2 · 3 January 2027

[PDF report](M4-AI-Integration.pdf) · [Methods and results](M4-AI-Integration.md) · [Verification log](verification.txt) · [Four review cases](outputs/review_examples.json)

A reviewer sees two separate decisions. The detector flags a five-minute window for investigation. The evidence mapper then either suggests MITRE ATT&CK T1110 (Brute Force) or records why the logs are insufficient. An alert remains visible in both cases.

On the same 2,000 synthetic test windows, logistic regression detected **382 of 400** suspicious windows. The M3 failure-count rule detected **250**. The model also raised 16 more false alarms. Its primary false positive rate of **5.19%** exceeded the 5% goal by three windows. A secondary calibration rule reduced the rate to **4.125%** with **94% recall**. Both results are retained.

## Start here

Run commands inside `final-project/m4`. The directory is self-contained. All input is fictional. No key, GPU, external service or real login traffic is needed.

### One-minute demonstration

With Python 3.12, run the exported model and the count rule on four complete example runs. This path uses only the standard library and reads no labels.

```sh
python3 predict.py --data examples --out build/demo.json
diff -u examples/expected.json build/demo.json
```

Expected result — eight windows, five alerts across the two methods and an empty diff. Open [the expected JSON](examples/expected.json) and match `alert_id` between `alerts` and `mappings`. The high-scoring window for `r20270103-00009` has a missing failure reason. Both methods flag it and the mapper withholds T1110. The four runs were selected from the test set for demonstration and contribute no additional test observations.

### Train and verify

The reference environment uses CPython 3.12. A network connection is needed only to install packages if they are uncached. On macOS or Linux, use a fresh environment.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python pipeline.py
python verify.py --full
```

On Windows PowerShell, use `py -3.12 -m venv .venv` and `.venv\Scripts\Activate.ps1` for the first two lines. The remaining commands are the same.

`pipeline.py` fits the scaler and model, calibrates both methods, scores the held-out set, evaluates the evidence decisions and replays the old M3 fixture. It writes into `build/` by default. The saved reference outputs remain in `outputs/`.

`verify.py --full` runs 38 tests, regenerates the dataset in a temporary directory, retrains, checks the expected outputs, recalculates cutoffs and confusion matrices, verifies all evidence links, replays the pilot and repeats the sensitivity study. A successful run ends with `VERIFIED`. Use `python verify.py` for the main checks alone. These checks use rounded scores and exact decisions. Different numerical libraries may change values close to a cutoff. Check the pinned versions first if a comparison fails.

### Individual commands

| Purpose | Command |
|---|---|
| Regenerate the 5,000-run dataset | `python generate_data.py --out build/data` |
| Train on the regenerated data | `python pipeline.py --data build/data --out build/retrained` |
| Run tests alone | `python -m unittest discover -s tests -v` |
| Run the saved model on the full test partition | `python predict.py --out build/primary.json` |
| Use the secondary 4% calibration cap | `python predict.py --stricter --out build/strict.json` |
| Reproduce the development pilot | `python pipeline.py --pilot --out build/pilot` |
| Repeat both calibration rules on six datasets | `python sensitivity.py --out build` |

For a separate offline sample, supply a folder with `events.csv` and `scenario-splits.csv` using the headers in [examples](examples/). Assign each complete run to `test` and use `python predict.py --data FOLDER`. Inference requires no reference labels. Training expects all three partitions and the three reference files shown under [data](data/). Use a new output location to keep previous runs.

## Implementation and evidence

| Component | Files |
|---|---|
| Synthetic data and independent scenario splits | [Generator](generate_data.py), [manifest](data/scenario-splits.csv), [events](data/events.csv) |
| M3 functions and M4 features | [M3 core](m3_core.py), [window IDs and features](features.py) |
| Model, calibration and offline inference | [Training](train.py), [model export](outputs/model.json), [prediction](predict.py) |
| Both detectors and the evidence mapper | [Pipeline](pipeline.py), [evaluation](evaluate.py) |
| Threshold selection | [Calibration scores](outputs/calibration_scores.csv), [candidate thresholds](outputs/operating_points.csv) |
| Test metrics, disagreements and replay | [Results](outputs/results.json), [paired predictions](outputs/test_predictions.csv), [case counts](outputs/by_case.csv), [M3 replay](outputs/m3_replay.csv) |
| Separate detection and mapping records | [Alerts](outputs/alerts.jsonl), [mappings](outputs/mappings.jsonl), [examples with raw logs](outputs/review_examples.json) |
| Stability across synthetic datasets | [Sensitivity script](sensitivity.py), [24 results](outputs/sensitivity.csv) |
| Reproduction | [Tests](tests/test_m4.py), [verification](verify.py), [pinned dependencies](requirements.txt) |

The nine observable features and the calibration policy are documented in [Methods and results](M4-AI-Integration.md). The [development](development/) directory preserves the exploratory run that motivated the revised design. It is excluded from the main evaluation.

## Team responsibilities

Elior Papo leads data generation, model training, calibration and detection evaluation. Shira Rivlin leads mapping, evidence review and the demonstration. Both team members review the interfaces and should be able to reproduce the comparison and explain the limitations.
