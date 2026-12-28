"""Period readings of the four schools on synthetic charts only."""
import ast
import copy
import datetime as dt
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

import bazi_period_schools as module
from bazi_arbitration import _clock_premises, arbitrate
from bazi_core import analyze_core
from bazi_engine import GAN, GENERATES, ZHI, calculate_bazi
from bazi_peer import _relations
from bazi_period import analyze_period
from bazi_period_schools import _Board, _read, _rule_period, analyze_period_schools
from bazi_schools import METHODS, _stages, analyze_schools
from build_demo import chart_for
from validate_cases import synthetic_chart

KEYS = {"status", "method", "elements", "summary", "methods", "changes", "counter", "conditions", "start", "end"}
METHOD_KEYS = {"id", "name", "status", "candidates", "summary", "evidence", "counter", "conditions"}
CYCLE = [GAN[i % 10] + ZHI[i % 12] for i in range(60)]


def with_luck(text, decade, annual=None):
    """Four fixed pillars and one hand-picked period, without a calendar."""
    chart = synthetic_chart(text)
    years = [dict(ganzhi=annual, start_date="2004-02-04", end_date="2005-02-04", partial=False)] if annual else []
    chart["luck"] = dict(da_yun=[dict(ganzhi=decade, start_date="2000-01-01", end_date="2010-01-01", liu_nian=years)])
    return chart


def read(text, decade, annual=None):
    chart = with_luck(text, decade, annual)
    return analyze_period_schools(chart, analyze_core(chart), 0, 0 if annual else None)


def method(result, key):
    return next(m for m in result["methods"] if m["id"] == key)


def check_contract(r):
    assert json.loads(json.dumps(r)) == r
    assert KEYS <= set(r)
    assert r["status"] in ("preferred", "conditional", "deferred")
    assert r["start"] < r["end"]
    assert r["summary"].endswith("。") and r["summary"].count("。") == 1
    assert [m["id"] for m in r["methods"]] == list(METHODS)
    for lines in (r["changes"], r["counter"], r["conditions"], r["evidence"]):
        assert all(isinstance(x, str) and x.endswith("。") and "。。" not in x for x in lines)
    assert r["changes"] and r["conditions"]
    for m in r["methods"]:
        assert METHOD_KEYS <= set(m) and not any(k.startswith("_") for k in m)
        assert m["status"] in ("candidate", "withheld", "neutral") and m["name"] == METHODS[m["id"]]
        assert set(m["candidates"]) <= set(GENERATES) and not set(m["candidates"]) & set(m["avoid"])
        assert bool(m["candidates"]) == (m["status"] == "candidate")
        assert m["summary"].endswith("。") and m["difference"].endswith("。") and m["conditions"]
        assert all(x.endswith("。") for k in ("evidence", "counter", "conditions") for x in m[k])
        assert m["counter"] or m["status"] != "withheld"
    if r["status"] == "deferred":
        assert r["method"] is None and r["elements"] == [] and r["counter"]
    else:
        assert r["elements"] and set(r["elements"]) <= set(method(r, r["method"])["candidates"])
        assert [m["id"] for m in r["methods"] if m["verdict"] == "adopted"] == [r["method"]]
    if r["status"] == "preferred":
        assert len(r["elements"]) == 1 and method(r, r["method"])["grade"] == "full"
        assert set(r["elements"]) & set(r["natal"]["elements"])
    if r["turn"] in ("opened", "overturned"):
        assert r["status"] == "conditional"


def test_without_a_period_every_reader_reproduces_the_natal_answer():
    """Any difference reported later therefore comes from the added columns."""
    for n in range(200):
        chart = calculate_bazi(dt.date(1950, 1, 3) + dt.timedelta(days=n * 131), dt.time(n * 5 % 24, 20),
                               "Asia/Shanghai", "Male")
        core = analyze_core(chart)
        s, natal = _stages(chart, core), arbitrate(chart, core)
        b = _Board(chart, s, {}, core["transform"], core["transform"])
        for role, force in core["structure"]["forces"].items():
            assert (b.root_level[role], b.effective[role], b.checked[role], b.bound[role]) == tuple(
                force[k] for k in ("root_level", "effective", "checked_by", "bound_by"))
        rel = _relations(chart["day_master"]["element"])
        methods, power = _read(b, rel)
        for old, new in zip(analyze_schools(chart, core)["methods"], methods, strict=True):
            assert all(old[k] == new[k] for k in ("id", "status", "reason", "candidates", "avoid", "considered"))
        holds, cautions = _clock_premises(chart, s["structure"])
        if not holds:
            ruled = _rule_period(methods, power, b, rel, cautions, natal)
            assert (ruled[0], ruled[2], sorted(ruled[3])) == (
                natal["status"], natal["method"], sorted(natal["elements"]))


def test_calendar_sample_keeps_contract_inputs_and_reaches_every_outcome():
    turns, changed = Counter(), set()
    for i in range(0, 90, 3):
        chart = chart_for(i)
        core = analyze_core(chart)
        before = json.dumps([chart, core])
        for j in [None, *range(len(chart["luck"]["da_yun"][2]["liu_nian"]))]:
            period = analyze_period(chart, core, 2, j)
            kept = copy.deepcopy(period)
            r = analyze_period_schools(chart, core, 2, j, period=period)
            check_contract(r)
            assert period == kept and r == analyze_period_schools(chart, core, 2, j)
            assert (r["start"], r["end"], r["columns"]) == (period["start"], period["end"], period["columns"])
            assert not set("财伤杀阳禄会冲时见无为药调气与运岁对绊动") & set(json.dumps(r, ensure_ascii=False))
            turns[r["turn"]] += 1
            changed |= {m["id"] for m in r["methods"] if m["change"] != "same"}
        assert json.dumps([chart, core]) == before
    assert {"kept", "opened", "suspended", "method_changed", "adjusted", "both_open"} <= set(turns)
    assert changed == set(METHODS)


@pytest.mark.parametrize("text,decade,turn,status,lead,elements", [
    ("辛卯 辛卯 庚申 辛巳", "戊辰", "kept", "preferred", "balance", ["fire"]),
    ("辛卯 辛卯 庚申 辛巳", "丙寅", "suspended", "deferred", None, []),
    ("辛卯 戊戌 戊戌 戊午", "丙寅", "overturned", "conditional", "balance", ["wood"]),
    ("壬辰 乙巳 丁卯 丙午", "庚午", "method_changed", "preferred", "climate", ["water"]),
    ("壬辰 乙巳 丁卯 丙午", "己巳", "suspended", "deferred", None, []),
    ("庚寅 庚辰 丁酉 丙午", "丁卯", "adjusted", "conditional", "pattern", ["wood"]),
    ("己丑 丙子 戊戌 壬子", "丙寅", "opened", "conditional", "balance", ["wood"]),
    ("己丑 丙子 戊戌 壬子", "甲子", "both_open", "deferred", None, []),
])
def test_hand_picked_turns(text, decade, turn, status, lead, elements):
    r = read(text, decade)
    check_contract(r)
    assert (r["turn"], r["status"], r["method"], r["elements"]) == (turn, status, lead, elements)


def test_period_clash_removes_the_natal_medicine_and_annual_is_judged_with_the_decade():
    text = "辛卯 辛卯 庚申 辛巳"
    r = read(text, "乙亥")  # 亥 clashes the only fire, 巳.
    m = method(r, "remedy")
    assert m["natal"]["candidates"] == ["fire"] and m["status"] == "withheld" and m["change"] == "closed"
    assert any("逢沖" in x for x in m["counter"])
    assert "大運支亥水沖時支巳火。" in r["evidence"]
    both = read(text, "戊辰", "乙亥")
    assert both["columns"] == {"decade": "戊辰", "annual": "乙亥"} and both["start"] == "2004-02-04"
    assert method(both, "remedy")["status"] == "withheld" != method(read(text, "戊辰"), "remedy")["status"]


def test_annual_stem_can_break_a_natal_pattern():
    chart = chart_for(24)
    core = analyze_core(chart)
    m = method(analyze_period_schools(chart, core, 2, 0), "pattern")
    assert m["natal"]["candidates"] == ["water"] and m["status"] == "withheld" and m["reason"] == "period_break"
    assert "流年干乙木（七殺）破格而未見救應" in m["summary"]


def test_month_stays_natal_even_when_the_period_clashes_it():
    r = read("癸巳 戊午 丙申 癸巳", "甲子")
    climate = method(r, "climate")
    assert climate["candidates"] == ["water"] and "午月" in climate["basis"]
    assert any("歲運不替換月令" in x for x in climate["evidence"])
    assert r["status"] == "conditional" and "歲運沖動月令。" in r["counter"]


def test_same_ganzhi_across_a_decade_cut_is_two_segments():
    chart = chart_for(1)
    core = analyze_core(chart)
    old, new = analyze_period_schools(chart, core, 2, 10), analyze_period_schools(chart, core, 3, 0)
    assert old["columns"] == {"decade": "丁丑", "annual": "甲午"}
    assert new["columns"] == {"decade": "丙子", "annual": "甲午"}
    assert old["end"] == new["start"] and old["methods"] != new["methods"]
    assert all(any("交運切開" in x for x in r["conditions"]) for r in (old, new))


@pytest.mark.parametrize("decade", CYCLE[::7])
def test_exceptional_candidate_is_never_settled_by_a_period(decade):
    for text in ("壬子 癸亥 壬辰 庚申", "庚申 辛酉 丁酉 庚申"):
        r = read(text, decade)
        check_contract(r)
        assert (r["status"], r["reason"]) == ("deferred", "exceptional")


@pytest.mark.parametrize("clock,longitude,reason", [
    (None, None, "hour_unknown"), (dt.time(13, 14), 0, "clock_edge")])
def test_uncertain_birth_time_withholds_every_method(clock, longitude, reason):
    chart = calculate_bazi(dt.date(2024, 2, 11), clock, "UTC", "Male", longitude=longitude)
    core = analyze_core(chart)
    r = analyze_period_schools(chart, core, 2, 1, period=analyze_period(chart, core, 2, 1))
    check_contract(r)
    assert r["status"] == "deferred" and reason in {m["reason"] for m in r["methods"]}
    assert all(m["status"] == "withheld" and not m["evidence"] for m in r["methods"])


@pytest.mark.parametrize("minutes,reason", [(5, "jie_edge"), (60, None)])
def test_solar_term_boundary(minutes, reason):
    chart = chart_for(13)
    command = chart["meta"]["month_command"]
    command["elapsed_seconds"] = minutes * 60
    r = analyze_period_schools(chart, analyze_core(chart), 2, 0)
    check_contract(r)
    if reason:
        assert (r["status"], r["reason"]) == ("deferred", reason)
    else:
        assert r["status"] != "preferred" and any("距交節不超過兩小時" in x for x in r["counter"])


def test_unsettled_natal_strength_or_solar_phase_is_not_decided_by_the_period():
    for decade in CYCLE[::5]:
        m = method(read("甲子 辛酉 乙卯 庚午", decade), "climate")
        assert (m["status"], m["reason"]) == ("withheld", "phase")
    found = 0
    for i in range(30):
        chart = chart_for(i)
        core = analyze_core(chart)
        if core["strength"]["status"] == "review":
            found += 1
            assert method(analyze_period_schools(chart, core, 2, 1), "balance")["status"] == "withheld"
    assert found


def test_existing_decisions_are_not_read():
    chart = chart_for(10)
    core = analyze_core(chart)
    period = analyze_period(chart, core, 2, 0)
    expected = analyze_period_schools(chart, core, 2, 0, period=period)
    period.update(status="changed", primary="metal", reason="new", remedy=None, changes=["x"])
    core["yongshen"]["decision"]["primary"] = "metal"
    changed = analyze_period_schools(chart, core, 2, 0, period=period)
    assert changed["natal"].pop("engine_primary") == "metal"
    expected["natal"].pop("engine_primary")
    assert changed == expected


@pytest.mark.parametrize("key", [(-1, None), (8, None), (True, None), (0, False), (2, 11), (1, -1)])
def test_reject_invalid_segments(key):
    chart = chart_for(1)
    with pytest.raises(ValueError):
        analyze_period_schools(chart, analyze_core(chart), *key)


def test_reject_foreign_core_or_period():
    chart, other = chart_for(1), chart_for(2)
    core = analyze_core(chart)
    with pytest.raises(ValueError, match="does not belong"):
        analyze_period_schools(chart, analyze_core(other), 2, 0)
    with pytest.raises(ValueError, match="period does not match"):
        analyze_period_schools(chart, core, 2, 0, period=analyze_period(chart, core, 2, 1))
    with pytest.raises(ValueError, match="period does not match"):
        analyze_period_schools(chart, core, 2, 0, period=analyze_period(other, analyze_core(other), 2, 0))


def test_imports_are_standard_library_or_project_rules():
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    names = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    names |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert all(n in sys.stdlib_module_names or n.startswith("bazi_") for n in names)
