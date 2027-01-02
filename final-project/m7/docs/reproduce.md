# Reproduction guide

All commands below start in `final-project/m7`. Use CPython 3.12 on macOS, Linux or Windows. The normal application and all evaluation replays use the standard library. Use a UTF-8 terminal. The verifier opens temporary loopback ports. No network service is required.

## Rebuild and verify

```sh
python3 -B -S verify.py
python3 -B -S verify.py --full
```

The full run checks the release inventory and detector lock, runs the tests, reconstructs workload by route and published classification metrics from the 40,000 per-window decisions, regenerates the exercise and demo, generates all four primary cohorts from scratch and compares their files byte for byte. It then reruns eight additional detection samples. Timing and browser screenshots are outside the byte comparison. All replays use temporary directories. The summary log is [here](../evidence/verification.txt).

To retain a new set of result files locally, run `python3 experiment.py --out build/my-trial`. Use a fresh output directory. Run `python3 replicate.py` for the additional seeds. To inspect a newly generated batch, run the following snippet from the same folder. Choose a fresh path.

```sh
python3 -c "from pathlib import Path; from samples import export; export('retry_heavy', Path('build/inspection'))"
python3 run.py scan --data build/inspection/unlabeled --out build/inspection-output
```

The manifest and events are in `unlabeled`. The label key is in its parent, outside the input path. Keep answer files away from reviewers. Use `python3 run.py serve --data build/inspection/unlabeled --port 0` to inspect the batch. Generating a standalone HTML view for the entire batch can consume substantial memory. Use the bundled small example for a classroom demo.

## Refit the models if needed

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-refit.txt
.venv/bin/python verify.py --refit
```

On Windows substitute `py -3.12` and `.venv\Scripts\python.exe`. Installation requires access to a compatible package source. `fit.py` uses scikit-learn standardization, L2 logistic regression, C = 1, lbfgs, a maximum of 2,000 iterations and tolerance 1e-8. Fitting is single-threaded. The deployed scorer uses an eight-decimal stable sigmoid and inclusive thresholds. The refit verifier allows 2e-5 relative or absolute variation in coefficients and scaler parameters and 1e-6 absolute variation in the threshold to accommodate numerical libraries. It also reports whether both files match exactly. For a persistent copy, use `.venv/bin/python fit.py` and inspect `build/refit/`. The application always uses the locked export. A digest mismatch stops verification.

## Optional browser checks and timing

```sh
.venv/bin/python -m pip install playwright==1.62.0
.venv/bin/python -m playwright install chromium
.venv/bin/python tests/browser_check.py
.venv/bin/python tests/blind_browser.py
.venv/bin/python tests/results_browser.py
python3 benchmark.py
```

Use `--chromium /path/to/chromium` with any browser script to select an existing binary. The recorded runs used Chromium 149.0.7827.0. Timing measures 100 successive batches of 100 already-windowed inputs after five warm-up batches. It includes feature calculation, scoring, mapping, deduplication and packet creation. It excludes service startup, human review, web rendering and database writes. The CSV and window creation time is measured separately. The original measurement was taken on a shared Linux x86-64 host, CPython 3.12.16. Performance is machine-dependent.

## Evidence and troubleshooting

- `metrics.csv` and `scenarios.csv` store fractions in [0,1]. Empty ratios or target flags mean no relevant denominator. `paired.csv` reports percentages and percentage-point differences. The 95% intervals are approximate, conditional on the simulator.
- `windows.csv` includes both quiet and flagged observations. The recipe calculates a possible mapping for every window to compare alternative detectors. A technique in this evaluation table is visible in the operational console only if the window is flagged. Use the appropriate method column to restrict any attribution analysis. `examples.json` uses the same convention.
- The application takes `events.csv` and `scenario-splits.csv` only. It rejects unexpected fields, repeated IDs, ambiguous time zones and non-test runs. Source and timestamp define a five-minute UTC interval with an excluded right endpoint. Data originate from one source per run. The built-in examples contain fictional identifiers.
- `python3 run.py scan --data examples/invalid --out build/recovery` must exit 2 on the duplicate row without creating a partial bundle. Recover with `python3 run.py scan --out build/recovery`. If an existing destination contains different files, choose a fresh path. Do not overwrite evidence.
- The server binds to 127.0.0.1. If a port is busy use `--port 0`. Use `--db build/another.sqlite` for a separate review session. A stale tab receives HTTP 409 and must reload before saving. Export the latest record after a refresh. The local console uses reviewer aliases and is intended for one trusted machine. A checksum protects against accidental inconsistency. It cannot authenticate reviewers or prevent privileged changes.
- Keep `build/`, raw review exports and databases out of Git. The published demo decisions are explicitly scripted. No scripts read personal accounts or send data elsewhere.
