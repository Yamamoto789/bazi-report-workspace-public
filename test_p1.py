"""Synthetic, offline coverage of special cases, climate and conditional roles."""
import copy
import datetime as dt
import json
from itertools import product
from pathlib import Path

import pytest

from bazi_climate import PROFILES, analyze_climate, climate_lines
from bazi_core import analyze_core, core_sections
from bazi_engine import GAN, ZHI, GENERATES, CONTROLS, calculate_bazi
from bazi_roles import analyze_roles
from bazi_structure import natal_structure
from validate_cases import SAMPLE, compare, read_chart, synthetic_chart


def core(gz):
    return analyze_core(synthetic_chart(gz))


def test_all_120_profiles_run_and_name_their_actual_stems():
    assert set(PROFILES) == set(product(GAN, ZHI))
    for day, month in product(GAN, ZHI):
        m = GAN[ZHI.index(month) % 2] + month
        d = day + ZHI[GAN.index(day) % 2]
        c = synthetic_chart(f"甲子 {m} {d} 庚午")
        r = analyze_climate(c, natal_structure(c))
        stems = [x["stem"] for x in r["checks"]]
        assert 1 <= len(stems) == len(set(stems)) <= 3
        assert set(stems) <= set(GAN)
        for x in r["checks"]:
            assert "day" not in x["visible"]
            assert all(c["pillars"][role]["stem"] == x["stem"] for role in x["visible"])
            assert all(x["stem"] in [h["stem"] for h in c["pillars"][role]["hidden"]]
                       for role in x["hidden"])
        for lang in ("中文", "English"):
            assert all(climate_lines(r, lang))


@pytest.mark.parametrize("day,month,jie,mid,early,late", [
    ("乙卯", "辛酉", "白露", "秋分", "癸丙", "丙癸"),
    ("癸卯", "丙辰", "清明", "谷雨", "丙", "丙辛甲"),
])
def test_intramonth_refinement_requires_matching_term(day, month, jie, mid, early, late):
    c = synthetic_chart(f"甲子 {month} {day} 庚午")
    assert analyze_core(c)["climate"]["priority"] is None
    c["meta"]["month_command"] = dict(status="known", jie=jie, month=month, stem="辛")
    for term, stems in ((jie, early), (mid, late)):
        c["meta"]["birth_term"] = dict(name=term)
        r = analyze_core(c)["climate"]
        assert "".join(x["stem"] for x in r["checks"]) == stems
        assert r["priority"] == stems[0]


@pytest.mark.parametrize("instant,before,after", [
    ("2006-09-23 12:03:22", "癸丙", "丙癸"),
    ("2024-04-19 21:59:47", "丙", "丙辛甲"),
])
def test_seasonal_split_at_actual_solar_term(instant, before, after):
    for offset, order in ((-1, before), (0, after), (1, after)):
        t = dt.datetime.fromisoformat(instant) + dt.timedelta(seconds=offset)
        chart = calculate_bazi(t.date(), t.time(), "Asia/Shanghai", "Female")
        result = analyze_core(chart)["climate"]
        assert result["phase"] == ("before" if offset < 0 else "after")
        assert "".join(item["stem"] for item in result["checks"]) == order


@pytest.mark.parametrize("gz,fixture", [
    ("甲寅 乙卯 甲辰 甲子", "曲直"), ("丙午 丁巳 丙戌 甲寅", "炎上"),
    ("戊辰 己未 戊戌 己丑", "稼穑"), ("庚申 辛酉 庚戌 戊申", "从革"),
    ("壬子 癸亥 壬辰 庚申", "润下"), ("庚申 辛酉 丁酉 庚申", "从财"),
    ("壬子 壬子 丙子 壬子", "从官杀"), ("辛酉 辛酉 己酉 辛酉", "从儿"),
    ("丙午 己丑 甲戌 丁巳", "甲己化土"), ("辛酉 庚申 乙酉 辛酉", "乙庚化金"),
    ("庚申 辛亥 丙子 壬子", "丙辛化水"), ("丁巳 戊午 癸巳 丙午", "戊癸化火"),
    ("丙午 丁卯 壬寅 丙午", "丁壬化木"),
])
def test_outside_cases_do_not_change_the_day_master_or_issue_ordinary_advice(gz, fixture):
    c = synthetic_chart(gz)
    before = copy.deepcopy(c)
    r = analyze_core(c)
    assert c == before and r == json.loads(json.dumps(r))
    assert read_chart(gz)["exceptional"] == fixture
    assert r["exceptional"]["focus"] in GENERATES
    assert "exceptional" in r["yongshen"]["review_reasons"]
    assert r["yongshen"]["elements"] == r["roles"]["scenarios"] == []


def test_multiple_routes_do_not_resolve_each_other_even_for_same_element():
    r = core("甲寅 丁卯 壬寅 甲寅")["exceptional"]
    assert r["status"] == "review" and r["reasons"] == ["competing"] and r["focus"] is None


def test_water_frame_does_not_excuse_an_additional_earth_branch_or_stem():
    assert core("壬子 癸亥 壬辰 庚申")["exceptional"]["focus"] == "water"
    for text in ("壬子 癸亥 壬辰 戊申", "壬辰 壬子 壬辰 壬申"):
        result = core(text)["exceptional"]
        assert not result["focus"]
        assert any("opposition" in case["reasons"] for case in result["cases"])


def test_all_root_branches_clash_with_mixed_support():
    result = core("丙午 壬子 丙午 壬子")
    assert result["strength"]["reason"] == "all_clashed"
    assert not result["yongshen"]["elements"]


def test_new_form_covers_twelve_months_without_answers_or_reused_examples():
    form = json.loads((Path(__file__).parent / "docs/validation-form.json").read_text(encoding="utf-8"))
    assert len(form) == len({row["pillars"] for row in form} - set(SAMPLE)) == 24
    assert all(row["expected"] == {} and set(row) == {"pillars", "expected"} for row in form)
    assert {synthetic_chart(row["pillars"])["pillars"]["month"]["branch"] for row in form} == set(ZHI)


@pytest.mark.parametrize("gz,rule", [
    ("甲寅 甲寅 甲寅 甲寅", "no_frame"),
    ("戊子 癸亥 壬辰 庚申", "opposition"),
    ("癸亥 壬子 丙子 壬子", "hidden"),
    ("庚申 辛酉 丁卯 庚申", "support"),
    ("己丑 丙辰 甲午 丁巳", "remote"),
    ("己丑 己丑 甲午 丁巳", "rival"),
    ("丙午 己未 甲午 丁巳", "roots"),
])
def test_counterevidence_is_retained(gz, rule):
    assert any(rule in c["reasons"] for c in core(gz)["exceptional"]["cases"])


@pytest.mark.parametrize("use", GENERATES)
def test_role_maps_are_exhaustive_and_obey_the_stated_convention(use):
    y = dict(status="candidate", elements=[use], climate=[], bridge=[], pattern_support=[])
    r = analyze_roles(y)["common"]
    assert set(r.values()) == set(GENERATES)
    assert GENERATES[r["helpful"]] == r["useful"] == use
    assert CONTROLS[r["adverse"]] == use
    assert GENERATES[r["hostile"]] == r["adverse"]
    assert CONTROLS[r["hostile"]] == r["helpful"]
    assert r["neutral"] == GENERATES[use]


def test_peer_route_and_roles_are_kept_separate_when_two_candidates_survive():
    r = core("癸卯 庚申 庚辰 甲申")
    assert r["pattern"]["decision"]["status"] == "withheld"
    assert r["yongshen"]["selection"] == "peer"
    assert {x["roles"]["useful"] for x in r["roles"]["scenarios"]} == {"wood", "water"}
    assert not r["roles"]["common"]


def test_incomplete_birth_withholds_all_new_routes():
    for clock, lng in ((None, None), (dt.time(13, 14), 0)):
        c = calculate_bazi(dt.date(2024, 2, 11), clock, "UTC", "Male", longitude=lng)
        r = analyze_core(c)
        assert all(r[k]["status"] == "withheld" for k in ("roles", "peer", "exceptional", "climate"))
        assert not r["roles"]["scenarios"]
        for lang in ("中文", "English"):
            assert all(lines for _, lines in core_sections(r, lang))


def test_partial_independent_labels_are_counted_separately_and_mismatches_not_hidden():
    result = compare([{"pillars": SAMPLE[0], "expected": {"strength": "strong", "exceptional": "曲直"}},
                      {"pillars": SAMPLE[1], "expected": {"strength": "strong"}}])
    assert result == {"strength": {"checked": 2, "matched": 1, "different": [2]},
                      "exceptional": {"checked": 1, "matched": 1, "different": []}}


def test_blind_comparison_separates_no_selection_from_a_conflicting_choice():
    data = json.loads((Path(__file__).parent / "docs/synthetic-model-labels.json").read_text(encoding="utf-8"))
    assert [row["pillars"] for row in data] == list(SAMPLE)
    results = compare(data)["elements"]
    assert results["checked"] == 9
    assert sorted(results["abstained"] + results["disagreed"]) == results["different"]
    assert results["matched"] + len(results["different"]) == results["checked"]
    # The old set metric tracks strict agreement only, not conditional choices.
    assert {2, 9} <= set(results["abstained"])
    conflict = compare([{"pillars": "庚申 甲申 乙丑 庚辰", "expected": {"elements": ["fire"]}}])
    assert conflict["elements"]["disagreed"] == [1]


@pytest.mark.parametrize("row", [
    {"pillars": "甲丑 乙卯 甲辰 甲子", "expected": {"elements": []}},
    {"pillars": SAMPLE[0], "name": "sample", "expected": {"strength": "weak"}},
    {"pillars": SAMPLE[0], "expected": {}},
    {"pillars": SAMPLE[0], "expected": {"elements": ["wood", "wood"]}},
    {"pillars": SAMPLE[0], "expected": {"strength": "invalid"}},
    {"pillars": SAMPLE[0], "expected": {"peer": "正官"}},
    {"pillars": SAMPLE[0], "expected": {"exceptional": "invalid"}},
])
def test_invalid_or_identifying_fields_rejected(row):
    with pytest.raises(ValueError):
        compare([row])
