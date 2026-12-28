"""Generating chains use one real position per step and keep their gaps."""
import copy
import json

import pytest

from bazi_engine import GENERATES
from bazi_flow import _REASONS, analyze_flow, flow_lines, trace
from bazi_structure import natal_structure
from test_rule_engine import pillars_chart

ALL = ["wood", "fire", "earth", "metal", "water"]


def flow_of(*pillars):
    chart = pillars_chart(*pillars)
    return analyze_flow(chart, natal_structure(chart))


def node(flow, position, element):
    return next(n for n in flow["nodes"] if (n["position"], n["element"]) == (position, element))


def step(path, i):
    return path["steps"][i]["grade"], path["steps"][i]["reasons"]


def test_all_open_chains_are_json_and_inputs_stay_unchanged():
    chart = pillars_chart("甲寅", "丙寅", "戊午", "庚申")
    structure = natal_structure(chart)
    before = copy.deepcopy((chart, structure))
    flow = analyze_flow(chart, structure)
    assert (chart, structure) == before
    assert json.loads(json.dumps(flow)) == flow
    assert flow["status"] == "assessed" and len(flow["paths"]) == 20
    assert {(p["elements"][0], len(p["elements"])) for p in flow["paths"]} == {
        (e, n) for e in ALL for n in range(2, 6)}
    for p in flow["paths"]:
        assert len(p["elements"]) == len(p["positions"]) == len(p["links"]) + 1
        assert all(GENERATES[a] == b for a, b in zip(p["elements"], p["elements"][1:]))
        assert p["reasons"] and set(p["reasons"]) <= set(_REASONS)


def test_adjacent_rooted_stems_flow_effectively():
    flow = flow_of("甲寅", "丙寅", "戊午", "庚戌")
    path = trace(flow, ["wood", "fire", "earth"],
                 fixed={0: "year.stem", 1: "month.stem", 2: "day.stem"})
    assert path["grade"] == "effective"
    assert path["positions"] == ["year.stem", "month.stem", "day.stem"]
    assert "continuous" in path["reasons"]


def test_day_stem_can_start_or_end():
    flow = flow_of("甲寅", "丙寅", "戊午", "庚申")
    start = trace(flow, ["earth", "metal"], fixed={0: "day.stem"})
    end = trace(flow, ["fire", "earth"], fixed={1: "day.stem"})
    assert start["positions"][0] == end["positions"][1] == "day.stem"


def test_middle_position_is_shared_not_spliced():
    # Fire in the month serves year wood, fire in the hour serves hour earth.
    flow = flow_of("甲寅", "丙寅", "庚寅", "戊午")
    assert trace(flow, ["wood", "fire"], fixed={0: "year.stem"})["grade"] == "effective"
    assert trace(flow, ["fire", "earth"], fixed={1: "hour.stem"})["grade"] == "effective"
    whole = trace(flow, ["wood", "fire", "earth"], fixed={0: "year.stem", 2: "hour.stem"})
    assert whole["grade"] == "limited" and "separated" in whole["reasons"]


def test_unavailable_fixed_position_returns_a_gap():
    flow = flow_of("甲寅", "丙寅", "壬子", "庚子")
    path = trace(flow, ["wood", "fire", "earth"], fixed={2: "hour.branch"})
    assert path["grade"] == "missing"
    assert path["positions"][2] is None and all(path["positions"][:2])
    assert path["steps"][2]["reasons"] == ["fixed_unavailable"]


def test_distance_breaks_the_link():
    flow = flow_of("甲寅", "庚申", "壬子", "丙午")
    path = trace(flow, ["wood", "fire"], fixed={0: "year.stem", 1: "hour.stem"})
    assert path["grade"] == "blocked" and "too_distant" in path["reasons"]


def test_missing_element_keeps_the_gap():
    flow = flow_of("甲子", "丙子", "甲子", "甲子")
    path = trace(flow, ["fire", "earth", "metal"])
    assert path["grade"] == "missing"
    assert path["positions"][0] and path["positions"][1:] == [None, None]
    assert "missing_element" in path["reasons"]


def test_controller_inside_chain_is_mediated():
    # Metal controls wood, but here passes through water first.
    flow = flow_of("辛酉", "甲子", "丙寅", "丙午")
    assert any(x["code"] == "stem_control" for x in node(flow, "month.stem", "wood")["limits"])
    through = trace(flow, ["metal", "water", "wood"],
                    fixed={0: "year.stem", 2: "month.stem"})
    grade, reasons = step(through, 2)
    assert grade == "effective" and "control_mediated" in reasons
    alone = trace(flow, ["water", "wood"], fixed={1: "month.stem"})
    assert step(alone, 1)[0] == "limited" and "stem_control" in step(alone, 1)[1]


def test_rootless_checked_stem_blocks_only_when_controller_is_outside():
    flow = flow_of("庚申", "甲申", "丙午", "戊戌")
    alone = trace(flow, ["wood", "fire"], fixed={0: "month.stem"})
    assert alone["grade"] == "blocked"
    # Every controller must be in the chain, so the month branch still blocks here.
    through = trace(flow, ["metal", "water", "wood"],
                    fixed={0: "year.stem", 2: "month.stem"})
    assert "control_mediated" in step(through, 2)[1] and step(through, 2)[0] == "blocked"


def test_adjacent_clash_and_combination():
    flow = flow_of("戊戌", "庚申", "丙寅", "戊戌")
    path = trace(flow, ["wood", "fire"], fixed={0: "day.branch"})
    assert path["grade"] == "blocked" and "adjacent_clash" in path["reasons"]
    # 亥 and 寅 combine, yet water generates wood in sequence.
    flow = flow_of("壬子", "辛亥", "甲寅", "丙午")
    path = trace(flow, ["water", "wood"], fixed={0: "month.branch", 1: "day.branch"})
    assert path["grade"] == "effective" and "combination_in_flow" in path["reasons"]


def test_day_master_pairing_is_not_binding():
    flow = flow_of("丙午", "己未", "甲子", "丙寅")
    for position, element in (("month.stem", "earth"), ("day.stem", "wood")):
        assert all(x["code"] != "stem_bound" for x in node(flow, position, element)["limits"])
    flow = flow_of("甲寅", "己未", "丙午", "丙申")
    assert any(x["code"] == "stem_bound" for x in node(flow, "month.stem", "earth")["limits"])


def test_hidden_qi_stays_limited():
    flow = flow_of("甲寅", "丙寅", "戊午", "庚申")
    path = trace(flow, ["metal", "water"], fixed={1: "hour.branch"})
    assert path["grade"] == "limited" and "hidden_qi" in path["reasons"]


@pytest.mark.parametrize("change, reason", [
    (lambda c: c["pillars"].update(hour=None), "unknown_hour"),
    (lambda c: c["meta"].update(ambiguous_pillars=["year"]), "multiple_charts"),
    (lambda c: c["meta"].update(solar={"near_boundary": True}), "clock_edge"),
])
def test_unsettled_charts_are_withheld(change, reason):
    chart = pillars_chart("甲寅", "丙寅", "戊午", "庚申")
    change(chart)
    flow = analyze_flow(chart, natal_structure(chart))
    assert flow["status"] == "withheld" and reason in flow["reasons"] and flow["paths"] == []
    assert trace(flow, ["wood", "fire"]) is None
    assert all(len(flow_lines(flow, lang)) == 1 for lang in ("中文", "English"))


@pytest.mark.parametrize("elements, fixed", [
    (["wood"], None), (["wood", "earth"], None), (ALL + ["wood"], None),
    (["wood", "fire"], {-1: "day.stem"}), (["wood", "fire"], {2: "day.stem"}),
    (["wood", "fire"], {0: "luck.stem"}),
])
def test_invalid_queries_are_rejected(elements, fixed):
    with pytest.raises(ValueError):
        trace(flow_of("甲寅", "丙寅", "戊午", "庚申"), elements, fixed=fixed)


def test_lines_show_gaps_in_both_languages():
    flow = flow_of("甲子", "丙子", "甲子", "甲子")
    zh, en = flow_lines(flow, "中文"), flow_lines(flow, "English")
    assert len(zh) == len(en)
    assert any("缺" in x for x in zh) and any("missing" in x for x in en)
    assert not any("一" <= c <= "鿿" and c not in "甲乙丙丁戊己庚辛壬癸"
                   for x in en for c in x)


def test_pruning_preserves_exhaustive_ranking_including_gaps_and_ties():
    from itertools import product
    from bazi_flow import POSITIONS, _path

    def score(path):
        grades = [x["grade"] for x in path["steps"] + path["links"]]
        order = [POSITIONS.index(p) if p else -1 for p in path["positions"]]
        distance = sum(abs(a // 2 - b // 2) + (a % 2 != b % 2)
                       for a, b in zip(order, order[1:]) if min(a, b) >= 0)
        return grades.count("blocked"), grades.count("limited"), distance, order

    for pillars in ["甲子 丙子 甲子 甲子", "己未 庚申 甲子 癸酉", "乙未 丙戌 壬申 庚戌",
                    "辛酉 甲子 丙寅 丙午", "丙午 庚申 丙午 庚申"]:
        flow = flow_of(*pillars.split())
        for path in flow["paths"]:
            elements = path["elements"]
            choices = [[n for n in flow["nodes"] if n["element"] == e] or [None] for e in elements]
            gaps = {i: "missing_element" for i, values in enumerate(choices) if values == [None]}
            paths = (_path(elements, nodes, gaps) for nodes in product(*choices))
            assert path == min(paths, key=score)
