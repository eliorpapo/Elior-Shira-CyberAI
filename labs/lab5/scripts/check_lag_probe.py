"""Is the lag gauge biased at low load? Time StreamConsumer.lag() against a cached high watermark.

The probe needs its own light traffic: 5 events every 200 ms, like 5 lock-stepped Locust users.
"""
import json
import statistics as st
import threading
import time

from confluent_kafka import Producer, TopicPartition

from lab5.config import load_settings
from lab5.consumer import StreamConsumer, start_group_at_end

s = load_settings()
topic, group = s.topic_1p, f"lagprobe-{int(time.time())}"
start_group_at_end(s.kafka_bootstrap, group, topic)
c = StreamConsumer(s.kafka_bootstrap, group, topic)
c.connect()
stop = threading.Event()


def produce():
    p = Producer({"bootstrap.servers": s.kafka_bootstrap, "broker.address.family": "v4", "linger.ms": 0})
    while not stop.is_set():
        for _ in range(5):
            p.produce(topic, json.dumps({"_meta": {"run_id": "lagprobe"}}).encode())
        p.flush()
        time.sleep(0.2)


threading.Thread(target=produce, daemon=True).start()
took, lags, before = [], [], []
end = time.time() + 20
while time.time() < end:
    chunk = c.poll_batch(64)
    if not chunk:
        continue
    c.commit(chunk)
    # what this process already knows, without a broker round trip
    _, hi = c._consumer.get_watermark_offsets(TopicPartition(topic, 0), cached=True)
    before.append(hi - c._next_offset[0])
    t = time.perf_counter()
    lags.append(c.lag())
    took.append((time.perf_counter() - t) * 1000)
stop.set()
c.close()
print(f"n={len(took)}  lag() call: median {st.median(took):.0f} ms, max {max(took):.0f} ms")
print(f"lag right after commit, cached watermark: mean {st.mean(before):.2f}")
print(f"lag returned by lag():                   mean {st.mean(lags):.2f}")
