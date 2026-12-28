"""Invented, intentionally short propositions. No external corpus required."""
import json

import pytest

from agent_ui import consult, evidence_payload
from build_demo import chart_for
from test_source_review import shelf, checks


@pytest.mark.parametrize("text,expected", [
    ("辛金生於未月。其取用先察提綱。", "supports"),
    ("若身強且時干己，則用神先看月令。", "supports"),
    ("苟生夏季，則取用先審月提。", "supports"),
    ("若不見丁，則用神不必看月令。", "opposes"),
    ("若身弱，則用神先看月令。", "insufficient"),
    ("若命逢奇格，則用神先看月令。", "insufficient"),
    ("若逢丙，則取用先看月令。", "insufficient"),
    ("用神先看月令，但若見己，則用神不看月令。", "opposes"),
    ("用神先看月令。惟時支丑者除外。", "insufficient"),
    ("用神先看月令。惟時支子者除外。", "supports"),
    ("用神先看月令。然此說有誤。", "insufficient"),
    ("用神先看月令。惟有異說", "insufficient"),
    ("用神先看月令。惟遇奇局者除外。", "insufficient"),
    ("用神不可不察月令。", "supports"),
    ("不可謂用神不看月令。", "insufficient"),
    ("或曰，用神先看月令。", "insufficient"),
    ("用神先看月令。用神不看月令。", "mixed"),
    ("八字用神專憑月令，月無用神，另查他處。", "supports"),
])
def test_context(monkeypatch, text, expected):
    t = consult(chart_for(2), "用神", [], shelf(monkeypatch,text))
    assert checks(t)["selection"]["status"] == expected
    assert text not in json.dumps(evidence_payload(t),ensure_ascii=False)


def test_verified_across_chunks_and_blank_lines(monkeypatch):
    first = "甲。" * 147 + "辛金生未月。"
    text = first + "\n\n其取用先察提綱。\n但若時干己，則用神不看月令。"
    result = checks(consult(chart_for(2), "用神", [], shelf(monkeypatch,text)))["selection"]
    assert result["status"] == "opposes"
    hit, = result["evidence"]
    assert (hit["line"], hit["end"]) == (2, 5)
    assert len(hit["ids"]) == 2 and hit["quote"].startswith("辛金")
    assert "例外" in hit["reason"] and len(hit["conditions"]) == 2


@pytest.mark.parametrize("text,expected", [
    ("命造庚申癸未辛亥己丑。此造以木為用神。", "supports"),
    ("庚申癸未辛亥己丑，取木為用神。惟時支丑，則忌木。", "opposes"),
    ("辛金生未月。其取木為用神。", "insufficient"),
    ("命造庚申癸未辛亥己丑。\n一、用神\n此造取木為用神。", "insufficient"),
    ("庚申癸未辛亥己丑。惟有例外。此造忌木。", "insufficient"),
    ("命造庚申癸未辛亥己丑。取木為用神？", "insufficient"),
])
def test_personal_scope(monkeypatch,text,expected):
    result = checks(consult(chart_for(2), "用神", [], shelf(monkeypatch,text)))
    assert result["primary"]["status"] == expected


def test_later_exception_added_after_index(monkeypatch):
    import private_library as lib
    library = shelf(monkeypatch,"用神先看月令。")
    with (lib.home()/"reference/test-0.txt").open("a",encoding="utf8") as f:
        f.write("\n惟時支丑者除外。")
    result = consult(chart_for(2), "用神", [], library)
    assert checks(result)["selection"]["status"] == "insufficient"
    assert not result["citations"]


def test_climate_and_cross_book_scope(monkeypatch):
    library = shelf(monkeypatch, "取用須察寒暖燥濕。庚申癸未辛亥己丑。", "其取木為用神。")
    result = checks(consult(chart_for(2), "四法比較", [], library))
    assert result["climate"]["status"] == "supports"
    assert result["primary"]["status"] == "insufficient"


@pytest.mark.parametrize("text,code,expected", [
    ("庚申癸未辛亥己丑，若身強，則取木為用神。", "primary", "supports"),
    ("庚申癸未辛亥己丑，若身弱，則取木為用神。", "primary", "insufficient"),
    ("庚申癸未辛亥己丑，若身強，則身旺。", "strength", "insufficient"),
    ("庚申癸未辛亥己丑。其取用先察提綱。", "selection", "supports"),
    ("若身強，則立格先察提綱。","month","supports"),
    ("取用先察提綱。惟時支子者除外。惟見己者除外。", "selection", "insufficient"),
    ("凡合必化。", "combination", "opposes"),
    ("雖合而未必能化。", "combination", "supports"),
])
def test_conditional_claims(monkeypatch, text, code, expected):
    t = consult(chart_for(2), "綜合報告", [], shelf(monkeypatch,text))
    assert checks(t)[code]["status"] == expected


@pytest.mark.parametrize("condition,expected", [
    ("日主得令而偏印透干", "supports"),
    ("日主有根且財星未透", "supports"),
    ("乙藏於月令且印綬透出", "supports"),
    ("時干己而食傷透", "supports"),
    ("日主失令而食傷透", "insufficient"),
    ("辛透干", "insufficient"),
    ("正印透", "insufficient"),
    ("印透而煞印相生", "insufficient"),
])
def test_inferred_chart_facts(monkeypatch, condition, expected):
    text = f"苟{condition}，則取用先察提綱。"
    result = checks(consult(chart_for(2),"用神",[],shelf(monkeypatch,text)))["selection"]
    assert result["status"] == expected
