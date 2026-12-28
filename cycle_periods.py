"""Clip the month and day drill-down to the selected luck cycle."""
from bazi_engine import liu_ri, liu_yue


def months_in_cycle(annual: dict, day_stem: str) -> list[dict]:
    start, end = annual["start_date"], annual["end_date"]
    months = []
    calendar = liu_yue(annual["year"], day_stem)
    # A natural year ends at the instant of 立春. Only a cycle cut ends
    # at midnight. Preserve the pre-term hours of the last day.
    natural_end = end == calendar[-1]["end"]
    for month in calendar:
        if month["start"] >= end or month["end"] < start:
            continue
        if month["end"] == start and month["end_time"] == "00:00":
            continue
        # Copy before clipping: liu_yue entries are shared by the calendar cache.
        part = dict(month)
        if month["start"] < start:
            part.update(start=start, start_time="00:00")
        if not natural_end and month["end"] >= end:
            part.update(end=end, end_time="00:00")
        months.append(part)
    return months


def days_in_cycle(annual: dict, month_index: int, day_stem: str) -> list[dict]:
    end = annual["end_date"]
    natural_end = end == liu_yue(annual["year"], day_stem)[-1]["end"]
    return [d for d in liu_ri(annual["year"], month_index, day_stem)
            if annual["start_date"] <= d["date"]
            and (d["date"] < end or (natural_end and d["date"] == end))]
