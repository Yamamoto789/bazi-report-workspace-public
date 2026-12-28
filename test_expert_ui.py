"""Headless run of the review panel. Labels are arbitrary fixtures, not readings."""
import json

from streamlit.testing.v1 import AppTest

import expert_ledger as e
import expert_ui
from validate_cases import SCHEMA, read_decision

CASE = sorted(e.REVIEW_CASES)[0]


def _script():
    from validation_ui import review_panel
    review_panel(lambda zh, en: zh)


def _sheet(name):
    strength = "strong" if read_decision(CASE)["layers"]["strength"] != "strong" else "weak"
    return json.dumps(dict(schema=SCHEMA, reviewer=dict(id=name, kind="rule"), cases=[
        dict(pillars=CASE, decision="defer", primary=None, alternatives=[], reasons=[],
             layers=dict(strength=strength))])).encode()


def _panel():
    at = AppTest.from_function(_script, default_timeout=15).run()
    return at.toggle(key="show_expert_ledger").set_value(True).run()


def _submit(at, label):
    next(b for b in at.button if b.label == label).click()
    return at.run()


def _box(at, prefix):
    return next(b for b in at.checkbox if b.key.startswith(prefix))


def _tick(at, prefix):
    return _box(at, prefix).check()


def test_labels_cover_every_code():
    assert expert_ui.FIELD_NAMES.keys() == e.FIELDS.keys()
    assert expert_ui.STATUS_NAMES.keys() == set(e.STATUSES)
    assert expert_ui.REASON_NAMES.keys() == e.REASONS.keys()
    assert all(v in expert_ui.VALUE_NAMES or not v.isascii() for values in e.FIELDS.values() for v in values)


def test_record_confirm_rerun_and_reimport(monkeypatch):
    at = _panel()
    assert at.button(key="expert_new").disabled and at.button(key="expert_load").disabled
    at.get("file_uploader")[0].set_value([(f"{n}.json", _sheet(n), "application/json")
                                          for n in ("rule-a", "rule-b")]).run()
    at.button(key="expert_new").click().run()
    assert not at.exception and not at.error
    assert any("只供测试" in x.value for x in at.warning)
    item = next(x for x in e.summarize(at.session_state["expert_ledger"])["items"] if x["field"] == "strength")
    assert item["status"] == "unresolved"

    pick = at.selectbox(key="expert_item")
    pick.select(next(x for x in pick.options if "旺衰" in x))
    at.selectbox(key="expert_reason").select("threshold")
    at.text_input(key="expert_by").set_value("Example Name")
    _submit(at, "登记")
    assert at.error and not at.session_state["expert_ledger"]["corrections"]
    at.text_input(key="expert_by").set_value("maint-01")
    _submit(at, "登记")
    assert at.session_state["expert_ledger"]["corrections"][0]["field"] == "strength"

    at.text_input(key="expert_confirmer").set_value("maint-01")
    _submit(at, "确认")
    assert at.error and not at.session_state["expert_ledger"]["corrections"][0]["confirmations"]
    _tick(at, "expert_checked")
    _submit(at, "确认")
    assert at.session_state["expert_ledger"]["corrections"][0]["confirmations"][0]["by"] == "maint-01"
    exported = e.dumps(at.session_state["expert_ledger"])
    assert at.button(key="expert_close").disabled
    _tick(at, "expert_discard").run()
    at.button(key="expert_close").click().run()
    assert at.session_state["expert_ledger"] is None

    at.get("file_uploader")[1].upload("ledger.json", exported.encode(), "application/json").run()
    at.button(key="expert_load").click().run()
    assert not at.exception and e.dumps(at.session_state["expert_ledger"]) == exported
    assert at.button(key="expert_rerun").disabled

    def fixed(text):
        found = read_decision(text)
        return dict(found, layers=dict(found["layers"], strength=item["target"]))

    monkeypatch.setattr(e, "FINGERPRINT", "a" * 12)
    monkeypatch.setattr(e, "read_decision", fixed)
    at.run()
    at.button(key="expert_rerun").click().run()
    assert not at.exception and len(at.session_state["expert_ledger"]["runs"]) == 2
    assert any("已修复 1" in x.value for x in at.markdown)
    assert not _box(at, "expert_checked").value
    _tick(at, "expert_checked")
    at.text_input(key="expert_confirmer").set_value("maint-01")
    _submit(at, "确认")
    assert e.summarize(at.session_state["expert_ledger"])["corrections"][0]["state"] == "closed"


def test_bad_ledger_is_not_loaded():
    at = _panel()
    at.get("file_uploader")[1].upload("bad.json", b'{"schema": "x"}', "application/json").run()
    at.button(key="expert_load").click().run()
    assert at.error and not at.exception and "expert_ledger" not in at.session_state


def test_ledger_stays_out_of_client_drafts():
    at = AppTest.from_file("app.py", default_timeout=15).run()
    at.toggle(key="show_blind_review").set_value(True).run()
    at.toggle(key="show_expert_ledger").set_value(True).run()
    assert not at.exception and not at.session_state["draft_text"]
