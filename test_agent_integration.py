"""Synthetic-only tests. Never access the user's private library or any LLM."""
import datetime as dt
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

import knowledge_base as kb
import private_library as library
from agent_ui import consult, evidence_payload
from build_demo import MODULES, chart_for
from llm_provider import OpenAICompatibleProvider
from test_app_ui import _app

BOOKS = [
    kb.BookConfig("測試甲", kb._REF/"alpha.txt", "X", kb._match_zpzq, "說明", "合成一版"),
    kb.BookConfig("測試乙", kb._REF/"beta.txt", "Y", kb._match_zpzq, "說明", "合成二版"),
]


@pytest.fixture
def shelf(monkeypatch):
    monkeypatch.setattr(kb, "BOOKS", BOOKS)
    folder = library.home()/"reference"
    folder.mkdir(parents=True)
    (folder/"alpha.txt").write_text("一、论用神变化\n模拟材料甲，用神与格局。\n二、论强弱\n模拟材料乙，身弱。", encoding="utf-8")
    (folder/"beta.txt").write_text("一、行运\n模拟材料丙，流年与格局。\n二、气候\n模拟材料丁，寒暖。", encoding="utf-8")
    (folder/"ignored.txt").write_text("未允許來源", encoding="utf-8")
    library.build()
    return library.current()


def test_hybrid_index(shelf):
    assert len(shelf.docs) == 4 and shelf.vectors.shape[1] > 0
    assert library.index_path().stat().st_mode & 0o077 == 0
    row = shelf.search("論用神變化")[0]
    assert row["line"] == row["end"] == 2 and row["title"] == "论用神变化"
    assert "模拟材料甲" in row["excerpt"] and row["edition"] == "合成一版"
    assert shelf.search("調候")[0]["title"] == "气候"
    assert shelf.search("旺衰")[0]["title"] == "论强弱"
    assert shelf.search("格局", book="測試乙")[0]["book"] == "測試乙"
    assert not shelf.search("格局", school="其他")
    assert not shelf.search("未允許來源")
    assert not shelf.search("xxx")
    assert len(shelf.search("格局",1)) == 1


def test_outside_project_and_empty_library(monkeypatch):
    assert library.current() is None
    with pytest.raises(ValueError, match="No configured"):
        library.build()
    monkeypatch.setenv("BAZI_LIBRARY_HOME", str(Path.cwd()/"tmp"))
    with pytest.raises(ValueError, match="outside"):
        library.build()
    assert not {"private_library", "knowledge_base","agent_ui","llm_provider"}.intersection(MODULES)


def test_index_refresh_and_unreadable_source(shelf):
    source = library.home()/"reference/alpha.txt"
    source.write_bytes(b"\xff\xff\xff")
    with pytest.raises(UnicodeError):
        library.build()
    assert library.current() is shelf
    source.write_text("一、用神\n更新用神說明",encoding="utf-8")
    library.build()
    assert library.current() is not shelf
    assert library.current().search("用神")[0]["excerpt"] == "更新用神說明"


def test_answer_and_preview_boundary(shelf):
    turn = consult(chart_for(2), "用神怎麼取？", [], shelf,"測試甲")
    assert turn["citations"] and all(x["book"]=="測試甲" for x in turn["citations"])
    assert turn["state"] == consult(chart_for(2), turn["question"], [])["state"]
    data = json.dumps(evidence_payload(turn),ensure_ascii=False)
    assert "模拟材料" not in data and "測試甲" not in data
    assert "模拟材料" in json.dumps(evidence_payload(turn, True),ensure_ascii=False)
    assert "模拟材料" not in turn["answer"]


def test_model_evidence_guard(monkeypatch):
    provider = OpenAICompatibleProvider("fake")
    payload = {"question":"測試","evidence":{"E1":"甲子"}}
    with pytest.raises(ValueError,match="local model"):
        provider.explain(dict(payload, passages={"B1":"合成原文"}))
    for refs, prose in [(["E9"],"測試"), (["E1"],"庚申"), (["E1"],"2098 年"), ([], "文字")]:
        monkeypatch.setattr(provider,"_chat", Mock(return_value=json.dumps(dict(explanation=prose, refs=refs))))
        with pytest.raises(ValueError):
            provider.explain(payload)
    monkeypatch.setattr(provider,"_chat", Mock(return_value='{"explanation":"甲子","refs":["E1"]}'))
    assert provider.explain(payload)["refs"] == ["E1"]


def test_private_local_only_request(monkeypatch):
    provider = OpenAICompatibleProvider("fake","http://127.0.0.1:8888/v1")
    def fake_post(session,url,**kwargs):
        assert not session.trust_env and not kwargs["allow_redirects"]
        assert url=="http://127.0.0.1:8888/v1/chat/completions"
        assert "合成原文" in kwargs["json"]["messages"][1]["content"]
        msg = '{"refs":["E1","B1"],"explanation":"待核對"}'
        response = Mock(status_code=200)
        response.json.return_value={"choices":[{"finish_reason":"stop","message":{"content":msg}}]}
        return response
    monkeypatch.setattr("requests.Session.post",fake_post)
    assert provider.explain(dict(question="問題",evidence={"E1":"待核對"},passages={"B1":"合成原文"}))["refs"] == ["E1","B1"]


def test_ui_chat_isolation_and_library(shelf):
    app = _app()
    assert not app.exception
    app.toggle(key="qa_library").set_value(True).run()
    app.button(key="qa_quick_0").click().run()
    assert not app.exception
    assert app.session_state["qa_history"][0]["citations"]
    app.text_input(key="qa_question").set_value("2028年呢？")
    app.button(key="qa_ask").click().run()
    assert not app.exception
    hist = app.session_state["qa_history"]
    assert len(hist)==2 and hist[-1]["year"]==2028 and "用神" in hist[-1]["topics"]
    app.button(key="qa_clear").click().run()
    assert not app.session_state["qa_history"]
    app.button(key="qa_quick_1").click().run()
    app.date_input(key="client_birth_date").set_value(dt.date(2000,1,1)).run()
    assert not app.exception and not app.session_state["qa_history"]
    app.button(key="qa_quick_3").click().run()
    app.button(key="new_client").click().run()
    assert not app.exception and not app.session_state["qa_history"]


def test_named_book_and_zero_results(shelf):
    assert not shelf.search("強弱", 0)
    rows = shelf.search("《測試乙》格局")
    assert rows and all(r["book"] == "測試乙" for r in rows)


def test_ui_provider_previews_then_explains_only_current_turn(shelf, monkeypatch):
    remote = OpenAICompatibleProvider("fake")
    explain = Mock(return_value={"explanation":"僅供覆核","refs":["E1"]})
    monkeypatch.setattr(remote, "explain", explain)
    monkeypatch.setattr("llm_provider.load_provider", lambda:remote)
    app = _app()
    app.toggle(key="qa_library").set_value(True).run()
    app.text_input(key="qa_lookup").set_value("論用神變化").run()
    assert any("模拟材料甲" in t.value for t in app.text)
    app.button(key="qa_quick_0").click().run()
    assert not app.exception
    explain.assert_not_called()
    app.button(key="qa_send").click().run()
    assert not app.exception
    explain.assert_called_once()
    assert "模拟材料" not in json.dumps(explain.call_args.args[0],ensure_ascii=False)
    assert app.session_state["qa_history"][-1]["model"]["refs"]==["E1"]


def test_audit_clock_details_not_in_preview():
    turn = dict(question="覆核",answer="規則結果\n・近似真太陽時 2000-01-01 00:00，經度 120.0")
    assert "2000-01-01" not in json.dumps(evidence_payload(turn))
