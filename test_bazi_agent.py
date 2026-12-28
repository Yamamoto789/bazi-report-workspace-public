"""Synthetic charts only. The library is a stub."""
import copy
import datetime as dt
import json

import pytest

from bazi_agent import ask
from bazi_core import analyze_core
from bazi_engine import calculate_bazi
from bazi_period import analyze_period
from build_demo import chart_for

TODAY = dt.date(2026, 6, 1)


def turn(chart, question, *history, **kw):
    return ask(chart, question, list(history), today=TODAY, **kw)


def library(calls=None, **changes):
    def search(query, limit=4):
        if calls is not None:
            calls.append((query, limit))
        return [dict(dict(id=f"s{len(calls or [])}", book="合成書", title="合成篇", line=7,
                          excerpt="合成摘錄不得外露", school="合成派"), **changes)]
    return search


def test_contract_and_inputs_are_unchanged():
    chart = chart_for(2)
    before = copy.deepcopy(chart)
    first = turn(chart, "用神是什麼？")
    saved = copy.deepcopy(first)
    second = turn(chart, "為什麼？", first)
    assert {"question", "answer", "topics", "tools", "citations", "year"} <= first.keys()
    assert first["year"] is None and first["citations"] == []
    assert "條件性候選為木" in first["headline"] and "辛亥" in first["answer"]
    assert "反證" in first["answer"] and "限制" in first["answer"]
    assert (chart, first) == (before, saved)
    assert json.loads(json.dumps(second)) == second


@pytest.mark.parametrize("question,topic,tool", [
    ("身強還是身弱", "旺衰", "strength"), ("是什么格局", "格局", "pattern"),
    ("是不是從財格", "外格", "exceptional"), ("喜用神", "用神", "yongshen"),
    ("需要調候嗎", "調候", "climate"), ("天干有沒有合化", "合化", "transform"),
    ("病药在哪", "病藥", "remedy"), ("五行流通嗎", "流通", "flow"),
    ("今年運勢", "歲運", "period"), ("幫我覆核", "覆核", "audit"),
    ("事业如何", "事業", "ten_gods")])
def test_question_selects_its_tool(question, topic, tool):
    r = turn(chart_for(2), question)
    assert topic in r["topics"] and tool in r["tools"]


def test_tools_follow_the_obstacle_not_a_fixed_list():
    seasonal = turn(chart_for(2), "用神")
    missing = turn(chart_for(1), "用神")
    assert "climate" in seasonal["tools"] and "climate" not in missing["tools"]
    assert "remedy" in missing["tools"]
    assert "period" not in seasonal["tools"]


@pytest.mark.parametrize("index", range(36))
def test_no_selection_is_invented(index):
    chart = chart_for(index)
    from bazi_arbitration import arbitrate
    from bazi_conclusion import conclude
    d = conclude(arbitrate(chart))
    r = turn(chart, "用神是什麼")
    assert r["state"]["primary"] == d["primary"] and d["summary"] in r["headline"]
    if not d["primary"]:
        assert "不指定用神" in r["headline"] and "首選" not in r["headline"]
    assert turn(chart, "綜合報告")["answer"]


def test_follow_up_keeps_topic_and_year():
    chart = chart_for(1)
    a = turn(chart, "用神是什麼")
    b = turn(chart, "2014年呢？", a)
    c = turn(chart, "為什麼？", a, b)
    d = turn(chart, "那事業呢", a, b, c)
    e = turn(chart, "下一年呢", a, b, c, d)
    f = turn(chart, "只看原局", a, b)
    assert b["topics"] == ["用神", "歲運"] and b["year"] == 2014
    assert c["topics"] == b["topics"] and c["year"] == 2014
    assert "事業" in d["topics"] and d["year"] == 2014 and "period" in d["tools"]
    assert e["year"] == 2015 and "事業" in e["topics"]
    assert f["topics"] == ["用神"] and f["year"] is None and "period" not in f["tools"]


def test_minimal_history_without_extra_fields_is_enough():
    old = dict(question="x", answer="x", topics=["用神"], tools=[], citations=[], year=2014)
    r = turn(chart_for(1), "為什麼", old)
    assert "用神" in r["topics"] and r["year"] == 2014 and r["segments"] == [[2, 10], [3, 0]]


def test_history_of_another_chart_is_ignored():
    other = turn(chart_for(2), "2014年財運")
    r = turn(chart_for(1), "為什麼", other)
    assert r["year"] is None and "財運" not in r["topics"] and "已忽略" in r["answer"]


def test_changeover_year_keeps_both_segments():
    chart = chart_for(1)
    r = turn(chart, "2014年歲運")
    old, new = (analyze_period(chart, analyze_core(chart), *k) for k in [(2, 10), (3, 0)])
    assert (old["primary"], new["primary"]) == ("fire", None)
    assert "大運丁丑" in r["answer"] and "大運丙子" in r["answer"]
    assert f"在 {old['end']} 交運" in r["answer"]
    assert [x["reason"] for x in r["period_conclusions"]] == ["same", "schools_only"]
    assert all(x["summary"] in r["answer"] for x in r["period_conclusions"])
    exact = turn(chart, f"{new['start']}歲運")
    assert exact["segments"] == [[3, 0]]


def test_year_forms():
    chart = chart_for(1)
    assert turn(chart, "明年運勢")["year"] == 2027
    assert turn(chart, "2026到2028年")["years"] == [2026, 2027, 2028]
    assert turn(chart, "未來三年財運")["years"] == [2026, 2027, 2028]
    assert turn(chart, "丙午年如何")["year"] == 2026
    assert turn(chart, "我1980年4月18日出生，用神是什麼")["year"] is None
    assert turn(chart, "下一步大運")["segments"][0][1] is None
    assert "未計流月" in turn(chart, "2026年3月如何")["answer"]
    scan = turn(chart, "哪一年適合結婚")
    assert all(f"・{y} 年" in scan["answer"] for y in range(2026, 2036))
    assert "不作應期" in scan["answer"]


def test_year_outside_listed_luck_is_not_assessed():
    r = turn(chart_for(1), "2190年運勢")
    assert r["year"] == 2190 and r["segments"] == []
    assert "不作判斷" in r["answer"] and "本期首選" not in r["answer"]


def test_unknown_hour_withholds_and_audit_shows_alternatives():
    chart = calculate_bazi(dt.date(1990, 6, 15), None, "Asia/Shanghai", "Female")
    r = turn(chart, "2026年用神")
    assert "暫緩" in r["answer"] and "本期首選" not in r["answer"]
    assert "正午估算" in r["answer"]
    audit = turn(chart, "覆核用神", r)
    assert "若時柱為" in audit["answer"] and "不按數目推算機率" in audit["answer"]


def test_challenged_element_and_pattern_get_a_direct_reply():
    assert "就你問的木" in turn(chart_for(1), "為什麼不是木？")["answer"]
    assert "就你問的" not in turn(chart_for(1), "用神會影響金錢和水平嗎")["answer"]
    assert "正財格不在本盤月令候選之列" in turn(chart_for(1), "是正財格嗎")["answer"]


def test_report_covers_all_modules():
    r = turn(chart_for(2), "綜合報告2002年")
    assert {"strength", "pattern", "yongshen", "climate", "transform", "remedy", "flow", "period", "audit"} <= set(r["tools"])
    assert r["year"] == 2002 and r["answer"].startswith("綜合報告")
    later = turn(chart_for(2), "2003年呢", r)
    assert later["topics"] == ["歲運"]


def test_health_is_not_diagnosed():
    r = turn(chart_for(2), "健康如何")
    assert "不能診斷" in r["answer"] and "就醫" in r["answer"]


def test_search_expands_queries_and_never_quotes_sources():
    calls = []
    r = turn(chart_for(2), "2002年用神", search=library(calls))
    assert calls and all(limit == 4 for _, limit in calls)
    assert all("辛金 未月" in q for q, _ in calls) and any("扶抑" in q for q, _ in calls)
    assert not any("1980" in q or "2002" in q for q, _ in calls)
    assert "search" in r["tools"] and len(r["citations"]) == len(calls)
    assert set(r["citations"][0]) == {"id", "book", "title", "line", "excerpt", "school"}
    assert "合成摘錄" not in r["answer"] and "合成書" in r["answer"]


def test_search_does_not_change_the_reading_and_bad_rows_are_dropped():
    chart = chart_for(2)
    plain = turn(chart, "用神")
    def broken(query, limit=4):
        raise RuntimeError("offline")
    for search, words in [(broken, "檢索失敗"), (library(excerpt=""), "沒有典籍引用"),
                          (lambda q, limit=4: [], "沒有典籍引用")]:
        r = turn(chart, "用神", search=search)
        assert r["citations"] == [] and words in r["answer"]
        assert r["answer"].startswith(plain["answer"]) and r["state"] == plain["state"]


def test_duplicate_sources_are_merged_and_blank_question_rejected():
    assert len(turn(chart_for(2), "綜合報告", search=library())["citations"]) == 1
    with pytest.raises(ValueError):
        ask(chart_for(2), "  ")
