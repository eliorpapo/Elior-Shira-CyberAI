"""Optional local timing. Repeat measurements on this host before drawing conclusions."""

import gc
import json
import math
import platform
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from common import ROOT, write_json
from samples import export
from workflow import assemble, read_input


def bench():
    with TemporaryDirectory() as tmp:
        data = export("retry_heavy", Path(tmp))
        t = perf_counter()
        windows = read_input(data)
        parsed = (perf_counter() - t) * 1000
        size = 100
        groups = [windows[i : i + size] for i in range(0, len(windows), size)]
        for batch in groups[:5]:
            assemble(batch)
        measured = []
        n = 0
        for batch in groups:
            t = perf_counter()
            result = assemble(batch)
            measured.append(1000 * (perf_counter() - t))
            n += result["summary"]["priority_cases"]
            del result
        if n != 2163:
            raise ValueError("Batch boundaries changed decisions")
        return dict(
            system=platform.system(),
            cpu_arch=platform.machine(),
            python=platform.python_version(),
            arm="retry_heavy",
            windows_per_batch=size,
            batches=len(measured),
            warmup=5,
            gc_enabled=gc.isenabled(),
            clock="perf_counter",
            unit="ms",
            priority_cases=n,
            csv_read_and_window_ms=parsed,
            median_batch_ms=median(measured),
            p95_batch_ms=sorted(measured)[math.ceil(len(measured) * 0.95) - 1],
            batches_ms=measured,
        )


if __name__ == "__main__":
    out = bench()
    write_json(ROOT / "build" / "benchmark.json", out)
    print(json.dumps({k: v for k, v in out.items() if k != "batches_ms"}, indent=2))
