"""Boundary behaviour of the calendar core, checked with synthetic births."""
import datetime as dt
from zoneinfo import ZoneInfo

import pytest

import bazi_engine
from bazi_engine import (calculate_bazi, current_luck_index, flow_year, liu_ri,
                         liu_yue, time_variants)

TZ = "Asia/Shanghai"
NY = "America/New_York"
DAY = dt.timedelta(days=1)
NOON = dt.time(12, 0)


def chart(date, time, gender="Male", tz=TZ, **kw):
    return calculate_bazi(date, time, tz, gender, **kw)


# ---------------------------------------------------------------------------
# 大运 change-over and the 流年 each cycle covers
# ---------------------------------------------------------------------------

# Births whose cycles change before, on, just after and long after 立春.
BIRTHS = [(dt.date(2000, 1, 15), "Male"), (dt.date(1990, 6, 15), "Male"),
          (dt.date(1990, 6, 15), "Female"), (dt.date(1984, 2, 4), "Male"),
          (dt.date(1976, 2, 29), "Female")]


# 1980-08-25 at noon starts on 1985-02-04, exactly a 立春 date.
BIRTHS.append((dt.date(1980, 8, 25), "Male"))


@pytest.mark.parametrize("birth", BIRTHS)
def test_every_day_of_a_cycle_has_exactly_one_annual_pillar(birth):
    day, gender = birth
    c = chart(day, NOON, gender)
    for i, cycle in enumerate(c["luck"]["da_yun"]):
        years = cycle["liu_nian"]
        assert years[0]["start_date"] == cycle["start_date"]
        assert years[-1]["end_date"] == cycle["end_date"]
        assert all(a["end_date"] == b["start_date"] for a, b in zip(years, years[1:]))
        assert years[0]["age"] == cycle["start_age"]
        assert not any(x["partial"] for x in years[1:-1])
        for x in years:
            first = dt.date.fromisoformat(x["start_date"])
            last = dt.date.fromisoformat(x["end_date"]) - DAY
            assert first <= last
            assert flow_year(first) == flow_year(last) == x["year"]
            assert current_luck_index(c, first) == current_luck_index(c, last) == i


def test_change_over_year_is_shared_by_both_cycles():
    a, b = chart(dt.date(1990, 6, 15), NOON)["luck"]["da_yun"][:2]
    old, new = a["liu_nian"][-1], b["liu_nian"][0]
    assert old["year"] == new["year"] == 2007
    assert old["ganzhi"] == new["ganzhi"] == "丁亥"
    assert old["partial"] and new["partial"]
    assert (old["start_date"], old["end_date"]) == ("2007-02-04", b["start_date"])
    assert (new["start_date"], new["end_date"]) == (b["start_date"], "2008-02-04")


def test_flow_year_of_a_datetime_uses_the_li_chun_instant():
    # 立春 2000 was at 20:40 UTC+8, i.e. 07:40 in New York.
    assert flow_year(dt.date(2000, 2, 4)) == 2000
    assert flow_year(dt.datetime(2000, 2, 4, 20, 40)) == 1999
    assert flow_year(dt.datetime(2000, 2, 4, 20, 41)) == 2000
    ny = ZoneInfo(NY)
    assert flow_year(dt.datetime(2000, 2, 4, 7, 40, tzinfo=ny)) == 1999
    assert flow_year(dt.datetime(2000, 2, 4, 7, 41, tzinfo=ny)) == 2000


# ---------------------------------------------------------------------------
# 流月 / 流日 at the 节 instants
# ---------------------------------------------------------------------------

def test_flowing_days_cover_the_month_without_gaps():
    for year in (2000, 2026):
        months = liu_yue(year, "壬")
        for i, m in enumerate(months):
            days = liu_ri(year, i, "壬")
            assert (days[0]["date"], days[0]["start_time"]) == (m["start"], m["start_time"])
            assert (days[-1]["date"], days[-1]["end_time"]) == (m["end"], m["end_time"])
            assert {d["start_time"] for d in days[1:]} == {"00:00"}
            assert {d["end_time"] for d in days[:-1]} == {"24:00"}
            dates = [dt.date.fromisoformat(d["date"]) for d in days]
            assert all(b - a == DAY for a, b in zip(dates, dates[1:]))
    july, august = liu_ri(2026, 5, "壬"), liu_ri(2026, 6, "壬")
    assert (july[-1]["date"], july[-1]["end_time"]) == ("2026-08-07", "19:42")
    assert (august[0]["date"], august[0]["start_time"]) == ("2026-08-07", "19:42")
    assert july[-1]["ganzhi"] == august[0]["ganzhi"]


@pytest.mark.parametrize("year", [1901, 1984, 2000, 2026, 2099])
def test_flowing_months_match_natal_month_pillars_at_the_edges(year):
    minute = dt.timedelta(minutes=1)
    for m in liu_yue(year, "甲"):
        at = dt.datetime.fromisoformat(f"{m['start']}T{m['start_time']}")
        before, after = (chart(t.date(), t.time(), tz="Etc/GMT-8")["pillars"]
                         for t in (at - minute, at + minute))
        assert after["month"]["ganzhi"] == m["ganzhi"] != before["month"]["ganzhi"]


@pytest.mark.parametrize("index", [-1, 12, None])
def test_flowing_days_reject_a_month_outside_the_year(index):
    with pytest.raises(ValueError, match="month_index"):
        liu_ri(2026, index, "壬")


# ---------------------------------------------------------------------------
# Early and late 子 hour
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("clock, sect2, sect1", [
    (dt.time(22, 59), ("己丑", "乙亥"), ("己丑", "乙亥")),
    (dt.time(23, 0), ("己丑", "丙子"), ("庚寅", "丙子")),
    (dt.time(23, 59), ("己丑", "丙子"), ("庚寅", "丙子")),
    (dt.time(0, 0), ("己丑", "甲子"), ("己丑", "甲子")),
])
def test_zi_hour_schools_differ_only_in_the_late_zi_day(clock, sect2, sect1):
    day = dt.date(2020, 6, 15)
    for sect, expected in ((2, sect2), (1, sect1)):
        c = chart(day, clock, sect=sect)
        assert tuple(c["pillars"][r]["ganzhi"] for r in ("day", "hour")) == expected
        assert c["day_master"]["stem"] == expected[0][0]
    assert chart(day, clock) == chart(day, clock, sect=2)


# ---------------------------------------------------------------------------
# Unknown birth time: sampling, daylight saving, local mean time
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("day, tz", [
    (dt.date(1990, 6, 15), TZ),                       # summer time all day
    (dt.date(1989, 5, 5), TZ),                        # 立夏 under summer time
    (dt.date(2000, 2, 4), NY),                        # 立春
    (dt.date(2021, 3, 14), NY),                       # 23-hour day
    (dt.date(2021, 11, 7), NY),                       # 25-hour day, 立冬
    (dt.date(2018, 11, 4), "America/Sao_Paulo"),      # midnight skipped
    (dt.date(2021, 4, 4), "Australia/Lord_Howe"),     # half-hour change
    (dt.date(2000, 2, 4), "Asia/Kathmandu"),          # +05:45
])
@pytest.mark.parametrize("sect", [1, 2])
def test_unknown_time_sampling_misses_no_possible_chart(day, tz, sect):
    c = chart(day, None, tz=tz, sect=sect)
    variants = time_variants(c)
    seen = {tuple(p["ganzhi"] for p in v["pillars"].values()) for v in variants}
    assert {v["meta"]["local_time"][:10] for v in variants} == {day.isoformat()}
    possible, starts = set(), set()
    for m in range(0, 24 * 60, 7):
        clock = dt.time(m // 60, m % 60)
        if bazi_engine.local_time_status(day, clock, tz) == "gap":
            continue
        for fold in (0, 1):
            known = chart(day, clock, tz=tz, sect=sect, fold=fold)
            possible.add(tuple(p["ganzhi"] for p in known["pillars"].values()))
            starts.add(known["luck"]["start_solar_date"])
    assert possible <= seen
    earliest, latest = c["meta"]["luck_start_range"]
    assert earliest <= min(starts) and max(starts) <= latest


@pytest.mark.parametrize("sect, first, last", [(2, "00:00", "00:59"), (1, "23:00", "23:59")])
def test_unknown_time_discloses_daylight_saving(sect, first, last):
    day = dt.date(1990, 6, 15)
    meta = chart(day, None, sect=sect)["meta"]
    assert meta["dst_minutes"] == 60
    # The pillar named in the note is the one a known time would mention.
    known = chart(day, dt.time.fromisoformat(first), sect=sect)["meta"]
    other = "辛亥" if sect == 1 else "庚戌"
    for lang in ("zh", "en"):
        note = meta[f"time_note_{lang}"]
        assert f"{first}–{last}" in note and other in note
        assert other in known[f"time_note_{lang}"]


def test_unknown_time_without_daylight_saving_stays_silent():
    meta = chart(dt.date(1995, 6, 15), None)["meta"]
    assert meta["dst_minutes"] == 0
    assert "夏令时" not in meta["time_note_zh"]
    assert "Daylight" not in meta["time_note_en"]


def test_unknown_time_on_a_clock_change_day():
    spring = chart(dt.date(2021, 3, 14), None, tz=NY)["meta"]
    assert spring["dst_minutes"] == 60 and "部分时段" in spring["time_note_zh"]
    assert "若按标准时" not in spring["time_note_zh"]    # midnight was standard time
    autumn = chart(dt.date(2021, 11, 7), None, tz=NY)["meta"]
    assert "部分时段" in autumn["time_note_zh"]
    assert "00:00–00:59" in autumn["time_note_zh"]


@pytest.mark.parametrize("day, tz", [(dt.date(1900, 3, 6), TZ),
                                     (dt.date(1930, 2, 4), "Europe/Amsterdam")])
def test_candidate_edges_are_exact_under_local_mean_time(day, tz):
    # Offsets such as +08:05:43 do not line up with whole UTC minutes.
    candidates = chart(day, None, tz=tz)["meta"]["pillar_candidates"]
    assert len(candidates) == 2
    for x in candidates:
        for edge in ("from", "to"):
            known = chart(day, dt.time.fromisoformat(x[edge]), tz=tz)
            assert known["pillars"]["month"]["ganzhi"] == x["month"]


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("sect", [0, 3, "1", None])
def test_unknown_sect_is_rejected(sect):
    for clock in (dt.time(23, 30), None):
        with pytest.raises(ValueError, match="sect"):
            chart(dt.date(1990, 6, 15), clock, sect=sect)


def test_birth_time_with_its_own_zone_is_rejected():
    with pytest.raises(ValueError, match="tz_name"):
        chart(dt.date(1990, 6, 15), dt.time(1, 0, tzinfo=dt.timezone.utc))


def test_dates_before_the_gregorian_calendar_are_rejected():
    for day in (dt.date(1500, 3, 1), dt.date(1582, 10, 10), dt.date(1582, 12, 31)):
        for clock in (NOON, None):
            with pytest.raises(ValueError, match="1583"):
                chart(day, clock)
    # Day pillars run without a break from the first supported date.
    a, b = (chart(dt.date(1583, 1, 1) + n * DAY, NOON)["pillars"]["day"]["ganzhi"]
            for n in (0, 1))
    assert (bazi_engine.ganzhi_index(b) - bazi_engine.ganzhi_index(a)) % 60 == 1
