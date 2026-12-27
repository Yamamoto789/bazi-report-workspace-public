import pytest
from llm_provider import (NullLLMProvider, OpenAICompatibleProvider,
                          load_provider)
from pdf_export import PDF_AVAILABLE, draft_to_pdf


class TestPdfExport:
    def test_reportlab_present(self):
        assert PDF_AVAILABLE

    @pytest.mark.parametrize("sample", [
        "# 八字命理咨询报告 — 测试\n\n**客户:** 测试(女)\n\n## 一、命盘总览\n- 四柱:庚午 壬午 辛亥 甲午\n\n正文段落,含中文与 R-DM-01 编号。\n\n> 引用行\n",
        "# Bazi Consultation Report — Test\n\n**Client:** Test\n\n## 1. Overview\n- Pillars: 庚午 壬午 辛亥 甲午\n\nBody paragraph with (R-DM-01).\n",
    ])
    def test_pdf_bytes(self, sample):
        pdf = draft_to_pdf(sample)
        assert pdf.startswith(b"%PDF")
        assert len(pdf) > 1500


# ---------------------------------------------------------------------------
# LLM provider
# ---------------------------------------------------------------------------

class TestLLMProvider:
    def test_null_provider(self):
        p = NullLLMProvider()
        assert not p.available
        with pytest.raises(RuntimeError):
            p.assist("rewrite", "text", "English")

    def test_load_provider_without_key(self, tmp_path, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        p = load_provider(tmp_path / "absent.env")
        assert isinstance(p, NullLLMProvider)

    def test_load_provider_from_env_file(self, tmp_path, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
        monkeypatch.delenv("OPENAI_MODEL", raising=False)
        env = tmp_path / ".env"
        env.write_text("OPENAI_API_KEY=example-only\nOPENAI_BASE_URL=https://x.example/v1\n"
                       "OPENAI_MODEL=test-model\n", encoding="utf-8")
        p = load_provider(env)
        assert isinstance(p, OpenAICompatibleProvider)
        assert p.available
        assert p.base_url == "https://x.example/v1"
        assert p.model == "test-model"
        # cleanup so later tests aren't polluted
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def test_unknown_task_rejected(self):
        p = OpenAICompatibleProvider("example-only")
        with pytest.raises(ValueError):
            p.assist("calculate_chart", "text", "English")

def test_no_books(monkeypatch):
    import knowledge_base as kb
    import rule_engine as rules
    empty = kb.KnowledgeBase(books=[])
    monkeypatch.setattr(rules, "get_kb", lambda: empty)
    assert empty.catalog() == []
    assert empty.reference("论用神") is None
    assert "unavailable" in rules.classical_risk_section({}, [], "English", "unfiltered")
