import json

import pytest

from blind_metrics import summarize


def row(a, b, baseline="wood", schools="wood", final="wood", status="agreed", alternatives=()):
    return {"pillars": "甲子 乙丑 丙寅 丁卯", "labels": [a, b], "baseline": baseline,
            "schools": schools, "final": final, "final_status": status,
            "alternatives": list(alternatives)}


def pick(stats, *keys):
    return tuple(stats[k] for k in keys)


def test_empty_is_json_safe_with_none_ratios():
    out = summarize([])
    assert json.loads(json.dumps(out)) == out
    assert out["total"] == 0 and out["agreement"] is None
    assert all(m["coverage"] is None and m["precision"] is None for m in out["methods"].values())


def test_missing_and_disputed_are_not_scored():
    out = summarize([row(None, "wood"), row(None, None), row("wood", "fire"),
                     row("wood", "defer"), row("wood", "wood"), row("defer", "defer")])
    assert pick(out, "total", "missing", "comparable", "disputed", "consensus",
                "selected", "deferred", "agreement") == (6, 2, 4, 2, 2, 1, 1, 0.5)
    for m in out["methods"].values():
        assert pick(m, "hit", "wrong", "abstain", "both_defer", "overcall",
                    "unresolved_on_defer") == (1, 0, 0, 0, 1, 0)


def test_selected_ratios_and_unresolved():
    out = summarize([row("fire", "fire", "fire", "multiple"), row("fire", "fire", "wood", "defer"),
                     row("fire", "fire", "defer", "fire"), row("fire", "fire", "fire", "fire")])
    base, schools = out["methods"]["baseline"], out["methods"]["schools"]
    assert pick(base, "hit", "wrong", "abstain", "coverage") == (2, 1, 1, 0.75)
    assert base["precision"] == pytest.approx(2 / 3)
    assert pick(schools, "hit", "wrong", "abstain", "unresolved_on_selected",
                "coverage", "precision") == (2, 0, 2, 1, 0.5, 1.0)


@pytest.mark.parametrize("value", ["fire", "defer"])
def test_conflict_never_counts_as_hit_or_defer(value):
    out = summarize([row("fire", "fire", final=value, status="conflict"),
                     row("defer", "defer", schools="multiple", final=value, status="conflict")])
    final = out["methods"]["final"]
    assert pick(final, "hit", "wrong", "abstain", "both_defer", "overcall",
                "unresolved_on_defer") == (0, 0, 1, 0, 0, 1)
    assert final["coverage"] == 0 and final["precision"] is None
    assert out["methods"]["schools"]["unresolved_on_defer"] == 1
    assert out["vs_baseline"]["final"] == {"gained": 0, "lost": 0}


def test_deferred_matches_joint_defer():
    out = summarize([row("defer", "defer", "defer", "defer", "defer", "deferred")])
    assert all(m["both_defer"] == 1 for m in out["methods"].values())


def test_alternatives_never_count_as_first_choice():
    out = summarize([row("fire", "fire", alternatives=["fire"]),
                     row("wood", "wood", alternatives=["wood"]),
                     row("defer", "defer", alternatives=["fire"])])
    assert out["baseline_alternative_hit"] == 1
    assert pick(out["methods"]["baseline"], "hit", "wrong") == (1, 1)


def test_final_strata_and_changes_from_baseline():
    out = summarize([row("fire", "fire", final="fire", status="conditional"),
                     row("wood", "wood", final="wood", status="conflict"),
                     row("wood", "wood"), row("fire", "fire")])
    assert out["vs_baseline"]["final"] == {"gained": 1, "lost": 1}
    strata = out["final_by_status"]
    assert pick(strata["conditional"], "hit", "wrong") == (1, 0)
    assert pick(strata["agreed"], "hit", "wrong", "precision") == (1, 1, 0.5)
    for key in ("hit", "wrong", "abstain"):
        assert sum(s[key] for s in strata.values()) == out["methods"]["final"][key]


@pytest.mark.parametrize("change", [
    {"labels": ["Wood", "Wood"]}, {"labels": ["wood"]}, {"baseline": "multiple"},
    {"final": "multiple"}, {"final_status": "unknown"}, {"alternatives": ["木"]}])
def test_unknown_values_are_rejected(change):
    with pytest.raises(ValueError):
        summarize([{**row("wood", "wood"), **change}])
