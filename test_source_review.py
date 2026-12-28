"""Fabricated sentences for scope, traceability and stance checks."""
import json

import pytest

import knowledge_base as kb
import private_library as lib
from agent_ui import consult, evidence_payload
from build_demo import chart_for
from source_review import claims, compare


def shelf(monkeypatch,first,second=""):
    folder=lib.home()/"reference"
    folder.mkdir(parents=True)
    settings=[]
    for i,body in enumerate((first,second)):
        if not body:
            continue
        name=f"test-{i}.txt"
        (folder/name).write_text("一、用神\n"+body,encoding="utf-8")
        settings.append(kb.BookConfig(f"合成{i}",kb._REF/name,f"X{i}",kb._match_zpzq,"序","測試版"))
    monkeypatch.setattr(kb,"BOOKS",settings)
    lib.build()
    return lib.current()


def checks(turn):
    return {c["code"]:c for c in turn["review"]}


def test_independent_search_mixed_sources_and_book_filter(monkeypatch):
    library=shelf(monkeypatch,"用神先看\n月令。辛金生未月，取火為用神。","用神不看月令。")
    c=chart_for(2)
    result=consult(c,"用神",[],library)
    rows=checks(result)
    assert rows["selection"]["status"]=="mixed"
    assert rows["primary"]["status"]=="insufficient"
    assert rows["primary"]["evidence"][0]["status"]=="analogy"
    assert {(h["line"],h["end"]) for h in rows["selection"]["evidence"]}=={(2,2),(2,3)}
    assert checks(consult(c,"用神",[],library,"合成1"))["selection"]["status"]=="opposes"
    assert checks(consult(c,"用神",[],library,"合成0"))["selection"]["status"]=="supports"
    preview=json.dumps(evidence_payload(result),ensure_ascii=False)
    assert "用神不看月令" not in preview and "測試版" not in preview
    assert result["state"]==consult(c,"用神",[])["state"]


@pytest.mark.parametrize("snippet,expected",[
    ("庚申癸未辛亥己丑，取火為用神。","supports"),
    ("庚申癸未辛亥己丑，忌火。","opposes"),
    ("庚申癸未辛亥己丑，喜火。","insufficient"),
    ("庚申癸未辛亥乙丑，忌火。","insufficient"),
    ("辛金生未月，忌火。","insufficient"),
    ("若庚申癸未辛亥己丑，忌火。","insufficient"),
    ("庚申癸未辛亥己丑，忌火？","insufficient"),
    ("庚申癸未辛亥己丑，忌火","insufficient"),
])
def test_full_pillars_required(monkeypatch,snippet,expected):
    result=consult(chart_for(2),"用神",[],shelf(monkeypatch,snippet))
    assert checks(result)["primary"]["status"]==expected


def test_never_use_heading_or_stale_text_as_proof(monkeypatch):
    library=shelf(monkeypatch,"用神先看月令。")
    chart=chart_for(2)
    (lib.home()/"reference/test-0.txt").write_text("一、用神先看月令\n重建前不可引用。",encoding="utf-8")
    result=consult(chart,"用神",[],library)
    assert not result["citations"] and "重建" in result["answer"]
    assert checks(result)["selection"]["status"]=="insufficient"


def test_qualified_and_negative_clauses():
    c=chart_for(2)
    check=next(x for x in claims(c,consult(c,"用神",[])) if x.code=="day")
    assert not compare(check,"若以日為主，則須覆核。以日為主之說有誤。")
    assert [x["status"] for x in compare(check,"不以日為主。以日為主。")]==["opposes","supports"]
