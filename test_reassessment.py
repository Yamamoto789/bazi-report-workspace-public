"""Synthetic end-to-end regressions for roots, specific helpers and seasonal priority."""
import copy
import datetime as dt
import json

import pytest

from bazi_core import analyze_core, core_sections
from bazi_decision import helper_check
from bazi_engine import calculate_bazi
from bazi_strength import strength_lines
from bazi_yongshen import yongshen_lines
from validate_cases import read_decision, synthetic_chart


def assess(gz):
    c = synthetic_chart(gz)
    snapshot = copy.deepcopy(c)
    a = analyze_core(c)
    assert c == snapshot and json.loads(json.dumps(a)) == a
    return a


@pytest.mark.parametrize("text,rule,status", [
    ("戊辰 己未 乙酉 壬午", "minor_pressure", "weak"),
    ("壬戌 辛亥 丁酉 丙午", "root_and_aid", "balanced"),
    ("庚寅 丙戌 乙巳 戊寅", "anchor_against_pressure", "balanced"),
    ("庚申 丙申 庚寅 庚辰", "no_intact", "review"),
    ("辛未 乙未 丁未 辛丑", "no_intact", "review"),
])
def test_strength_second_pass_is_traceable_and_never_issues_strict_advice(text, rule, status):
    a = assess(text)
    s, y = a["strength"], a["yongshen"]
    second = s["second_pass"]
    assert second["rule"] == rule and second["status"] == s["status"] == status
    assert not set(second["primary"]).intersection(second["secondary"])
    assert not y["elements"] and not a["roles"]["scenarios"]
    assert ("strength_recheck" in y["review_reasons"]) == (status != "review")
    assert "旺衰复判" in str(strength_lines(s, "中文"))
    assert "Strength reassessment" in str(strength_lines(s, "English"))


def test_conflicting_command_cannot_corroborate_itself():
    c = synthetic_chart("乙丑 丙戌 庚寅 丁丑")
    c["meta"]["month_command"] = dict(status="known", month="丙戌", stem="丁")
    a = analyze_core(c)
    result = a["strength"]["second_pass"]
    assert result["trigger"] == "variable_season"
    assert all("month" not in roles for roles in result["pressure"].values())
    assert result["rule"] == "pressure_outside"
    assert not a["yongshen"]["elements"]


def test_no_root_or_identical_clashes_are_not_cured_by_recounting_stems():
    for t in ["壬子 壬子 甲子 庚午", "丙午 壬子 丙午 壬子", "庚申 己卯 庚子 戊寅"]:
        a = assess(t)
        assert a["strength"]["second_pass"] is None
        assert a["yongshen"]["decision"]["primary"] is None


def test_a_damaged_helper_cannot_become_an_alternative_by_element_alone():
    # The old profile tie break ranked wood then metal. The 辛 is rootless and bound.
    y = assess("壬午 辛亥 戊辰 丙辰")["yongshen"]
    assert y["helper_check"]["restricted"] == ["metal"]
    d = y["decision"]
    assert d["primary"] == "wood" and d["tier"] == "provisional"
    assert d["alternatives"] == [] and not y["elements"]
    assert "impaired" in d["evidence"]["metal"] and "usable" not in d["evidence"]["metal"]


def test_competing_patterns_cannot_share_the_other_output_star():
    def option(god, star):
        return dict(god=god, support_gods=[star], ruling=dict(
            verdict="clear", effective_helpers=[star], limited_helpers=[], helper_audit=[]))
    p = dict(candidates=[option("正财", "伤官"), option("七杀", "食神")])
    result = helper_check({"selection": "unresolved"}, p, {"output": "water"})
    assert result["effective"] == result["eligible"] == []


def test_a_real_relief_can_be_traced_to_its_star_but_still_needs_review():
    y = assess("辛未 丁酉 甲子 癸酉")["yongshen"]
    assert y["helper_check"]["effective"] == ["正印"]
    assert "effective_helper" in y["decision"]["evidence"]["water"]
    assert not y["elements"] and "relief_pending" in y["review_reasons"]


@pytest.mark.parametrize("gz,state,primary", [
    ("乙酉 壬午 庚午 壬午", "supplied", "water"),
    ("乙未 壬午 庚午 壬午", "unsupported", None),
    ("戊申 壬午 庚午 丙午", "blocked", None),
    ("庚申 壬午 庚午 壬午", "met", "earth"),
    ("丙寅 壬子 丁亥 庚子", "blocked", "wood"),
])
def test_acute_season_checks_roots_supply_and_interference(gz, state, primary):
    a = assess(gz)
    y = a["yongshen"]
    assert a["climate"]["thermal"]["state"] == state
    assert y["decision"]["primary"] == primary
    if state != "met":
        assert not y["elements"] and "thermal_review" in y["review_reasons"]
    for lang, label in (("中文", "寒热与燥湿并重"), ("English", "Acute seasonal check")):
        assert label in str(core_sections(a, lang))


def test_summer_metal_cannot_trigger_reinforcement_or_contradict_its_summary():
    text = "乙酉 壬午 庚午 壬午"
    a = assess(text)
    y = a["yongshen"]
    d = read_decision(text)
    assert d["tier"] == "provisional" and d["alternatives"] == ["metal"]
    assert d["thermal"]["source_branches"] == ["year"]
    assert d["thermal"]["effective"] == [] and d["thermal"]["stems"] == ["month", "hour"]
    assert d["reasons"][0] == "summer_metal" and "season_priority" in d["blockers"]
    assert not a["roles"]["scenarios"]
    assert "暂不定用" not in str(yongshen_lines(y, "中文"))
    assert "Preference withheld" not in str(yongshen_lines(y, "English"))


def test_unknown_time_never_gets_a_root_or_thermal_override():
    c = calculate_bazi(dt.date(2024, 6, 15), None, "Asia/Shanghai", "Female")
    a = analyze_core(c)
    assert not a["strength"]["second_pass"] and not a["climate"].get("thermal")
    assert a["yongshen"]["decision"]["tier"] == "withheld"


def test_independent_non_month_roots_can_resolve_a_conflicting_command():
    c = synthetic_chart("癸丑 丙申 癸亥 壬辰")
    c["meta"]["month_command"] = dict(status="known", month="丙申", stem="戊")
    a = analyze_core(c)
    check = a["strength"]["second_pass"]
    assert check["status"] == "strong" and check["rule"] == "aid_outside"
    assert set(check["aid"]) == {"year", "hour"}
    assert all("month" not in path for path in check["aid"].values())
    assert not a["yongshen"]["elements"]


@pytest.mark.parametrize("gz", ["戊辰 戊午 甲午 癸酉", "辛巳 癸巳 乙酉 丙戌"])
def test_season_does_not_promote_a_broken_helper(gz):
    y = assess(gz)["yongshen"]
    assert "impaired" in y["decision"]["evidence"]["water"]
    assert y["decision"]["primary"] is None and y["decision"]["tier"] == "contested"
    assert not y["elements"]
