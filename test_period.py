"""Calendar and integration cases, independent of professional sheets."""
import copy
import datetime as dt
import json

import pytest

from bazi_core import analyze_core
from bazi_engine import calculate_bazi
from bazi_period import analyze_period, period_lines, period_on
from build_demo import chart_for
from report_builder import build_drafts


def test_same_ganzhi_across_decade_boundary_has_separate_assessments():
    chart = chart_for(1)
    core = analyze_core(chart)
    before = copy.deepcopy((chart, core))
    old, new = (analyze_period(chart, core, *key) for key in [(2, 10), (3, 0)])
    assert old["columns"] == {"decade": "丁丑", "annual": "甲午"}
    assert new["columns"] == {"decade": "丙子", "annual": "甲午"}
    assert old["end"] == new["start"]
    cut = dt.date.fromisoformat(old["end"])
    assert period_on(chart, core, cut - dt.timedelta(days=1)) == old
    assert period_on(chart, core, cut) == new
    assert (old["status"], old["primary"]) == ("restored", "fire")
    assert (new["status"], new["primary"]) == ("unresolved", None)
    assert (chart, core) == before and json.loads(json.dumps(old)) == old


def test_period_can_interrupt_natal_use_without_changing_the_chart():
    chart = chart_for(34)
    core = analyze_core(chart)
    decade = analyze_period(chart, core, 2)
    annual = analyze_period(chart, core, 2, 0)
    assert decade["status"] == "retained" and decade["primary"] == "water"
    assert annual["status"] == "withdrawn" and not annual["primary"]
    assert annual["remedy"]["adverse"] == ["wood"]
    assert any(e["scope"] == "dynamic" for e in annual["transform"]["events"])
    assert core["yongshen"]["decision"]["primary"] == "water"
    assert analyze_period(chart, core, 2) == decade
    assert not any("annual" in p for p in decade["transform"]["columns"])


def test_period_columns_can_connect_directly_without_a_natal_preference():
    chart = chart_for(2)
    annual = analyze_period(chart, analyze_core(chart), 2, 1)
    assert annual["status"] == "unresolved" and not annual["primary"]
    assert annual["remedy"]["adverse"] == ["fire"]
    assert any(p["after"]["positions"] == ["annual.branch", "decade.branch"] for p in annual["changes"])


def test_period_response_has_real_positions_not_added_to_birth_counts():
    chart = chart_for(26)
    core = analyze_core(chart)
    r = analyze_period(chart, core, 2, 1)
    assert not r["natal"] and r["primary"] == "fire" and r["status"] == "restored"
    assert r["remedy"]["pressures"][0]["actor"] == "decade.stem"
    assert len(core["strength"]["support"] + core["strength"]["pressure"]) == 7
    assert not core["roles"]["scenarios"]
    for lang in ("中文", "English"):
        assert all(period_lines(r, lang))


@pytest.mark.parametrize("key", [(-1,None),(8,None),(True,None),(0,False),(2,11),(1,-1)])
def test_reject_negative_or_nonexistent_segments(key):
    chart = chart_for(1)
    with pytest.raises(ValueError):
        analyze_period(chart, analyze_core(chart), *key)


def test_noon_estimate_boundary_and_out_of_range_never_acquire_a_preference():
    for clock, longitude in [(None, None), (dt.time(13, 14), 0)]:
        chart = calculate_bazi(dt.date(2024,2,11), clock, "UTC", "Male", longitude=longitude)
        core = analyze_core(chart)
        assert analyze_period(chart, core, 2, 1)["status"] == "withheld"
        assert period_on(chart, core, dt.date(1900, 1, 1))["reason"] == "outside_range"


@pytest.mark.parametrize("lang,title", [("中文","报告当期岁运取用"),("English","Period assessment at report date")])
def test_report_uses_generation_date_and_keeps_internal_evidence_private(lang, title):
    chart = chart_for(2)
    client = dict(name="Synthetic", birth_date=dt.date(1980,8,6), birth_time=dt.time(2,32),
                  time_unknown=False, tz="Asia/Shanghai", gender="Male", birthplace="")
    internal, public = build_drafts(client,lang,"2002-05-01",chart,
                                    [("internal","guarded"),("client","guarded")]).values()
    assert title in internal and title not in public
    assert "丙戌 / 壬午" in internal


def test_change_needs_a_lost_preference_and_unique_new_compatible_route():
    # Isolate arbitration. The fixed 90-chart calendar sample has no direct switch.
    from bazi_period import _choose
    y = dict(decision=dict(primary="earth", alternatives=["fire"]),
             remedy=dict(pressures=[dict(path="resource", grade="limited")]),
             balance=["earth", "fire"], helper_check=dict(restricted=[]),
             seasonal_policy=[None, None], active_methods=[], pattern_support=["earth", "fire"],
             selection="single", review_reasons=[])
    r = dict(adverse=["earth"], bridge=None,
             pressures=[dict(path="resource", grade="effective", element="fire")])
    assert _choose(y, r, {"nodes": []}) == ("changed", "fire", "new")
    assert _choose(y, {**r, "adverse":[]}, {"nodes":[]}) == ("retained", "earth", "same")
    y["helper_check"]["restricted"] = ["fire"]
    assert _choose(y, r, {"nodes":[]}) == ("withdrawn", None, "weak")
    y["helper_check"]["restricted"] = []
    y["active_methods"] = ["climate"]
    y["climate"] = ["earth"]
    assert _choose(y, r, {"nodes":[]}) == ("withdrawn", None, "weak")
