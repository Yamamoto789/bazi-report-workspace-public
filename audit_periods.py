"""Reproduce period coverage with public synthetic inputs, independent of any blind form."""
from collections import Counter
import json

from bazi_core import analyze_core
from bazi_engine import ENGINE_VERSION
from bazi_period import analyze_period, period_lines
from build_demo import chart_for


def run():
    counts, states = Counter(), Counter()
    for i in range(90):
        chart = chart_for(i)
        core = analyze_core(chart)
        snapshot = json.dumps([chart, core])
        for n in (2, 3):
            for j in [None, *range(len(chart["luck"]["da_yun"][n]["liu_nian"]))]:
                r = analyze_period(chart, core, n, j)
                counts[r["status"]] += 1
                if r["transform"]:
                    states.update(e["state"] for e in r["transform"]["events"] if e["scope"] == "dynamic")
                assert r["primary"] is None or r["primary"] not in r["remedy"]["adverse"]
                assert bool(r["primary"]) == (r["status"] in {"restored", "changed", "retained"})
                assert all(all(period_lines(r, lang)) for lang in ("中文", "English"))
        assert snapshot == json.dumps([chart, core])
    return dict(engine=ENGINE_VERSION, charts=90, periods=sum(counts.values()),
                decisions=counts, dynamic_events=states)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
