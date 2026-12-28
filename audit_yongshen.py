"""Reproduce decision coverage and two model comparisons, without opening the professional form."""
from collections import Counter
import datetime as dt
import json
from pathlib import Path

from bazi_engine import ENGINE_VERSION, calculate_bazi
from bazi_core import analyze_core
from validate_cases import blind_sheet, compare_yongshen, read_json

DOCS = Path(__file__).parent / "docs"


def coverage():
    tiers, held = Counter(), Counter()
    second, thermal, helpers = Counter(), Counter(), Counter()
    paths, pressure, bridges, imbalances = Counter(), Counter(), Counter(), Counter()
    for i in range(480):
        day = dt.date(1980, 1, 1) + dt.timedelta(days=i * 29)
        zone = ("Asia/Shanghai", "Australia/Sydney", "Europe/London")[i % 3]
        chart = calculate_bazi(day, dt.time(i % 24, 32), zone, ("Male", "Female")[i % 2])
        a = analyze_core(chart)
        y = a["yongshen"]
        d = y["decision"]
        paths.update(p["grade"] for p in a["flow"]["paths"])
        remedy = y["remedy"]
        if remedy["bridge"] and not remedy["hold"]:
            bridges[remedy["bridge"]["grade"]] += 1
        if remedy["pressures"]:
            imbalances["charts"] += 1
            pressure.update(p["grade"] for p in remedy["pressures"])
        if remedy["adverse"]:
            imbalances["feeds_pressure"] += 1
        if remedy["breaks"]:
            imbalances["pattern_cases"] += 1
        if check := a["strength"]["second_pass"]:
            second[check["status"]] += 1
        if scope := a["climate"].get("thermal"):
            thermal[scope["state"]] += 1
        for k in ("effective", "limited", "restricted"):
            if y["helper_check"][k]:
                helpers[k] += 1
        tiers[d["tier"]] += 1
        if not d["primary"]:
            held[d["reasons"][0]] += 1
    return dict(cases=sum(tiers.values()), tiers=tiers, no_first_choice=held,
                flow_paths=paths, pressure_routes=pressure, assessed_bridges=bridges,
                remedy_incidences=imbalances, reassessment=second, acute_climate=thermal, helper_incidences=helpers)


def development_sheet():
    records = read_json(DOCS / "synthetic-model-labels.json")
    form = blind_sheet(records)
    form["reviewer"] = dict(kind="model", id="model-claude-opus-5-6")
    for record, row in zip(records, form["cases"], strict=True):
        # No definite choice in three legacy cases. Do not infer a defer label.
        if "elements" in record["expected"]:
            first, = record["expected"]["elements"]
            row.update(decision="select", primary=first)
    return form


if __name__ == "__main__":
    print(json.dumps(dict(engine=ENGINE_VERSION, synthetic_calendar=coverage(),
                          development_12=compare_yongshen([development_sheet()])["summary"],
                          model_24=compare_yongshen([read_json(DOCS / "validation-model-24.json")])["summary"]),
                     ensure_ascii=False, indent=2))
