"""Time-average the true backlog of a running experiment from outside the worker.

The worker's own lag gauge blocks behind its open Kafka fetch and answers when new events land, so it over-reads
at low load. This observer never fetches messages; it only asks the broker for end offsets and committed offsets.

usage: uv run python scripts/observe_lag.py RUN_ID TOPIC SECONDS     (start it while the run is on its plateau)
"""
import statistics as st
import sys
import time

from confluent_kafka import Consumer, TopicPartition
from confluent_kafka.admin import AdminClient

from lab5.config import load_settings

run, topic, seconds = sys.argv[1], sys.argv[2], float(sys.argv[3])
conf = {"bootstrap.servers": load_settings().kafka_bootstrap, "broker.address.family": "v4"}
admin = AdminClient(conf)  # keep a reference, or the request is cancelled when the client is collected
groups = [g.group_id for g in admin.list_consumer_groups(request_timeout=10).result().valid]
group = max(g for g in groups if g.startswith(f"lab5-{run}-"))
c = Consumer({**conf, "group.id": group, "enable.auto.commit": False})
parts = [TopicPartition(topic, p) for p in c.list_topics(topic, timeout=5).topics[topic].partitions]
samples, first, last = [], None, None
end = time.time() + seconds
while time.time() < end:
    committed = {t.partition: t.offset for t in c.committed(parts, timeout=5)}
    high = sum(c.get_watermark_offsets(p, timeout=5)[1] for p in parts)
    done = sum(committed.values())
    samples.append(high - done)
    last = (time.time(), done)
    first = first or last
    time.sleep(0.007)
c.close()
x = (last[1] - first[1]) / (last[0] - first[0])
L = st.mean(samples)
print(f"{run}: {len(samples)} samples in {seconds:g} s | mean backlog L={L:.2f} | X={x:.1f} EPS | L/X={1000 * L / x:.1f} ms")
