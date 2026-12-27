# Lab 5: High-load architecture and observability

**Elior Papo, Shira Rivlin** · Group 11 · Runs measured on 27 December 2026

**Main results**

- Scoring one event at a time handled 79 events/s against 200 arriving. The p95 delay reached 24.9 s while Locust reported 0 failures and an 18 ms p95.
- Batching fixed the overload. Treelite then cut peak worker utilization from 10.8% to 2.8%.
- With a 2 ms lookup per event, one worker stops near 360 events/s. Four workers passed the SLA.
- Stage 5 failed because **one partition was hot**, not because the whole system lacked capacity. Changing the partition key made it pass in both trials.
- Three workers failed a two-wave attack although their average utilization was only 43–45%. One worker owned two partitions and ran at 99%.

SLA used throughout: **p95 end-to-end latency ≤ 1,000 ms and peak lag ≤ 500 events**. Every number comes from [`exports/lab5_comparison.csv`](exports/lab5_comparison.csv), a screenshot in `report_assets/`, or a script in `scripts/`.

## 1. Environment

| Item | Value |
|---|---|
| Machine | MacBook Air, Apple M4, 10 cores (4 performance + 6 efficiency), 32 GB RAM |
| OS | macOS 26.6.2 |
| Docker | 28.5.1, VM with 10 CPUs and 8 GB RAM |
| Broker / observability | Redpanda v24.3.18, ClickStack local (ClickHouse 26.10.3) |
| Python | 3.13.9, uv 0.11.23, Locust 2.48.0, Treelite 4.8.1, scikit-learn 1.10.0 |

**Conditions.** About 15 unrelated containers and endpoint-security software were running. They were mostly idle, but they add noise. Load tests ran one at a time.

**Changes to the lab project**

| File | Change | Why |
|---|---|---|
| `compose.yml`, `.env.example` | Host ports can be overridden; defaults are unchanged | 8080, 9092 and 9644 were taken on this machine |
| `compose.yml` | Pandaproxy connects through the broker's internal listener | With a remapped Kafka port, it could not reach the broker and Locust sent 0 requests |
| `src/lab5/locustfile.py` | New shape `double_surge` and new option `--partition-key` (default `host`, as before) | Own experiment |
| `src/lab5/export.py` | `partition_key` column in the CSV | Own experiment |
| `tests/test_locust_pipeline.py` | Tests for both additions; all 17 tests pass | |
| `scripts/` | Run, analysis and lag-observer scripts | Reproducibility |

**Reproduce**

```bash
docker compose up -d
uv sync --extra dev && uv run lab5-train
scripts/run_reference.sh          # Stages 0-5
scripts/run_custom.sh 1 2         # own experiment, two trials
scripts/run_partition_key.sh 1 2  # follow-up experiment and Question 6
uv run lab5-export
```

If a port is taken, copy `.env.example` to `.env` and set the port overrides at the bottom. The current guide has Locust start the workers and the model server, so there are no separate worker terminals as in the slide runbook. The CSV leaves out the first smoke tests.

## 2. Tools warm-up

**Offline benchmark (1.1).** `sklearn-single` at batch 1 processes **88.6 events/s**. `treelite (1T)` at batch 64 processes **40,514 events/s**, about 457 times more. Test F1 is 1.0 on synthetic data, and Treelite scores differ from sklearn by at most 3e-9.

![Offline benchmark](report_assets/streamlit_benchmark.png)

**Locust (1.2).**

| Users | RPS | HTTP p95 | Failures |
|---:|---:|---:|---:|
| 5 | 25 | 15 ms | 0% |
| 40 | 200 | 30 ms | 0% |

The end-to-end p95 (48.4 ms) is higher than the HTTP p95 because HTTP timing stops when the broker accepts the event. End-to-end time also covers waiting, batching, scoring and the alert mapping.

![Locust at 5 and 40 users](report_assets/locust_charts.png)

**Dashboard (1.3).** The highest utilization was **4.5%** (CSV, 4-second averages). Produced and processed lines matched: 9,620 events each. After Stop, the queue drained in 0.86 s.

**One alert (1.4).** Host `win-02`, user `user_054`, technique **T1110 BruteForce** (tactic TA0006 Credential Access), anomaly score **0.0150**. It was a real injected attack (`lab5.label = attack`) and took 44.8 ms, so it was not late.

![Alert details](report_assets/alert_log.png)

**One trace (1.5).** This is the trace of the same alert (`4e1b522adf74bdb6139bbab21fb41771`). The longest-waiting event in the batch waited **42.2 ms** from production to pickup. The worker then processed the batch of 25 in **3.4 ms**, of which 2.2 ms was inference.

**SLA (1.6).** `warmup` is **PASS**. Both limits decide it: p95 48.4 ms ≤ 1,000 ms and peak lag 35 ≤ 500.

## 3. Reference experiments

| run_id | SLA | Peak EPS | Max lag | Avg util % | Max util % | p95 E2E ms | Queue wait ms | Inference ms | Lookup ms | Produced | Scored |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `exp0_baseline` | **FAIL** | 79 | 1,816 | 83.2 | 97.3 | 24,910 | 12,599.6 | 12.48 | 0.00 | 3,790 | 3,790 |
| `exp1_batch` | **PASS** | 207 | 22 | 9.7 | 10.8 | 89 | 33.0 | 3.00 | 0.00 | 3,790 | 3,790 |
| `exp2_treelite` | **PASS** | 204 | 35 | 1.9 | 2.8 | 49 | 29.9 | 0.27 | 0.00 | 3,790 | 3,790 |
| `exp3_one_worker` | **FAIL** | 364 | 19,115 | 72.2 | 97.5 | 33,755 | 15,136.9 | 0.14 | 2.45 | 33,325 | 18,354 |
| `exp4_scaled` | **PASS** | 1,016 | 168 | 36.8 | 65.6 | 236 | 69.8 | 0.19 | 2.48 | 33,330 | 33,330 |
| `exp5_dynbatch` | **FAIL** | 955 | 1,892 | 55.1 | 87.5 | 7,410 | 1,190.4 | 2.89 | 2.45 | 33,335 | 33,335 |

HTTP failures were 0 in all six runs, with an HTTP p95 between 18 and 34 ms.

Two notes on reading the table:

- p95 is interpolated inside histogram buckets. For Stage 0 it falls in the 20–30 s bucket and is capped at the largest observed value, so 24.9 s is an upper estimate. The alert logs hold exact times and give a p95 of 23.9 s for the flagged events. The dashboard shows 27.8 s because it does not apply the cap.
- The per-event cost columns average one value per batch, so small batches count as much as large ones.

![Streamlit comparison](report_assets/streamlit_summary.png)

**Stage 0, one event at a time: FAIL.** The model needs 12.5 ms per event, so one worker cannot exceed about 80 events/s. The burst brings 200. Lag reached 1,816, and utilization 97%. Events waited 12.6 s on average for 12.5 ms of work.

![Stage 0 dashboard: overload](report_assets/clickstack_dashboard.png)

**Stage 1, micro-batching: PASS.** The same model scores up to 64 events per call. Most of the sklearn cost is per call, not per event, so inference fell from 12.48 to 3.00 ms per event and lag stayed at 22 or below. Batches averaged only 11.8 events, because the worker takes what is waiting.

**Stage 2, Treelite: PASS.** Peak throughput hardly changed (204 vs 207) because Stage 1 already kept up with the load. The gain is spare capacity: peak utilization fell from 10.8% to 2.8%.

**Stage 3, one worker with a lookup: FAIL.** Inference takes 0.14 ms, but the lookup takes 2.45 ms (2 ms requested plus timer overhead). The worker peaked at 364 events/s while 1,000 arrived. Lag reached 19,115. When the 15 s drain window ended, **14,971 of 33,325 events had never been scored**, so the 99.5% recall covers only the events that were scored.

**Stage 4, four workers: PASS.** Only the worker count changed. Peak throughput rose to 1,016 events/s, lag stayed at 168 or below and p95 was 236 ms. The busiest worker still reached 90%, because it received 33% of the events (see Section 4).

**Stage 5, shared model server: FAIL.** Inference cost rose from 0.19 to 2.89 ms per event. The server merged 2,891 requests into 1,321 batches, 25.2 rows on average ([`/health` snapshot](report_assets/exp5_health.json)). Three workers kept their lag under 60. The fourth reached 1,833 of the total 1,892.

![Stage 5 trace across three services](report_assets/trace_waterfall.png)

This trace (`e550b08c8e2a9738b41ee27953f6094d`) comes from the overloaded worker. The event waited about 1.96 s, then the batch took 64 ms. The remote call took 21.1 ms:

| Part of the remote call | ms |
|---|---:|
| Waiting for the server batch to fill | 15.2 |
| Model scoring (22 rows, 2 requests merged) | 3.4 |
| HTTP and serialization (remainder) | 2.4 |

**Security impact.** Overload did not make the model worse. Recall on scored events stayed between 99.3% and 99.5%, with no false positives. It made alerts late or missing:

| Run | Alerts | Later than 1 s | Events never scored |
|---|---:|---:|---:|
| exp0_baseline | 1,204 | 1,056 (88%) | 0 |
| exp3_one_worker | 5,622 | 4,918 (87%) | 14,971 |
| exp4_scaled | 10,253 | 0 | 0 |
| exp5_dynbatch | 10,268 | 2,666 (26%) | 0 |

## 4. Own experiment

The questions, predictions and refutation criteria were written in [`EXPERIMENT_PLAN.md`](EXPERIMENT_PLAN.md) before the runs.

### 4.1 How many workers survive two attack waves?

**Question:** How many workers does the pipeline need when a second attack wave starts 15 s after the first?

**Hypothesis (with a reason):** Two workers fail because the lookup caps each one at 500 events/s at best. Three workers look sufficient on paper (1,500 against 1,000), but they also fail: four partitions split 2-1-1, so one worker gets about half of the traffic. Four workers pass.

**Load:** New shape `double_surge` with 5 events per request: 5 users (10 s) → 40 (20 s) → 5 (15 s) → 40 (20 s) → 5 (15 s). A wave targets 1,000 events/s.

**Before (pipeline settings):** Treelite, batch 16, 1 thread, 2 ms lookup, `secops.raw.4p`, **2 workers**.

**Change:** `--workers` only: 2 → 3 → 4. Two trials each, in the order 2, 3, 4, 2, 3, 4, so slow drift does not favour one setting.

**After (results):**

| run_id | SLA | Peak EPS | Max lag | Avg util % | Max util % | p95 E2E ms | Queue wait ms | Inference ms | Lookup ms | Produced | Scored |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `custom_w2_1` | **FAIL** | 762 | 5,291 | 73.8 | 98.2 | 10,839 | 3,800.7 | 0.13 | 2.40 | 45,400 | 45,400 |
| `custom_w2_2` | **FAIL** | 837 | 3,474 | 64.5 | 97.9 | 8,528 | 2,417.4 | 0.12 | 2.21 | 45,310 | 45,375 |
| `custom_w3_1` | **FAIL** | 859 | 3,003 | 44.5 | 68.7 | 8,110 | 2,083.9 | 0.12 | 2.24 | 45,200 | 45,200 |
| `custom_w3_2` | **FAIL** | 860 | 3,058 | 43.2 | 68.9 | 8,196 | 2,140.2 | 0.16 | 2.25 | 45,235 | 45,245 |
| `custom_w4_1` | **PASS** | 1,012 | 175 | 33.0 | 65.0 | 236 | 65.6 | 0.26 | 2.28 | 45,195 | 45,195 |
| `custom_w4_2` | **PASS** | 1,012 | 184 | 32.4 | 60.1 | 194 | 57.3 | 0.17 | 2.27 | 45,375 | 45,375 |

Produced events differ by less than 0.5% between trials, so the load is comparable.

| Before the fix: 3 workers | After the fix: 4 workers |
|---|---|
| ![3 workers](report_assets/custom_experiment.png) | ![4 workers](report_assets/custom_experiment_after.png) |

**Conclusion: confirmed, except for one detail.**

*Why three workers fail.* The generator uses the host as the Kafka key. The 30 hosts hash to the four partitions as 10, 7, 7 and 6, which matches the measured event shares of 33, 23, 23 and 20%. With three workers, one owns the 10-host partition plus a 7-host partition, so it receives 17/30 = 57% of the traffic:

| Worker in `custom_w3_1` | Share of events | Peak lag | Peak utilization |
|---|---:|---:|---:|
| worker-1 | 23.1% | 87 | 62% |
| worker-2 | 20.2% | 63 | 56% |
| **worker-3** | **56.7%** | **3,230** | **99%** |

During a wave about 567 events/s arrive for that worker, and it completes about 405. The gap of 160 events/s over 20 s predicts a backlog of 3,200. The measured peaks were 3,003 and 3,058.

*Why the third worker did not solve it.* With two workers, the busier one already owned 17 hosts. The third worker only relieved the other one. Peak lag fell from 5,291 to 3,003 in trial 1 and from 3,474 to 3,058 in trial 2. Most of the trial 1 difference is noise: the busy worker completed about 366 events/s in `custom_w2_1` and about 410 in the other runs.

*What the prediction got wrong.* We expected the backlog of two workers to carry over into wave 2. It did in trial 1 (lag was still 392 in the lull) but not in trial 2 (36).

*What it means.* Average utilization hid the problem: 43–45% looks healthy. **Watch the busiest worker, not the average.** Four workers pass, but the one with 10 hosts peaked at 83–93%, so there is little room for growth.

### 4.2 Follow-up: does an even partition key fix Stage 5?

**Question:** Stage 5 failed on one worker only. Was the model server too slow, or was the load uneven?

**Hypothesis (with a reason):** With `event_id` as the key, every worker gets about 250 events/s. That is below the 275 the overloaded worker managed, so Stage 5 passes with the same server.

**Load:** `attack_surge`, 5 events per request, the same as Stage 5.

**Before / change / after:** Stage 5 settings, `--partition-key host` → `event_id`, two trials each, interleaved.

| run_id | SLA | Peak EPS | Max lag | Avg util % | Max util % | p95 E2E ms | Queue wait ms | Inference ms | Lookup ms | Produced | Scored |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `custom_key_host_1` | **FAIL** | 971 | 1,528 | 54.9 | 91.2 | 4,842 | 956.5 | 2.24 | 2.25 | 33,325 | 33,325 |
| `custom_key_host_2` | **FAIL** | 992 | 1,168 | 55.3 | 86.3 | 3,945 | 663.7 | 2.90 | 2.25 | 33,325 | 33,325 |
| `custom_key_event_id_1` | **PASS** | 1,012 | 180 | 54.4 | 86.8 | 277 | 90.0 | 2.56 | 2.25 | 33,325 | 33,325 |
| `custom_key_event_id_2` | **PASS** | 1,019 | 190 | 50.8 | 87.9 | 292 | 93.0 | 2.23 | 2.24 | 33,325 | 33,325 |

| | Largest worker share | Peak lag of the busiest worker |
|---|---:|---:|
| `host`, trials 1 / 2 | 33.5% / 33.3% | 1,510 / 1,146 |
| `event_id`, trials 1 / 2 | 25.3% / 25.1% | 70 / 102 |

**Conclusion: confirmed.** The verdict changed from FAIL to PASS in both trials, and p95 fell from 3.9–4.8 s to under 0.3 s, with the same server, workers and load. The cost is ordering: events of one host no longer arrive in order within one partition. That is fine here because each event is scored alone. A detector that follows a sequence per host would have to keep the host key.

| Before: key = host | After: key = event_id |
|---|---|
| ![host key](report_assets/partition_key_before.png) | ![event_id key](report_assets/partition_key_after.png) |

**Limits.** Two trials per setting on one laptop, with synthetic hosts of equal activity. Real hosts are less even, so real skew would probably be worse.

## 5. Analysis questions

### 1. Async blind spot

| Stage 0 | Locust | Pipeline |
|---|---:|---:|
| Failures | 0 of 3,790 | – |
| p95 | 18 ms | 24,910 ms |
| Peak queue | – | 1,816 events |

Locust's clock stops when Redpanda stores the event. Storing is cheap and does not depend on the worker, so ingestion succeeds at 200 events/s while the worker finishes 79. The difference accumulates in the topic, where Locust cannot see it. An HTTP check alone would call this system healthy while 88% of its alerts were over a second late.

### 2. Little's Law

**Estimate from the dashboard gauge** (`warmup`, 40 users, a stable 30 s window): mean lag 15.6 events ÷ 194.7 events/s = **80 ms**. The measured mean queue wait in the same window is **28.7 ms**, so the estimate is almost three times too high.

**Why.** The lag gauge is biased at low load. The worker's `lag()` call queues behind its open Kafka fetch, so it only returns when the next events arrive, and then counts them. [`scripts/check_lag_probe.py`](scripts/check_lag_probe.py) confirms this: with groups of 5 events every 200 ms, `lag()` took a median of 197 ms and returned 5.0 events on average. The real lag at the moment of the call was 0.

**Corrected estimate.** [`scripts/observe_lag.py`](scripts/observe_lag.py) samples the broker from outside the worker, about 95 times per second. On a repeat run with the same load (`littles_law_v2`): L = 3.68 events, X = 200 events/s, so W = L/X = **18.4 ms**. The worker measured 32.3 ms in that run. The remaining 14 ms is plausible because the worker's clock starts before the HTTP request, which takes 24 ms on average, while broker lag starts only when the event is stored.

**Why peak lag ÷ average throughput is a poor p95 estimate in a burst.** Little's Law links *averages* in a *stable* system. A burst is not stable, a peak is not an average, and p95 is not a mean. The error has no fixed direction:

| Run | Peak lag ÷ average EPS | Measured p95 |
|---|---:|---:|
| exp0_baseline | 27.8 s | 24.9 s |
| exp3_one_worker | 68.8 s | 33.8 s |
| exp5_dynbatch | 3.4 s | 7.4 s |

Stage 3 is too high partly because events that were never scored have no latency. Stage 5 is too low because the backlog sat on one worker while the throughput is the sum of four.

### 3. Batching vs compilation

| Step | Streaming inference per event | Speedup | Time saved |
|---|---|---:|---:|
| exp0 → exp1 (batching) | 12.48 → 3.00 ms | 4.2× | **9.48 ms** |
| exp1 → exp2 (Treelite) | 3.00 → 0.27 ms | **11.1×** | 2.73 ms |

**Batching removed more time; Treelite gave the larger ratio.** Batching mattered more for the outcome, because it turned FAIL into PASS.

The offline benchmark ranks them the other way. At batch 64, batching gives 11.29 → 0.112 ms per event (100×), and Treelite then gives 0.112 → 0.0247 ms (4.6×). The difference is batch size. Offline batches are full, but the stream filled only about 12 of 64 slots. An sklearn call costs about 6 ms whether it scores 1 or 16 events, so small batches leave much of that cost for Treelite to remove. Treelite is already fast at batch 1 (0.044 ms).

### 4. Amdahl's Law

`treelite (auto)` at batch 64: 0.062 ms preprocessing + 0.536 ms inference = 0.598 ms ([table](report_assets/streamlit_benchmark_table_end.png)).

- Preprocessing share: 0.062 / 0.598 = **10.4%**.
- With inference at zero, the whole batch could be at most 0.598 / 0.062 = **9.6× faster**.

**Stage 3.** At its peak of 364 events/s the worker spends about 2.75 ms per event. The lookup is 2.45 ms (89%) and inference 0.14 ms (5%). A model that took no time would give at most 2.75 / 2.61 = 1.05×, or about 384 events/s against 1,000 arriving. The bottleneck is **waiting for the lookup**. More workers, parallel lookups or a cache help; a faster model does not.

### 5. Model server

`mean_inference_ms` rose from **0.19 to 2.89 ms per event, about 15×**. The model did not get slower. The worker now also waits for the server batch and for HTTP: in the trace above, only 3.4 of 21.1 ms was scoring.

The extra time also lowers capacity, because the worker is blocked while it waits. A batch of 16 needs about 39 ms of lookups. Adding about 19 ms for the remote call brings the worker to 16 / 58 ms ≈ 275 events/s, which matches the overloaded worker's measured 273. In Stage 4 the worker with the same 10 hosts kept up with its 333.

A separate server is still the right choice when:

- the model is large or needs a GPU, so that one copy per worker is too expensive and 15 ms of waiting is small next to scoring;
- many small clients can fill real batches;
- the model must be updated, scaled or secured separately from the workers.

For a 250-tree forest that scores 16 events in 0.4 ms, local scoring wins.

### 6. Partitions and threads

**Four workers on one partition** (measured, `q6_4workers_1p`, Stage 4 settings on `secops.raw.1p`): only one worker received data. It scored all 25,154 processed events at 99% utilization, and three stayed idle. Lag reached 17,470, p95 was 36.2 s and the result was FAIL. Kafka gives each partition to one consumer per group, so extra workers can only act as standby.

**Why `--threads 1`.** With several workers, parallelism already comes from the processes. Four workers with automatic threading could start up to 40 threads on 10 cores, which Locust, Redpanda and ClickStack also need. The benchmark shows small batches gain little: at batch 16, automatic threading is only 1.4× faster than one thread, and at batch 1 it is 3.7× **slower**. Inference is also just 5% of the work here. We did not run four workers with automatic threads, so the effect on this pipeline is untested.

### 7. Own experiment

**Biggest surprise:** a third worker added 50% more capacity on paper but did not fix the overload, and the average utilization looked healthy (43–45%) while one worker was at 99%.

**What we would change first for 10× the traffic (10,000 events/s):** the lookup. At about 400 events/s per worker, 25 perfectly balanced workers and partitions would be needed just to wait. Running lookups in parallel, in bulk or from a cache raises the capacity of every worker. Next would be more partitions with an even key, because 30 hosts can never spread evenly over many partitions. The model comes last: one Treelite thread already scores about 40,000 events/s offline.

**One more finding.** The blocking `lag()` call also slows recovery. After the load stopped in Stage 3, throughput fell from about 360 to 115 events/s at only 21–25% utilization, with 15,000 events still waiting. The likely cause is that the call waits for each of the four partitions in turn. Reading the cached offset (`cached=True`) should fix it. We left the code as it is so that the results stay comparable with the course.
