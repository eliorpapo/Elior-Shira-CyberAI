# Custom experiment plan

Written 2026-12-27 17:58 IST, before any `custom_*` run.

**Question.** How many workers does the pipeline need to survive two attack waves 15 s apart?

**Load.** New shape `double_surge` in `src/lab5/locustfile.py`: 5 users, 40 users for 20 s, 5 users for 15 s,
40 users for 20 s, 5 users for 15 s. Five events per request, so a wave targets 1,000 EPS.
Topic `secops.raw.4p`, Treelite, batch 16, 1 thread, 2 ms lookup per event.

**One change.** `--workers` = 2, 3, 4. Each setting runs at least twice, interleaved.

**Prediction.** One worker can never exceed 500 EPS because of the 2 ms lookup.

| Workers | Aggregate ceiling | Prediction |
|---:|---:|---|
| 2 | 1,000 EPS | FAIL. No headroom at 1,000 EPS, lag carries into wave 2 |
| 3 | 1,500 EPS | FAIL, although the aggregate looks sufficient. Four partitions split 2-1-1, so one worker gets about half the traffic (~500 EPS) and sits at its own ceiling |
| 4 | 2,000 EPS | PASS. One partition each, ~250 EPS per worker |

**What would refute it.** Three workers passing both limits in every trial, or four workers failing.

**Measure.** SLA verdict (p95 E2E <= 1,000 ms and peak lag <= 500), peak lag, lag at the start of wave 2,
per-worker lag and utilization, accepted EPS per trial.

## Follow-up: partition key

Added 2026-12-27 18:11 IST, after Stage 5 and before any `custom_key_*` run.

**Why.** Stage 5 failed with 1,892 lag, but 1,833 of it sat on one worker. That worker received 33.6% of the events
because the Kafka key is `host` and 30 hosts do not hash evenly onto 4 partitions.
It scored about 275 EPS while about 336 EPS arrived for it.

**One change.** `--partition-key` = host (before) or event_id (after), all other Stage 5 settings fixed. Two trials each, interleaved.

**Prediction.** With event_id every worker gets ~25% (~250 EPS), below 275, so Stage 5 passes the SLA.
**What would refute it.** Even shares but lag still above 500.
**Price.** Events of one host are no longer ordered within one partition.
