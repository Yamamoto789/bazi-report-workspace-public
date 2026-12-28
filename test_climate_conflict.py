"""Opposite seasonal needs name no direction. Independent methods and acute states still do."""
import pytest

from bazi_climate import climate_lines
from bazi_core import analyze_core
from bazi_decision import seasonal_policy
from bazi_period import analyze_period
from bazi_schools import analyze_schools
from bazi_yongshen import yongshen_lines
from build_demo import chart_for
from validate_cases import synthetic_chart

SEASONAL = {"season", "summer_wood", "winter_wood", "summer_metal", "thermal_priority", "thermal_blocked", "profile"}


def cites_season(decision):
    return SEASONAL & {code for codes in [decision["reasons"], *decision["evidence"].values()] for code in codes}


def test_hot_and_damp_chart_does_not_choose_fire_because_it_is_absent():
    chart = chart_for(2)
    assert [p["ganzhi"] for p in chart["pillars"].values()] == ["庚申", "癸未", "辛亥", "己丑"]
    core = analyze_core(chart)
    climate, y = core["climate"], core["yongshen"]
    d = y["decision"]
    assert climate["conditions"] == ["heat", "damp"] and climate["constraints"] == ["water", "fire"]
    assert climate["direction"] == climate["missing"] == y["climate"] == []
    assert "climate" not in y["active_methods"] and not y["elements"] and not core["roles"]["scenarios"]
    assert (d["tier"], d["primary"], d["alternatives"]) == ("contested", None, [])
    # Balance and pattern assistance keep their own record for fire.
    assert {"balance", "helpers"} <= set(d["evidence"]["fire"]) and not cites_season(d)
    assert next(m for m in analyze_schools(chart, core)["methods"] if m["id"] == "climate")["reason"] == "mixed"
    assert "相反" in climate_lines(climate, "中文")[1] and any("水、火相反" in x for x in yongshen_lines(y, "中文"))
    assert "opposite" in climate_lines(climate, "English")[1]
    assert any("both water, fire" in x for x in yongshen_lines(y, "English"))


def test_every_opposed_case_in_the_public_sample_is_neutral():
    found = []
    for i in range(90):
        chart = chart_for(i)
        core = analyze_core(chart)
        climate, y = core["climate"], core["yongshen"]
        if len(climate["constraints"]) < 2:
            assert climate["direction"] == climate["constraints"]
            continue
        found.append(i)
        assert not climate["thermal"] and not climate["direction"] and not climate["missing"]
        assert not y["climate"] and "climate" not in y["active_methods"] and not y.get("climate_first")
        assert not y["decision"]["primary"] and not cites_season(y["decision"])
        for n in (2, 3):
            for j in [None, *range(len(chart["luck"]["da_yun"][n]["liu_nian"]))]:
                r = analyze_period(chart, core, n, j)
                assert r["primary"] is None and r["status"] in ("unresolved", "withheld")
    assert found == [2, 10, 15, 37, 52, 55]


@pytest.mark.parametrize("text", ["戊子 戊午 甲辰 丙子", "戊子 己未 癸酉 壬子", "乙丑 癸未 癸亥 癸亥"])
def test_other_seasonal_shortcuts_also_stop(text):
    d = analyze_core(synthetic_chart(text))["yongshen"]["decision"]
    assert d["tier"] == "contested" and not d["primary"] and not cites_season(d)


@pytest.mark.parametrize("text,primary", [("壬辰 乙巳 乙酉 丙子", "water"), ("辛巳 庚子 丙寅 乙未", "metal")])
def test_independent_pattern_assistance_survives(text, primary):
    core = analyze_core(synthetic_chart(text))
    d = core["yongshen"]["decision"]
    assert len(core["climate"]["constraints"]) == 2
    assert d["primary"] == primary and d["reasons"] == ["limited_helper", "helpers"]


def test_wood_shortcut_requires_one_seasonal_direction():
    rel, light = dict(peers="wood"), dict(status="weak", month_branch="午")
    assert seasonal_policy(light, dict(constraints=["water"]), rel) == ("summer_wood", "water")
    assert seasonal_policy(light, dict(constraints=["water", "fire"]), rel) == (None, None)


@pytest.mark.parametrize("text,primary,reason", [
    ("乙酉 壬午 庚午 壬午", "water", "summer_metal"),
    ("甲午 己巳 甲申 己巳", "water", "thermal_priority"),
    ("乙亥 辛亥 己亥 甲辰", "fire", "thermal_priority"),
])
def test_acute_heat_and_cold_keep_their_priority(text, primary, reason):
    core = analyze_core(synthetic_chart(text))
    d = core["yongshen"]["decision"]
    assert core["climate"]["thermal"] and core["climate"]["direction"] == [primary]
    assert (d["primary"], d["reasons"][0]) == (primary, reason)


def test_agreement_of_other_methods_is_not_blocked_by_opposed_climate():
    core = analyze_core(synthetic_chart("甲戌 丁丑 丁酉 丙午"))
    y = core["yongshen"]
    assert len(core["climate"]["constraints"]) == 2 and not y["review_reasons"]
    assert set(y["balance"]) & set(y["pattern_support"]) == {"metal"} == set(y["elements"])
    assert y["decision"]["tier"] == "supported" and not cites_season(y["decision"])
