# M7 · Authentication triage

**Suspicious login detection and evidence-based MITRE ATT&CK mapping**  
Shira Rivlin and Elior Papo · Group 11 · Holon Institute of Technology  
AI in Cybersecurity based on NVIDIA Morpheus · Type 2 · Release candidate `v1.0.0-rc.1`  
Prepared 30 December 2026 · M7 target 24 January 2027 · Instructor review pending

[Draft final report](M7-Final-Report-Draft.pdf) · [Demo guide](docs/demo.md) · [Feedback and changes](docs/instructor-feedback.md) · [Release notes](docs/release.md) · [Reproduction](docs/reproduce.md)

## Run the release

Download the folder and open [the guided replay](evidence/demo/review.html) in a browser. It works offline. Press **Next step** five times to inspect the evidence, decisions, escalation and unresolved request. GitHub's source viewer displays the HTML as text.

For **live review**, use CPython 3.12 with SQLite. From the repository root run

```sh
cd final-project/m7
python3 verify.py
python3 run.py serve
```

Open the printed loopback URL. The first session starts with no decisions. Enter an alias, check cited events and give a reason. The server saves decisions in `build/reviews.sqlite`. Restarting with the same database restores them. Use `Ctrl+C` to stop. A fresh demonstration can use `python3 run.py serve --db build/class-02.sqlite --port 0` with a new file name.

Python's standard library is sufficient for inference, local review and the entire evaluation replay. No API keys, GPU, external service or earlier project folders are needed. Use the optional [refit and browser instructions](docs/reproduce.md) only to retrain or automate a browser.

## Who needs to act?

One occupied UTC window covers five minutes for a single source. The model and count rule each retain their own alert ID. The review queue contains at most one case per window.

| Model score ≥ 0.11258893 | Failures ≥ 9 | Initial route | Analyst responsibility |
|---|---|---|---|
| Yes | Yes | Human review required | Inspect both alerts in one case. |
| Yes | No | Human review required | Evaluate the evidence and document a decision. |
| No | Yes | Monitoring only | Retain the case. Escalate with evidence and a reason if warranted. |
| No | No | No alert | Retain the window for audit. |

The evidence rule can propose T1110 (Brute Force) or withhold attribution in any flagged case. A proposal has no effect on routing. An evidence request remains open. Accepting a proposal or challenging the assessment records a disposition. Escalation opens a task and requires a separate decision. No action changes scores, labels or accounts.

The example contains **76 synthetic events, 11 windows, 6 detector alerts and 5 cases**. Initially 3 require review, 2 are monitored and 6 windows are quiet. After five scripted actions there are 3 resolved cases, 1 open evidence request, 1 monitored case and 6 quiet windows. The [initial routes](evidence/demo/routes.jsonl) and [current worklist](evidence/demo/worklist.json) remain separate.

## Verify the evidence

From `final-project/m7` run

```sh
python3 -B -S verify.py --full
python3 run.py demo
python3 run.py scan --data examples --out build/scan
```

The first command checks the [release inventory](release-manifest.json), runs the tests, recounts 40,000 decisions, regenerates four test cohorts and replays another eight seeds. The other commands create local bundles in `build/`. The scan contains no scripted answers. See the [full verification log](evidence/verification.txt), [refit](evidence/refit.txt) and [browser tests](evidence/live-browser.txt).

## What the approved M6 detector does in this release

The RC preserves the fitted model, cutoffs, windows and mapper. We replayed the same synthetic test data to inspect workload. These results are a regression check on existing evidence. Each row contains 8,000 benign and 2,000 suspicious windows.

| Mix | Review required | Monitoring only | No alert | Review FPR | Review recall |
|---|---:|---:|---:|---:|---:|
| Standard | 2,015 | 300 | 7,685 | 1.8250% | 93.45% |
| Retry-heavy | 2,163 | 291 | 7,546 | 3.2750% | 95.05% |
| Interleaved outcomes | 2,283 | 306 | 7,411 | 4.8250% | 94.85% |
| Sparse activity | 1,854 | 311 | 7,835 | 1.6625% | 86.05% |

In the retry-heavy cohort, 262 benign windows entered review and 99 suspicious windows went undetected. Assigning every flagged window would send 553 benign windows to review, an FPR of 6.9125%. For legitimate retries alone the review FPR was 254/1,600 (15.875%). All 291 monitoring-only cases happened to be benign in that sample. Future cases require independent scrutiny.

[Workload by route](evidence/routes.csv) · [Metrics](evidence/measures/metrics.csv) · [Threshold protocol](docs/protocol.md) · [Findings and limits](docs/findings.md) · [Oversight protocol](docs/oversight.md)

The two M6-named HTML files are retained reference tools. [Results](M6-Results.html) explores the frozen evaluation. The [separate exercise](study/M6-Analyst-Review.html) tests reviewer judgment with hidden labels. The live RC never deliberately injects incorrect advice. All published review actions are scripted. No human performance estimate is claimed.

## Submission checklist

The candidate is self-contained under `final-project/m7/`. Keep prior milestones intact. Commit this directory including the evidence, tests, web assets, models, PDF and manifest. Exclude `build/`, personal decisions and SQLite files. Verify a fresh checkout before submitting the directory link. The [feedback record](docs/instructor-feedback.md) distinguishes implemented feedback from open questions for M8.
