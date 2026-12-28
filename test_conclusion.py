"""Cross-surface regression checks on the public calendar samples."""
import datetime as dt
import json
from collections import Counter

import pytest

from agent_ui import evidence_payload
from bazi_agent import ask
from bazi_arbitration import arbitrate
from bazi_conclusion import TIERS, conclude, describe, period_assessment
from bazi_core import analyze_core
from bazi_engine import calculate_bazi
from build_demo import chart_for
from chart_model import validate_reply
from disagreement_audit import _case
from report_builder import build_drafts
from rule_engine import analyze
from web_chart import pack, view


@pytest.mark.parametrize("index,status,primary", [
    (2, "conditional", "wood"), (22, "conflict", None), (71, "agreed", "fire"),
])
def test_every_natal_surface_uses_the_same_conclusion(index, status, primary):
    chart = chart_for(index)
    final = conclude(arbitrate(chart))
    assert (final["status"], final["primary"]) == (status, primary)
    web = view(chart, 2, 0)
    assert web["conclusion"] == final and web["primary"] == primary
    findings = analyze(chart, dt.date(2003, 5, 1))
    assert findings[0]["conclusion"] == findings[2]["conclusion"] == final
    for question in ("用神", "哪一法優先", "四法比較", "綜合報告"):
        turn = ask(chart, question)
        assert turn["conclusion"] == final and final["summary"] in turn["headline"]
        assert turn["state"]["primary"] == primary and turn["state"]["tier"] == TIERS[status]
    if status != "agreed":
        assert not findings[2]["params"]["elements"]


@pytest.mark.parametrize("lang", ["中文", "English"])
def test_jie_edge_blocks_raw_water_in_reports_qa_model_and_period(lang):
    day, clock = dt.date(1999, 3, 6), dt.time(9, 2)
    client = dict(name="Synthetic", birth_date=day, birth_time=clock, time_unknown=False,
                  tz="Asia/Shanghai", gender="Male", birthplace="")
    chart = calculate_bazi(day, clock, client["tz"], client["gender"])
    final = conclude(arbitrate(chart))
    assert final["baseline"] == "water" and final["reason"] == "jie_edge"
    assert final["status"] == "deferred" and final["primary"] is None
    as_of = dt.date(2026, 5, 1)
    findings = analyze(chart, as_of)
    assert findings[0]["conclusion"] == final and not findings[2]["params"]["elements"]
    for draft in build_drafts(client, lang, as_of.isoformat(), chart,
                              [("internal", "guarded"), ("client", "guarded")]).values():
        assert describe(final, lang) in draft
        assert not any(x in draft for x in ("温和补益", "gently reinforced", "用神水", "首选水"))
    for q in ("用神", "四法比較", "2026年用神"):
        turn = ask(chart, q)
        assert final["summary"] in turn["headline"]
        payload = evidence_payload(turn)
        assert payload["primary"] is None and payload["tier"] == "withheld"
        with pytest.raises(ValueError, match="Conflicting selection"):
            validate_reply(json.dumps(dict(explanation="取水為用神。", refs=["E1"])), payload)
    web = view(chart, 2, 0)
    assert web["primary"] is None and web["conclusion"] == final
    assert all(p["conclusion"]["reason"] == "jie_edge" for d in web["cycles"] for p in [d, *d["years"]])


def test_no_reinforcement_when_supported_baseline_conflicts_with_four_methods():
    chart = _case(967)
    f = analyze(chart, dt.date(2026, 5, 1))[2]
    assert f["assessment"]["decision"]["tier"] == "supported"
    assert f["conclusion"]["baseline"] == "metal" and f["conclusion"]["schools"] == ["earth"]
    assert not f["conclusion"]["primary"] and not f["params"]["elements"]


def test_named_cycle_followup_and_changeover_boundaries():
    chart = chart_for(2)
    cycle = ask(chart, "第三步大運")
    for q in ("丙戌大運", "丙戌这步大运", "大運丙戌", "第3步", "第三大運"):
        named = ask(chart, q)
        assert named["segments"] == [[2, None]]
        assert named["period_conclusions"] == cycle["period_conclusions"]
    for q in ("為什麼", "用神呢", "四法呢", "這步大運呢"):
        assert ask(chart, q, [cycle])["segments"] == [[2, None]]
    assert ask(chart, "下一步呢", [cycle])["segments"] == [[3, None]]
    assert ask(chart, "上一步呢", [cycle])["segments"] == [[1, None]]
    assert ask(chart, "回到原局用神", [cycle])["segments"] == []
    assert ask(chart, "丙戌年")["years"] == [2006]
    split = ask(chart, "2001年流年")
    assert split["segments"] == [[1, 10], [2, 0]] and "各段判斷不同" in split["headline"]
    assert [x["status"] for x in split["period_conclusions"]] == ["deferred", "conditional"]
    assert evidence_payload(split)["primary"] is None
    assert ask(chart, "二十二歲")["segments"] == split["segments"]
    assert ask(chart, "2001年2月25日")["segments"] == [[1, 10]]
    for q in ("2001年2月26日", "丙戌大運2001年", "丙戌大運辛巳流年"):
        part = ask(chart, q)
        assert part["segments"] == [[2, 0]]
        assert ask(chart, "有何反證", [part])["segments"] == [[2, 0]]
    why = ask(chart, "為什麼這樣取用神？")
    assert "四法依據 · " + why["arbitration"]["summary"] in why["answer"]
    assert "身強印星為重" in why["answer"] and "明確方向" not in why["answer"]
    turn = ask(chart, "2003年用神")
    web = pack(chart, analyze_core(chart), 2, 2)
    assert web["conclusion"]["summary"] in turn["headline"]
    assert web["primary"] == "wood" and evidence_payload(turn)["primary"] == "木"


@pytest.mark.parametrize("question", ["第九步大運", "甲子大運", "99歲", "一百岁", "零歲",
                                      "丙戌大運2026年", "2026-02-30", "丙戌大運與丁亥大運"])
def test_unavailable_time_never_defaults_to_today_or_a_prior_year(question):
    chart = chart_for(2)
    invalid = ask(chart, question, [ask(chart, "2001年")])
    for turn in (invalid, ask(chart, "用神呢", [invalid])):
        assert not turn["segments"] and not turn["period_schools"] and not turn["period_conclusions"]
        assert "沒有可評估" in turn["headline"] and turn["tools"] == ["period"]
        assert evidence_payload(turn)["primary"] is None
    assert ask(chart, "丙戌大運", [invalid])["segments"] == [[2, None]]


# All 85 disjoint annual pairs from c83d1aa. Keys are sample and zero-based cycle.
OLD_CONFLICTS = {
    (2, 2): [0, 2, 3, 4, 5, 6, 7, 8, 9, 10],
    (2, 3): [0, 1, 2, 3, 4, 7, 8],
    (4, 2): [3, 4, 5, 10],
    (4, 3): [1, 4, 5, 6, 7, 8],
    (22, 2): [0, 1, 2, 4, 5, 6, 7, 8, 9, 10],
    (22, 3): [0, 2, 3, 4, 6, 7, 8, 9, 10],
    (34, 2): [5],
    (34, 3): [1],
    (36, 2): [8],
    (36, 3): [1],
    (38, 2): [0, 6, 10],
    (38, 3): [0, 1],
    (56, 2): [0, 7],
    (62, 2): [10],
    (62, 3): [4],
    (72, 2): [9],
    (72, 3): [6, 8],
    (73, 2): [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    (73, 3): [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
    (89, 2): [0, 5],
    (89, 3): [1],
}


def test_original_85_conflicts_are_all_accounted_for():
    counts = Counter()
    for (i, n), years in OLD_CONFLICTS.items():
        chart = chart_for(i)
        core = analyze_core(chart)
        for j in years:
            period, methods, final = period_assessment(chart, core, (n, j))
            assert final["baseline"] == period["primary"] and final["schools"] == methods["elements"]
            counts[final["status"]] += 1
            if i == 2:
                assert final["reason"] == "schools_only" and final["primary"] == "wood"
            else:
                assert final["reason"] == "different" and final["primary"] is None
    assert counts == {"conflict": 68, "conditional": 17}
