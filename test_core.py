"""Regression cases for the three stages and their shared report contract."""
import copy
import datetime as dt
import json

import pytest

import rule_engine as rules
from bazi_core import analyze_core, core_sections
from bazi_engine import calculate_bazi, time_variants
from bazi_strength import analyze_strength
from bazi_yongshen import analyze_yongshen
from pdf_export import draft_to_pdf
from report_builder import build_drafts
from test_rule_engine import TODAY, by_code, make, pillars_chart


def natal(gz):
    return pillars_chart(*gz.split())


def test_season_is_not_a_second_vote_and_secondary_qi_is_not_a_slot():
    s = analyze_strength(natal("甲寅 丙寅 甲寅 乙亥"))
    assert s["in_season"] and s["outside_support"] == 5
    assert len(s["support"]) == 6
    seen = {(item["role"], item["part"]) for item in s["support"] + s["pressure"]}
    assert len(seen) == 7 and ("day", "stem") not in seen
    assert len(s["roots"]) == 4
    assert [(i["glyph"], i["path"]) for i in s["pressure"]] == [("丙", "output")]


def test_single_main_root_and_secondary_root_at_same_support_level():
    a = analyze_strength(natal("甲午 辛酉 甲午 戊寅"))
    b = analyze_strength(natal("甲子 辛酉 甲午 戊辰"))
    assert a["outside_support"] == b["outside_support"] == 2
    assert a["roots"][0]["rank"] == 0 < b["roots"][0]["rank"]
    assert a["status"] == "balanced" and b["status"] == "weak"


@pytest.mark.parametrize("gz, reason", [
    ("庚申 己卯 庚子 戊寅", "root_clash"),
    ("庚申 庚寅 甲申 庚午", "root_clash_check"),
    ("甲寅 甲寅 甲寅 甲寅", "one_sided"),
    ("壬子 壬子 甲子 庚午", "no_root"),
    ("甲寅 庚申 甲寅 乙亥", "contested_pattern"),
    ("壬子 甲申 甲午 戊辰", "competing_patterns"),
    ("辛未 丁酉 甲子 癸酉", "relief_pending"),
    ("辛酉 甲午 乙卯 乙酉", "control_route"),
])
def test_review_gates_keep_evidence_and_block_preferences(gz, reason):
    r = analyze_core(natal(gz))
    y = r["yongshen"]
    assert reason in y["review_reasons"] and y["status"] == "review"
    assert not y["elements"] and not y["caution"]
    if reason.startswith("root_clash"):
        assert r["strength"]["roots"] and r["strength"]["root_clashes"]


def test_agreement_is_a_candidate_and_not_every_missing_element_is_chosen():
    chart = natal("庚申 甲申 乙丑 庚辰")
    before = copy.deepcopy(chart)
    r = analyze_core(chart)
    y = r["yongshen"]
    assert r["strength"]["status"] == "weak" and y["pattern_god"] == "正官"
    assert y["balance"] == ["water", "wood"] and y["pattern_support"] == ["earth", "water"]
    assert y["status"] == "candidate" and y["elements"] == ["water"]
    assert y["caution"] == ["metal"]
    assert chart["element_counts"]["fire"] == chart["element_counts"]["water"] == 0
    assert not y["conflicts"] and not y["review_reasons"]
    assert json.loads(json.dumps(r)) == analyze_core(chart)
    assert chart == before
    findings = rules.analyze(chart, TODAY)
    missing = {f["params"]["element"]: f["params"]["supplement"]
               for f in findings if f["code"] == "element_missing"}
    # The original assessment supports water, but the four-method ruling is conditional.
    assert by_code(findings, "favorable_elements")["conclusion"]["status"] == "conditional"
    assert missing == {"water": "review", "fire": "review"}


@pytest.mark.parametrize("gz, pair, reason", [
    ("壬戌 乙巳 癸卯 乙卯", ["balance", "pattern_support"], "pattern_conflict"),
    ("丙子 己亥 庚午 丁亥", ["balance", "bridge"], "bridge_conflict"),
    ("乙酉 甲午 乙卯 乙酉", ["pattern_support", "climate"], "climate_conflict"),
])
def test_disagreement_names_the_methods_instead_of_forcing_a_winner(gz, pair, reason):
    r = analyze_core(natal(gz))
    y = r["yongshen"]
    assert pair in y["conflicts"] and reason in y["review_reasons"]
    assert y["status"] == "review" and not y["elements"]
    if y["bridge"]:
        assert y["pair"] == ["water", "fire"] and y["bridge"] == ["wood"]
        assert y["bridge_visible"] == 0
    if y.get("climate_visible"):
        assert "climate" not in y["active_methods"]


def test_climate_screen_can_narrow_a_pair_or_leave_visible_adjustment_alone():
    # Isolate selection from pattern recognition to exercise the same pattern twice.
    pattern = {"status": "candidate", "candidates": [
        {"god": "正财", "support_gods": ["食神", "伤官", "正官"]}]}
    for year, expected in [("甲寅", ["fire"]), ("丙寅", ["fire", "metal"])]:
        chart = natal(year + " 甲子 甲寅 辛亥")
        y = analyze_yongshen(chart, analyze_strength(chart), pattern)
        assert y["climate"] == ["fire"]
        assert ("climate" in y["active_methods"]) == (year == "甲寅")
        assert y["elements"] == expected


@pytest.mark.parametrize("day", [dt.date(2000, 2, 4), dt.date(2000, 2, 16)])
def test_unknown_hour_keeps_distinct_readings_without_selecting_noon(day):
    c = make(day, None)
    r = analyze_core(c)
    assert r["strength"]["status"] == "review"
    assert set(r["strength"]["possible"]) == {analyze_strength(v)["status"] for v in time_variants(c)}
    assert r["pattern"]["status"] == r["yongshen"]["status"] == "withheld"
    assert not r["pattern"]["candidates"] and not r["yongshen"]["elements"]
    for f in rules.analyze(c, TODAY):
        if f["rule_id"] in {"R-PT-01", "R-DM-01", "R-FAV-01"}:
            assert f["provisional"]


def test_solar_boundary_withholds_all_three_assessments():
    c = calculate_bazi(dt.date(2024, 2, 11), dt.time(13, 14), "UTC", "Male", longitude=0)
    assert c["meta"]["solar"]["near_boundary"]
    core = analyze_core(c)
    for key in ("strength", "pattern", "yongshen"):
        assert core[key]["review_reasons"] == ["clock_edge"]
    assert not core["pattern"]["candidates"] and not core["yongshen"]["elements"]


@pytest.mark.parametrize("lang", ["中文", "English"])
@pytest.mark.parametrize("day, hour", [(dt.date(1980, 8, 20), 8), (dt.date(1982, 5, 20), 6),
                                        (dt.date(2000, 2, 4), None)])
def test_report_and_review_panel_share_verdict_without_leaking_audit(lang, day, hour):
    birth = dt.time(hour, 32) if hour is not None else None
    chart = make(day, birth)
    client = dict(name="Sample", gender="Male", birth_date=day, birth_time=birth,
                  time_unknown=hour is None, birthplace="", tz="Asia/Shanghai")
    profiles = [("internal", "guarded"), ("client", "guarded")]
    drafts = build_drafts(client, lang, TODAY.isoformat(), chart, profiles)
    internal, public = (drafts[p] for p in profiles)
    findings = rules.analyze(chart, TODAY)
    core = findings[0]["core"]
    assert by_code(findings, "pattern_assessment")["assessment"] == core["pattern"]
    assert by_code(findings, "favorable_elements")["assessment"] == core["yongshen"]
    for title, lines in core_sections(core, lang):
        assert "### " + title in internal and title not in public
        assert all(line in internal for line in lines)
    if core["yongshen"]["status"] != "candidate":
        for text in (public, internal):
            assert not any(s in text for s in ("温和补益", "gently reinforced", "用神候选 ·", "Candidate elements ·"))
    assert "R-DM-01" not in public and "R-FAV-01" not in public
    assert draft_to_pdf(internal).startswith(b"%PDF")


def test_selection_consistency_across_synthetic_birth_times():
    """Exercise real calendar output. This measures rule consistency only."""
    states = set()
    for i in range(480):
        day = dt.date(1980, 1, 1) + dt.timedelta(days=i * 29)
        zone = ("Asia/Shanghai", "Australia/Sydney", "Europe/London")[i % 3]
        chart = calculate_bazi(day, dt.time(i % 24, 32), zone, ("Male", "Female")[i % 2])
        core = analyze_core(chart)
        y = core["yongshen"]
        states.add(y["status"])
        rank = y["decision"]
        assert rank["blockers"] == y["review_reasons"]
        assert (rank["tier"] == "supported") == (y["status"] == "candidate")
        assert bool(rank["primary"]) == (rank["tier"] in {"supported", "provisional"})
        assert rank["primary"] not in rank["alternatives"]
        if rank["tier"] == "supported":
            assert y["elements"] == [rank["primary"], *rank["alternatives"]]
        else:
            assert not core["roles"]["scenarios"] and not y["caution"]
        for lang in ("中文", "English"):
            assert all(lines for _, lines in core_sections(core, lang))
        decision = core["pattern"]["decision"]
        peer = core["peer"]
        if y.get("selection") == "peer":
            assert decision["status"] == "withheld" and peer["god"]
            assert decision["reasons"] == ["special_month"]
            assert y["pattern_support"] == peer["elements"]
        elif decision["status"] in {"blocked", "unresolved", "withheld"}:
            assert y["status"] != "candidate" and not y["pattern_support"]
        if core["exceptional"]["status"] != "inactive":
            assert not y["elements"] and not core["roles"]["scenarios"]
        if y["status"] == "candidate":
            if y["selection"] == "peer":
                assert peer["status"] == "candidate" and peer["god"] == y["pattern_god"]
            else:
                assert decision["status"] in {"single", "preferred"}
                assert y["pattern_god"] == decision["god"]
            common = set(y["balance"]) & set(y["pattern_support"])
            for key in ("bridge", "climate"):
                if y[key] and not y[key + "_visible"]:
                    common &= set(y[key])
            assert common and common == set(y["elements"])
            assert not y["conflicts"] and not y["review_reasons"]
            assert not common.intersection(y["caution"])
        else:
            assert y["review_reasons"] and not y["elements"]
    assert states == {"review", "candidate"}
