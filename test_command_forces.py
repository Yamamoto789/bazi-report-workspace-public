"""Check calendar boundaries and natal forces separately from the report templates."""
import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from bazi_core import analyze_core, core_sections
from bazi_engine import _month_start_end, calculate_bazi, time_variants
from bazi_structure import natal_structure
from bazi_strength import analyze_strength
from test_rule_engine import make, pillars_chart

SECOND = dt.timedelta(seconds=1)
DAY = dt.timedelta(days=1)


def at(m, zone="Asia/Shanghai", **kwargs):
    local = m.replace(tzinfo=ZoneInfo("Asia/Shanghai")).astimezone(ZoneInfo(zone))
    return calculate_bazi(local.date(), local.time(), zone, "Male", fold=local.fold, **kwargs)


@pytest.mark.parametrize("index,stems,cuts", [
    (0, "戊丙甲", [5, 10]), (1, "甲乙", [7]), (2, "乙壬戊", [7, 12]),
    (3, "戊庚丙", [7, 12]), (4, "丙丁", [7]), (5, "丁甲己", [7, 12]),
    (6, "戊壬庚", [5, 10]), (7, "庚辛", [7]), (8, "辛丙戊", [7, 12]),
    (9, "戊甲壬", [5, 10]), (10, "壬癸", [7]), (11, "癸庚己", [7, 12]),
])
def test_each_phase_is_half_open_including_cross_year_month(index, stems, cuts):
    start, end = _month_start_end(2024, index)
    edges = [start] + [start + d * DAY for d in cuts] + [end]
    for n, stem in enumerate(stems):
        for t in (edges[n], edges[n + 1] - SECOND):
            c = at(t)
            phase = c["meta"]["month_command"]
            assert phase["stem"] == stem and phase["phase"] == n + 1
            assert phase["month"] == c["pillars"]["month"]["ganzhi"]
            assert phase["start"] == edges[n].isoformat()
            assert phase["end"] == edges[n + 1].isoformat()
            assert phase["elapsed_seconds"] == (t - start).total_seconds()
    assert at(end)["meta"]["month_command"]["elapsed_seconds"] == 0


def test_jie_not_mid_month_term_drives_command_and_no_solar_clock_drift():
    moment = dt.datetime(2024, 2, 24, 12)
    c = at(moment)
    assert c["meta"]["birth_term"]["name"] == "雨水"
    expected = c["meta"]["month_command"]
    assert expected["jie"] == "立春" and expected["stem"] == "甲"
    for zone in ("UTC", "Australia/Sydney", "Asia/Kathmandu", "America/New_York"):
        assert at(moment, zone, longitude=-90)["meta"]["month_command"] == expected


def test_unknown_hour_samples_both_sides_of_switch_in_one_hour_pillar():
    chart = make(dt.date(2024, 2, 9), None)
    assert not chart["meta"]["ambiguous_pillars"]
    readings = {v["meta"]["month_command"]["stem"] for v in time_variants(chart)
                if v["pillars"]["hour"]["branch"] == "申"}
    assert readings == {"戊", "丙"}
    r = analyze_core(chart)
    assert r["structure"]["command"] == dict(status="unknown", stem=None, possible=["戊", "丙"])
    assert r["yongshen"]["status"] == "withheld"
    assert "戊 / 丙" in str(core_sections(r, "中文"))


def test_carry_over_qi_does_not_invent_a_hidden_stem_root_or_pattern():
    data = natal_structure(make(dt.date(2024, 3, 7)))
    assert data["command"]["stem"] == "甲" and not data["command"]["in_hidden"]
    assert [h["stem"] for h in data["month_qi"]] == ["乙"]
    assert not any(r["commanding"] for f in data["forces"].values() for r in f["roots"])
    assert all(c["stem"] == "乙" for c in data["candidates"])


def test_same_four_pillars_at_the_phase_switch_change_strength_without_extra_votes():
    moment = dt.datetime(2023, 8, 13, 2, 22, 53)
    c, d = at(moment - SECOND), at(moment)
    assert c["pillars"] == d["pillars"]
    a, b = [analyze_core(chart) for chart in (c, d)]
    x, y = a["strength"], b["strength"]
    assert x["outside_support"] == y["outside_support"] == 3
    assert x["reason"] == "variable_season" and y["reason"] == "rooted_aid"
    assert x["status"] == "review" and y["status"] == "strong"
    assert a["yongshen"]["elements"] == []
    assert (a["structure"]["command"]["stem"], b["structure"]["command"]["stem"]) == ("戊", "壬")
    assert any(r["commanding"] for r in y["roots"])


def test_nonmatching_calendar_month_is_not_borrowed_for_manual_pillars():
    data = natal_structure(pillars_chart("甲子", "丙寅", "甲戌", "己巳"))
    assert data["command"]["status"] == "unavailable"
    assert not any(r["commanding"] for r in data["roots"])


def forces(gz):
    return natal_structure(pillars_chart(*gz.split()))["forces"]


def test_distant_secondary_root_differs_from_local_root_without_removing_either():
    far = forces("甲辰 丙午 甲午 丙午")["day"]
    near = forces("丙午 丙午 甲午 甲辰")["day"]
    assert [x["roots"][0]["stem"] for x in (far, near)] == ["乙", "乙"]
    assert (far["root_level"], near["root_level"]) == ("fragile", "limited")


def test_bound_or_checked_once_with_distant_pair_retained():
    f = forces("壬子 戊戌 甲寅 丁未")
    assert f["year"]["bound_by"] == ["hour"]
    assert f["year"]["checked_by"] == ["month"]
    assert f["year"]["root_level"] == "firm" and f["year"]["effective"] == "limited"
    assert f["hour"]["effective"] == f["hour"]["root_level"]
    bound = forces("壬寅 辛卯 甲午 己未")["day"]
    assert bound["bound_by"] == ["hour"] and bound["effective"] == "limited"
    assert bound["indirect_checks"] == ["month"]


@pytest.mark.parametrize("gz,status,reason", [
    ("庚申 丙申 庚寅 庚辰", "review", "thin_support"),
    ("丙寅 癸酉 己巳 壬寅", "balanced", "root_relief"),
    ("戊寅 辛亥 丁巳 戊子", "weak", "root_damage"),
])
def test_stem_constraints_change_raw_support_conclusion(gz, status, reason):
    s = analyze_strength(pillars_chart(*gz.split()))
    assert (s["status"], s["reason"]) == (status, reason)
    if reason == "root_damage":
        assert s["effective_pressure"] and not s["effective_aid"]
        assert all(r["quality"] == "fragile" for r in s["roots"])


def test_preferred_path_informs_only_its_own_element_route_and_both_languages():
    from rule_engine import analyze, render_sections

    chart = make(dt.date(1991, 10, 30), dt.time(0, 12))
    findings = analyze(chart, dt.date(2026, 1, 1))
    r = findings[0]["core"]
    p, y = r["pattern"], r["yongshen"]
    assert [c["god"] for c in p["candidates"]] == ["正官", "偏印"]
    assert p["decision"]["status"] == "preferred" and "command_lead" in p["decision"]["reasons"]
    assert y["pattern_god"] == "正官" and y["elements"] == ["fire"]
    assert y["support_gods"] == p["candidates"][0]["support_gods"]
    assert "暂以正官格为先" in render_sections(findings, "中文")["guidance"]
    assert "provisionally preferred" in render_sections(findings, "English")["guidance"]


def test_preferred_is_still_subject_to_strength_and_limited_relief_is_not_usable():
    balanced = analyze_core(make(dt.date(1981, 10, 22), dt.time(12, 12)))
    assert balanced["pattern"]["decision"]["status"] == "preferred"
    assert balanced["yongshen"]["review_reasons"] == ["balanced"]
    chart = make(dt.date(1990, 1, 2), dt.time(6, 32))
    r = analyze_core(chart)
    assert r["pattern"]["status"] == "candidate"
    assert r["pattern"]["decision"]["status"] == "unresolved"
    assert "limited_relief" in r["yongshen"]["review_reasons"]
    assert not r["yongshen"]["elements"]
