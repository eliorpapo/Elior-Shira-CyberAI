"""Numbers the CSV does not hold: a Little's Law window, per-worker load, lag over time and drain.

usage: uv run python scripts/analyze.py RUN_ID [START END]     (START/END = seconds after the first gauge)
"""
import sys

from lab5.config import load_settings
from lab5.export import _query_clickhouse

run = sys.argv[1].replace("'", "")
lo, hi = (float(x) for x in sys.argv[2:4]) if len(sys.argv) > 3 else (0.0, 1e9)
q = lambda sql: _query_clickhouse(load_settings(), sql)
t0 = q(f"SELECT toUnixTimestamp(min(TimeUnix)) AS t FROM otel_metrics_gauge WHERE Attributes['run_id']='{run}'")[0]["t"]
T = f"toInt64(toUnixTimestamp(TimeUnix)) - {t0}"
W = f"Attributes['run_id']='{run}' AND {T} BETWEEN {lo} AND {hi}"

print(f"== {run}: gauges per 4 s step (lag and EPS summed over workers)")
for r in q(f"""SELECT step, round(sumIf(v,m='lab5.consumer.lag')) lag, round(sumIf(v,m='lab5.worker.throughput_eps')) eps,
        round(avgIf(v,m='lab5.worker.utilization_pct')) util
    FROM (SELECT intDiv(toInt64({T}),4)*4 step, MetricName m, Attributes['worker_id'] w, avg(Value) v
          FROM otel_metrics_gauge WHERE {W} GROUP BY step,m,w) GROUP BY step ORDER BY step"""):
    print(f"  t={int(r['step']):3d}s lag={r['lag']:>6} eps={r['eps']:>5} util={r['util']:>3}%")

print("== per worker: events scored, share, peak lag, peak utilization")
rows = q(f"""SELECT Attributes['worker_id'] w, max(Value) n FROM otel_metrics_sum
    WHERE MetricName='lab5.events.processed' AND Attributes['run_id']='{run}' GROUP BY w ORDER BY w""")
peaks = {r["w"]: r for r in q(f"""SELECT Attributes['worker_id'] w, maxIf(Value,MetricName='lab5.consumer.lag') lag,
    maxIf(Value,MetricName='lab5.worker.utilization_pct') util FROM otel_metrics_gauge WHERE {W} GROUP BY w""")}
total = sum(float(r["n"]) for r in rows) or 1
for r in rows:
    p = peaks.get(r["w"], {})
    print(f"  {r['w']}: {float(r['n']):7.0f}  {100*float(r['n'])/total:5.1f}%  lag {p.get('lag')}  util {p.get('util')}%")

if hi < 1e9:
    def delta(table, metric, col):
        """Growth of a cumulative counter inside the window, plus the exact time it spans."""
        r = q(f"""SELECT sum(b-a) d, max(t1)-min(t0) s FROM (SELECT argMin({col},TimeUnix) a, argMax({col},TimeUnix) b,
            min({T}) t0, max({T}) t1 FROM {table} WHERE MetricName='{metric}' AND {W} GROUP BY Attributes['worker_id'],StartTimeUnix)""")[0]
        return float(r["d"]), float(r["s"])
    n, s = delta("otel_metrics_sum", "lab5.events.processed", "Value")
    waited, _ = delta("otel_metrics_histogram", "lab5.queue_wait.ms", "Sum")
    cnt, _ = delta("otel_metrics_histogram", "lab5.queue_wait.ms", "Count")
    L = float(q(f"""SELECT sum(l) l FROM (SELECT avg(Value) l FROM otel_metrics_gauge
        WHERE MetricName='lab5.consumer.lag' AND {W} GROUP BY Attributes['worker_id'])""")[0]["l"])
    print(f"== Little's Law window {lo:g}-{hi:g} s: X={n/s:.1f} EPS, mean lag L={L:.1f} (all workers), "
          f"L/X={1000*L/(n/s):.1f} ms, measured mean queue wait={waited/cnt:.1f} ms")
