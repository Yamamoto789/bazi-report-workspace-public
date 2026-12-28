"""Combinations are settled by position, season and opposition, never by pairing alone."""
import copy
import json
import random

import pytest

from bazi_engine import BRANCH_ELEMENT, GAN, ZHI, derive_column
from bazi_structure import natal_structure
from bazi_transform import _REASONS, STATES, analyze_transform, transform_lines
from test_rule_engine import pillars_chart


def result_of(pillars, command=None, **extra):
    pillars = pillars.split()
    chart = pillars_chart(*pillars)
    # The helper keeps another chart's command. Set it explicitly instead.
    chart["meta"]["month_command"] = (
        dict(status="known", month=pillars[1], stem=command) if command
        else dict(status="unavailable", stem=None))
    extra = {k: derive_column(gz, pillars[2][0], k) for k, gz in extra.items()}
    return analyze_transform(chart, natal_structure(chart), extra=extra)


def event(result, kind, *positions):
    return next(e for e in result["events"] if e["kind"] == kind
                and (not positions or e["positions"] == list(positions)))


def test_json_contract_and_inputs_stay_unchanged():
    chart = pillars_chart("庚戌", "乙卯", "戊寅", "辛丑")
    structure = natal_structure(chart)
    extra = {"decade": derive_column("丙申", "戊"), "annual": derive_column("癸亥", "戊")}
    before = copy.deepcopy((chart, structure, extra))
    result = analyze_transform(chart, structure, extra=extra)
    assert (chart, structure, extra) == before
    assert json.loads(json.dumps(result)) == result
    assert result == analyze_transform(chart, structure, extra=dict(reversed(extra.items())))
    assert result["columns"] == ["year", "month", "day", "hour", "decade", "annual"]
    for e in result["events"]:
        assert e["state"] in STATES and e["reasons"] and set(e["reasons"]) <= set(_REASONS)
        assert len(e["positions"]) == len(e["chars"])
        assert {x["code"] for x in e["evidence"]} == set(e["reasons"])
        assert (e["scope"] == "dynamic") == any(p.startswith(("decade", "annual"))
                                                for p in e["positions"])


def test_stem_pair_qualifies_only_in_season():
    pair = "stem_combination", "day.stem", "hour.stem"
    good = event(result_of("癸亥 庚子 辛巳 丙子"), *pair)
    assert good["state"] == "transformed" and good["element"] == "water"
    assert {"season_met", "echo"} <= set(good["reasons"])
    off = event(result_of("癸亥 庚申 辛巳 丙子"), *pair)
    assert off["state"] == "combined" and {"season_unmet", "day_master"} <= set(off["reasons"])


def test_untransformed_pair_without_the_day_master_is_bound():
    e = event(result_of("庚戌 乙卯 戊寅 辛丑"), "stem_combination", "year.stem", "month.stem")
    assert e["state"] == "bound" and {"season_unmet", "retained_root"} <= set(e["reasons"])


@pytest.mark.parametrize("command, state, reason", [
    ("己", "transformed", "season_met"), ("甲", "bound", "command_opposes"),
    (None, "pending", "command_unknown"),
])
def test_command_settles_or_holds_the_pair(command, state, reason):
    e = event(result_of("甲申 己未 庚辰 辛丑", command), "stem_combination")
    assert e["state"] == state and reason in e["reasons"]


def test_distance_blocks_a_stem_pair():
    e = event(result_of("壬申 庚子 戊午 乙卯"), "stem_combination")
    assert (e["state"], e["reasons"]) == ("blocked", ["separated"])


def test_adjacent_rivals_contest_both_pairs():
    result = result_of("癸亥 乙巳 庚午 乙亥")
    pairs = [e for e in result["events"] if e["kind"] == "stem_combination"]
    assert [e["state"] for e in pairs] == ["contested", "contested"]
    assert all("rival" in e["reasons"] for e in pairs)


def test_rooted_strike_releases_a_stem_pair_but_rootless_does_not():
    # 丙 strikes 庚. Fire roots in 午 and 戌, and has none in the second chart.
    pair = "stem_combination", "day.stem", "hour.stem"
    e = event(result_of("丙午 丙戌 庚辰 乙亥"), *pair)
    assert e["state"] == "released" and "struck" in e["reasons"]
    assert event(result_of("丙申 丙申 庚辰 乙酉"), *pair)["state"] == "combined"


def test_annual_strike_releases_a_transformed_natal_pair():
    natal = "癸亥 庚子 辛巳 丙子"
    pair = "stem_combination", "day.stem", "hour.stem"
    assert event(result_of(natal), *pair)["state"] == "transformed"
    # 丁 is rooted in 巳 and strikes 辛.
    after = event(result_of(natal, annual="丁未"), *pair)
    assert after["state"] == "released"
    assert after["evidence"][-1] == dict(code="struck", positions=["annual.stem"], chars=["丁"])


def test_dynamic_duplicate_contests_a_natal_pair():
    result = result_of("癸亥 庚子 辛巳 丙子", decade="丙申")
    assert event(result, "stem_combination", "day.stem", "hour.stem")["state"] == "contested"
    assert event(result, "stem_combination", "day.stem", "decade.stem")["state"] == "contested"


def test_six_combination_needs_season_and_exposure():
    good = event(result_of("乙亥 丙寅 丁卯 乙卯"), "six_combination")
    assert good["state"] == "transformed" and good["element"] == "wood"
    hidden = event(result_of("丁亥 丙寅 丁卯 丙午"), "six_combination")
    assert hidden["state"] == "bound" and "unexposed" in hidden["reasons"]


def test_free_clash_releases_but_a_combined_striker_leaves_it_open():
    pair = "six_combination", "year.branch", "month.branch"
    assert event(result_of("乙亥 丙寅 甲申 甲戌"), *pair)["state"] == "released"
    held = event(result_of("乙亥 丙寅 甲申 己巳"), *pair)
    assert held["state"] == "contested" and "striker_engaged" in held["reasons"]


def test_branch_rivals_contest():
    result = result_of("庚戌 己未 壬午 辛未")
    pairs = [e for e in result["events"] if e["kind"] == "six_combination"]
    assert [e["state"] for e in pairs] == ["contested", "contested"]


def test_full_frame_qualifies_and_yields_when_its_middle_is_struck():
    natal = "己卯 戊午 戊寅 丙戌"
    assert event(result_of(natal), "trine")["state"] == "transformed"
    assert event(result_of(natal, annual="壬子"), "trine")["state"] == "released"
    side = event(result_of(natal, annual="戊申"), "trine")
    assert side["state"] == "combined" and "side_clash" in side["reasons"]


def test_dynamic_branch_completes_a_frame():
    natal = "己卯 戊午 戊寅 丙辰"
    assert not any(e["kind"] == "trine" for e in result_of(natal)["events"])
    e = event(result_of(natal, decade="甲戌"), "trine")
    assert e["positions"] == ["month.branch", "day.branch", "decade.branch"]
    assert e["scope"] == "dynamic"


def test_directional_frame_outranks_trine_and_pair():
    # 亥子丑 also touches 申子辰 and 子丑.
    result = result_of("甲子 己亥 庚申 戊午", decade="丙辰", annual="丁丑")
    assert event(result, "directional_frame")["state"] not in ("blocked", "released")
    for kind in ("trine", "six_combination"):
        e = event(result, kind)
        assert e["state"] == "blocked" and "superseded" in e["reasons"]


def test_separated_natal_frame_is_not_effective():
    e = event(result_of("戊寅 丁卯 壬戌 戊辰"), "directional_frame")
    assert (e["state"], e["reasons"]) == ("blocked", ["separated"])


def test_half_trine_never_transforms():
    e = event(result_of("庚申 戊子 丁未 丁丑"), "half_trine")
    assert e["state"] == "combined" and "half_frame" in e["reasons"]


@pytest.mark.parametrize("change, reason", [
    (lambda c: c["pillars"].update(hour=None), "unknown_hour"),
    (lambda c: c["meta"].update(ambiguous_pillars=["year"]), "multiple_charts"),
    (lambda c: c["meta"].update(solar={"near_boundary": True}), "clock_edge"),
])
def test_unsettled_charts_are_withheld(change, reason):
    chart = pillars_chart("癸亥", "庚子", "辛巳", "丙子")
    change(chart)
    result = analyze_transform(chart, natal_structure(chart),
                               extra={"annual": derive_column("丁未", "辛")})
    assert result["status"] == "withheld" and result["events"] == []
    assert reason in result["reasons"]
    assert all(len(transform_lines(result, lang)) == 1 for lang in ("中文", "English"))


def test_extra_pillars_are_validated_and_optional():
    chart = pillars_chart("癸亥", "庚子", "辛巳", "丙子")
    structure = natal_structure(chart)
    plain = analyze_transform(chart, structure)
    assert analyze_transform(chart, structure, extra={"decade": None}) == plain
    for bad in ({"month": derive_column("丁未", "辛")}, {"annual": {}}, {"annual": "丁未"}):
        with pytest.raises(ValueError):
            analyze_transform(chart, structure, extra=bad)


def test_random_boards_keep_one_active_combination_per_position():
    rng = random.Random(8)
    cycle = [GAN[i % 10] + ZHI[i % 12] for i in range(60)]
    seen = set()
    for _ in range(400):
        gz = rng.choices(cycle, k=6)
        result = result_of(" ".join(gz[:4]), decade=gz[4], annual=gz[5])
        # One middle branch may serve two half trines of the same element.
        active = [p for e in result["events"] for p in e["positions"]
                  if e["kind"] != "half_trine" and e["state"] in ("transformed", "bound", "combined", "pending")]
        assert len(active) == len(set(active)), gz
        for e in result["events"]:
            seen.add(e["state"])
            if e["state"] == "transformed":
                assert e["element"] == BRANCH_ELEMENT[gz[1][1]]
        zh, en = (transform_lines(result, lang) for lang in ("中文", "English"))
        assert len(zh) == len(en) == max(1, len(result["events"]))
        assert not any("一" <= c <= "鿿" and c not in GAN + ZHI for x in en for c in x)
    assert {"bound", "combined", "contested", "released", "blocked"} <= seen
