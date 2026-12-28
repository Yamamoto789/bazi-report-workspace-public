"""Priority of breaks, reliefs and candidates on synthetic pillars only."""
import copy
import json
import random

import pytest

from bazi_engine import GAN, TEN_GOD_EN, ZHI, derive_column
from bazi_pattern import (_BREAKS, _DECISION, _DECISION_REASONS, _GRADES, _LIMITS, _VOID,
                          PATTERNS, analyze_pattern, pattern_lines)
from bazi_structure import natal_structure
from test_rule_engine import pillars_chart

ROLES = ("year", "month", "day", "hour")


def run(gz, command=None, levels=None, bare=False):
    """`levels` overrides root force by role. `bare` drops both optional inputs."""
    chart = pillars_chart(*gz.split())
    s = natal_structure(chart)
    if bare:
        s.pop("forces", None)
        s.pop("command", None)
    if command:
        s["command"] = {"status": "known", "stem": command}
    if levels:
        s["forces"] = {r: {**(s.get("forces") or {}).get(r, {}), "root_level": v}
                       for r, v in levels.items()}
    return analyze_pattern(chart, s)


def verdict(r):
    return r["decision"]["status"], r["decision"]["god"]


def breaks(r, code, god=None):
    c = next(c for c in r["candidates"] if god in (None, c["god"]))
    return [b for b in c["ruling"]["breaks"] if b["code"] == code]


def relief(b, char):
    return next(x for x in b["reliefs"] if x["char"] == char)


# --- grading one relief -------------------------------------------------------

@pytest.mark.parametrize("bare", [False, True])
def test_firm_relief_after_the_damage_is_effective(bare):
    r = run("辛未 丁酉 甲子 癸酉", bare=bare)
    b, = breaks(r, "damage")
    assert relief(b, "癸") == {"kind": "remedy", "role": "hour", "layer": "stem", "char": "癸",
                              "grade": "effective", "limits": []}
    assert verdict(r) == ("single", "正官")
    assert r["candidates"][0]["ruling"]["verdict"] == "relieved"


def test_relief_before_the_damage_is_only_limited():
    r = run("辛亥 癸酉 甲子 丁未")
    b, = breaks(r, "damage")
    assert relief(b, "癸")["limits"] == ["precedes"] and b["grade"] == "limited"
    assert verdict(r) == ("unresolved", None)


@pytest.mark.parametrize("level, grade, status", [
    ("firm", "effective", "single"), ("limited", "limited", "unresolved"),
    ("fragile", "open", "blocked"), ("none", "open", "blocked")])
def test_supplied_root_force_sets_the_grade(level, grade, status):
    r = run("辛未 丁酉 甲子 癸酉", levels={"hour": level})
    assert breaks(r, "damage")[0]["grade"] == grade
    assert r["decision"]["status"] == status


def test_unknown_force_values_fall_back_to_the_chart():
    r = run("辛未 丁酉 甲子 癸酉", levels={"hour": "unheard-of"})
    assert verdict(r) == ("single", "正官")


def test_relief_that_is_itself_controlled_or_bound_cannot_act():
    # 己 beside 癸 controls it. 丁 stands at the hour.
    r = run("己未 癸酉 甲子 丁卯")
    b, = breaks(r, "damage")
    assert "checked" in relief(b, "癸")["limits"] and b["grade"] == "open"
    # 戊 beside 癸 pairs with it instead.
    r = run("戊辰 癸酉 甲子 丁未")
    b, = breaks(r, "damage")
    assert "bound" in relief(b, "癸")["limits"] and b["grade"] == "open"
    assert verdict(r) == ("blocked", None)


def test_distant_interference_limits_without_voiding():
    b, = breaks(run("癸亥 丁酉 甲子 己巳"), "damage")
    x = relief(b, "癸")
    assert "strained" in x["limits"] and x["grade"] == "limited"


def test_combination_alone_never_fully_relieves():
    r = run("庚申 乙酉 甲子 辛未", levels={"month": "firm", "year": "none", "hour": "none"})
    x = relief(breaks(r, "damage")[0], "乙")
    assert (x["kind"], x["grade"]) == ("combination", "limited")
    assert "combination_only" in x["limits"]


def test_one_star_does_not_fully_answer_two_breaks():
    r = run("丁未 丁酉 甲子 癸酉")
    found = breaks(r, "damage")
    assert len(found) == 2
    for b in found:
        assert "shared_duty" in relief(b, "癸")["limits"] and b["grade"] == "limited"
    assert verdict(r) == ("unresolved", None)


def test_resource_attacked_by_the_wealth_it_should_answer():
    # 己 wealth feeds 庚 and controls 癸.
    r = run("己未 庚申 甲子 癸酉")
    b, = breaks(r, "damage", "七杀")
    assert "attacked" in relief(b, "癸")["limits"] and b["grade"] == "open"


# --- grading the pattern god and month ----------------------------------------

def test_binding_of_the_god_depends_on_a_free_exposure():
    near = {r: "firm" for r in ROLES}
    b, = breaks(run("丙午 辛酉 甲子 甲子", levels=near), "god_combined")
    assert b["grade"] == "open" and not b["notes"]
    b, = breaks(run("丙午 辛酉 甲子 辛未", levels=near), "god_combined")
    assert b["grade"] == "open"  # both 辛 pair with 丙
    b, = breaks(run("丙午 癸酉 甲子 辛未", levels=near), "god_combined")
    assert b["notes"] == ["remote"] and b["grade"] == "limited"


def test_month_clash_is_never_fully_relieved():
    r = run("己未 癸酉 甲子 丁卯")
    b, = breaks(r, "month_clash")
    assert b["grade"] == "limited" and b["notes"] == ["remote"]
    assert r["decision"]["god"] is None


def test_present_but_powerless_control_is_still_a_break():
    r = run("丙午 庚申 甲子 甲子", levels={"year": "fragile"})
    b, = breaks(r, "control", "七杀")
    assert relief(b, "丙")["limits"] == ["root_weak"]
    assert b["grade"] != "effective" and r["decision"]["god"] is None


def test_metal_water_officer_question_stays_open_to_review():
    r = run("丁未 壬子 庚申 癸未")
    assert breaks(r, "school_split", "伤官")[0]["grade"] == "limited"
    assert r["decision"]["god"] is None


# --- comparing candidates -----------------------------------------------------

def test_sound_candidate_is_put_forward_over_a_broken_one():
    r = run("丙午 戊申 乙丑 丁卯")
    assert verdict(r) == ("preferred", "正财") and "standing_lead" in r["decision"]["reasons"]
    assert [c["ruling"]["verdict"] for c in r["candidates"]] == ["open", "clear"]
    # Existing consumers still see several contested candidates.
    assert r["status"] == "contested" and "multiple_candidates" in r["review_reasons"]


def test_commanding_stem_of_the_broken_rival_reopens_the_choice():
    r = run("丙午 戊申 乙丑 丁卯", command="庚")
    assert verdict(r) == ("unresolved", None) and r["decision"]["reasons"] == ["split_axes"]


@pytest.mark.parametrize("command, status, god", [
    (None, "unresolved", None), ("庚", "preferred", "正官"), ("壬", "unresolved", None)])
def test_exposure_alone_is_too_thin(command, status, god):
    r = run("壬申 庚申 乙卯 壬辰", command=command)
    assert [c["god"] for c in r["candidates"]] == ["正官", "正印"]
    assert verdict(r) == (status, god)
    if command is None:
        assert {"thin_margin", "command_unknown"} <= set(r["decision"]["reasons"])


@pytest.mark.parametrize("state", ["unknown", "unavailable"])
def test_command_is_ignored_unless_known(state):
    chart = pillars_chart(*"壬申 庚申 乙卯 壬辰".split())
    s = {**natal_structure(chart), "command": {"status": state, "stem": "庚"}}
    d = analyze_pattern(chart, s)["decision"]
    assert (d["status"], d["command"]) == ("unresolved", None)


def test_command_outside_the_candidates_is_noted_and_favours_nobody():
    r = run("辛巳 甲申 丁丑 戊辰", command="壬")
    assert verdict(r) == ("unresolved", None) and "command_elsewhere" in r["decision"]["reasons"]


@pytest.mark.parametrize("gz", ["庚午 戊寅 甲子 庚午", "庚午 己卯 甲子 庚午", "甲子 己巳 戊申 壬子"])
def test_special_months_are_withheld_even_beside_ordinary_candidates(gz):
    r = run(gz)
    assert verdict(r) == ("withheld", None) and r["decision"]["reasons"] == ["special_month"]
    assert r["candidates"][0]["ruling"]["verdict"] == "review"


@pytest.mark.parametrize("change", ["hour", "ambiguous", "edge"])
def test_uncertain_birth_time_is_withheld(change):
    chart = pillars_chart(*"己未 癸酉 甲子 辛未".split())
    chart = copy.deepcopy(chart)
    if change == "hour":
        chart["pillars"]["hour"] = None
    elif change == "ambiguous":
        chart["meta"]["ambiguous_pillars"] = ["day"]
    else:
        chart["meta"]["solar"] = {**(chart["meta"].get("solar") or {}), "near_boundary": True}
    r = analyze_pattern(chart)
    assert verdict(r) == ("withheld", None) and r["decision"]["reasons"] == ["birth_time"]


# --- text and contract --------------------------------------------------------

def test_lines_explain_the_decision_in_both_languages():
    zh, en = ("\n".join(pattern_lines(run("丙午 戊申 乙丑 丁卯"), x)) for x in ("中文", "English"))
    assert "取舍：首选正财格，供覆核（成破较优" in zh and "裁决：破而未解" in zh
    assert "Decision: Direct Wealth put forward for review" in en and "Ruling: unrelieved break" in en


def test_older_results_without_a_decision_still_render():
    r = run("己未 癸酉 甲子 辛未")
    del r["decision"], r["candidates"][0]["ruling"]
    for lang in ("中文", "English"):
        assert len(pattern_lines(r, lang)) == 3


def test_random_charts_never_name_an_unsafe_god():
    rng = random.Random(11)
    cycle = [GAN[i % 10] + ZHI[i % 12] for i in range(60)]
    base = pillars_chart(*cycle[:4])
    seen, limits = set(), set()
    for k in range(3000):
        gz = rng.choices(cycle, k=4)
        chart = {**base, "pillars": {r: derive_column(g, gz[2][0], r) for r, g in zip(ROLES, gz)}}
        s = natal_structure(chart)
        if k % 2:
            s.pop("forces", None)
        if k % 3:
            s["command"] = {"status": "known", "stem": rng.choice(s["month_qi"])["stem"]}
        before = copy.deepcopy(s)
        r = analyze_pattern(chart, s)
        assert s == before and json.loads(json.dumps(r)) == r
        d, by_god = r["decision"], {c["god"]: c for c in r["candidates"]}
        seen.add(d["status"])
        assert set(d["reasons"]) <= set(_DECISION_REASONS) and d["reasons"]
        assert (d["god"] is not None) == (d["status"] in ("preferred", "single"))
        if d["god"]:
            c = by_god[d["god"]]
            assert d["god"] in PATTERNS and r["status"] != "review"
            assert c["ruling"]["verdict"] in ("clear", "relieved") and c["status"] != "contested"
        if d["status"] == "single":
            assert len(by_god) == 1
        if d["status"] == "preferred":
            assert len(by_god) > 1 and not c["ruling"]["gaps"]
            mine = [x for x in d["comparisons"] if x["god"] == d["god"]]
            assert len(mine) == len(by_god) - 1
            assert all(not x["behind"] and {"standing", "command"} & set(x["ahead"]) for x in mine)
        for c in r["candidates"]:
            found = c["ruling"]["breaks"]
            order = [_BREAKS.index(b["code"]) for b in found]
            assert order == sorted(order)
            for b in found:
                assert b["grade"] in _GRADES and set(b["notes"]) <= set(_LIMITS)
                for x in b["reliefs"]:
                    limits |= set(x["limits"])
                    assert (x["grade"] == "effective") == (not x["limits"])
                    assert (x["grade"] == "open") == bool(_VOID & set(x["limits"]))
        en = "".join(pattern_lines(r, "English"))
        assert not any(ch in en for ch in "，。；、（）") and not any(g in en for g in TEN_GOD_EN)
        assert all(pattern_lines(r, "中文"))
    assert seen == set(_DECISION) and limits <= set(_LIMITS)
    assert {"precedes", "remote", "shared_duty", "attacked", "bound", "checked"} <= limits


@pytest.mark.parametrize("gz", ["辛亥 癸酉 甲子 丁未", "丁未 丁酉 甲子 癸酉"])
def test_limited_relief_is_not_endorsed_in_the_evidence_line(gz):
    r = run(gz)
    assert "救应有据" not in "".join(pattern_lines(r, "中文"))
    assert "substantive relief from" not in "".join(pattern_lines(r, "English"))
    assert "救应受限" in "".join(pattern_lines(r, "中文"))
