"""Artificial review choices test the scoring protocol only."""
import copy
import json
import re

import pytest
from streamlit.testing.v1 import AppTest

from disagreement_audit import audit, blind_form, calibrate
from test_expert_ui import _script
from validate_cases import SCHEMA, read_sheet


@pytest.fixture(scope="module")
def report():
    return audit()


def fixture_sheets(report):
    cases=[]
    for r in report["rows"]:
        choice=r["candidates"][0]
        cases.append(dict(pillars=r["pillars"],decision="select",primary=choice,alternatives=[],reasons=[]))
    return [dict(schema=SCHEMA,cohort=report["cohort"],cases=copy.deepcopy(cases),
                 reviewer=dict(id=name,kind="professional_self_reported")) for name in ("pro-01","pro-02")]


def test_fixed_cohort_and_blind(report):
    assert report["scanned"]==len(report["rows"])==55
    assert report["relations"]==dict(different=52,same=2,arbitration_only=1)
    for row in report["rows"]:
        if row["relation"]=="different":
            assert row["conclusion"]["status"]=="conflict" and row["conclusion"]["primary"] is None
    assert report["methods"]==dict(balance=38,climate=6,pattern=7,remedy=4)
    assert report["multiple"]==2
    assert sum(r["split"]=="test" for r in report["rows"])==18
    html=blind_form(report)
    cases=json.loads(re.search(r"const charts = (.*?);",html).group(1))
    assert set(cases)=={r["pillars"] for r in report["rows"]}
    assert report["cohort"] in html and "commands[row.pillars]" in html
    assert all(x not in html for x in ("baseline","holdout","candidates","split","fetch(","https://"))
    with pytest.raises(ValueError):
        read_sheet(fixture_sheets(report)[0])


def test_pairing_abstentions_no_leakage(report):
    sheets=fixture_sheets(report)
    a=calibrate(report,sheets)
    assert a["identical_labels"] and a["status"]=="evaluated" and a["policy"]==["balance","pattern"]
    assert sum(a[k]["arbitration"] for k in ("fit","test"))==53
    assert a["test"]["gains"]>0 and not a["test"]["losses"]
    for i,r in enumerate(report["rows"]):
        if r["split"]=="test":
            for s in sheets:
                if r["baseline"]=="defer":
                    s["cases"][i].update(primary=None, decision="defer")
                else:
                    s["cases"][i]["primary"]=r["baseline"]
    b=calibrate(report,sheets)
    assert a["policy"]==b["policy"] and a["fit"]==b["fit"]
    assert b["test"]["losses"]==a["test"]["gains"] and b["test"]["gains"]==0
    sheets[0]["cases"][0].update(primary=None,decision="defer")
    sheets[1]["cases"][1].update(primary=None,decision=None)
    c=calibrate(report,sheets)
    assert sum(c[k]["n"] for k in ("fit","test"))==53
    assert {r["review"] for r in c["rows"]}=={"missing","disputed","consensus"}


@pytest.mark.parametrize("bad",["cohort","same","missing","rule","sparse"])
def test_invalid_or_insufficient(report,bad):
    a,b=fixture_sheets(report)
    if bad=="cohort":
        a["cohort"]="old"
    if bad=="same":
        b["reviewer"]=a["reviewer"]
    if bad=="missing":
        b["cases"].pop()
    if bad=="rule":
        b["reviewer"]=dict(kind="rule",id="rule-01")
    if bad=="sparse":
        for row in b["cases"][1:]:
            row.update(primary=None,decision=None)
        assert calibrate(report,[a,b])["status"]=="insufficient_fit"
        return
    with pytest.raises(ValueError):
        calibrate(report,[a,b])


def test_dual_panel():
    at=AppTest.from_function(_script,default_timeout=15).run()
    at.toggle(key="show_dual_review").set_value(True).run()
    assert not at.exception and not at.selectbox
    at.checkbox(key="dual_reveal").check().run()
    assert not at.exception and any("裁決" in t.value for t in at.text)
