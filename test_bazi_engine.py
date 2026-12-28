import datetime as dt

import pytest

from bazi_engine import (branch_relations, calculate_bazi, current_luck_index,
                         day_void_branches, derive_column, flow_year,
                         ganzhi_index, liu_ri, liu_yue, local_time_status,
                         stem_relations, ten_god, time_variants, twelve_stage,
                         void_pair)

TZ = "Asia/Shanghai"


def chart(date, time, gender="Male", tz=TZ):
    return calculate_bazi(date, time, tz, gender)


def test_li_chun_year_boundary_not_lunar_new_year():
    before = chart(dt.date(2000, 2, 3), dt.time(12, 0))
    after = chart(dt.date(2000, 2, 5), dt.time(12, 0))
    assert before["pillars"]["year"]["ganzhi"] == "己卯"
    assert after["pillars"]["year"]["ganzhi"] == "庚辰"
    assert before["pillars"]["month"]["ganzhi"] == "丁丑"
    assert after["pillars"]["month"]["ganzhi"] == "戊寅"


def _find_lichun_instant_cst(year: int) -> dt.datetime:
    """Bisect the Li Chun instant (CST, minute precision) via the engine."""
    lo = dt.datetime(year, 2, 2, 0, 0)
    hi = dt.datetime(year, 2, 6, 0, 0)
    old_year = chart(lo.date(), lo.time())["pillars"]["year"]["ganzhi"]
    while (hi - lo) > dt.timedelta(minutes=1):
        mid = lo + (hi - lo) / 2
        mid = mid.replace(second=0, microsecond=0)
        if chart(mid.date(), mid.time())["pillars"]["year"]["ganzhi"] == old_year:
            lo = mid
        else:
            hi = mid
    return hi.replace(tzinfo=dt.timezone(dt.timedelta(hours=8)))


def test_timezone_conversion_at_li_chun():
    """A New York birth must flip year pillar at the same absolute instant."""
    flip_cst = _find_lichun_instant_cst(2000)
    ny = "America/New_York"
    from zoneinfo import ZoneInfo

    before_ny = (flip_cst - dt.timedelta(minutes=30)).astimezone(ZoneInfo(ny))
    after_ny = (flip_cst + dt.timedelta(minutes=30)).astimezone(ZoneInfo(ny))

    c_before = chart(before_ny.date(), before_ny.time(), tz=ny)
    c_after = chart(after_ny.date(), after_ny.time(), tz=ny)
    assert c_before["pillars"]["year"]["ganzhi"] == "己卯"
    assert c_after["pillars"]["year"]["ganzhi"] == "庚辰"

    # A same-clock-time birth in China falls on the other side of the boundary:
    # the conversion, not the wall clock, must decide.
    c_naive = chart(before_ny.date(), before_ny.time(), tz=TZ)
    assert c_naive["pillars"]["year"]["ganzhi"] == "己卯"
    assert before_ny.date() == dt.date(2000, 2, 4)


def test_day_and_hour_follow_local_clock():
    ny = "America/New_York"
    noon = chart(dt.date(2020, 6, 15), dt.time(12, 0), tz=ny)
    cst_noon = chart(dt.date(2020, 6, 15), dt.time(12, 0), tz=TZ)
    # Same local date → same day pillar, regardless of zone.
    assert noon["pillars"]["day"]["ganzhi"] == cst_noon["pillars"]["day"]["ganzhi"]
    # Local noon is always a 午 hour.
    assert noon["pillars"]["hour"]["branch"] == "午"
    assert cst_noon["pillars"]["hour"]["branch"] == "午"


def test_zi_hour_branches():
    late = chart(dt.date(2020, 6, 15), dt.time(23, 30))
    early = chart(dt.date(2020, 6, 16), dt.time(0, 30))
    assert late["pillars"]["hour"]["branch"] == "子"
    assert early["pillars"]["hour"]["branch"] == "子"
    # Default sect 2: the 23:00–24:00 birth keeps the same day pillar.
    same_day = chart(dt.date(2020, 6, 15), dt.time(12, 0))
    assert late["pillars"]["day"]["ganzhi"] == same_day["pillars"]["day"]["ganzhi"]


# ---------------------------------------------------------------------------
# Unknown birth time + invariants
# ---------------------------------------------------------------------------

def test_unknown_birth_time():
    c = calculate_bazi(dt.date(1990, 6, 15), None, TZ, "Female")
    assert c["pillars"]["hour"] is None
    assert c["meta"]["approximate_time"] is True
    assert sum(c["element_counts"].values()) == 6


def test_invalid_inputs():
    with pytest.raises(ValueError):
        calculate_bazi(dt.date(1990, 6, 15), dt.time(12, 0), "Mars/Olympus", "Male")
    with pytest.raises(ValueError):
        calculate_bazi(dt.date(1990, 6, 15), dt.time(12, 0), TZ, "other")


def test_ganzhi_index_and_void():
    assert ganzhi_index("甲子") == 0
    assert ganzhi_index("壬子") == 48
    assert ganzhi_index("癸亥") == 59
    assert day_void_branches("壬子") == ("寅", "卯")
    assert day_void_branches("壬戌") == ("子", "丑")
    assert day_void_branches("甲子") == ("戌", "亥")


def test_ten_god_full_table_spot_checks():
    # Day master 戊 (yang earth) — used by the Phase 1 sample chart.
    assert ten_god("戊", "甲") == "七杀"
    assert ten_god("戊", "丙") == "偏印"
    assert ten_god("戊", "癸") == "正财"
    assert ten_god("戊", "辛") == "伤官"
    assert ten_god("戊", "己") == "劫财"
    # Day master 辛 (yin metal).
    assert ten_god("辛", "戊") == "正印"
    assert ten_god("辛", "丁") == "七杀"
    assert ten_god("辛", "乙") == "偏财"
    assert ten_god("辛", "甲") == "正财"


def test_relations_synthetic():
    assert stem_relations(["丙", "辛", "壬"]) == ["丙辛合水", "丙壬相冲"]
    # Full trine suppresses its component half-combines.
    assert branch_relations(["申", "子", "辰"]) == ["申子辰三合水"]
    # The classic 寅巳申 tangle: combine, clash, punishment, harm, break.
    assert branch_relations(["寅", "巳", "申"]) == [
        "巳申六合水", "寅申相冲", "寅巳申三刑", "寅巳相害", "巳申相破"]
    assert "午午自刑" in branch_relations(["午", "午"])


def test_derive_column():
    col = derive_column("丙申", "辛")
    assert col["ten_god"] == "正官"
    assert col["na_yin"] == "山下火"
    assert col["stage_day"] == "帝旺"              # 辛 on 申
    assert col["stage_self"] == "病"               # 丙 on 申
    assert col["void_pair"] == ["辰", "巳"]
    assert [h["stem"] for h in col["hidden"]] == ["庚", "壬", "戊"]


def test_twelve_stage_and_void_helpers():
    assert twelve_stage("甲", "亥") == "长生"
    assert twelve_stage("乙", "午") == "长生"      # yin stem, reverse
    assert twelve_stage("乙", "巳") == "沐浴"
    assert twelve_stage("壬", "子") == "帝旺"
    assert void_pair("甲子") == ("戌", "亥")


def test_liu_yue_flowing_months():
    # 2026 丙午 → 庚寅…辛丑 (五虎遁).
    ly = liu_yue(2026, "壬")
    assert [m["ganzhi"] for m in ly] == [
        "庚寅", "辛卯", "壬辰", "癸巳", "甲午", "乙未",
        "丙申", "丁酉", "戊戌", "己亥", "庚子", "辛丑"]
    assert ly[0]["jie"] == "立春" and ly[0]["start"] == "2026-02-04"
    assert ly[5]["jie"] == "小暑" and ly[5]["start"] == "2026-07-07"
    assert ly[11]["start"] == "2027-01-05"          # 丑月 crosses the year
    # ten gods vs 壬 day master
    assert [m["ten_god"] for m in ly[:4]] == ["偏印", "正印", "比肩", "劫财"]


def test_liu_ri_flowing_days():
    # 未月 (index 5, 小暑 → 立秋) of 2026; day pillars from the calendar backend.
    lr = liu_ri(2026, 5, "壬")
    assert lr[0]["date"] == "2026-07-07"            # 小暑
    assert lr[-1]["date"] == "2026-08-07"           # 立秋 day, until 19:42
    by_date = {x["date"]: x for x in lr}
    assert by_date["2026-07-16"]["ganzhi"] == "辛卯"
    assert by_date["2026-07-16"]["ten_god"] == "正印"
    assert by_date["2026-07-19"]["ganzhi"] == "甲午"
    # 丑月 spills into the next calendar year
    lr2 = liu_ri(2026, 11, "壬")
    assert lr2[0]["date"] == "2027-01-05"
    assert lr2[-1]["date"] == "2027-02-04"          # 立春 day


# ---------------------------------------------------------------------------
# Instants: fixed UTC+8, daylight saving, repeated and skipped clock times
# ---------------------------------------------------------------------------

NY = "America/New_York"


def test_solar_terms_use_fixed_utc8_not_shanghai_dst():
    # 立夏 1989 fell at 20:53 UTC+8, i.e. 21:53 on the Shanghai summer clock.
    before = chart(dt.date(1989, 5, 5), dt.time(21, 30))
    after = chart(dt.date(1989, 5, 5), dt.time(22, 0))
    assert before["meta"]["beijing_time"] == "1989-05-05 20:30"
    assert before["pillars"]["month"]["ganzhi"] == "戊辰"
    assert after["pillars"]["month"]["ganzhi"] == "己巳"


def test_daylight_saving_is_disclosed_and_clock_pillars_kept():
    c = chart(dt.date(1990, 6, 15), dt.time(13, 30))
    assert c["meta"]["dst_minutes"] == 60
    assert c["pillars"]["hour"]["ganzhi"] == "乙未"          # clock time
    assert "甲午" in c["meta"]["time_note_zh"]               # standard time
    assert "甲午" in c["meta"]["time_note_en"]
    winter = chart(dt.date(1990, 12, 15), dt.time(13, 30))["meta"]
    assert winter["dst_minutes"] == 0
    assert winter["time_note_zh"] == winter["time_note_en"] == ""
    assert winter["ambiguous_pillars"] is False


def test_repeated_clock_time_needs_fold():
    day, clock = dt.date(2021, 11, 7), dt.time(1, 30)
    assert local_time_status(day, clock, NY) == "ambiguous"
    with pytest.raises(ValueError, match="fold=0"):
        calculate_bazi(day, clock, NY, "Male")
    first = calculate_bazi(day, clock, NY, "Male", fold=0)
    second = calculate_bazi(day, clock, NY, "Male", fold=1)
    assert first["meta"]["beijing_time"] == "2021-11-07 13:30"
    assert second["meta"]["beijing_time"] == "2021-11-07 14:30"
    with pytest.raises(ValueError):
        calculate_bazi(day, clock, NY, "Male", fold=2)


def test_skipped_clock_time_is_rejected_with_any_fold():
    day, clock = dt.date(2021, 3, 14), dt.time(2, 30)
    assert local_time_status(day, clock, NY) == "gap"
    for fold in (None, 0, 1):
        with pytest.raises(ValueError, match="never existed"):
            calculate_bazi(day, clock, NY, "Male", fold=fold)
    assert local_time_status(day, dt.time(12, 0), NY) == "ok"
    # Samoa skipped this whole date when it crossed the date line.
    with pytest.raises(ValueError, match="never existed"):
        calculate_bazi(dt.date(2011, 12, 30), None, "Pacific/Apia", "Male")


def test_birth_term_is_never_in_the_future():
    # 立春 2000 was at 20:40 UTC+8: earlier that day 大寒 is still in force.
    before = chart(dt.date(2000, 2, 4), dt.time(12, 0))["meta"]["birth_term"]
    after = chart(dt.date(2000, 2, 4), dt.time(21, 0))["meta"]["birth_term"]
    assert before["name"] == "大寒" and before["days_after"] == 14
    assert (after["name"], after["days_after"], after["hours_after"]) == ("立春", 0, 0)


# ---------------------------------------------------------------------------
# Unknown birth time
# ---------------------------------------------------------------------------

def test_unknown_time_on_an_ordinary_day():
    c = chart(dt.date(1990, 6, 15), None)
    meta = c["meta"]
    assert meta["ambiguous_pillars"] is False
    assert len(meta["pillar_candidates"]) == 1
    earliest, latest = meta["luck_start_range"]
    assert earliest < c["luck"]["start_solar_date"] < latest
    for note in (meta["time_note_zh"], meta["time_note_en"]):
        assert earliest in note and latest in note
    variants = time_variants(c)
    assert len(variants) == 13                       # 12 时辰, early/late 子 apart
    assert all(v["pillars"]["hour"] for v in variants)
    assert time_variants(chart(dt.date(1990, 6, 15), dt.time(12, 0))) == []


def test_unknown_time_on_li_chun_lists_every_candidate():
    c = chart(dt.date(2000, 2, 4), None)
    meta = c["meta"]
    assert meta["ambiguous_pillars"] is True
    a, b = meta["pillar_candidates"]
    assert (a["from"], a["to"], a["year"], a["month"]) == ("00:00", "20:40", "己卯", "丁丑")
    assert (b["from"], b["to"], b["year"], b["month"]) == ("20:41", "23:59", "庚辰", "戊寅")
    assert (a["luck_direction"], b["luck_direction"]) == ("reverse", "forward")
    for note in (meta["time_note_zh"], meta["time_note_en"]):
        assert all(x in note for x in ("己卯", "丁丑", "庚辰", "戊寅", "20:40", "20:41"))
    # The edges really are the last/first minute of each candidate.
    assert chart(dt.date(2000, 2, 4), dt.time(20, 40))["pillars"]["year"]["ganzhi"] == "己卯"
    assert chart(dt.date(2000, 2, 4), dt.time(20, 41))["pillars"]["year"]["ganzhi"] == "庚辰"


def test_unknown_time_sect_1_late_zi_day_is_a_candidate():
    c = calculate_bazi(dt.date(1990, 6, 15), None, TZ, "Male", sect=1)
    assert c["meta"]["ambiguous_pillars"] is True
    assert [x["from"] for x in c["meta"]["pillar_candidates"]] == ["00:00", "23:00"]


# ---------------------------------------------------------------------------
# Luck cycles: nominal age and exact change-over
# ---------------------------------------------------------------------------

def test_nominal_age_counts_li_chun_years():
    # Born January 2000 = still 己卯 (1999), so 2003 is nominal age 5.
    c = chart(dt.date(2000, 1, 15), dt.time(12, 0))
    first = c["luck"]["da_yun"][0]
    assert first["start_date"] == "2003-01-25"          # before 立春 2003
    assert first["start_age"] == 4
    assert [(x["year"], x["age"]) for x in first["liu_nian"][:2]] == [(2002, 4), (2003, 5)]
    assert flow_year(dt.date(2003, 1, 25)) == 2002
    assert flow_year(dt.date(2003, 2, 4)) == 2003


def test_current_luck_index_switches_on_the_exact_day():
    c = chart(dt.date(1990, 6, 15), dt.time(12, 0))
    cycles = c["luck"]["da_yun"]
    assert cycles[0]["start_date"] == c["luck"]["start_solar_date"]
    assert all(a["end_date"] == b["start_date"] for a, b in zip(cycles, cycles[1:]))
    change = dt.date.fromisoformat(cycles[1]["start_date"])
    day = dt.timedelta(days=1)
    assert current_luck_index(c, change - day) == 0
    assert current_luck_index(c, change) == 1
    assert current_luck_index(c, dt.date(1990, 7, 1)) == -1
    last = dt.date.fromisoformat(cycles[-1]["end_date"])
    assert current_luck_index(c, last - day) == len(cycles) - 1
    assert current_luck_index(c, last) == -1


def test_flowing_months_expose_utc8_start_times():
    months = liu_yue(2000, "壬")
    assert (months[0]["start"], months[0]["start_time"]) == ("2000-02-04", "20:40")
    assert all((a["end"], a["end_time"]) == (b["start"], b["start_time"])
               for a, b in zip(months, months[1:]))
    days = liu_ri(2000, 0, "壬")
    assert days[0]["start_time"] == "20:40"
    assert {d["start_time"] for d in days[1:]} == {"00:00"}
