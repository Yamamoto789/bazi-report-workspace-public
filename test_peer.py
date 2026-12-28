"""Peer-month selection on synthetic pillars. No real births are used."""
import copy
import datetime as dt
import json
import random

import pytest

import bazi_peer
from bazi_engine import GAN, TEN_GOD_CATEGORY, ZHI, calculate_bazi, twelve_stage
from bazi_pattern import analyze_pattern
from bazi_peer import analyze_peer, peer_lines
from bazi_strength import analyze_strength
from bazi_structure import natal_structure
from test_rule_engine import make, pillars_chart


def assess(chart, **strength_changes):
    structure = natal_structure(chart)
    strength = {**analyze_strength(chart, structure), **strength_changes}
    pattern = analyze_pattern(chart, structure)
    return analyze_peer(chart, structure, strength, pattern), strength, pattern


def run(gz, **changes):
    return assess(pillars_chart(*gz.split()), **changes)[0]


def synthetic(rng):
    """Random pillars whose month and hour stems follow the year and day."""
    cycle = [GAN[i % 10] + ZHI[i % 12] for i in range(60)]
    year, day = rng.choice(cycle), rng.choice(cycle)
    m, h = rng.randrange(12), rng.randrange(12)
    month = GAN[(GAN.index(year[0]) % 5 * 2 + 2 + m) % 10] + ZHI[(m + 2) % 12]
    hour = GAN[(GAN.index(day[0]) % 5 * 2 + h) % 10] + ZHI[h]
    return pillars_chart(year, month, day, hour)


@pytest.mark.parametrize("gz, god, route, elements, gods", [
    ("乙巳 己丑 戊寅 丁巳", "月劫", "officer", ["wood"], ["正官"]),
    ("甲寅 丁卯 乙卯 辛巳", "建禄", "food_controls_killing", ["fire"], ["食神"]),
    ("癸卯 庚申 庚辰 甲申", "建禄", "output_to_wealth", ["water", "wood"], ["伤官", "偏财"]),
    ("甲辰 丙寅 甲戌 甲子", "建禄", "output", ["fire"], ["食神"]),
    ("庚子 戊子 壬戌 庚子", "阳刃", "blade_control", ["earth"], ["七杀"]),
    ("庚寅 己丑 己卯 己巳", "月比", "output", ["metal"], ["伤官"]),
])
def test_strong_routes(gz, god, route, elements, gods):
    r = run(gz)
    assert (r["status"], r["god"], r["route"]) == ("candidate", god, route)
    assert r["elements"] == elements and r["support_gods"] == gods
    assert not r["review_reasons"]


def test_heavy_wealth_on_a_light_day_master_uses_peers():
    r = run("戊申 戊午 丁酉 辛亥")
    assert (r["status"], r["basis"], r["route"]) == ("candidate", "weak", "peers_share_wealth")
    assert r["elements"] == ["fire"] and r["support_gods"] == ["比肩", "劫财"]
    # A rooted authority star turns the same wealth into further pressure.
    r = run("庚戌 己卯 甲戌 庚午")
    assert r["status"] == "review" and "wealth_feeds_authority" in r["review_reasons"]


@pytest.mark.parametrize("gz, reason", [
    ("丙寅 丁酉 辛酉 己丑", "mixed_control"),
    ("乙未 己卯 甲午 甲子", "blade_uncontrolled"),
    ("己未 甲戌 己巳 戊辰", "control_unassisted"),
    ("戊子 壬戌 己巳 乙丑", "wealth_feeds_killing"),
    ("丁未 戊申 辛酉 丁酉", "killing_uncontrolled"),
    ("癸亥 乙卯 乙巳 戊寅", "wealth_unbridged"),
    ("丁巳 庚戌 戊子 丁巳", "seal_blocks_output"),
    ("丙申 甲午 丁巳 乙巳", "no_outlet"),
    ("壬申 庚戌 戊辰 丁巳", "ordinary_competes"),
    ("甲申 丁丑 己丑 庚午", "output_attacks"),
    ("己巳 丙子 癸未 甲寅", "pressure_mixed"),
    ("甲戌 乙亥 癸未 甲寅", "support_unseen"),
    ("己未 甲戌 己巳 戊辰", "month_clash"),
    ("庚寅 丙戌 戊戌 戊午", "month_frame"),
    ("甲子 壬申 庚申 丙戌", "strength_open"),
])
def test_conflicts_keep_evidence_and_name_no_element(gz, reason):
    r = run(gz)
    assert r["status"] == "review" and reason in r["review_reasons"]
    assert r["evidence"] and not r["elements"] and not r["support_gods"]


@pytest.mark.parametrize("gz", ["甲子 己巳 戊申 壬子", "甲子 庚午 己酉 甲子", "甲子 庚午 戊申 壬子"])
@pytest.mark.parametrize("status", ["strong", "weak"])
def test_earth_days_in_fire_months_wait_for_a_school(gz, status):
    r = run(gz, status=status, review_reasons=[], root_clashes=[])
    assert r["status"] == "review" and "fire_earth_school" in r["review_reasons"]
    assert r["god"] in ("建禄", "阳刃") and not r["elements"]


def test_ji_day_in_si_month_keeps_the_ordinary_resource_reading():
    r = run("甲子 己巳 己酉 甲子")
    assert r["status"] == "inactive" and r["god"] is None


def test_open_strength_checks_block_an_otherwise_sound_route():
    gz = "甲辰 丙寅 甲戌 甲子"
    assert run(gz)["status"] == "candidate"
    for changes, reason in (({"review_reasons": ["one_sided"]}, "strength_review"),
                            ({"status": "balanced"}, "strength_open")):
        r = run(gz, **changes)
        assert r["status"] == "review" and reason in r["review_reasons"] and not r["elements"]


def test_uncertain_time_is_withheld():
    unknown = make(dt.date(2000, 2, 16), None)
    edge = calculate_bazi(dt.date(2024, 2, 11), dt.time(13, 14), "UTC", "Male", longitude=0)
    approximate, several = (pillars_chart(*"甲辰 丙寅 甲戌 甲子".split()) for _ in range(2))
    approximate["meta"]["approximate_time"] = True
    several["meta"]["ambiguous_pillars"] = ["day"]
    for chart, reason in ((unknown, "hour_unknown"), (edge, "clock_edge"),
                          (approximate, "time_approximate"), (several, "multiple_charts")):
        r = assess(chart)[0]
        assert r["status"] == "withheld" and reason in r["review_reasons"]
        assert r["god"] is None and not r["elements"] and not r["evidence"]
        assert all(peer_lines(r, lang) for lang in ("中文", "English"))


def test_ordinary_month_is_inactive_and_silent():
    r = run("己未 癸酉 甲子 辛未")
    assert r["status"] == "inactive" and r["god"] is None and not r["elements"]
    assert peer_lines(r, "中文") == peer_lines(r, "English") == []


def test_inputs_are_untouched_and_pattern_stays_withheld():
    chart = pillars_chart(*"甲辰 丙寅 甲戌 甲子".split())
    structure = natal_structure(chart)
    strength, pattern = analyze_strength(chart, structure), analyze_pattern(chart, structure)
    args = (chart, structure, strength, pattern)
    before = copy.deepcopy(args)
    r = analyze_peer(*args)
    assert json.loads(json.dumps(r)) == r
    for star in r["evidence"]:
        star["bound_by"].append("x")
        star["checked_by"].append("x")
    assert args == before
    assert pattern["decision"]["status"] == "withheld"
    assert pattern["decision"]["reasons"] == ["special_month"]


def test_lines_are_bilingual_and_never_claim_a_final_choice():
    r = run("癸卯 庚申 庚辰 甲申")
    zh, en = "\n".join(peer_lines(r, "中文")), "\n".join(peer_lines(r, "English"))
    assert "水、木（伤官、偏财）" in zh and "未定用神" in zh
    assert "water, wood" in en and "not a final selection" in en
    r = run("乙未 己卯 甲午 甲子")
    assert "可供比较的方向" not in "\n".join(peer_lines(r, "中文"))
    assert "Direction to compare" not in "\n".join(peer_lines(r, "English"))


def test_every_code_has_text_in_both_languages():
    for table in (bazi_peer._REASONS, bazi_peer._ROUTES, bazi_peer._NOTES, bazi_peer._STATUS):
        assert all(len(pair) == 2 and all(pair) for pair in table.values())


def test_invariants_over_synthetic_charts():
    rng = random.Random(20240)
    allowed = {"strong": {"output", "wealth", "authority"}, "weak": {"resource", "peers"}}
    seen = set()
    for _ in range(6000):
        chart = synthetic(rng)
        r, strength, pattern = assess(chart)
        seen.add((r["status"], r["god"]))
        assert (r["status"] == "inactive") == (pattern["decision"]["reasons"] != ["special_month"])
        for lang in ("中文", "English"):
            assert bool(peer_lines(r, lang)) == (r["status"] != "inactive")
        if r["status"] != "candidate":
            assert not r["elements"] and not r["support_gods"]
            assert r["status"] == "inactive" or r["review_reasons"]
            continue
        assert r["elements"] and r["support_gods"] and not r["review_reasons"]
        assert set(r["elements"]) <= set(r["direction"])
        assert {TEN_GOD_CATEGORY[g] for g in r["support_gods"]} <= allowed[strength["status"]]
        assert not strength["review_reasons"]
        day, month = (chart["pillars"][k] for k in ("day", "month"))
        assert not (day["stem_element"] == "earth" and month["branch"] in "巳午")
        if r["god"] == "阳刃":
            assert GAN.index(day["stem"]) % 2 == 0
            assert twelve_stage(day["stem"], month["branch"]) == "帝旺"
    assert {("candidate", g) for g in bazi_peer.SPECIAL} <= seen
    assert {("review", g) for g in bazi_peer.SPECIAL} <= seen
