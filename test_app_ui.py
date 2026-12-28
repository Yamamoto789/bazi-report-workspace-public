"""Headless UI smoke tests for app.py via streamlit.testing.AppTest.

These complement the engine tests: they run the real Streamlit script,
drive the sidebar widgets, and check the rendered output paths that are
hard to reach reliably from a browser (e.g. the unknown-hour pillar card).
"""

import tomllib
from pathlib import Path

from streamlit.testing.v1 import AppTest


def _app() -> AppTest:
    at = AppTest.from_file("app.py", default_timeout=15)
    at.run()
    return at


def _click_button(at: AppTest, label: str) -> None:
    btn = next(b for b in at.button if getattr(b, "label", "") == label)
    btn.click()
    at.run()


def test_app_runs_without_exception():
    at = _app()
    assert not at.exception


def test_native_light_and_dark_themes_without_legacy_iframe_watcher():
    config = tomllib.loads(Path(".streamlit/config.toml").read_text(encoding="utf-8"))
    assert config["theme"]["light"]["backgroundColor"] == "#F6F0E4"
    assert config["theme"]["dark"]["backgroundColor"] == "#16120C"
    source = Path("app.py").read_text(encoding="utf-8")
    assert "streamlit.components.v1" not in source
    assert "_THEME_WATCHER_JS" not in source
    assert "st.components.v2.component" in source
    assert "data-bz-theme" in source
    assert "stAppViewContainer" in source
    assert "--background-color" in source


def test_theme_css_keeps_preview_readable_in_both_modes():
    app_source = Path("app.py").read_text(encoding="utf-8")
    report_source = Path("report_renderer.py").read_text(encoding="utf-8")
    assert "[data-testid=\"stSidebar\"] label" in app_source
    assert ".bz-report.theme-dark" in report_source
    assert '.bz-report[data-bz-theme="dark"]' in report_source
    assert "color:#EDE4D2 !important" in report_source
    assert 'classList.toggle("theme-dark"' in app_source


def test_chart_tab_renders_engine_output_by_default():
    at = _app()
    blobs = " ".join(str(m.value) for m in at.markdown)
    # Default client: 1990-06-15 12:00 Asia/Shanghai → 庚午 壬午 辛亥 甲午.
    for gz in ("庚", "壬", "辛", "亥"):
        assert gz in blobs
    assert "大运" in blobs  # luck-cycle strip present


def test_unknown_time_renders_empty_hour_card():
    at = _app()
    at.checkbox(key="client_time_unknown").check()
    at.run()
    assert not at.exception
    blobs = " ".join(str(m.value) for m in at.markdown)
    assert "时柱从缺" in blobs           # dashed empty hour card
    assert "pillar-card empty" in blobs


def test_card_view_pillars_relations_and_prosperity():
    at = _app()
    blobs = " ".join(str(m.value) for m in at.markdown)
    # Pillar cards with the full field set (design card view).
    assert "pillar-card" in blobs and "pillar-grid" in blobs
    for label in ("藏干", "空亡", "地势", "自坐"):
        assert label in blobs
    # Relation summary block + prosperity chips.
    assert "本命 · 天干" in blobs and "本命 · 地支" in blobs
    assert "rel-block" in blobs and "prosp-chip" in blobs


def test_dayun_cascade_appends_luck_cards():
    at = _app()
    at.text_input(key="client_name").set_value("测试客户A")
    at.radio(key="client_gender").set_value("Female")
    at.run()
    at.session_state["sel_dayun_idx"] = 1
    at.session_state["sel_liunian_idx"] = 3
    at.session_state["sel_liuyue_idx"] = 5
    at.session_state["sel_liuri_idx"] = 9
    at.run()
    assert not at.exception
    blobs = " ".join(str(m.value) for m in at.markdown)
    for label in ("大运", "流年", "流月", "流日"):
        assert label in blobs
    assert "所选岁运取用" in blobs
    assert "运势 · 地支" in blobs               # luck relation lines appear
    # four selected luck pillars appended as cards (natal 4 + 4 luck = 8)
    assert blobs.count("pillar-card luck") == 4


def test_findings_panel_rendered():
    at = _app()
    blobs = " ".join(str(m.value) for m in at.markdown)
    for key in ("R-DM-01", "R-PT-01", "R-FAV-01", "旺衰依据", "格局与成破", "用神取舍",
                "分日司令", "各干根气与制化", "干支合化", "寒暖与燥湿", "五行流通", "病药取用", "五行喜忌"):
        assert key in blobs
    at.radio(key="ui_lang").set_value("English").run()
    assert not at.exception
    blobs = " ".join(str(m.value) for m in at.markdown)
    for heading in ("Strength evidence", "Pattern checks", "Element selection",
                    "Monthly command", "Root and stem checks", "Combination review", "Seasonal checks", "Elemental flow",
                    "Imbalance and remedies", "Conditional element roles"):
        assert heading in blobs


def test_ai_expander_unconfigured_state(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    at = _app()
    at.text_input(key="client_name").set_value("测试")
    at.run()
    _click_button(at, "生成客户报告")
    blobs = " ".join(str(c.value) for c in at.caption)
    assert "OPENAI_API_KEY" in blobs  # hint shown when no provider configured


def test_version_matrix_generates_three_safe_detailed_versions():
    at = _app()
    at.text_input(key="client_name").set_value("测试客户A")
    at.radio(key="report_lang").set_value("中文")
    at.selectbox(key="report_audience").set_value("internal").run()
    at.selectbox(key="classical_mode").set_value("unfiltered").run()
    at.selectbox(key="report_audience").set_value("client").run()
    assert at.session_state["classical_mode"] == "guarded"
    _click_button(at, "🧩 生成安全版本矩阵(3 版)")
    versions = at.session_state["versions"]
    assert len(versions) == 3
    assert {(v["audience"], v["classical_mode"]) for v in versions} == {
        ("internal", "guarded"), ("internal", "unfiltered"),
        ("client", "guarded"),
    }
    client_text = next(v["text"] for v in versions if v["audience"] == "client")
    assert "死亡" not in client_text and "灾祸" not in client_text
    assert {v["depth"] for v in versions} == {"detailed"}
    # The selected profile (client · guarded) is loaded into the editor.
    draft = at.session_state["draft_text"]
    assert "您好" in draft                 # client greeting
    assert "事业发展" in draft             # only the full detailed structure remains
    assert "大运详解" in draft
    assert "限制器已开启" in draft
    assert "白話解讀" not in draft
    assert "具体时间窗（公历）" in draft
    assert "触发依据" in draft
    assert all(term not in draft for term in ("死亡", "灾祸", "早亡", "刑伤"))
    assert "格局凶者死" not in draft      # literary original is not shown
    assert "R-DM-01" not in draft          # rule IDs stripped for clients
    assert "附:结论出处" not in draft      # no appendix in client versions
    assert "免责声明" in draft             # disclaimer always stays


def test_detailed_internal_includes_dayun_walkthrough():
    at = _app()
    at.text_input(key="client_name").set_value("测试客户A")
    at.radio(key="report_lang").set_value("中文")
    at.selectbox(key="report_audience").set_value("internal").run()
    at.selectbox(key="classical_mode").set_value("guarded").run()
    _click_button(at, "生成内部草稿")
    draft = at.session_state["draft_text"]
    assert "大运详解" in draft
    assert "限制器已开启" in draft
    assert "R-DM-01" in draft              # internal audience keeps rule IDs
    assert len(at.session_state["versions"]) == 1  # auto-saved with labels
    v = at.session_state["versions"][0]
    assert (v["audience"], v["depth"]) == ("internal", "detailed")
    assert v["classical_mode"] == "guarded"
    blobs = " ".join(str(m.value) for m in at.markdown)
    assert "bz-report" in blobs             # designed preview, not raw Markdown UI


def test_approve_then_pdf_path_renders():
    at = _app()
    at.text_input(key="client_name").set_value("测试客户A")
    at.radio(key="report_lang").set_value("中文")
    at.run()
    _click_button(at, "生成客户报告")
    _click_button(at, "✅ 审批报告")
    assert len(at.get("download_button")) == 3
    assert at.session_state["pdf_cache"][1].startswith(b"%PDF")
    assert not at.exception
    assert at.session_state["approved_hash"] is not None


def test_ui_language_switch_to_english():
    at = _app()
    at.radio(key="ui_lang").set_value("English")
    at.run()
    assert not at.exception
    blobs = " ".join(str(m.value) for m in at.markdown)
    assert "Client info" in blobs or "Client Information" in blobs


def test_english_draft_without_books():
    at = _app()
    at.text_input(key="client_name").set_value("Example")
    at.radio(key="report_lang").set_value("English")
    at.run()
    _click_button(at, "生成客户报告")
    assert not at.exception
    assert "Bazi Consultation Report" in at.session_state["draft_text"]


def test_case_review_upload_is_isolated_from_client_drafts():
    at = _app()
    assert not at.get("download_button")
    at.toggle(key="show_blind_review").set_value(True).run()
    assert not at.main.get("download_button")
    assert "36" in at.sidebar.get("download_button")[0].label
    sheet = Path("docs/validation-model-24.json").read_bytes()
    at.get("file_uploader")[0].upload("one.json", sheet, "application/json").run()
    assert not at.exception and not at.error
    assert "单份比对" in at.sidebar.info[0].value
    assert len(at.sidebar.get("download_button")) == 2
    assert not at.session_state["draft_text"]
    at.get("file_uploader")[0].set_value([
        ("one.json", sheet, "application/json"), ("two.json", sheet, "application/json")
    ]).run()
    assert not at.exception and at.error
    assert len(at.sidebar.get("download_button")) == 1
