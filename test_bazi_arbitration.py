"""Rulings between schools on synthetic charts only."""
import copy
import datetime as dt
import json

import pytest

from bazi_arbitration import _settle, arbitrate
from bazi_core import analyze_core
from bazi_engine import GENERATES, calculate_bazi
from bazi_schools import METHODS, analyze_schools
from validate_cases import synthetic_chart

KEYS = {"status", "method", "element", "summary", "evidence", "counter", "conditions", "assessments"}
# pillars, status, method, element
RULINGS = [
    ("辛卯 辛卯 庚申 辛巳", "preferred", "balance", "fire"),
    ("辛卯 戊戌 戊戌 戊午", "preferred", "pattern", "metal"),
    ("壬辰 乙巳 丁卯 丙午", "preferred", "pattern", "water"),
    ("癸巳 戊午 丙申 癸巳", "preferred", "climate", "water"),
    ("戊寅 乙丑 己未 己巳", "preferred", "remedy", "wood"),
    ("庚寅 壬午 癸未 甲寅", "conditional", "balance", "metal"),
    ("戊寅 乙卯 戊午 丙辰", "conditional", "pattern", "fire"),
    ("甲午 己巳 甲申 己巳", "conditional", "climate", "water"),
    ("己丑 丁丑 乙卯 己卯", "conditional", "remedy", "wood"),
    ("庚寅 庚辰 丁酉 丙午", "conditional", "pattern", None),
    ("己丑 丙子 戊戌 壬子", "deferred", None, None),
    ("庚寅 己卯 丙午 戊戌", "deferred", None, None),
    ("庚寅 戊寅 己丑 壬申", "deferred", None, None),
    ("壬子 癸亥 壬辰 庚申", "deferred", None, None),
]


def read(text):
    return arbitrate(synthetic_chart(text))


def assessment(result, key):
    return next(a for a in result["assessments"] if a["id"] == key)


def check_contract(r):
    assert json.loads(json.dumps(r)) == r
    assert KEYS <= set(r)
    assert r["status"] in ("preferred", "conditional", "deferred")
    assert r["method"] in (None, *METHODS) and r["element"] in (None, *GENERATES)
    assert r["summary"].endswith("。") and r["summary"].count("。") == 1
    for key in ("evidence", "counter", "conditions"):
        assert all(isinstance(x, str) and x.endswith("。") and "。。" not in x for x in r[key])
    assert [a["id"] for a in r["assessments"]] == list(METHODS)
    assert all(a["reason"].endswith("。") for a in r["assessments"])
    assert r["conditions"]
    adopted = [a["id"] for a in r["assessments"] if a["verdict"] == "adopted"]
    if r["status"] == "deferred":
        assert r["method"] is None and r["element"] is None and not r["elements"]
        assert r["counter"] and not adopted
    else:
        lead = assessment(r, r["method"])
        assert adopted == [r["method"]] and r["evidence"]
        # The ruling narrows its own method. It never borrows another direction.
        assert r["elements"] and set(r["elements"]) <= set(lead["elements"])
        assert r["element"] == (r["elements"][0] if len(r["elements"]) == 1 else None)
        assert not set(r["elements"]) & set(r["avoid"])
    if r["status"] == "conditional":
        assert r["counter"]
    if r["status"] == "preferred":
        assert r["element"] and assessment(r, r["method"])["grade"] == "full"
        assert not any(c["ruling"] == "open" and r["method"] in (c["left"], c["right"]) for c in r["conflicts"])


@pytest.mark.parametrize("text,status,method,element", RULINGS)
def test_reachable_rulings(text, status, method, element):
    chart = synthetic_chart(text)
    core = analyze_core(chart)
    schools = analyze_schools(chart, core)
    before = copy.deepcopy((chart, core, schools))
    r = arbitrate(chart, core, schools)
    check_contract(r)
    assert (r["status"], r["method"], r["element"]) == (status, method, element)
    assert r == arbitrate(chart) == arbitrate(chart, core)
    assert (chart, core, schools) == before


def test_calendar_sample_keeps_contract():
    seen = set()
    for n in range(300):
        day = dt.date(1950, 1, 3) + dt.timedelta(days=n * 85)
        r = arbitrate(calculate_bazi(day, dt.time(n * 5 % 24, 20), "Asia/Shanghai", "Male"))
        check_contract(r)
        seen.add(r["status"])
        text = json.dumps(r, ensure_ascii=False)
        assert not set("财伤杀阳禄会冲时见无为药调气与") & set(text)
    assert seen == {"preferred", "conditional", "deferred"}


def test_more_supporters_never_settle_an_open_conflict():
    open_rows = [dict(left=a, right="remedy", ruling="open") for a in ("balance", "pattern", "climate")]
    assert _settle(list(METHODS), open_rows) == (set(), set())
    # One applicable premise is enough against three compatible readings.
    lost = [dict(row, ruling="remedy") for row in open_rows]
    assert _settle(list(METHODS), lost) == ({"remedy"}, {"balance", "pattern", "climate"})


def test_method_set_aside_by_a_third_no_longer_blocks():
    rows = [dict(left="balance", right="pattern", ruling="open"),
            dict(left="pattern", right="climate", ruling="climate")]
    assert _settle(["balance", "pattern", "climate"], rows) == ({"balance", "climate"}, {"pattern"})


@pytest.mark.parametrize("text", [row[0] for row in RULINGS])
def test_final_selection_changes_only_the_comparison(text):
    chart = synthetic_chart(text)
    core = analyze_core(chart)
    first = arbitrate(chart, core)
    other = next(e for e in GENERATES if e not in first["elements"])
    core["yongshen"]["decision"].update(tier="supported", primary=other, alternatives=[])
    core["roles"] = None
    second = arbitrate(chart, core)
    note = second["engine"]["note"]
    assert second["engine"]["relation"] == ("different" if first["elements"] else "engine_only")
    assert note in second["counter"] and "既有決策照舊保留" in note
    for key in set(first) - {"engine", "counter"}:
        assert first[key] == second[key]
    del core["yongshen"]
    assert arbitrate(chart, core) == first


def test_difference_from_real_decision_is_explained():
    text = "戊戌 乙卯 辛丑 己亥"
    decision = analyze_core(synthetic_chart(text))["yongshen"]["decision"]
    r = read(text)
    assert decision["primary"] == r["engine"]["primary"] == "water" and r["element"] == "wood"
    assert r["engine"]["relation"] == "different"
    assert any("首選水" in x and "取木不同" in x for x in r["counter"])


def test_urgent_climate_leads_but_stays_conditional():
    r = read("甲午 己巳 甲申 己巳")
    row = next(c for c in r["conflicts"] if (c["left"], c["right"]) == ("pattern", "climate"))
    assert row["ruling"] == "climate" and "調候之急" in row["reason"]
    assert assessment(r, "pattern")["verdict"] == "yielded"
    assert assessment(r, "climate")["grade"] == "limited"


def test_rootless_day_master_overrides_wealth_or_authority():
    r = read("庚寅 壬午 癸未 甲寅")
    row = next(c for c in r["conflicts"] if (c["left"], c["right"]) == ("balance", "pattern"))
    assert row["ruling"] == "balance" and "無可用之根" in row["reason"]
    assert any("改由格局重審" in x for x in r["conditions"])


def test_equal_or_insufficient_premises_defer():
    r = read("己丑 丙子 戊戌 壬子")
    assert r["reason"] == "open_conflict"
    assert {assessment(r, k)["verdict"] for k in ("balance", "climate")} == {"disputed"}
    assert r["school_conflicts"] == analyze_schools(synthetic_chart("己丑 丙子 戊戌 壬子"))["conflicts"]
    r = read("丁巳 丙午 辛酉 辛卯")
    assert r["status"] == "deferred" and any("兩邊各有先行理由" in x for x in r["counter"])


def test_opposite_of_seasonal_need_is_never_unqualified():
    r = read("乙卯 癸未 乙卯 壬午")
    assert (r["status"], r["method"], r["element"]) == ("conditional", "balance", "fire")
    assert any("正與之相反" in x for x in r["counter"])


def test_exceptional_candidate_defers_and_names_the_existing_choice():
    r = read("壬子 癸亥 壬辰 庚申")
    assert r["reason"] == "exceptional" and r["engine"]["relation"] == "engine_only"
    assert any("首選水" in x for x in r["counter"])


@pytest.mark.parametrize("clock,longitude,reason", [
    (None, None, "hour_unknown"), (dt.time(13, 14), 0, "clock_edge")])
def test_uncertain_birth_time_defers(clock, longitude, reason):
    r = arbitrate(calculate_bazi(dt.date(2024, 2, 11), clock, "UTC", "Male", longitude=longitude))
    check_contract(r)
    assert r["status"] == "deferred"
    assert reason == r["reason"] or r["reason"] == "multiple_charts"


@pytest.mark.parametrize("flag,reason", [("ambiguous_pillars", "multiple_charts"),
                                         ("approximate_time", "time_approximate")])
def test_time_flags_defer_an_otherwise_preferred_chart(flag, reason):
    chart = synthetic_chart(RULINGS[0][0])
    chart["meta"][flag] = True
    r = arbitrate(chart)
    check_contract(r)
    assert (r["status"], r["reason"]) == ("deferred", reason)


@pytest.mark.parametrize("minutes,status,word", [
    (0, "deferred", "緊貼交節"), (15, "deferred", "緊貼交節"),
    (16, "conditional", "不超過兩小時"), (120, "conditional", "不超過兩小時"), (121, "preferred", None)])
@pytest.mark.parametrize("before_next", [False, True])
def test_distance_from_jie(minutes, status, word, before_next):
    chart = synthetic_chart(RULINGS[0][0])
    start, end = dt.datetime(2020, 3, 5), dt.datetime(2020, 4, 4)
    elapsed = dt.timedelta(minutes=minutes)
    if before_next:
        elapsed = end - start - elapsed
    middle = start + dt.timedelta(days=15)
    chart["meta"]["month_command"] = dict(
        status="known", month="辛卯", stem="乙", jie_start=start.isoformat(), next_jie=end.isoformat(),
        elapsed_seconds=int(elapsed.total_seconds()), start=(middle if before_next else start).isoformat(),
        end=(end if before_next else middle).isoformat())
    r = arbitrate(chart)
    check_contract(r)
    assert r["status"] == status
    assert word is None or any(word in x for x in r["counter"])


def test_command_and_clock_edges_prevent_an_unqualified_preference():
    chart = synthetic_chart(RULINGS[0][0])
    chart["meta"]["local_time"] = "2020-03-15 11:01"
    r = arbitrate(chart)
    assert r["status"] == "conditional" and any("時辰或換日交界" in x for x in r["counter"])
    chart["meta"]["local_time"] = "2020-03-15 10:00"
    assert arbitrate(chart)["status"] == "preferred"


def test_real_boundary_near_lichun():
    r = arbitrate(calculate_bazi(dt.date(2024, 2, 4), dt.time(16, 30), "Asia/Shanghai", "Male"))
    assert (r["status"], r["reason"]) == ("deferred", "jie_edge")
    r = arbitrate(calculate_bazi(dt.date(2024, 2, 4), dt.time(17, 50), "Asia/Shanghai", "Male"))
    assert r["status"] != "preferred" and any("不超過兩小時" in x for x in r["counter"])


def test_foreign_or_altered_inputs_are_rejected():
    chart = synthetic_chart(RULINGS[0][0])
    other = synthetic_chart(RULINGS[1][0])
    with pytest.raises(ValueError, match="does not belong"):
        arbitrate(chart, analyze_core(other))
    with pytest.raises(ValueError, match="does not match"):
        arbitrate(chart, schools=analyze_schools(other))
    with pytest.raises(ValueError, match="lacks stages"):
        arbitrate(chart, {})
