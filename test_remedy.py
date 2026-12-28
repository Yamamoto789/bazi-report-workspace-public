"""Position-specific natal remedies on synthetic charts only."""
import copy
import datetime as dt
import json

import pytest

from bazi_core import analyze_core, core_sections
from bazi_engine import calculate_bazi
from bazi_remedy import remedy_lines
from bazi_yongshen import analyze_yongshen
from validate_cases import read_decision, synthetic_chart


def assess(text):
    chart = synthetic_chart(text)
    before = copy.deepcopy(chart)
    core = analyze_core(chart)
    y = core["yongshen"]
    assert analyze_yongshen(chart, core["strength"], core["pattern"]) == y
    assert chart == before and json.loads(json.dumps(core)) == core
    assert y["decision"]["blockers"] == y["review_reasons"]
    return y


@pytest.mark.parametrize("text,path,element,grade,actor", [
    ("庚子 甲子 丙寅 辛亥", "authority", "wood", "effective", "month.stem"),
    ("己卯 丙寅 壬寅 辛丑", "output", "metal", "limited", "hour.stem"),
    ("甲戌 丁丑 乙酉 己酉", "wealth", "wood", "blocked", "year.stem"),
    ("辛酉 丁酉 辛亥 己亥", "peers", "water", "effective", "day.branch"),
    ("戊辰 乙卯 庚申 庚辰", "resource", "wood", "effective", "month.stem"),
    ("辛酉 戊戌 庚辰 戊子", "resource", "wood", "missing", None),
])
def test_all_five_pressure_routes_have_a_specific_answer(text, path, element, grade, actor):
    r = assess(text)["remedy"]
    p, = r["pressures"]
    assert (p["path"], p["element"], p["grade"], p["actor"]) == (path, element, grade, actor)
    assert len(p["targets"]) >= 3 and "day.stem" not in p["targets"]
    assert r["preferred"] == ([element] if grade == "effective" else [])
    if p["counter"]:
        assert p["counter"]["positions"][-1] in p["targets"]
    if path == "peers":
        assert p["chain"]["positions"][0] == "day.stem"
    if path in ("output", "authority"):
        assert p["chain"]["positions"][-2:] == [actor, "day.stem"]
    if path == "output":
        assert p["controls"][0]["position"] == actor
        assert "year.branch" not in p["controls"][0]["reaches"]
    if grade == "blocked":
        assert p["controls"][0]["reaches"] == []


def test_chain_cannot_join_the_best_two_subpaths_at_different_positions():
    y = assess("庚子 甲子 丙寅 辛亥")
    p, = y["remedy"]["pressures"]
    assert p["counter"]["positions"][-1] != p["chain"]["positions"][0]
    assert p["chain"]["grade"] == "effective" and p["extended"]["grade"] == "limited"
    assert p["extended"]["positions"][1] in p["targets"]
    assert p["extended"]["positions"][-1] == "day.stem"
    assert "remedy" in y["decision"]["reasons"]
    assert y["decision"]["tier"] == "provisional" and not y["elements"]


def test_damaged_pattern_star_and_independent_branch_are_kept_separate():
    text = "己未 庚申 甲子 癸酉"
    y = assess(text)
    p, = y["remedy"]["pressures"]
    assert p["separate_relief"] == ["hour.stem"] and p["actor"] == "day.branch"
    b = next(b for b in y["remedy"]["breaks"] if b["kind"] == "damage")
    assert not b["selected"] and b["targets"][0]["ten_god"] == "正财"
    relief, = b["remedies"]
    assert relief["grade"] == "open" and "attacked" in relief["limits"]
    assert "separate_relief" in y["decision"]["reasons"] and not y["elements"]
    assert read_decision(text)["remedy"] == y["remedy"]


def test_specific_relief_keeps_exact_god_and_target():
    y = assess("辛未 丁酉 甲子 癸酉")
    b, = y["remedy"]["breaks"]
    assert b["selected"] and b["pattern"] == "正官"
    assert b["targets"] == [dict(role="month", layer="stem", char="丁", ten_god="伤官")]
    relief, = b["remedies"]
    assert relief["god"] == "正印" and relief["grade"] == "effective"
    assert y["remedy"]["pressures"][0]["grade"] == "limited"
    assert not y["elements"]


def test_control_of_killings_keeps_output_stars_distinct():
    b, = assess("丁未 庚申 甲子 甲子")["remedy"]["breaks"]
    assert b["kind"] == "control" and "食神" in b["eligible"]
    assert "伤官" not in b["eligible"] and all(r["god"] != "伤官" for r in b["remedies"])


def test_multiple_breaks_and_competing_patterns_are_not_pooled():
    first, second = assess("丁未 丁酉 甲子 癸酉")["remedy"]["breaks"]
    assert first["targets"] != second["targets"]
    assert first["remedies"][0]["grade"] == second["remedies"][0]["grade"] == "limited"
    cases = assess("乙亥 辛亥 己亥 甲辰")["remedy"]["breaks"]
    assert {x["pattern"] for x in cases} == {"正财", "正官"}
    assert not any(x["selected"] for x in cases)


@pytest.mark.parametrize("text,reason", [
    ("戊戌 甲子 丙申 戊午", "remedy_blocked"),
    ("辛酉 戊戌 庚辰 戊子", "remedy_missing"),
    ("壬申 戊辰 丙申 乙亥", "remedy_limited"),
])
def test_unsupported_remedy_cannot_make_a_choice(text, reason):
    y = assess(text)
    assert y["decision"]["reasons"] == [reason]
    assert not y["decision"]["primary"] and not y["elements"]


def test_feeding_excess_resource_removes_strict_and_alternative_advice():
    a = analyze_core(synthetic_chart("庚辰 乙酉 壬午 辛亥"))
    y = a["yongshen"]
    assert y["remedy"]["adverse"] == ["earth"]
    assert y["remedy"]["pressures"][0]["counter"]["grade"] == "effective"
    assert "feeds_pressure" in y["review_reasons"]
    assert y["decision"]["primary"] == "fire" and y["decision"]["tier"] == "provisional"
    assert "earth" not in y["decision"]["alternatives"]
    assert not y["elements"] and not a["roles"]["scenarios"]


def test_a_tie_gives_no_priority_and_peer_month_gate_stays_closed():
    y = assess("己未 庚申 辛卯 辛未")
    assert len(y["remedy"]["pressures"]) == 2 and not y["remedy"]["preferred"]
    assert not y["decision"]["primary"]
    y = assess("辛酉 丁酉 辛亥 己亥")
    assert y["remedy"]["preferred"] and y["selection"] == "peer"
    assert not y["decision"]["primary"]


@pytest.mark.parametrize("text,grade", [
    ("辛未 壬申 戊子 戊子", "effective"),
    ("甲寅 戊辰 甲寅 戊辰", "limited"),
    ("丁亥 甲辰 戊辰 癸亥", "missing"),
])
def test_bridge_is_evaluated_as_one_route(text, grade):
    y = assess(text)
    bridge = y["remedy"]["bridge"]
    assert bridge["grade"] == grade
    assert bridge["elements"] == [y["pair"][0], *y["bridge"], y["pair"][1]]
    assert not y["elements"]
    if grade == "missing":
        assert bridge["positions"][1] is None
        assert "bridge" not in y["decision"]["evidence"].get(y["bridge"][0], [])


@pytest.mark.parametrize("text,hold", [
    ("辛酉 辛酉 丁酉 庚申", "outside"),
    ("丙午 壬子 丙午 壬子", "roots"),
    ("甲子 辛酉 乙卯 庚午", "phase"),
])
def test_ordinary_remedies_do_not_override_existing_guards(text, hold):
    r = assess(text)["remedy"]
    assert r["hold"] == hold and r["status"] == "withheld"
    assert not (r["pressures"] or r["breaks"] or r["preferred"] or r["adverse"])


def test_unknown_time_and_clock_boundary_are_withheld_in_both_languages():
    for time, longitude in [(None, None), (dt.time(13, 14), 0)]:
        c = calculate_bazi(dt.date(2024, 2, 11), time, "UTC", "Male", longitude=longitude)
        a = analyze_core(c)
        r = a["yongshen"]["remedy"]
        assert a["flow"]["status"] == r["status"] == "withheld" and r["hold"] == "time"
        for lang in ("中文", "English"):
            assert len(remedy_lines(r, lang)) == 1
            assert all(lines for _, lines in core_sections(a, lang))
