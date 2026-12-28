"""Correction ledger with arbitrary labels and a mocked engine. No label here is a professional reading."""
import copy
import json

import pytest

import expert_ledger as e
from validate_cases import SCHEMA, blind_sheet, read_sheet

A, B, C = sorted(e.REVIEW_CASES)[:3]
DAY = "2026-01-02"


def row(pillars, primary=None, decision="select", **layers):
    return dict(pillars=pillars, decision=decision, primary=primary, alternatives=[], reasons=[], layers=layers)


def sheet(*rows, id="rule-a"):
    kind = {"pro": "professional_self_reported"}.get(id.split("-")[0], id.split("-")[0])
    return dict(schema=SCHEMA, reviewer=dict(id=id, kind=kind), cases=list(rows))


@pytest.fixture
def engine(monkeypatch):
    """Answers per case, plus a helper that pretends the engine was updated."""
    answers = {}

    def fake(text):
        if isinstance(answers[text], Exception):
            raise answers[text]
        primary, layers = answers[text]
        return dict(primary=primary, layers=layers)

    def update(version, **changes):
        monkeypatch.setattr(e, "ENGINE_VERSION", version)
        monkeypatch.setattr(e, "FINGERPRINT", version.replace(".", "").rjust(12, "0"))
        answers.update({dict(A=A, B=B, C=C)[k]: v for k, v in changes.items()})
    monkeypatch.setattr(e, "read_decision", fake)
    update("1.0.0", A=("fire", dict(strength="weak")), B=("wood", {}), C=(None, {}))
    return update


@pytest.fixture
def ledger(engine):
    one = sheet(row(A, "fire", strength="strong"), row(B, "wood"), row(C, decision="defer"))
    return e.create([one, dict(copy.deepcopy(one), reviewer=dict(id="rule-b", kind="rule"))], DAY)


def statuses(ledger):
    return {(x["pillars"], x["field"]): x["status"] for x in e.summarize(ledger)["items"]}


def test_missing_and_disputed_labels_are_isolated_per_layer(engine):
    one = sheet(row(A, "fire", strength="weak", reach="limited"), row(B, "wood"), row(C, decision=None))
    two = sheet(row(A, "water", strength="weak", reach="blocked", bridge="none"), id="rule-b")
    report = e.summarize(e.create([one, two], DAY))
    assert [(x["pillars"], x["field"], x["status"]) for x in report["items"]] == [(A, "strength", "stable")]
    held = {(x["pillars"], x["field"]): (x["status"], x["values"]) for x in report["isolated"]}
    assert held == {(A, "decision"): ("reviewer_conflict", ["fire", "water"]),
                    (A, "reach"): ("reviewer_conflict", ["limited", "blocked"]),
                    (A, "bridge"): ("incomplete", [None, "none"]), (B, "decision"): ("incomplete", ["wood", None]),
                    (C, "decision"): ("incomplete", [None, None])}
    assert report["layers"]["reach"]["agreed"] == 0 and report["layers"]["reach"]["reviewer_conflict"] == 1
    with pytest.raises(ValueError, match="shared by both"):
        e.open_correction(e.create([one, two], DAY), A, "reach", "threshold", "pro-01", DAY)


def test_full_loop_fix_regression_and_round_trip(ledger, engine):
    assert statuses(ledger) == {(A, "decision"): "stable", (A, "strength"): "unresolved",
                                (B, "decision"): "stable", (C, "decision"): "stable"}
    ledger = e.open_correction(ledger, A, "strength", "threshold", "rule-a", DAY)
    assert e.summarize(ledger)["corrections"][0]["state"] == "pending"
    ledger = e.confirm(ledger, "c-001", "reason", "maint-01", DAY)
    with pytest.raises(ValueError, match="matches the shared label"):
        e.confirm(ledger, "c-001", "fix", "maint-01", DAY)
    ledger = e.loads(e.dumps(ledger))

    engine("1.1.0", A=("fire", dict(strength="strong")), B=("water", {}))
    assert e.engine_changed(ledger)
    ledger = e.rerun(ledger, DAY)
    assert not e.engine_changed(ledger)
    now = statuses(ledger)
    assert now[A, "strength"] == "fixed" and now[B, "decision"] == "regression" and now[C, "decision"] == "stable"
    ledger = e.confirm(ledger, "c-001", "fix", "pro-01", DAY)
    record = e.summarize(ledger)["corrections"][0]
    assert (record["before"], record["after"], record["state"]) == ("weak", "strong", "closed")
    assert (record["engine_before"], record["engine_after"]) == ("1.0.0", "1.1.0")
    assert [x["by"] for x in record["confirmations"]] == ["maint-01", "pro-01"]

    engine("1.2.0", A=("fire", dict(strength="balanced")), B=RuntimeError("broken"))
    ledger = e.loads(e.dumps(e.rerun(ledger, DAY)))
    report = e.summarize(ledger)
    assert report["corrections"][0]["state"] == "reopened"
    assert statuses(ledger)[A, "strength"] == "regression" and statuses(ledger)[B, "decision"] == "not_evaluated"
    assert [r["matched"] for r in report["runs"]] == [3, 3, 2]
    assert report["items"][0]["status"] == "regression"


def test_same_engine_adds_no_run_but_a_source_edit_does(ledger, monkeypatch):
    assert e.rerun(ledger, DAY) == ledger
    monkeypatch.setattr(e, "FINGERPRINT", "a" * 12)
    assert len(e.rerun(ledger, DAY)["runs"]) == 2 and len(ledger["runs"]) == 1


def test_kept_difference_needs_confirmation_and_covers_one_value(ledger, engine):
    ledger = e.open_correction(ledger, A, "strength", "school", "pro-01", DAY)
    assert statuses(ledger)[A, "strength"] == "unresolved"
    ledger = e.confirm(ledger, "c-001", "reason", "pro-02", DAY)
    assert statuses(ledger)[A, "strength"] == "waived"
    engine("1.1.0", A=("fire", dict(strength="balanced")))
    assert statuses(e.rerun(ledger, DAY))[A, "strength"] == "unresolved"


@pytest.mark.parametrize("target,values,expected", [
    ("a", ["a"], "stable"), ("a", ["b"], "unresolved"), ("a", ["b", "a"], "fixed"), ("a", ["b", "a", "a"], "fixed"),
    ("a", ["a", "b"], "regression"), ("a", ["b", "a", "b"], "regression"), ("a", ["a", "b", "b"], "regression"),
    ("a", ["b", "c"], "unresolved"), ("a", ["a", None], "not_evaluated"), ("a", ["a", None, "b"], "regression"),
    ("a", [None, "a"], "stable"),
])
def test_status_uses_the_whole_history(target, values, expected):
    assert e.status(target, values) == expected


def test_models_and_names_cannot_confirm(ledger):
    ledger = e.open_correction(ledger, A, "strength", "threshold", "model-a", DAY)
    for by in ("model-a", "rule-a", "someone@example.com", "pro-0912345678", "Example Name", "", None):
        with pytest.raises(ValueError, match="human pseudonym"):
            e.confirm(ledger, "c-001", "reason", by, DAY)
    report = e.summarize(ledger)
    assert report["self_reported_professionals"] is False and report["source_kind"] == "rule"
    assert report["credentials_verified"] is report["independence_verified"] is False


def test_only_two_self_reported_professionals_carry_that_label(engine):
    report = [e.summarize(e.create([sheet(row(A, "fire"), id="pro-01"), sheet(row(A, "fire"), id=other)], DAY))
              for other in ("pro-02", "model-a")]
    assert [r["self_reported_professionals"] for r in report] == [True, False]
    assert report[1]["source_kind"] == "mixed:model+professional_self_reported"
    assert report[0]["identical_labels"] and not report[0]["credentials_verified"]


def test_private_or_single_input_is_refused_before_the_engine(monkeypatch):
    monkeypatch.setattr(e, "read_decision", lambda *_: pytest.fail("Engine ran"))
    unknown = "甲子 丙寅 甲子 甲子"
    assert unknown not in e.CASES
    pair = [sheet(row(unknown, "fire")), sheet(row(unknown, "fire"), id="rule-b")]
    read_sheet(pair[0])  # still valid for the older comparison
    named = sheet(row(A, "fire"), id="rule-b")
    named["name"] = "x"
    for sheets, message in ((pair, "synthetic cases"), ([sheet(row(A, "fire"))], "exactly two"),
                            ([sheet(row(A, "fire"))] * 2, "different reviewers"),
                            ([sheet(row(A, "fire")), named], "only schema")):
        with pytest.raises(ValueError, match=message):
            e.create(sheets, DAY)


@pytest.mark.parametrize("change", [
    lambda x: x.update(client="name"),
    lambda x: x["runs"][0].update(note="free text"),
    lambda x: x["runs"][0].update(on="1990-01-01"),
    lambda x: x["runs"][0].update(on="someday"),
    lambda x: x["runs"][0].update(engine_version="Example Name"),
    lambda x: x["runs"][0].update(fingerprint="phone"),
    lambda x: x["runs"][0]["results"][A].update(strength="name"),
    lambda x: x["runs"][0]["results"][A].update(email="x"),
    lambda x: x["runs"][0]["results"].pop(A),
    lambda x: x.update(runs=[]),
    lambda x: x["corrections"][0].update(reason="free text"),
    lambda x: x["corrections"][0].update(reason=["school"]),
    lambda x: x["corrections"][0].update(before="balanced"),
    lambda x: x["corrections"][0].update(target="weak"),
    lambda x: x["corrections"][0].update(run=True),
    lambda x: x["corrections"][0].update(run=2),
    lambda x: x["corrections"][0].update(id="c-002"),
    lambda x: x["corrections"][0].update(field=["strength"]),
    lambda x: x["corrections"][0].update(by="Example Name"),
    lambda x: x["corrections"][0]["confirmations"][0].update(by="model-a"),
    lambda x: x["corrections"][0]["confirmations"][0].update(stage="fix"),
    lambda x: x["corrections"][0]["confirmations"].append(dict(stage="fix", by="pro-01", on=DAY, run=1)),
    lambda x: x["sheets"].pop(),
    lambda x: x["sheets"][0]["cases"][0]["layers"].update(strength="weak"),
])
def test_edited_ledgers_are_rejected_even_with_a_new_digest(ledger, change):
    ledger = e.confirm(e.open_correction(ledger, A, "strength", "threshold", "pro-01", DAY),
                       "c-001", "reason", "pro-01", DAY)
    bad = copy.deepcopy(ledger)
    change(bad)
    with pytest.raises(ValueError):
        e.loads(e.dumps(bad))
    bad["digest"] = e._digest(bad)
    with pytest.raises(ValueError):
        e.loads(e.dumps(bad))


def test_duplicate_or_unneeded_corrections_are_refused(ledger):
    opened = e.open_correction(ledger, A, "strength", "threshold", "pro-01", DAY)
    with pytest.raises(ValueError, match="already"):
        e.open_correction(opened, A, "strength", "threshold", "pro-02", DAY)
    with pytest.raises(ValueError, match="difference"):
        e.open_correction(ledger, B, "decision", "threshold", "pro-01", DAY)
    with pytest.raises(ValueError, match="Unknown"):
        e.confirm(ledger, "c-009", "reason", "pro-01", DAY)


def test_all_36_cases_run_through_the_real_engine():
    first = blind_sheet([dict(pillars=p) for p in sorted(e.REVIEW_CASES)])
    for item in first["cases"]:
        item.update(decision="defer")  # placeholder, not a reading
    first["reviewer"] = dict(id="rule-a", kind="rule")
    ledger = e.create([first, dict(first, reviewer=dict(id="rule-b", kind="rule"))], DAY)
    report = e.summarize(e.loads(e.dumps(ledger)))
    assert report["summary"]["agreed"] == 36 and not report["summary"]["not_evaluated"]
    assert {x["case_set"] for x in report["items"]} == {"review_36"}


def test_cli_loop(engine, tmp_path, capsys):
    paths = []
    for name in ("rule-a", "rule-b"):
        paths.append(tmp_path / f"{name}.json")
        paths[-1].write_text(json.dumps(sheet(row(A, "fire", strength="strong"), id=name)), encoding="utf-8")
    one, two, three, four = (str(tmp_path / f"{n}.json") for n in range(1, 5))
    assert e.main(["new", *map(str, paths), "-o", one]) == 0
    e.main(["open", one, "--pillars", A, "--field", "strength", "--reason", "threshold", "--by", "pro-01", "-o", two])
    e.main(["confirm", two, "--id", "c-001", "--stage", "reason", "--by", "pro-01", "-o", three])
    engine("1.1.0", A=("water", dict(strength="strong")))
    e.main(["rerun", three, "-o", four])
    capsys.readouterr()
    assert e.main(["report", four]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["fixed"] == 1
    assert e.main(["report", four, "--check"]) == 1
    for args in (["rerun", three, "-o", four], ["report", str(paths[0])], ["new", str(paths[0]), str(paths[0])]):
        with pytest.raises(SystemExit) as stop:
            e.main(args)
        assert stop.value.code == 2


def test_fingerprint_follows_source_not_line_endings(tmp_path, monkeypatch):
    monkeypatch.setattr(e, "ROOT", tmp_path)
    (tmp_path / "review_layers.py").write_bytes(b"x\n")
    (tmp_path / "bazi_core.py").write_bytes(b"a\nb\n")
    before = e._fingerprint()
    (tmp_path / "bazi_period_schools.py").write_bytes(b"period only")
    assert e._fingerprint() == before
    (tmp_path / "bazi_core.py").write_bytes(b"a\r\nb\r\n")
    assert e._fingerprint() == before
    (tmp_path / "bazi_core.py").write_bytes(b"a\nc\n")
    assert e._fingerprint() != before
