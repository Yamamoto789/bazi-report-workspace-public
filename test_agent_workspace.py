"""End-to-end checks of the two local views, using generated charts only."""
import json

import pytest

from agent_ui import _period_prompt, consult, evidence_payload
from bazi_agent import ask
from bazi_schools import analyze_schools
from build_demo import MODULES, chart_for
from test_app_ui import _app
from test_source_review import shelf
from web_chart import cast


@pytest.mark.parametrize("i,status",[(2,"insufficient"),(13,"partial"),(32,"divergent"),(36,"agreement")])
def test_shared_reading(i,status):
    chart = chart_for(i)
    result = ask(chart, "四法比較")
    web = json.loads(cast(json.dumps({"sample":i,"question":"四法比較"})))
    assert result == web
    assert "schools" in result["tools"]
    assert result["schools"] == analyze_schools(chart)
    assert result["schools"]["status"] == status
    assert result["sections"][0]["title"] == "四法比較"
    assert result["state"] == ask(chart,"用神")["state"]
    assert all(x["reason"] in result["answer"] for x in result["schools"]["conflicts"])
    assert not set(MODULES) & {"classical_reasoning","source_review","chart_model","private_library"}


def test_agent_follows_school_then_audit_without_changing_original():
    chart = chart_for(32)
    first = ask(chart, "扶抑與格局有什麼不同？")
    assert "schools" in first["tools"] and "pattern" in first["tools"]
    second = ask(chart,"有什麼反證？",[first])
    assert {"schools","audit"} <= set(second["tools"])
    assert first["schools"] == second["schools"]
    focused = ask(chart,"扶抑怎麼取？")
    assert focused["schools"]["methods"][0]["summary"] in focused["headline"]


def test_selected_period_uses_exact_segment():
    chart = chart_for(1)
    assert ask(chart,"2014年流年")["segments"] == [[2,10],[3,0]]
    for di,yi in [(2,10),(3,0),(3,None)]:
        label, prompt = _period_prompt(chart,dict(sel_dayun_idx=di,sel_liunian_idx=yi))
        turn = ask(chart,prompt)
        assert turn["segments"] == [[di,yi]]
        assert ask(chart,"有什麼反證？",[turn])["segments"] == [[di,yi]]
        assert chart["luck"]["da_yun"][di]["ganzhi"] in label
    jan = ask(chart,"2015-01-02流年如何？")
    assert jan["year"] == 2014 and jan["segments"] == [[2,10]]
    assert ask(chart,"2015-01-08流年如何？")["segments"] == [[3,0]]
    assert ask(chart,"下一年呢？",[jan])["year"] == 2015


def test_workspace_book_and_model_boundaries(monkeypatch):
    lib = shelf(monkeypatch,"身強。其取用先察提綱。惟時支丑者除外。")
    turn = consult(chart_for(2),"四法比較",[],lib)
    assert any(c["evidence"] for c in turn["review"])
    preview = json.dumps(evidence_payload(turn),ensure_ascii=False)
    assert "例外成立" not in preview and "提綱" not in preview and "合成0" not in preview
    app = _app()
    app.toggle(key="qa_library").set_value(True).run()
    app.button(key="qa_quick_2").click().run()
    assert not app.exception
    assert {"命盤依據","古籍核對","反證"} <= {tab.label for tab in app.tabs}
    assert len(app.session_state["qa_history"][-1]["schools"]["methods"]) == 4
    app.button(key="qa_period").click().run()
    assert not app.exception
    assert "period" in app.session_state["qa_history"][-1]["tools"]
    app.toggle(key="qa_library").set_value(False).run()
    assert not app.exception and not app.session_state["qa_history"]


@pytest.mark.parametrize("question",["哪一法優先？", "哪一法优先？", "分歧裁決", "流派裁决的反例呢？", "優先取法"])
def test_ruling_leads_but_cannot_replace_baseline(question):
    chart = chart_for(2)
    turn = ask(chart, question)
    assert turn["sections"][0]["title"]=="分歧裁決"
    assert turn["arbitration"]["engine"]["relation"]=="different"
    assert turn["arbitration"]["element"]=="wood" and turn["state"]["primary"]=="fire"
    assert "既有決策" in turn["answer"]
    assert ask(chart,"反證呢？",[turn])["arbitration"]==turn["arbitration"]


def test_arbitration_answer_can_defer_without_hiding_candidates():
    turn = ask(chart_for(32), "四法分歧怎麼裁決？")
    assert turn["arbitration"]["status"] == "deferred"
    assert turn["arbitration"]["method"] is None
    assert turn["schools"]["status"] == "divergent"
    assert turn["arbitration"]["school_conflicts"]==turn["schools"]["conflicts"]
    assert turn["arbitration"]["conditions"]
