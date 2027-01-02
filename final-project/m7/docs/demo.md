# Demonstration guide

This five-minute demonstration traces the supplied synthetic CSVs to a saved decision. Either presenter should be able to explain the entire flow. The handoff below is a suggested speaking order.

## Before presenting

From `final-project/m7` run `python3 verify.py`, then `python3 run.py demo`. Open `build/demo/review.html` locally. The same scripted replay ships as [review.html](../evidence/demo/review.html). The role of this file is to show a fixed, repeatable sequence. Click the five counters to filter by **current** state. Click a selected counter again to return to all flagged cases.

In a second window run `python3 run.py serve --db build/class-01.sqlite --port 0`. Choose a new file for each fresh practice session. Open the printed address. This window allows real local decisions. Keep the terminal open.

## Five minutes at the screen

| Time | Presenter | Show and explain |
|---|---|---|
| 0:00–0:40 | Shira | Open [events.csv](../examples/events.csv) and [the split manifest](../examples/scenario-splits.csv). There are no answer columns. Nine service failures are followed by a success at exactly 10:05 UTC. That success starts the next window. |
| 0:40–1:15 | Shira | Start the replay. Six alerts create five cases. Source ending 00009 has two IDs. The model score rounds to 1.00000000. Click **Find cited event**. Event ending 0000121 lacks a reason, so no technique is proposed. |
| 1:15–2:05 | Shira | Press **Next step** twice. The first analyst accepts a hypothesis supported by six records across three accounts. The second challenges a three-failure proposal because a retry is plausible. Under **Decision history**, expand **Checked events and record ID**. |
| 2:05–2:40 | Elior | Advance once. The earlier evidence gap is now an open request. Review the orange and blue states and the original trace IDs. No account changes occur. |
| 2:40–3:30 | Elior | Advance to step four. A reviewer noticed a change of failure reason on `service-b`. Show the original monitoring route and the new open task. Advance once more. The reviewer challenges further action. One evidence request stays open. The unassigned `service-a` case is still visible. |
| 3:30–4:30 | Elior | Switch to the fresh live console and perform the two writes below. Reload and export the decision trail. |
| 4:30–5:00 | Both | Open [routes.csv](../evidence/routes.csv). Explain the 291 count-only flags, 262 false positives and 99 misses in the retry-heavy cohort. Distinguish those results from the five scripted actions. |

## The two live writes

1. Select **Monitoring only**, then **service-b**. Check events `rc-b-04` and `rc-b-05`. The latter is cited. Enter a reviewer alias and a reason such as “The failure reason changes on the same account. Check whether a service fault masked a second issue.” Click **Escalate for human review**.
2. Confirm the new state **Human review required** and the original route **Monitoring only**. A disposition is still needed. Select `rc-b-05` again. Select **Request evidence** and record “Check the service log for the change in failure reason at 10:01:18 UTC.” Save.
3. Reload, select **Awaiting evidence**, then inspect the two revisions. Choose **Export JSON**. In the downloaded file the two entries for this window have revisions 1 and 2. The second entry's `previous` equals the first entry's `record_sha256`. The original detector flags and withheld mapping are unchanged. The live example deliberately stops before resolution.
4. Stop the server, restart with the **same** database and open the newly printed address. Recheck the request. Live entries have `scripted=false`. The standalone replay is unaffected.

## Expected replay checkpoints

| Step | Needs a decision | Awaiting evidence | Monitoring only | Resolved | Quiet | Total open tasks |
|---|---:|---:|---:|---:|---:|---:|
| Start | 3 | 0 | 2 | 0 | 6 | 3 |
| 1 · Accept | 2 | 0 | 2 | 1 | 6 | 2 |
| 2 · Challenge | 1 | 0 | 2 | 2 | 6 | 1 |
| 3 · Request | 0 | 1 | 2 | 2 | 6 | 1 |
| 4 · Escalate | 1 | 1 | 1 | 2 | 6 | 2 |
| 5 · Challenge | 0 | 1 | 1 | 3 | 6 | 1 |

## Questions worth rehearsing

**Why retain the count rule?** It is interpretable and supplies a comparison signal. The monitoring queue preserves its unique cases. A reviewer can escalate with supporting evidence.

**Can a high score prove an attack?** No. The score determines workload. Explicit event reasons determine whether a technique can be proposed. The reviewer can challenge even a supported suggestion.

**Did M7 improve detection again?** M7 keeps the approved M6 detector. The measured false positives fell from 497 with M5 to 262 with M6 on the same retry-heavy sample. The release adds operational routing and a reproducible demonstration.

**How can a reviewer see a failure safely?** Try `python3 run.py scan --data examples/invalid --out build/invalid-run`. The duplicate event must return exit code 2 without publishing a new bundle. Then scan `examples`. A second tab attempting to overwrite a stale revision gets HTTP 409 and must reload.
