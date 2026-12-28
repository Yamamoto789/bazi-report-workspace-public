"""Synthetic sources only. No graph data in the public runtime or model payload."""
import json

import pytest

from agent_ui import consult, evidence_payload
from build_demo import MODULES, chart_for
from private_library import home
from rule_graph import neighborhood
from test_source_review import shelf
from test_app_ui import _app


def rules(g):
    return [g["nodes"][i] for i in g["rules"]]


def test_conflict_scope_provenance_and_rebuild(monkeypatch):
    lib = shelf(monkeypatch, "甲。"*147 + "辛金生未月。\n\n其取用先察提綱。",
                "若身強，則用神不看月令。")
    chart = chart_for(2)
    t = consult(chart, "四法比較", [], lib)
    g = t["graph"]
    assert t["state"] == consult(chart, "四法比較", [])["state"]
    assert t["arbitration"] == consult(chart, "四法比較", [])["arbitration"]
    assert len(g["conflicts"]) == 1 and g["conflicts"][0]["topic"] == "selection"
    pos = g["conflicts"][0]["positive"][0]
    src = g["nodes"][g["nodes"][pos]["source"]]
    assert len(src["provenance"]["ids"]) == 2
    assert (src["provenance"]["line"],src["provenance"]["end"]) == (2,4)
    assert "相反" in neighborhood(g,pos)
    assert all(e["start"] in g["nodes"] and e["end"] in g["nodes"] for e in g["edges"])
    assert "提綱" not in json.dumps(evidence_payload(t),ensure_ascii=False)
    assert not consult(chart, "用神", [], lib, "合成0")["graph"]["conflicts"]
    assert json.loads(json.dumps(g)) == g
    (home()/"reference/test-0.txt").write_text("一、用神\n改版。", encoding="utf-8")
    changed = consult(chart, "用神", [], lib)
    assert not changed["graph"]["conflicts"]
    assert "提綱" not in json.dumps(changed["graph"], ensure_ascii=False)
    assert "重建" in changed["answer"]


@pytest.mark.parametrize("sentence,expected", [
    ("身強喜火。","supports"), ("身弱喜火。","inactive"),
    ("若偏印透干，則忌火。","opposes"), ("喜火。","unresolved"),
    ("若逢奇局，則喜火。","unresolved"),
    ("辛金生未月，喜火。惟時支丑者除外。","inactive"),
    ("身強喜火。惟時支丑，則忌火。","opposes"),
    ("身強喜火。惟時支子，則忌火。","supports"),
])
def test_preference_is_never_a_personal_claim(monkeypatch, sentence, expected):
    turn = consult(chart_for(2),"用神",[],shelf(monkeypatch,sentence))
    r, = rules(turn["graph"])
    assert r["topic"] == "preference-火" and r["status"] == expected
    assert turn["review"][0]["status"] == "insufficient"


def test_only_applicable_statements_can_conflict(monkeypatch):
    g = consult(chart_for(2),"用神",[],shelf(monkeypatch,
        "身強喜火。身弱忌火。庚申癸未辛亥己丑，忌火。木不克土。土生金。"))["graph"]
    assert not g["conflicts"] and len(g["rules"]) == 2
    assert len(g["mentions"]) == 2
    assert g["nodes"][g["mentions"][0]]["qualifier"] == "不"
    assert all(g["nodes"][i]["status"]=="unresolved" for i in g["mentions"])
    assert not set(MODULES) & {"rule_graph","professional_calibration","private_library","source_review"}


def test_graph_panel_and_reset(monkeypatch):
    shelf(monkeypatch,"用神先看月令。土生金。","用神不看月令。")
    app = _app()
    app.toggle(key="qa_library").set_value(True).run()
    app.button(key="qa_quick_2").click().run()
    assert not app.exception
    app.selectbox(key="qa_graph_topic").select("正反並見").run()
    assert not app.exception and any("相反論述" in t.value for t in app.text)
    app.selectbox(key="qa_graph_topic").select("關係片語").run()
    app.text_input(key="qa_graph_filter").set_value("土").run()
    assert not app.exception and any("土生金" in t.value for t in app.text)
    app.button(key="qa_quick_1").click().run()
    assert "graph" not in app.session_state["qa_history"][0]
    app.toggle(key="qa_library").set_value(False).run()
    assert not app.exception and not app.session_state["qa_history"]
