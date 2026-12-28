"""Month-command patterns on synthetic pillars. No real births are used."""
import copy
import datetime as dt
import json
import random

import pytest

from bazi_engine import GAN, HIDDEN_STEMS, TEN_GOD_EN, ZHI, derive_column, ten_god
from bazi_pattern import _REASONS, analyze_pattern, pattern_lines
from bazi_structure import natal_structure
from test_rule_engine import make, pillars_chart


def run(gz):
    return analyze_pattern(pillars_chart(*gz.split()))


def items(candidate, side, code):
    return [i for i in candidate[side] if i["code"] == code]


def at(item):
    return [(p["role"], p["layer"], p["char"]) for p in item["positions"]]


# --- basis ------------------------------------------------------------------

def test_exposed_main_qi_with_rooted_helper_is_supported():
    r = run("己未 癸酉 甲子 辛未")
    c, = r["candidates"]
    assert (r["status"], c["god"], c["basis"]) == ("supported", "正官", "main_exposed")
    assert at(c["evidence"][0]) == [("month", "main_qi", "辛"), ("hour", "stem", "辛")]
    wealth, seal = items(c, "evidence", "support")
    assert wealth["substantive"] and at(wealth) == [("year", "stem", "己")]
    # 癸 is rooted in 子 but 己 controls it, so it does not count on its own.
    assert not seal["substantive"] and seal["positions"][0]["checked_by"] == ["year"]
    assert r["review_reasons"] == ["strength_not_assessed"]


def test_unexposed_main_qi_stays_a_candidate():
    r = run("己未 癸酉 甲子 己巳")
    c, = r["candidates"]
    assert (c["god"], c["status"], c["basis"]) == ("正官", "candidate", "main_unexposed")
    assert "main_qi_unexposed" in r["review_reasons"]


@pytest.mark.parametrize("branch, god", [
    ("子", "正印"), ("酉", "正官"), ("申", "七杀"), ("亥", "偏印"), ("午", "伤官"),
    ("巳", "食神"), ("丑", "正财"), ("辰", "偏财")])
def test_each_of_the_eight_patterns_is_reached_from_main_qi(branch, god):
    stem = "甲" if ZHI.index(branch) % 2 == 0 else "乙"
    gods = [c["god"] for c in run(f"甲寅 {stem}{branch} 甲寅 甲子")["candidates"]]
    assert gods[0] == god


def test_secondary_exposure_competes_with_unexposed_main_qi():
    # 丑 holds 己 (main), 癸, 辛. Only 辛 is exposed.
    r = run("辛未 乙丑 甲寅 甲子")
    assert r["status"] == "contested"
    assert [(c["god"], c["basis"]) for c in r["candidates"]] == [
        ("正财", "main_unexposed"), ("正官", "secondary_exposed")]
    assert {"multiple_candidates", "storage_month"} <= set(r["review_reasons"])
    assert all(c["status"] != "supported" for c in r["candidates"])
    assert items(r["candidates"][1], "counterevidence", "competing")[0]["gods"] == ["正财"]


# --- damage and relief --------------------------------------------------------

def damage(gz, god="正官"):
    c = next(c for c in run(gz)["candidates"] if c["god"] == god)
    return c, items(c, "counterevidence", "damage")[0]


def test_officer_met_by_hurting_officer_without_visible_relief_is_contested():
    c, d = damage("辛未 丁酉 甲子 己巳")
    assert c["status"] == "contested" and at(d) == [("month", "stem", "丁")]
    # 子 stores 癸, which is named but is not treated as effective relief.
    assert [(r["kind"], r["role"], r["char"], r["substantive"]) for r in d["reliefs"]] == [
        ("latent_remedy", "day", "癸", False)]


def test_rooted_resource_relieves_but_never_restores_supported():
    c, d = damage("辛未 丁酉 甲子 癸酉")
    remedy = d["reliefs"][0]
    assert (remedy["kind"], remedy["char"], remedy["substantive"]) == ("remedy", "癸", True)
    assert c["status"] == "candidate"


@pytest.mark.parametrize("gz, limit", [
    ("癸未 丁酉 甲午 辛未", "roots"),        # no water root
    ("癸亥 丁酉 甲子 己巳", "checked_by"),   # 己 controls 癸
    ("癸亥 丁酉 甲午 戊辰", "bound_by"),     # 戊癸 pair
])
def test_impaired_relief_does_not_settle_damage(gz, limit):
    c, d = damage(gz)
    remedy = next(r for r in d["reliefs"] if r["kind"] == "remedy")
    assert not remedy["substantive"] and bool(remedy[limit]) == (limit != "roots")
    assert c["status"] == "contested"


def test_unrooted_damage_is_minor():
    c, d = damage("辛酉 丁酉 甲子 甲子")
    assert d["severity"] == "minor" and not d["positions"][0]["roots"]
    assert c["status"] == "candidate"


def test_combination_is_only_possible_relief_and_not_a_transformation():
    # 乙 pairs with 庚 (七杀) beside the 辛 officer.
    c, d = damage("庚申 乙酉 甲子 辛未")
    pair = next(r for r in d["reliefs"] if r["kind"] == "combination")
    assert (pair["role"], pair["char"], pair["substantive"]) == ("month", "乙", False)
    assert c["status"] == "contested"


@pytest.mark.parametrize("gz, roles", [
    ("丙午 癸酉 甲子 辛未", {"year", "hour"}),
    ("丙午 辛酉 甲子 辛未", {"year", "month", "hour"})])  # one 丙, two rivals
def test_pattern_god_in_a_combination_is_contested(gz, roles):
    r = run(gz)
    c, = r["candidates"]
    pair, = items(c, "counterevidence", "god_combined")
    assert {p["role"] for p in pair["positions"]} == roles
    assert c["status"] == "contested" and "stem_combination" in r["review_reasons"]


def test_day_stem_pairing_is_not_counted_as_losing_the_officer():
    c, = run("戊辰 庚申 乙未 己卯")["candidates"][:1]
    assert c["god"] == "正官" and not items(c, "counterevidence", "god_combined")


def test_output_with_killings_depends_on_visible_wealth():
    base, fed = run("丙寅 癸巳 甲子 庚午"), run("丙寅 己巳 甲子 庚午")
    food = [next(c for c in r["candidates"] if c["god"] == "食神") for r in (base, fed)]
    assert "庚" in [p["char"] for i in items(food[0], "evidence", "support") for p in i["positions"]]
    assert "庚" in [p["char"] for i in items(food[1], "counterevidence", "damage")
                    for p in i["positions"]]


def test_uncontrolled_killings_are_contested():
    c = run("甲寅 庚申 甲寅 甲子")["candidates"][0]
    assert (c["god"], c["status"]) == ("七杀", "contested")
    assert items(c, "counterevidence", "no_control")


def test_metal_water_exception_is_a_school_question():
    r = run("丁未 癸亥 庚申 癸未")
    assert "metal_water_output" not in r["review_reasons"]  # 亥 main qi is 食神
    r = run("丁未 壬子 庚申 癸未")
    assert r["candidates"][0]["god"] == "伤官" and "metal_water_output" in r["review_reasons"]


# --- month branch -------------------------------------------------------------

def test_month_clash_is_positioned_and_blocks_supported():
    r = run("己未 癸酉 甲子 丁卯")
    c = r["candidates"][0]
    clash, = items(c, "counterevidence", "month_clash")
    assert at(clash) == [("month", "branch", "酉"), ("hour", "branch", "卯")]
    assert c["status"] == "contested"


def test_full_frame_reinforces_only_its_own_element():
    same = run("辛丑 丁酉 甲子 己巳")["candidates"][0]
    assert items(same, "evidence", "month_reinforced")[0]["relation"] == "巳酉丑三合金"
    assert not items(same, "counterevidence", "month_combination")
    other = run("壬申 壬子 丙辰 甲午")["candidates"][0]     # 子 is water, frame is water
    assert items(other, "evidence", "month_reinforced")
    shift = run("甲子 戊辰 甲申 己巳")["candidates"][0]      # 戊 wealth inside a water frame
    assert (shift["god"], shift["status"]) == ("偏财", "contested")
    assert items(shift, "counterevidence", "month_frame")


# --- special months -----------------------------------------------------------

@pytest.mark.parametrize("gz, god", [
    ("庚午 戊寅 甲子 庚午", "建禄"), ("庚午 己卯 甲子 庚午", "阳刃"),
    ("庚午 戊寅 乙丑 庚辰", "月劫"),   # no Yang Blade for yin stems
    ("庚午 庚辰 戊子 甲寅", "月比"),
])
def test_peer_months_need_review(gz, god):
    r = run(gz)
    assert r["status"] == r["candidates"][0]["status"] == "review"
    assert r["candidates"][0]["god"] == god and "special_month" in r["review_reasons"]


@pytest.mark.parametrize("gz, special, seal", [
    ("甲子 己巳 戊申 壬子", "建禄", "偏印"), ("甲子 庚午 己酉 甲子", "建禄", "偏印"),
    ("甲子 庚午 戊申 壬子", "阳刃", "正印")])
def test_earth_in_fire_months_keeps_both_readings(gz, special, seal):
    r = run(gz)
    assert [c["god"] for c in r["candidates"]][:2] == [special, seal]
    assert r["status"] == "review" and "fire_earth_palace" in r["review_reasons"]


# --- uncertainty and contract -------------------------------------------------

@pytest.mark.parametrize("day, reasons", [
    (dt.date(2000, 2, 4), ["multiple_charts", "hour_unknown"]),
    (dt.date(2000, 2, 16), ["hour_unknown"])])
def test_unknown_hour_is_withheld(day, reasons):
    r = analyze_pattern(make(day, None))
    assert (r["status"], r["candidates"], r["review_reasons"]) == ("withheld", [], reasons)
    for lang, word in (("中文", "暂不定格"), ("English", "withheld")):
        text = "".join(pattern_lines(r, lang))
        assert word in text and not any(g in text for g in (*TEN_GOD_EN, *TEN_GOD_EN.values()))


def test_lines_carry_positions_and_follow_the_language():
    r = run("辛未 丁酉 甲子 癸酉")
    zh, en = ("\n".join(pattern_lines(r, lang)) for lang in ("中文", "English"))
    for part in ("正官格（候选）", "月支酉本气辛（正官）透于年干", "所忌月干丁", "救应有据时干癸", "待核"):
        assert part in zh
    for part in ("Direct Officer (candidate)", "exposed on year stem", "month stem 丁", "To verify"):
        assert part in en
    assert not any(ch in en for ch in "，。；、（）正官")


def test_random_charts_keep_the_contract():
    rng = random.Random(7)
    cycle = [GAN[i % 10] + ZHI[i % 12] for i in range(60)]
    seen = set()
    base = pillars_chart(*rng.choices(cycle, k=4))
    for _ in range(1500):
        gz = rng.choices(cycle, k=4)
        roles = ("year", "month", "day", "hour")
        chart = {**base, "pillars": {r: derive_column(g, gz[2][0], r) for r, g in zip(roles, gz)}}
        before, structure = copy.deepcopy(chart), natal_structure(chart)
        r = analyze_pattern(chart, structure)
        assert chart == before and structure == natal_structure(chart)
        assert r == analyze_pattern(chart) == json.loads(json.dumps(r))
        assert r["candidates"] and set(r["review_reasons"]) <= set(_REASONS)
        seen |= {r["status"], *(c["god"] for c in r["candidates"])}
        pillars = dict(zip(roles, gz))
        for c in r["candidates"]:
            for i in c["evidence"] + c["counterevidence"]:
                for p in i["positions"] + i.get("reliefs", []):
                    stem, branch = pillars[p["role"]]
                    if p["layer"] == "branch":
                        assert p["char"] == branch
                        continue
                    assert p["ten_god"] == ten_god(gz[2][0], p["char"])
                    if p["layer"] == "stem":
                        assert p["char"] == stem and p["role"] != "day"
                    else:
                        rank = HIDDEN_STEMS[branch].index(p["char"])
                        assert (p["layer"] == "main_qi") == (rank == 0)
        if r["status"] == "supported":
            c, = r["candidates"]
            assert c["basis"] == "main_exposed"
            assert all(i["severity"] == "info" for i in c["counterevidence"])
        for lang in ("中文", "English"):
            lines = pattern_lines(r, lang)
            assert len(lines) == len(r["candidates"]) + 2 and all(lines)
    assert {"supported", "candidate", "contested", "review", "正官", "七杀", "正财", "偏财",
            "正印", "偏印", "食神", "伤官", "建禄", "阳刃", "月劫", "月比"} <= seen
