"""Blind yongshen sheets. Engine decisions are mocked and labels are arbitrary fixtures."""
import copy
import json

import pytest

import validate_cases as v

A, B, C = "甲寅 丁卯 甲辰 乙亥", "庚申 辛酉 丁酉 庚申", "丙午 己未 甲午 丁巳"


def row(pillars, primary=None, *alternatives, decision="select", reasons=()):
    return dict(pillars=pillars, decision=decision, primary=primary,
                alternatives=list(alternatives), reasons=list(reasons))


def sheet(*rows, id="model-a", kind="model"):
    return dict(schema=v.SCHEMA, reviewer=dict(id=id, kind=kind), cases=list(rows))


@pytest.fixture
def engine(monkeypatch):
    calls, decisions = [], {}

    def fake(chart):
        text = " ".join(chart["pillars"][r]["stem"] + chart["pillars"][r]["branch"] for r in v.ROLES)
        calls.append(text)
        tier, primary, *alternatives = decisions[text]
        return dict(yongshen=dict(decision=dict(tier=tier, primary=primary, alternatives=alternatives,
                                                reasons=["because"], extra=1)))
    monkeypatch.setattr(v, "analyze_core", fake)
    return decisions, calls


def run(monkeypatch, *args):
    monkeypatch.setattr("sys.argv", ["validate_cases.py", *map(str, args)])
    v.main()


def test_blind_form_never_runs_the_engine(monkeypatch, capsys):
    monkeypatch.setattr(v, "analyze_core", lambda *_: pytest.fail("Engine ran"))
    run(monkeypatch, "--yongshen-form")
    form = json.loads(capsys.readouterr().out)
    source = json.loads(v.FORM.read_text(encoding="utf-8"))
    assert [c["pillars"] for c in form["cases"]] == [c["pillars"] for c in source]
    assert all(c == row(c["pillars"], decision=None) for c in form["cases"])
    assert "fire" not in json.dumps(v.blind_sheet([dict(pillars=A, expected=dict(elements=["fire"]))]))


def test_legacy_cli(monkeypatch, capsys):
    run(monkeypatch)
    assert json.loads(capsys.readouterr().out) == [dict(pillars=p, expected={}) for p in v.SAMPLE]


def test_two_sheets_align_by_pillars_and_score_only_agreement(engine):
    decisions, calls = engine
    decisions[A] = ("supported", "fire")
    one = sheet(row(A, "fire", "earth"), row(B, "wood"), row(C, "water"))
    two = sheet(row(C, decision="defer"), row(B, "fire"), row(" ".join(A.split()), "fire"),
                id="pro-01", kind="professional_self_reported")
    r = v.compare_yongshen([one, two])
    assert calls == [A]
    assert r["coverage"] == dict(cases=3, fully_labelled=3, incomplete=0, compared=1,
                                 primary_conflict=1, select_defer_conflict=1)
    assert r["summary"]["primary_matched"] == r["by_engine_tier"]["supported"]["primary_matched"] == 1
    assert r["source_kind"] == "mixed:model+professional_self_reported"
    assert r["credentials_verified"] is r["independence_verified"] is False
    assert [c["pillars"] for c in r["attention"]] == [B, C]
    assert r["matched"][0]["reference"]["alternatives"] == []


def test_missing_and_blank_rows_are_incomplete(engine):
    engine[0][A] = ("supported", "fire")
    r = v.compare_yongshen([sheet(row(A, "fire"), row(B, "fire")),
                            sheet(row(A, "fire"), row(C, decision=None), id="model-b")])
    assert r["coverage"]["incomplete"] == 2
    assert r["coverage"]["compared"] == 1


@pytest.mark.parametrize("label,decision,outcome", [
    (row(A, "fire"), ("supported", "fire"), "primary_match"),
    (row(A, "fire", "wood"), ("provisional", "wood"), "alternative_match"),
    (row(A, "fire"), ("contested", "wood", "fire"), "alternative_match"),
    (row(A, "fire"), ("provisional", "wood"), "different"),
    (row(A, "fire"), ("contested", None, "fire"), "engine_abstained"),
    (row(A, decision="defer"), ("withheld", None), "both_deferred"),
    (row(A, decision="defer"), ("provisional", "wood"), "engine_decided_on_deferred"),
])
def test_single_sheet_outcomes(engine, label, decision, outcome):
    engine[0][A] = decision
    r = v.compare_yongshen([sheet(label)])
    assert r["reference"] == "single_reviewer"
    assert r["summary"]["outcomes"][outcome] == r["by_engine_tier"][decision[0]]["reference_rows"] == 1
    case = (r["attention"] + r["matched"])[0]
    assert case["outcome"] == outcome and case["engine"]["reasons"] == ["because"]


def test_same_reviewer_cannot_fill_both_sheets(engine):
    with pytest.raises(ValueError, match="different reviewers"):
        v.compare_yongshen([sheet(row(A, "fire")), sheet(row(A, "wood"))])
    engine[0][A] = ("supported", "fire")
    assert v.compare_yongshen([sheet(row(A, "fire")), sheet(row(A, "fire"), id="model-b")])["identical_labels"]


@pytest.mark.parametrize("change", [
    lambda s: s.update(name="x"),
    lambda s: s.update(schema="other"),
    lambda s: s["reviewer"].update(email="x"),
    lambda s: s["reviewer"].update(id="someone@example.com"),
    lambda s: s["reviewer"].update(id="model-0912345678"),
    lambda s: s["reviewer"].update(kind="professional_self_reported"),
    lambda s: s["reviewer"].update(kind=["model"]),
    lambda s: s["cases"][0].update(birth_date="x"),
    lambda s: s["cases"][0].update(pillars="1990-01-01 12:00"),
    lambda s: s["cases"][0].update(primary=None),
    lambda s: s["cases"][0].update(primary=["fire"]),
    lambda s: s["cases"][0].update(primary="火"),
    lambda s: s["cases"][0].update(alternatives=["fire"]),
    lambda s: s["cases"][0].update(alternatives=["wood", "wood"]),
    lambda s: s["cases"][0].update(reasons=["free text"]),
    lambda s: s["cases"][0].update(decision="defer"),
    lambda s: s["cases"][0].update(decision=None),
    lambda s: s["cases"].append(row(A.replace(" ", "  "), "fire")),
    lambda s: s.update(cases=[row(A, decision=None)]),
])
def test_invalid_sheets_stop_before_the_engine(engine, change):
    bad = copy.deepcopy(sheet(row(A, "fire")))
    change(bad)
    with pytest.raises(ValueError):
        v.compare_yongshen([bad])
    assert engine[1] == []


@pytest.mark.parametrize("decision", [("unknown", None), ("withheld", "fire"), ("supported", None),
                                      ("provisional", "火")])
def test_invalid_engine_decision_is_reported(engine, decision):
    engine[0][A] = decision
    with pytest.raises(ValueError, match="Invalid engine decision"):
        v.compare_yongshen([sheet(row(A, "fire"))])


def test_missing_engine_decision_is_reported(monkeypatch):
    monkeypatch.setattr(v, "analyze_core", lambda chart: dict(yongshen={}))
    with pytest.raises(ValueError, match="complete yongshen decision"):
        v.compare_yongshen([sheet(row(A, "fire"))])


def test_comparison_cli(engine, monkeypatch, capsys, tmp_path):
    engine[0][A] = ("supported", "fire")
    one, two = tmp_path / "a.json", tmp_path / "b.json"
    one.write_text(json.dumps(sheet(row(A, "fire"))), encoding="utf-8")
    two.write_text(json.dumps(sheet(row(A, "fire"), id="model-b")), encoding="utf-8")
    for paths, reference in (([one], "single_reviewer"), ([one, two], "agreement_of_two")):
        run(monkeypatch, "--yongshen", *paths)
        assert json.loads(capsys.readouterr().out)["reference"] == reference
    one.write_text('{"schema": "a", "schema": "b"}', encoding="utf-8")
    for args in (("--yongshen", one), ("--yongshen", two, two, two), ("--yongshen-form", "--yongshen", two)):
        with pytest.raises(SystemExit):
            run(monkeypatch, *args)
