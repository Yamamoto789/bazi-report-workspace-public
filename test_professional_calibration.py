"""Arbitrary reviewer fixtures exercise the workflow, not professional readings."""
import json
import re
from copy import deepcopy

import pytest

import professional_calibration as pc
from expert_ledger import CALIBRATION_CASES, REVIEW_CASES, create, summarize
from validate_cases import SAMPLE, blind_sheet, read_decision
from test_expert_ui import _panel

FIT, TEST = sorted(CALIBRATION_CASES), sorted(REVIEW_CASES)


def sheets(pillars):
    one = blind_sheet([dict(pillars=p) for p in pillars])
    one["reviewer"] = dict(id="pro-01",kind="professional_self_reported")
    for row in one["cases"]:
        row.update(decision="select", primary="wood",
                   layers=dict(school="balance", strength="strong", climate="丙", pattern="正官"))
    two = deepcopy(one)
    two["reviewer"]["id"] = "pro-02"
    return [one,two]


def test_blind_form_is_fixed_disjoint_and_contains_no_predictions():
    html = pc.blind_form()
    rows = json.loads(re.search("const charts = (.*?);",html)[1])
    assert len(set(rows)) == len(rows) == 84 and set(rows) == REVIEW_CASES | CALIBRATION_CASES
    assert not (set(SAMPLE) & set(rows))
    assert 'max="84"' in html and 'school:[' in html
    assert not any(word in html for word in ("fetch(", "arbitration", "preferred", "calibration_48"))
    assert html == pc.blind_form()


def test_full_import_summaries_and_new_ledger_field():
    pair = sheets(FIT+TEST)
    report = pc.evaluate(pair)
    assert not report["credentials_verified"] and not report["independence_verified"]
    assert report["identical_labels"] and len(report["rows"]) == 84*5
    for metric in report["metrics"].values():
        assert metric["fit"]["n"]==48 and metric["test"]["n"]==36
        assert 0 <= metric["test"]["brier"] <= 1 and 0 <= metric["test"]["baseline_brier"] <= 1
        assert sum(c["count"] for c in metric["test"]["confusion"]) == 36
    ledger = summarize(create(sheets([FIT[0],TEST[0]])))
    assert {r["case_set"] for r in ledger["items"]} == {"review_36","calibration_48"}
    assert ledger["layers"]["school"]["agreed"] == 2
    assert read_decision(FIT[0])["layers"]["school"] in ("balance","pattern","remedy","climate","defer")


def test_held_out_labels_and_order_cannot_change_profile():
    pair = sheets(FIT[:8]+TEST[:8])
    before = pc.evaluate(pair)
    for sheet in pair:
        for row in sheet["cases"]:
            if row["pillars"] in TEST:
                row.update(primary="water",layers={"school":"defer"})
        sheet["cases"].reverse()
    after = pc.evaluate(pair)
    for field in pc.FIELDS:
        assert before["metrics"][field]["profile"] == after["metrics"][field]["profile"]
    assert after["metrics"]["strength"]["test"]["missing"]==36
    assert after["metrics"]["strength"]["status"]=="insufficient_test"
    assert after["metrics"]["strength"]["test"]["brier"] is None


def test_independent_denominators_and_exclusion():
    pair = sheets(FIT[:2]+TEST[:3])
    pair[1]["cases"][2]["layers"]["school"]="remedy"
    del pair[1]["cases"][3]["layers"]["school"]
    pair[1]["cases"][4]["primary"]="fire"
    fields = pc.evaluate(pair)["metrics"]
    assert fields["decision"]["test"]["n"]==2 and fields["decision"]["test"]["disputed"]==1
    assert fields["school"]["test"]["n"]==1 and fields["school"]["test"]["disputed"]==1
    assert fields["school"]["test"]["missing"]==34
    assert fields["strength"]["test"]["n"]==3
    assert all(v["profile"] is None and v["status"]=="insufficient_fit" for v in fields.values())


def test_calibration_math_and_sparse_fallback():
    a = dict(actual="fire",expected="fire",group="supported",match=True)
    b = dict(actual="water",expected="fire",group="contested",match=False)
    profile = pc._fit([a]*5+[b]*2)
    assert profile["groups"]["supported"]["probability"] == 6/7
    items = [dict(a) for _ in range(3)]+[dict(b) for _ in range(2)]
    score = pc._score(items, profile)
    assert score["brier"] == pytest.approx((3*(1/7)**2 + 2*(6/9)**2)/5)
    assert items[-1]["fallback"] and not items[0]["fallback"]


@pytest.mark.parametrize("kind",["model","rule","same","extra","unknown","one","legacy"])
def test_reject_mixed_sources_unknown_fields_or_unpublished_cases(kind):
    pair = sheets([SAMPLE[0] if kind=="legacy" else FIT[0]])
    if kind in ("model","rule"):
        pair[1]["reviewer"]=dict(id=kind+"-a",kind=kind)
    elif kind=="same":
        pair[1]["reviewer"]=pair[0]["reviewer"]
    elif kind=="extra":
        pair[0]["cases"][0]["name"]="private"
    elif kind=="unknown":
        pair[1]["cases"][0]["layers"]["school"]="invented"
    elif kind=="one":
        pair.pop()
    with pytest.raises(ValueError):
        pc.evaluate(pair)


def test_calibration_interface():
    app = _panel()
    app.get("file_uploader")[0].set_value([(f"{n}.json",json.dumps(s).encode(),"application/json")
                                         for n,s in enumerate(sheets(FIT[:6]+TEST[:6]))]).run()
    app.toggle(key="show_calibration").set_value(True).run()
    assert not app.exception and not app.error
    assert any("84" in btn.label for btn in app.get("download_button"))
    assert any("Brier" in table.value.columns for table in app.dataframe)
