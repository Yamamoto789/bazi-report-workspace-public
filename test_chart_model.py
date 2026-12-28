"""Offline doubles for real-model boundaries. No account or API required."""
import json
from types import SimpleNamespace

import pytest

from agent_ui import consult, evidence_payload, explain_and_check
from build_demo import chart_for
from chart_model import ClaudePrint, validate_reply
from llm_provider import OpenAICompatibleProvider


def test_claude_restricted_io_and_actual_tool_result(monkeypatch):
    chart = chart_for(2)
    turn = consult(chart, "為什麼這樣取用神？", [])
    payload = evidence_payload(turn)
    monkeypatch.setenv("OPENAI_API_KEY", "do-not-inherit")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://invalid.invalid")
    calls = []
    def run(args, **kwargs):
        calls.append(args)
        for option in ("--no-session-persistence","--disable-slash-commands","--strict-mcp-config"):
            assert option in args
        assert args[args.index("--tools")+1] == ""
        assert turn["question"] not in " ".join(args)
        assert json.loads(kwargs["input"]) == payload
        assert not set(kwargs["env"]) & {"OPENAI_API_KEY", "ANTHROPIC_BASE_URL"}
        assert "shell" not in kwargs
        reply = dict(explanation="原局首選火，只屬條件性。", refs=["E1"], checks=["pattern","strength"])
        return SimpleNamespace(stdout=json.dumps(dict(subtype="success", result=json.dumps(reply),
                                                       modelUsage={"synthetic-model":{}})))
    monkeypatch.setattr("chart_model.subprocess.run",run)
    model = ClaudePrint("/fake/claude")
    result = explain_and_check(model,payload,chart,turn)
    assert result["provider"]=="synthetic-model"
    assert len(result["results"])==2 and "格局" in result["results"][0][1]
    with pytest.raises(ValueError):
        model.explain(dict(payload,passages={"B1":"private"}))
    assert len(calls)==1


@pytest.mark.parametrize("reply",[
    dict(explanation="偏印格雖有條件但已成立。"),
    dict(explanation="原局首選水，暫時保留。"),
    dict(explanation="原局首選火。"),
    dict(explanation="有條件。見B9。"),
    dict(explanation="有條件。參考《未驗證》"),
    dict(checks=["shell"]),dict(checks=["audit"]*3),dict(checks=[{}]),dict(refs=["E2"]),
    dict(explanation="有條件，2027年。"),
])
def test_conflicting_draft_or_unsupported_actions_fail_closed(reply):
    payload = dict(evidence={"E1":"有爭議，首選火。"},pattern=None,primary="火",tier="provisional")
    data = dict(explanation="偏印格未成立，僅作條件性判斷。", refs=["E1"])
    assert validate_reply(json.dumps(data),payload)["refs"]==["E1"]
    with pytest.raises(ValueError):
        validate_reply(json.dumps({**data,**reply}),payload)


def test_openai_model_receipt_and_validation(monkeypatch):
    model = OpenAICompatibleProvider("test","https://example.invalid/v1","gpt-test")
    def post(url, **kw):
        assert url=="https://example.invalid/v1/chat/completions"
        assert not kw["allow_redirects"]
        content=json.dumps(dict(refs=["E1"],explanation="請覆核。",checks=["audit"]))
        return SimpleNamespace(status_code=200,json=lambda:dict(model="actual-model",choices=[
            dict(finish_reason="stop",message=dict(content=content))]))
    monkeypatch.setattr("llm_provider.requests.post",post)
    assert model.explain({"evidence":{"E1":"待核"}})["checks"]==["audit"]
    assert model.executed_model=="actual-model"


def test_cli_failure_has_no_raw_error_or_fallback(monkeypatch):
    def fail(*a,**k):
        raise OSError("sensitive text")
    monkeypatch.setattr("chart_model.subprocess.run",fail)
    with pytest.raises(RuntimeError,match="Claude request failed") as err:
        ClaudePrint("fake").explain({"evidence":{"E1":"private"}})
    assert "sensitive" not in str(err.value) and "private" not in str(err.value)


def test_cloud_receives_no_raw_context():
    model = ClaudePrint("not-run")
    with pytest.raises(ValueError, match="Unexpected context"):
        model.explain({"question":"q", "evidence":{}, "history":["private"]})


def test_real_panel_claude_opt_in(monkeypatch):
    from test_app_ui import _app
    monkeypatch.setattr(ClaudePrint, "available", True)
    monkeypatch.setattr("chart_model.shutil.which", lambda name: "/fake/claude" if name=="claude" else None)
    events=[]
    def model_call(self,system,prompt,**kwargs):
        events.append(json.loads(prompt))
        return json.dumps(dict(explanation="這是有條件的判斷，需再核對。",refs=["E1"],checks=["audit"]))
    monkeypatch.setattr(ClaudePrint, "_chat",model_call)
    app=_app()
    app.button(key="qa_quick_0").click().run()
    assert not app.exception and not events
    assert "Claude" in app.selectbox(key="qa_model").value
    app.button(key="qa_send").click().run()
    assert not app.exception and len(events)==1 and "passages" not in events[0]
    assert app.session_state["qa_history"][-1]["model"]["results"]
