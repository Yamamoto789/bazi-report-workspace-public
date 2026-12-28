"""Offline synthetic latency benchmark. Run with python benchmark_engine.py."""
from __future__ import annotations

import datetime as dt
import statistics
import time
from functools import partial

from bazi_engine import calculate_bazi
from report_builder import build_drafts
from rule_engine import analyze
from knowledge_base import get_kb


def measure(label, calls):
    timings = []
    results = []
    for call in calls:
        start = time.perf_counter()
        results.append(call())
        timings.append(1000 * (time.perf_counter() - start))
    print(f"{label:25} n={len(calls):2}  median={statistics.median(timings):8.2f} ms  "
          f"max={max(timings):8.2f} ms", flush=True)
    return results


def main():
    if get_kb().available:
        raise SystemExit("Run the benchmark in a checkout without reference texts.")
    dates = [dt.date(1980, 1, 1) + dt.timedelta(days=389 * i) for i in range(16)]
    client = dict(name="Benchmark", gender="Male", birth_time=dt.time(12),
                  birthplace="", tz="Asia/Shanghai", consultation_focus="")
    for unknown in (False, True):
        label = "unknown" if unknown else "known"
        clock = None if unknown else client["birth_time"]
        calls = [partial(calculate_bazi, day, clock, client["tz"], client["gender"]) for day in dates]
        charts = measure(label + " chart", calls)
        measure(label + " repeat chart", calls)
        measure(label + " analysis", [partial(analyze, c, dt.date(2026, 6, 1)) for c in charts])
        measure(label + " 3 reports", [
            lambda c=c, day=day: build_drafts(dict(client, birth_date=day, time_unknown=unknown),
                                               "中文", "2026-06-01", c,
                                               (("client", "guarded"), ("internal", "guarded"),
                                                ("internal", "unfiltered")))
            for c, day in zip(charts, dates)])


if __name__ == "__main__":
    main()
