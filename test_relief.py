"""Which stars a pattern may count as helpers. Synthetic pillars only."""
import json
import random

import pytest

from bazi_engine import GAN, TEN_GOD_EN, ZHI, derive_column, ten_god
from bazi_pattern import _GRADES, _LIMITS, PATTERNS, analyze_pattern, pattern_lines
from bazi_structure import natal_structure
from test_pattern_priority import ROLES, run
from test_rule_engine import pillars_chart


def ruling(gz, god="正官", **kw):
    return next(c["ruling"] for c in run(gz, **kw)["candidates"] if c["god"] == god)


def row(r, god):
    return next(x for x in r["helper_audit"] if x["god"] == god)


def named(r):
    return r["effective_helpers"], r["limited_helpers"]


def test_sound_relief_is_effective_and_traceable():
    r = ruling("辛未 丁酉 甲子 癸酉")
    # 己 in 未 is unexposed wealth, worth a check but no more.
    assert named(r) == (["正印"], ["正财"])
    assert row(r, "正印") == {
        "god": "正印", "role": "hour", "layer": "stem", "char": "癸", "grade": "effective",
        "limits": [], "uses": [{"kind": "remedy", "break": "damage", "grade": "effective",
                                "target": {"role": "month", "layer": "stem", "char": "丁"},
                                "limits": []}]}


@pytest.mark.parametrize("level, place", [
    ("firm", "effective_helpers"), ("limited", "limited_helpers"),
    ("fragile", None), ("none", None)])
def test_root_force_decides_the_list(level, place):
    r = ruling("辛未 丁酉 甲子 癸酉", levels={"hour": level})
    assert [k for k in ("effective_helpers", "limited_helpers") if "正印" in r[k]] == \
        ([place] if place else [])
    assert row(r, "正印")["grade"] == {"effective_helpers": "effective",
                                     "limited_helpers": "limited"}.get(place, "open")


@pytest.mark.parametrize("gz, god, limit", [
    ("己未 癸酉 甲子 丁卯", "正官", "checked"),    # 己 beside 癸
    ("戊辰 癸酉 甲子 丁未", "正官", "bound"),      # 戊癸 pair
    ("己未 庚申 甲子 癸酉", "七杀", "attacked"),   # the wealth to be answered controls 癸
])
def test_broken_relief_is_in_neither_list(gz, god, limit):
    r = ruling(gz, god)
    assert limit in row(r, "正印")["limits"] and "正印" not in sum(named(r), [])


@pytest.mark.parametrize("gz, limit", [
    ("辛亥 癸酉 甲子 丁未", "precedes"), ("丁未 丁酉 甲子 癸酉", "shared_duty")])
def test_misplaced_or_shared_relief_is_limited(gz, limit):
    r = ruling(gz)
    assert limit in row(r, "正印")["limits"]
    assert "正印" in r["limited_helpers"] and "正印" not in r["effective_helpers"]


def test_plain_support_across_the_chart_is_limited():
    # 己 on the year, the only 辛 on the hour.
    r = ruling("己未 癸酉 甲子 辛未")
    assert r["verdict"] == "clear" and row(r, "正财")["limits"] == ["remote"]
    assert named(r) == ([], ["正财"])


def test_hidden_relief_fails_once_its_branch_is_clashed():
    safe, struck = ruling("辛未 丁酉 甲子 己巳"), ruling("辛未 丁酉 甲子 庚午")
    assert safe["verdict"] == "limited" and row(safe, "正印")["limits"] == ["latent"]
    assert struck["verdict"] == "open" and row(struck, "正印")["limits"] == ["latent", "seat_clashed"]
    assert "正印" in safe["limited_helpers"] and "正印" not in struck["limited_helpers"]


def test_same_element_gods_are_not_interchangeable():
    # 食神 controls 七杀 in its own pattern. 伤官 is the same element but not the method.
    for gz, god in (("丙午 庚申 甲子 甲子", "七杀"), ("丁未 庚申 甲子 甲子", "七杀")):
        r = ruling(gz, god, levels={"year": "firm"})
        assert ("食神" in {x["god"] for x in r["helper_audit"]}) == gz.startswith("丙")
        assert "伤官" not in {x["god"] for x in r["helper_audit"]}


def test_pairing_alone_is_not_a_helper():
    # 乙 pairs with 庚, but 劫财 is no part of the Officer method.
    r = ruling("庚申 乙酉 甲子 辛未", levels={"month": "firm"})
    assert any(x["char"] == "乙" for b in r["breaks"] for x in b["reliefs"])
    assert "劫财" not in {x["god"] for x in r["helper_audit"]}


def test_helpers_of_an_unrelieved_pattern_are_never_strong():
    c = {c["god"]: c["ruling"] for c in run("丙午 戊申 乙丑 丁卯")["candidates"]}
    assert c["正官"]["verdict"] == "open" and c["正官"]["effective_helpers"] == []
    assert "pattern_open" in row(c["正官"], "正财")["limits"]
    assert c["正财"]["effective_helpers"] == ["伤官", "食神"]


def test_special_months_keep_the_same_shape():
    r = run("庚午 戊寅 甲子 庚午")["candidates"][0]["ruling"]
    assert named(r) == ([], []) and r["helper_audit"] == []


def test_lines_name_helpers_in_both_languages():
    r = run("辛未 丁酉 甲子 癸酉")
    zh, en = ("".join(pattern_lines(r, x)) for x in ("中文", "English"))
    assert "有力相辅或救应正印（时干癸）" in zh and "受限相辅或救应正财（年支己，藏而未透）" in zh
    assert "effective helpers: Direct Resource (hour stem 癸)" in en
    for key in ("effective_helpers", "limited_helpers", "helper_audit"):
        del r["candidates"][0]["ruling"][key]
    assert all(pattern_lines(r, "中文"))  # results saved before this field


def test_random_charts_keep_the_helper_contract():
    rng = random.Random(23)
    cycle = [GAN[i % 10] + ZHI[i % 12] for i in range(60)]
    base = pillars_chart(*cycle[:4])
    limits, listed = set(), set()
    for k in range(3000):
        gz = rng.choices(cycle, k=4)
        chart = {**base, "pillars": {r: derive_column(g, gz[2][0], r) for r, g in zip(ROLES, gz)}}
        s = natal_structure(chart)
        if k % 2:
            s.pop("forces")
        r = analyze_pattern(chart, s)
        assert json.loads(json.dumps(r)) == r
        for c in r["candidates"]:
            u = c["ruling"]
            strong, weak = named(u)
            if c["god"] not in PATTERNS:
                assert not strong and not weak
                continue
            listed |= {*strong, *weak}
            assert not set(strong) & set(weak) and set(strong + weak) <= set(TEN_GOD_EN)
            assert not (u["verdict"] == "open" and strong)
            if c["god"] in ("食神", "伤官") and any(
                    chart["pillars"][x]["ten_god"] == "七杀" for x in ROLES if x != "day"):
                assert not {"正财", "偏财"} & set(strong + weak)
            for x in u["helper_audit"]:
                limits |= set(x["limits"])
                assert x["god"] == ten_god(gz[2][0], x["char"]) and x["uses"]
                assert x["grade"] in _GRADES and set(x["limits"]) <= set(_LIMITS)
                assert (x["grade"] == "effective") == (not x["limits"])
                assert x["grade"] != "effective" or x["layer"] == "stem"
            for grade, gods in (("effective", strong), ("limited", weak)):
                assert set(gods) <= {x["god"] for x in u["helper_audit"] if x["grade"] == grade}
            if u["verdict"] == "relieved":
                assert strong
    assert {"feeds_killings", "pattern_open", "seat_clashed", "shared_duty", "remote",
            "precedes", "bound", "checked", "attacked", "root_weak"} <= limits
    assert len(listed) == 10
