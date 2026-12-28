"""Generated labels exercise import and partition isolation, never professional results."""
import copy
import json

import pytest
from streamlit.testing.v1 import AppTest

from blind_evaluation import PILOT, PRO, cohort, evaluate, freeze
from blind_metrics import summarize
from test_expert_ui import _script
from validate_cases import blind_sheet, read_decision


def pair(kind):
    sheet = blind_sheet([dict(pillars=p) for p in cohort(kind)])
    for row in sheet["cases"]:
        row.update(decision="select", primary="wood", layers={"strength": "strong"})
    prefix = "model-" if kind == PILOT else "pro-"
    return [dict(copy.deepcopy(sheet), reviewer=dict(kind=kind, id=prefix+i)) for i in ("01","02")]


@pytest.mark.parametrize("kind", [PRO, PILOT])
def test_frozen_partitions_and_no_leak(kind):
    sheets = pair(kind)
    pinned = freeze(kind)
    base = evaluate(sheets, kind=kind, frozen=pinned)
    assert len(base["rows"]) == 48 and base["identical_labels"]
    sheets[1]["cases"].reverse()
    for r in sheets[1]["cases"]:
        if cohort(kind)[r["pillars"]] == "test":
            r.update(primary="fire", layers={})
    assert base == evaluate(sheets, kind=kind, frozen=pinned)
    test = evaluate(sheets, kind=kind, scope="all")["metrics"]
    assert test["all"]["total"] == 84 and test["test"]["disputed"] == 36
    assert test["test"]["layers"]["strength"]["missing"] == 36
    assert test["fit"]["layers"]["strength"]["consensus"] == 48
    assert test["test"]["methods"]["final"]["precision"] is None
    for row in base["rows"]:
        assert (read_decision(row["pillars"])["primary"] or "defer") == row["baseline"]
        assert row["split"] == "fit"


def test_changed_freeze_or_sheets_rejected():
    sheets = pair(PILOT)
    snap = freeze(PILOT)
    snap["predictions"][0]["final"] = "altered"
    with pytest.raises(ValueError):
        evaluate(sheets, kind=PILOT, frozen=snap)
    for x in (sheets[:1], sheets[:1]*2, [sheets[0],pair(PRO)[1]], pair(PRO)):
        with pytest.raises(ValueError):
            evaluate(x, kind=PILOT)
    sheets[0]["cases"].pop()
    with pytest.raises(ValueError):
        evaluate(sheets, kind=PILOT)


def test_ambiguous_is_never_counted_as_deferred_match():
    row = dict(labels=["defer","defer"],baseline="defer",baseline_status="contested",alternatives=[],
               schools="multiple",final="defer",final_status="conflict")
    for m in summarize([row])["methods"].values():
        assert m["both_defer"] == 0 and m["unresolved_on_defer"] == 1


def test_review_panel_hides_test_until_reveal():
    app = AppTest.from_function(_script, default_timeout=15).run()
    app.toggle(key="show_benchmark").set_value(True).run()
    assert not app.exception
    app.get("file_uploader")[0].upload("predictions.json", json.dumps(freeze(PRO)).encode(), "application/json").run()
    app.get("file_uploader")[1].set_value([(str(i)+".json",json.dumps(s).encode(),"application/json")
                                          for i,s in enumerate(pair(PRO))]).run()
    assert not app.exception and not app.error and len(app.dataframe)==2
    assert not any("保留組" in m.value for m in app.markdown)
    app.checkbox[0].check().run()
    assert not app.exception and len(app.dataframe)==6


def test_pilot_ballot_mapping_and_strict_order():
    from pilot_review import questions, convert
    questions_only = questions().splitlines()
    assert len(questions_only) == 84 and all(len(q) == 10 for q in questions_only)
    labels = "\n".join(q[:2] + " 弱 七殺 待 扶抑 木" for q in questions_only)
    sheet = convert(labels.replace("01 弱 七殺 待 扶抑 木","01 中 未定 待 暫緩 暫緩"), "model-a")
    first, second = sheet["cases"][:2]
    assert first["decision"] == "defer" and first["primary"] is None
    assert first["layers"] == dict(strength="balanced",pattern="unresolved",climate="review",school="defer")
    assert second["layers"]["pattern"] == "七杀" and second["primary"] == "wood"
    assert first["pillars"].replace(" ", "") == questions_only[0][2:]
    for bad in (labels.replace("02 ", "01 "), labels[15:], labels.replace("木","天"), labels.replace("待","丑")):
        with pytest.raises(ValueError):
            convert(bad, "model-a")
    with pytest.raises(ValueError):
        convert(labels, "pro-01")


def test_model_panel_rejects_other_cohort_and_resets_reveal_on_reupload():
    app = AppTest.from_function(_script, default_timeout=15).run()
    app.toggle(key="show_benchmark").set_value(True).run()
    app.radio(key="bench_kind").set_value(PILOT).run()
    assert any("模型空白題單" in button.label for button in app.get("download_button"))
    app.get("file_uploader")[0].upload("predictions.json", json.dumps(freeze(PILOT)).encode(), "application/json").run()
    def send(kind):
        app.get("file_uploader")[1].set_value([(str(i)+".json", json.dumps(s).encode(), "application/json")
                                              for i,s in enumerate(pair(kind))]).run()
    send(PRO)
    assert app.error and not app.dataframe
    send(PILOT)
    app.checkbox[0].check().run()
    assert not app.exception and len(app.dataframe) == 6
    send(PILOT)
    assert len(app.dataframe) == 2
