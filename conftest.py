"""All tests run offline with synthetic inputs, even in a configured checkout."""
import pytest


@pytest.fixture(autouse=True)
def isolated_services(monkeypatch, tmp_path):
    monkeypatch.setenv("BAZI_LIBRARY_HOME", str(tmp_path / "library"))
    import chart_model
    import knowledge_base
    monkeypatch.setattr(chart_model.ClaudePrint, "available", False)
    import llm_provider
    for key in ("OPENAI_API_KEY", "OPENAI_MODEL", "OPENAI_BASE_URL"):
        monkeypatch.delenv(key, raising=False)
    load = llm_provider._load_env_file
    monkeypatch.setattr(llm_provider, "_load_env_file",
                        lambda path: {} if path.parent == llm_provider.Path(llm_provider.__file__).parent else load(path))
    monkeypatch.setattr(knowledge_base, "BOOKS", [])
    knowledge_base.get_kb.cache_clear()
    monkeypatch.setattr(llm_provider.requests, "post", lambda *a, **kw: pytest.fail("Unexpected network request"))
    yield
    knowledge_base.get_kb.cache_clear()
