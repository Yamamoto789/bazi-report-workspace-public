"""Independent school readings on synthetic charts only."""
import copy
import datetime as dt
import json

import pytest

from bazi_core import analyze_core
from bazi_engine import CONTROLS, GENERATES, calculate_bazi
from bazi_schools import METHODS, _compare, _method, analyze_schools
from validate_cases import synthetic_chart

STATUSES = {"agreement", "partial", "divergent", "insufficient"}
SAMPLES = [
    "辛卯 辛卯 庚申 辛巳", "庚寅 癸未 壬戌 丙午", "己丑 丙子 戊戌 壬子", "己丑 丁丑 乙卯 己卯",
    "庚寅 庚辰 丁酉 丙午", "癸巳 甲寅 甲寅 丙寅", "庚寅 戊寅 己丑 壬申", "庚寅 甲申 丙申 己亥",
    "壬子 癸亥 壬辰 庚申", "庚申 辛酉 丁酉 庚申", "辛未 丁酉 甲子 癸酉", "甲子 辛酉 乙卯 庚午",
]


def read(text):
    return analyze_schools(synthetic_chart(text))


def method(result, key):
    return next(m for m in result["methods"] if m["id"] == key)


def check_contract(result):
    assert json.loads(json.dumps(result)) == result
    assert [m["id"] for m in result["methods"]] == list(METHODS)
    assert result["status"] in STATUSES and result["summary"]
    for m in result["methods"]:
        assert m["name"] == METHODS[m["id"]] and m["summary"].endswith("。")
        assert m["status"] in ("candidate", "withheld", "neutral")
        assert set(m["candidates"] + m["avoid"] + m["considered"]) <= set(GENERATES)
        assert not set(m["candidates"]) & set(m["avoid"])
        assert bool(m["candidates"]) == (m["status"] == "candidate")
        assert m["conditions"] and all(isinstance(x, str) and x for k in ("evidence", "counter", "conditions")
                                       for x in m[k])
        if m["status"] == "candidate":
            assert m["evidence"] and m["basis"]
        else:
            assert not m["avoid"]
        if m["status"] == "withheld":
            assert m["counter"]
    active = [m for m in result["methods"] if m["status"] == "candidate"]
    assert result["compared"] == [m["id"] for m in active]
    assert (result["status"] == "insufficient") == (len(active) < 2)
    for e in result["common"]:
        assert all(e in m["candidates"] and e not in m["avoid"] for m in active)
    for c in result["conflicts"]:
        assert {c["left"], c["right"]} <= set(result["compared"]) and c["left"] != c["right"]
        assert METHODS[c["left"]] in c["reason"] and METHODS[c["right"]] in c["reason"]


@pytest.mark.parametrize("text", SAMPLES)
def test_contract_and_optional_core_agree_without_mutation(text):
    chart = synthetic_chart(text)
    core = analyze_core(chart)
    before = copy.deepcopy((chart, core))
    result = analyze_schools(chart, core)
    check_contract(result)
    assert result == analyze_schools(chart)
    assert (chart, core) == before


def test_calendar_sample_keeps_contract_and_reaches_every_outcome():
    seen = set()
    for n in range(240):
        day = dt.date(1950, 1, 3) + dt.timedelta(days=n * 107)
        chart = calculate_bazi(day, dt.time(n * 5 % 24, 20), "Asia/Shanghai", "Male")
        result = analyze_schools(chart)
        check_contract(result)
        seen.add(result["status"])
        text = json.dumps(result, ensure_ascii=False)
        assert not set("财伤杀阳禄会冲时见无为药调气与") & set(text)
    assert seen == STATUSES


@pytest.mark.parametrize("text", SAMPLES)
def test_final_selection_is_never_read(text):
    chart = synthetic_chart(text)
    core = analyze_core(chart)
    expected = analyze_schools(chart, core)
    for key in ("yongshen", "roles", "peer", "transform"):
        del core[key]
    assert analyze_schools(chart, core) == expected


def test_schools_do_not_read_each_other():
    chart = synthetic_chart("庚寅 癸未 壬戌 丙午")
    core = analyze_core(chart)
    first = analyze_schools(chart, core)
    core["climate"].update(constraints=[], conditions=["mild"], thermal=None)
    second = analyze_schools(chart, core)
    assert method(second, "climate")["status"] == "neutral"
    for key in ("balance", "pattern", "remedy"):
        assert method(first, key) == method(second, key)
    core["strength"]["status"] = "balanced"
    third = analyze_schools(chart, core)
    assert method(third, "balance")["status"] == "neutral"
    for key in ("pattern", "climate", "remedy"):
        assert method(second, key) == method(third, key)


def test_agreement_requires_two_separate_reasons():
    r = read("辛卯 辛卯 庚申 辛巳")
    assert (r["status"], r["common"], r["compared"]) == ("agreement", ["fire"], ["balance", "remedy"])
    assert not r["conflicts"]
    assert method(r, "balance")["basis"] != method(r, "remedy")["basis"]
    # A withheld school keeps its direction visible, outside the comparison.
    assert method(r, "pattern")["considered"] and "pattern" not in r["compared"]


def test_partial_overlap_keeps_each_concrete_conflict():
    r = read("庚寅 癸未 壬戌 丙午")
    assert r["status"] == "partial" and not r["common"]
    assert [(m["id"], m["candidates"]) for m in r["methods"] if m["candidates"]] == [
        ("balance", ["metal", "water"]), ("pattern", ["fire"]), ("climate", ["water"])]
    assert [(c["left"], c["right"], c["kind"]) for c in r["conflicts"]] == [
        ("balance", "pattern", "opposed"), ("pattern", "climate", "opposed")]
    assert all("忌火" in c["reason"] for c in r["conflicts"])
    assert r["overlaps"] == [dict(left="balance", right="climate", elements=["water"])]
    assert "格局" not in r["summary"]


def test_divergence_and_tied_concentration():
    r = read("己丑 丙子 戊戌 壬子")
    assert r["status"] == "divergent" and not r["common"]
    assert r["conflicts"][0]["reason"] == "調候因子月偏寒、濕取火，扶抑因身強比劫為重忌火。"
    m = method(r, "remedy")
    assert m["reason"] == "tied" and "土、水" in m["summary"]


def test_shared_element_rejected_by_a_third_school_is_not_common():
    def reading(key, candidates, avoid):
        return _method(key, "candidate", "x", "x", basis="x", candidates=candidates, avoid=avoid)

    r = _compare([reading("balance", ["wood", "fire"], ["metal"]), reading("pattern", ["fire"], ["wood"])])
    assert r["status"] == "partial" and r["common"] == ["fire"]
    assert r["conflicts"][0]["kind"] == "opposed"
    r = _compare([reading("balance", ["wood"], []), reading("pattern", ["earth"], [])])
    assert r["status"] == "divergent" and r["conflicts"][0]["kind"] == "disjoint"
    assert "木又剋土" in r["conflicts"][0]["reason"]


@pytest.mark.parametrize("text", SAMPLES)
def test_remedy_restrains_the_disease_regardless_of_day_strength(text):
    m = method(read(text), "remedy")
    if m["status"] == "candidate":
        medicine, = m["candidates"]
        disease = CONTROLS[medicine]
        assert set(m["avoid"]) == {disease, next(e for e in GENERATES if GENERATES[e] == disease)}


def test_exceptional_candidate_stops_balance_pattern_and_remedy():
    r = read("庚申 辛酉 丁酉 庚申")
    for key in ("balance", "pattern", "remedy"):
        assert method(r, key)["status"] == "withheld" and method(r, key)["reason"] == "exceptional"
    assert r["status"] == "insufficient"


def test_unknown_solar_term_phase_withholds_climate_only():
    m = method(read("甲子 辛酉 乙卯 庚午"), "climate")
    assert m["status"] == "withheld" and m["reason"] == "phase" and "秋分" in m["summary"]


@pytest.mark.parametrize("clock,longitude,reason", [
    (None, None, "hour_unknown"), (dt.time(13, 14), 0, "clock_edge")])
def test_uncertain_birth_time_withholds_every_school(clock, longitude, reason):
    chart = calculate_bazi(dt.date(2024, 2, 11), clock, "UTC", "Male", longitude=longitude)
    r = analyze_schools(chart, analyze_core(chart))
    check_contract(r)
    assert r["status"] == "insufficient" and not r["common"] and not r["conflicts"]
    assert all(m["status"] == "withheld" and not m["considered"] for m in r["methods"])
    assert any(reason == m["reason"] for m in r["methods"])


@pytest.mark.parametrize("flag,reason", [("ambiguous_pillars", "multiple_charts"),
                                         ("approximate_time", "time_approximate")])
def test_time_flags_withhold_even_with_four_pillars(flag, reason):
    chart = synthetic_chart(SAMPLES[0])
    chart["meta"][flag] = True
    r = analyze_schools(chart)
    check_contract(r)
    assert {(m["status"], m["reason"]) for m in r["methods"]} == {("withheld", reason)}


def test_foreign_or_incomplete_core_is_rejected():
    chart = synthetic_chart(SAMPLES[0])
    with pytest.raises(ValueError, match="does not belong"):
        analyze_schools(chart, analyze_core(synthetic_chart(SAMPLES[1])))
    with pytest.raises(ValueError, match="lacks stages"):
        analyze_schools(chart, {})
