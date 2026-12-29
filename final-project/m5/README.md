# M5 · Login detection and analyst review

**Shira Rivlin and Elior Papo** · Group 11 · Holon Institute of Technology  
AI in Cybersecurity based on NVIDIA Morpheus · Type 2 integrated project · Due 10 January 2027

[Report (PDF)](M5-End-to-End-Integration.pdf) · [Methods and findings](M5-End-to-End-Integration.md) · [All 27 comparisons](evidence/metrics.csv) · [Verification log](evidence/verification.txt) · [Browser checks](evidence/browser.txt)

A login detector flags a five-minute window. A separate mapper proposes MITRE ATT&CK T1110 (Brute Force) only when the records support it. A reviewer can check the source events, challenge the proposal or request more evidence. Each revision keeps the original evidence and recommendation.

**Response to the 27 December review.** The original model raised 83 false alerts among 1,600 benign windows. The stricter cutoff already documented in M4 raised 66 on those same windows. We made it the M5 default. In a new confirmation batch the priority queue reached **3.5125% FPR and 94.05% recall**. A separate stress sample with twice the share of legitimate retries reached **6.3625% FPR**, above the 5% goal. The [analysis](M5-End-to-End-Integration.md) retains the original result and the cost of the change.

![Analyst examining six cited events in a local browser test](evidence/screens/live.png)

## Run the complete workflow

Use **CPython 3.12** with its standard SQLite module. No packages, accounts, network access, GPU or sibling project folders are required for the application or full verifier. Extract the archive before running. From the repository root on macOS or Linux, run

```sh
cd final-project/m5
python3 run.py demo
python3 verify.py --full
```

On Windows, use `py -3.12` in place of `python3`. The demo consumes two CSV files, performs inference, builds evidence, writes three **scripted** decisions to a temporary SQLite database, reopens it and exports the records. Expect 56 events, 8 windows, 4 alerts and 3 priority cases. The verifier ends with `VERIFIED | FULL`. It regenerates five synthetic samples, including the original M4 test partition. For the faster check, use `python3 verify.py`.

To inspect the results without running Python, download the folder and open [evidence/demo/review.html](evidence/demo/review.html) in a browser. GitHub displays the source of HTML files. The offline view supports search, evidence inspection and history export. The live application supports saving new decisions.

## Try an analyst decision

```sh
python3 run.py serve
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/) on the **same computer**. If that port is busy, use `python3 run.py serve --port 0` and follow the address printed in the terminal. Stop with Ctrl+C. The server listens on loopback only. It serves the in-memory batch and provides no file browser.

1. Select the source ending in **00011**. Expand **Why this score?** and **Trace**. Check the six cited events. Enter a reviewer alias, select **Accept proposal** and use your own rationale. An acceptance endorses further investigation. It does not establish compromise.
2. Select **00074**. Three failures on one account can also indicate a typo. Check the cited events, choose **Challenge / reject** and explain why the evidence may be ambiguous.
3. Select **00009**. Click **Go to first citation**. The reason on event `e20270103-0000121` is missing. Check that event, select **Request more evidence** and specify what the reviewer needs. Acceptance is disabled here.
4. Reload and use **Evidence requested** to retrieve the open case. Save a revised decision, then use **Export history**. Each entry includes every contributing alert ID, a snapshot, checked events, a rationale, revision and UTC timestamp. Rerun the server to confirm persistence.

The live session starts without scripted history. Decisions persist in `build/reviews.sqlite` and are scoped to the exact input batch and engine. To start a separate session, use `python3 run.py serve --db build/second.sqlite`. Keep review databases and any private exports out of source control.

## Demonstrate graceful failure and recovery

From this directory, run each command separately.

```sh
python3 run.py scan --data examples/invalid --out build/recovery
python3 run.py scan --data examples/comparison --out build/recovery
```

The first command must exit with code 2 and identify duplicate event `e1` on line 3. It writes nothing. The second uses a valid sample with service errors. It produces 15 events, 2 windows, 1 count-only case and 0 priority cases. Open `build/recovery/review.html` or use `python3 run.py serve --data examples/comparison`. The mapper withholds T1110.

The writer stages every file before publication. An existing identical bundle is accepted. If its contents differ, the program preserves the old bundle and asks for another destination. A failed invocation never certifies the contents of an old directory. Check the exit code and batch ID.

## Inspect the evidence

| Question | File |
|---|---|
| What entered the example? | [Events](examples/events.csv) and [run assignments](examples/scenario-splits.csv) |
| What happened to each window, including the five quiet ones? | [Scores, features and flags](evidence/demo/windows.jsonl) |
| Which alerts and evidence decisions were produced? | [Four alerts](evidence/demo/alerts.jsonl) and [four linked mappings](evidence/demo/mappings.jsonl) |
| Why are there three cases? | [Merged cases with event snapshots](evidence/demo/cases.jsonl) and [summary](evidence/demo/summary.json) |
| Did the decisions survive a new connection? | [Scripted inputs](examples/actions.json), [reopened audit records](evidence/demo/decisions.jsonl) and [file checksums](evidence/demo/checksums.json) |
| What happens to a count-only alert? | [Separate comparison sample](evidence/comparison/summary.json) |
| How were the results calculated? | [Protocol](docs/protocol.md), [four comparisons](evidence/followup.json) and [end-to-end confirmation](evidence/confirmation.json) |
| Which assets came from M4? | [Pinned source revision and digests](provenance.json) and [model](frozen/model.json) |
| How can failures be reproduced? | [Input tests](tests/test_pipeline.py), [review and HTTP tests](tests/test_review.py) and [failure guide](docs/operations.md) |

## Other commands

| Purpose | Command |
|---|---|
| Run the 47 automated checks directly | `python3 -m unittest discover -s tests -v` |
| Scan another synthetic test batch | `python3 run.py scan --data PATH --out build/new-scan` |
| Review a different batch interactively | `python3 run.py serve --data PATH --port 0` |
| Recalculate all four detector comparisons | `python3 followup.py` |
| Independently exercise the final routing policy | `python3 confirmation.py` |

For the optional live browser automation, use [the browser test instructions](docs/operations.md). All datasets shipped here are synthetic. This prototype takes no action on external accounts. No student or analyst ratings are claimed from scripted or automated records.

**Team responsibilities.** Elior Papo leads data generation, detection and performance checks. Shira Rivlin leads evidence mapping, analyst review and demonstration. Both members share responsibility for the interfaces, documentation and oral explanation.
