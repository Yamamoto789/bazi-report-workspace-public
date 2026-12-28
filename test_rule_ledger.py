import pytest

from build_demo import MODULES
from private_library import home
import rule_ledger as ledger
from test_app_ui import _app
from test_source_review import shelf


def test_private_sources_dedup_approval_and_recheck(monkeypatch):
    lib = shelf(monkeypatch, "身強喜火。土生金。喜水。庚申癸未辛亥己丑，忌火。",
                "身强喜火。身強忌火。身強喜火。惟時支子，則忌火。")
    assert ledger.catalog() == {} and not ledger.path().exists()
    assert ledger.collect(lib) == (3,4,0)
    assert ledger.collect(lib) == (0,0,0)
    assert ledger.path().stat().st_mode & 0o077 == 0
    rows = ledger.catalog()
    key, = [k for k,r in rows.items() if len(r["sources"])==2]
    assert not any(x in ledger.dump(rows) for x in ("庚申", "土生金", "喜水", "checks"))
    with pytest.raises(ValueError):
        ledger.decide(key,1,"approve","pro-01","已核對")
    ledger.decide(key,1,"approve","pro-01","已核對",library=lib,book="合成0")
    assert ledger.catalog(ledger.scan(lib)[0])[key]["active"]
    assert not ledger.catalog(ledger.scan(lib,"合成1")[0])[key]["active"]
    (home()/"reference/test-0.txt").write_text("改版。",encoding="utf8")
    assert not ledger.catalog(ledger.scan(lib)[0])[key]["active"]
    with pytest.raises(ValueError):
        ledger.decide(key,1,"revise","pro-02","舊視窗",category="旺衰",wording="更正")
    ledger.decide(key,2,"revise","maint-01","補充適用條件",category="旺衰",wording="限身強")
    assert ledger.catalog()[key]["state"]=="pending"
    with pytest.raises(ValueError):
        ledger.decide(key,3,"approve","pro-01","核對",library=lib,book="合成0")
    ledger.decide(key,3,"approve","pro-01","另本可核",library=lib)
    ledger.decide(key,4,"revoke","maint-01","新異文")
    r = ledger.catalog(ledger.scan(lib)[0])[key]
    assert not r["active"] and r["wording"]=="限身強"
    assert [v["state"] for v in r["history"]]==["pending","approved","pending","approved","revoked"]
    assert "rule_ledger" not in MODULES


def test_no_implicit_write_bad_actors_reject_and_paths(monkeypatch,tmp_path):
    lib = shelf(monkeypatch,"用神先看月令。")
    assert ledger.collect(lib)==(1,1,0)
    key, = ledger.catalog()
    for actor,note in [("agent","文字"),("pro-01"," ")]:
        with pytest.raises(ValueError):
            ledger.decide(key,1,"reject",actor,note)
    ledger.decide(key,1,"reject","pro-02","原文疑誤")
    assert ledger.collect(lib)==(0,0,0)
    with pytest.raises(ValueError):
        ledger.decide(key,2,"approve","pro-01","重看",library=lib)
    monkeypatch.setenv("BAZI_LIBRARY_HOME",str(tmp_path))
    ledger.path().symlink_to(tmp_path/"other")
    with pytest.raises(ValueError):
        ledger.catalog()
    monkeypatch.setenv("BAZI_LIBRARY_HOME",".")
    with pytest.raises(ValueError):
        ledger.path()


def test_library_ui(monkeypatch):
    shelf(monkeypatch,"用神先看月令。")
    app = _app()
    app.toggle(key="qa_library").set_value(True).run()
    app.toggle(key="qa_ledger").set_value(True).run()
    assert not ledger.path().exists()
    app.button(key="rule_collect").click().run()
    assert not app.exception and len(ledger.catalog())==1
    next(x for x in app.selectbox if x.label=="處理方式").select("approve").run()
    next(x for x in app.text_input if x.label=="覆核代號").set_value("pro-01")
    next(x for x in app.text_input if x.label=="覆核理由").set_value("已核對")
    next(x for x in app.button if x.label=="核准目前版本").click().run()
    assert not app.exception
    assert next(iter(ledger.catalog().values()))["state"]=="approved"
