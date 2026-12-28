"""Exercise the public UI, including stale case changes and the actual download payloads."""
import datetime as dt
import json
from io import BytesIO
from unittest.mock import Mock

import pytest
import streamlit as st
from pypdf import PdfReader

import bazi_engine
import llm_provider
import pdf_export
from test_app_ui import _app, _click_button


def start(name="Case_A"):
    a = _app()
    a.text_input(key="client_name").set_value(name).run()
    return a


def generate(a):
    a.button(key="generate").click().run()
    assert not a.exception


def approve(a):
    _click_button(a, "✅ 审批报告")
    assert not a.exception


def test_cross_client_edit_restore_and_export(monkeypatch):
    files = {}
    real = st.delta_generator.DeltaGenerator.download_button

    def capture(self, *args, **kw):
        files[kw["file_name"]] = kw["data"]
        return real(self, *args, **kw)

    monkeypatch.setattr(st.delta_generator.DeltaGenerator, "download_button", capture)
    a = start()
    a.selectbox(key="report_audience").set_value("internal").run()
    a.text_area(key="review_notes").set_value("Private-A").run()
    generate(a)
    original = a.session_state["draft_text"]
    assert "Private-A" in original
    approve(a)
    assert len(files) == 3 and all("Case_A_INTERNAL" in key for key in files)
    files.clear()
    a.text_input(key="client_name").set_value("Case_B").run()
    assert not a.exception and not files and not a.get("download_button")
    assert not a.session_state["approved_hash"]
    assert not a.session_state["review_notes"]
    a.date_input(key="client_birth_date").set_value(dt.date(2000, 2, 1)).run()
    generate(a)
    assert "Private-A" not in a.session_state["draft_text"]
    a.text_area(key="draft_text").set_value("Manual edit B").run()
    a.button(key="restore_0").click().run()
    assert not a.exception
    assert a.session_state["client_name"] == "Case_A"
    assert a.session_state["client_birth_date"] == dt.date(1990, 6, 15)
    assert a.session_state["draft_text"] == original
    assert a.session_state["versions"][-1]["text"] == "Manual edit B"
    assert not a.get("download_button")
    approve(a)
    assert len(files) == 3 and all("Case_A_INTERNAL" in key for key in files)
    assert next(v for k, v in files.items() if k.endswith(".txt")) == original
    for key, payload in files.items():
        if key.endswith(".pdf"):
            payload = "".join(page.extract_text() for page in PdfReader(BytesIO(payload)).pages)
        assert "Case_A" in payload and "Private-A" in payload
        assert "Case_B" not in payload
    files.clear()
    a.selectbox(key="report_audience").set_value("client").run()
    assert not a.get("download_button")
    generate(a)
    assert "Private-A" not in a.session_state["draft_text"]
    approve(a)
    assert len(files) == 3 and all("Case_A_CLIENT" in key for key in files)
    for key, payload in files.items():
        if key.endswith(".pdf"):
            payload = "".join(page.extract_text() for page in PdfReader(BytesIO(payload)).pages)
        assert "Case_A" in payload and "Private-A" not in payload
    a.button(key="new_client").click().run()
    assert not a.exception and not a.session_state["draft_meta"]
    assert not a.session_state["client_name"]


def test_empty_editor_and_approval_revocation():
    a = start()
    generate(a)
    approve(a)
    a.text_area(key="draft_text").set_value("").run()
    assert not a.get("download_button")
    assert a.text_area(key="draft_text").value == ""
    a.text_area(key="draft_text").set_value("Saved revision").run()
    generate(a)
    assert a.session_state["versions"][-2]["text"] == "Saved revision"


def test_failed_chart_blocks_both_generate_paths(monkeypatch):
    monkeypatch.setattr(bazi_engine, "calculate_bazi", Mock(side_effect=ValueError("test fault")))
    a = start()
    generate(a)
    _click_button(a, "🧩 生成安全版本矩阵(3 版)")
    assert a.error and not a.session_state["versions"]
    assert not a.get("download_button")


def test_uncertain_time_requires_confirmation():
    a = start()
    a.date_input(key="client_birth_date").set_value(dt.date(2024, 2, 4))
    a.checkbox(key="client_time_unknown").check().run()
    generate(a)
    assert "候选" in a.session_state["draft_text"]
    assert next(b for b in a.button if b.label == "✅ 审批报告").disabled
    a.checkbox(key="confirmed_time").check().run()
    approve(a)
    assert len(a.get("download_button")) == 3


def test_simulated_ai_redaction_translation_and_change(monkeypatch):
    provider = llm_provider.OpenAICompatibleProvider("example-only", "https://provider.invalid/v1")
    monkeypatch.setattr(llm_provider, "load_provider", lambda: provider)
    requests = []

    def respond(url, **kw):
        prompt = kw["json"]["messages"][-1]["content"]
        requests.append(prompt)
        fields = json.loads(prompt.split("--- REPORT TEXT ---\n")[-1])
        fields["career"] += " Offline revision."
        response = Mock(status_code=200)
        response.json.return_value = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(fields)}}]}
        return response

    monkeypatch.setattr(llm_provider.requests, "post", respond)
    a = start()
    a.text_input(key="client_birthplace").set_value("Place_A")
    a.text_area(key="fact_notes").set_value("Private-A")
    a.text_area(key="review_notes").set_value("Review-A")
    a.selectbox(key="report_audience").set_value("internal").run()
    generate(a)
    a.selectbox(key="ai_task").set_value("translate").run()
    assert a.button(key="ai_run").disabled and not requests
    next(c for c in a.checkbox if c.key.startswith("consent_")).check().run()
    a.button(key="ai_run").click().run()
    assert not a.exception and len(requests) == 1
    assert "into English" in requests[0]
    assert all(value not in requests[0] for value in ("Private-A", "Case_A", "Place_A", "1990-06", "Review-A"))
    a.button(key="ai_apply_btn").click().run()
    assert not a.exception and a.session_state["draft_lang"] == "English"
    assert "Disclaimer" in a.session_state["draft_text"]
    assert "Offline revision" in a.session_state["draft_text"]
    assert "no LLM" not in a.session_state["draft_text"]
    next(c for c in a.checkbox if c.key.startswith("consent_")).check().run()
    a.button(key="ai_run").click().run()
    assert a.session_state["ai_result"]
    a.text_input(key="client_name").set_value("Case_B").run()
    generate(a)
    assert not a.session_state["ai_result"]
    assert "Case_A" not in a.session_state["draft_text"]


def test_pdf_failure_is_visible(monkeypatch):
    monkeypatch.setattr(pdf_export, "draft_to_pdf", Mock(side_effect=RuntimeError("Private-A")))
    a = start()
    generate(a)
    approve(a)
    assert len(a.get("download_button")) == 2
    assert a.error and "Private-A" not in a.error[0].value


@pytest.mark.parametrize("reason,content", [("length", "text"), ("stop", None), ("stop", "")])
def test_bad_llm_response(monkeypatch, reason, content):
    response = Mock(status_code=200)
    response.json.return_value = {"choices": [{"finish_reason": reason, "message": {"content": content}}]}
    monkeypatch.setattr(llm_provider.requests, "post", Mock(return_value=response))
    with pytest.raises(RuntimeError):
        llm_provider.OpenAICompatibleProvider("test").assist("rewrite", "text", "中文")


@pytest.mark.parametrize("topic,marker", [(0, "最近做得顺手"), (1, "当前大运 "), (2, "共 8 个字")])
def test_question_leads_to_local_reading_and_draft(topic, marker):
    a = start()
    a.button(key=f"focus_{topic}").click().run()
    assert not a.exception and any(marker in item.value for item in a.markdown)
    generate(a)
    assert marker in a.session_state["draft_text"]
    a.radio(key="report_lang").set_value("English").run()
    generate(a)
    assert "Initial reading:" in a.session_state["draft_text"]
    assert a.session_state["consultation_focus"] not in a.session_state["draft_text"]


def test_draft_chart_change_blocks_approval():
    a = start()
    generate(a)
    text = a.session_state["draft_text"].replace("庚午", "甲子", 1)
    a.text_area(key="draft_text").set_value(text).run()
    assert any("命盘总览" in err.value for err in a.error)
    assert next(b for b in a.button if b.label == "✅ 审批报告").disabled


def test_repeated_clock_time_and_gap():
    a = start()
    a.selectbox(key="client_tz").set_value("America/New_York")
    a.date_input(key="client_birth_date").set_value(dt.date(2024, 11, 3))
    a.time_input(key="client_birth_time").set_value(dt.time(1, 30)).run()
    generate(a)
    assert a.error and not a.session_state["versions"]
    a.selectbox(key="client_fold").set_value(1).run()
    generate(a)
    assert "重复时段：第 2 次" in a.session_state["draft_text"]
    a.date_input(key="client_birth_date").set_value(dt.date(2024, 3, 10))
    a.time_input(key="client_birth_time").set_value(dt.time(2, 30)).run()
    generate(a)
    assert a.error and len(a.session_state["versions"]) == 1
    assert not a.get("download_button")


def test_restore_internal_profile_and_question_search():
    a = start()
    a.button(key="focus_2").click().run()
    a.selectbox(key="report_audience").set_value("internal").run()
    a.selectbox(key="classical_mode").set_value("unfiltered").run()
    generate(a)
    a.button(key="new_client").click().run()
    a.text_input(key="client_name").set_value("Case_B").run()
    generate(a)
    a.text_input(key="version_query").set_value("五行").run()
    assert [b.key for b in a.button if b.key and b.key.startswith("restore_")] == ["restore_0"]
    a.button(key="restore_0").click().run()
    assert not a.exception
    assert a.session_state["client_name"] == "Case_A"
    assert a.session_state["report_audience"] == "internal"
    assert a.session_state["classical_mode"] == "unfiltered"
    assert "五行" in a.session_state["consultation_focus"]
    assert not a.get("download_button")


def test_ai_rejects_changed_figures_and_missing_sections():
    import ai_edit
    a = start("金")
    generate(a)
    meta = a.session_state["draft_meta"]
    text = a.session_state["draft_text"]
    payload, lang, _ = ai_edit.prepare(meta, text, "中文", "rewrite", "")
    assert "[…]" not in payload
    data = json.loads(payload)
    data["career"] += " 99999"
    with pytest.raises(ValueError, match="career"):
        ai_edit.assemble(meta, text, "rewrite", payload, lang, json.dumps(data))
    del data["career"]
    with pytest.raises(ValueError, match="Incomplete"):
        ai_edit.assemble(meta, text, "rewrite", payload, lang, json.dumps(data))


def test_translation_keeps_the_original_cycle_reference_date():
    import ai_edit
    from report_builder import build_draft
    a = start()
    generate(a)
    meta = a.session_state["draft_meta"]
    meta["generated_at"] = "2009-06-01 12:00 UTC+8"
    draft = build_draft(meta["client"], "中文", meta["generated_at"], meta["chart"], "client")
    payload, target, _ = ai_edit.prepare(meta, draft, "中文", "translate", "")
    output = ai_edit.assemble(meta, draft, "translate", payload, target, payload)
    cycles = meta["chart"]["luck"]["da_yun"]
    current = next(d for d in cycles if d["start_date"] <= "2009-06-01" < d["end_date"])
    assert current["ganzhi"] in next(line for line in output.splitlines() if "(current)" in line)


def test_solar_settings_are_bound_to_report_and_restored():
    a = start()
    a.selectbox(key="client_sect").set_value(1)
    a.number_input(key="client_longitude").set_value(87.6).run()
    generate(a)
    original = a.session_state["draft_text"]
    assert "近似真太阳时" in original and "日柱换日：23:00" in original
    approve(a)
    assert len(a.get("download_button")) == 3
    a.number_input(key="client_longitude").set_value(121.0).run()
    assert not a.get("download_button")
    a.button(key="new_client").click().run()
    assert a.number_input(key="client_longitude").value is None
    assert a.selectbox(key="client_sect").value == 2
    a.button(key="restore_0").click().run()
    assert a.number_input(key="client_longitude").value == 87.6
    assert a.selectbox(key="client_sect").value == 1
    assert a.session_state["draft_text"] == original
    a.checkbox(key="client_time_unknown").check().run()
    generate(a)
    assert a.session_state["draft_meta"]["client"]["longitude"] is None
    assert "近似真太阳时" not in a.session_state["draft_text"]
