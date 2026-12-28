"""Synthetic natal combinations and independent boundary checks."""
import datetime as dt
from unittest.mock import patch

import pytest

import report_builder
import rule_engine as rules
from bazi_engine import calculate_bazi
from bazi_structure import natal_structure, structure_lines
from solar_clock import apparent_clock
from test_rule_engine import pillars_chart, make, by_code, TODAY


def test_conflicting_roots_stop_automatic_preference():
    c = make(dt.date(2000, 2, 16))
    findings = rules.analyze(c, TODAY)
    dm = by_code(findings, "day_master_review")
    assert dm["params"]["supporters"] == 1
    roots = dm["structure"]["roots"]
    assert [(r["role"], r["stem"], r["exact"]) for r in roots] == [
        ("year", "乙", False), ("month", "甲", True), ("day", "乙", False)]
    assert dm["review_state"] == "needs_practitioner_review"
    assert by_code(findings, "favorable_elements")["params"]["elements"] == []
    guidance = rules.render_sections(findings, "中文")["guidance"]
    assert "暂不按一般扶抑法" in guidance and "温和补益" not in guidance


def test_same_support_count_can_have_different_root_evidence():
    bare = pillars_chart("壬子", "壬子", "甲子", "庚午")
    rooted = pillars_chart("壬子", "壬子", "甲子", "庚辰")
    a, b = [rules.analyze(x, TODAY)[0] for x in (bare, rooted)]
    assert a["params"]["supporters"] == b["params"]["supporters"] == 5
    assert a["code"] == "day_master_review"
    assert b["code"] == "day_master_strong"


def test_month_exposure_exact_and_ordered_without_counting_day_stem():
    c = pillars_chart("丙午", "戊寅", "甲子", "丙寅")
    data = natal_structure(c)
    assert [(h["stem"], h["exposed_at"]) for h in data["month_qi"]] == [
        ("甲", []), ("丙", ["year", "hour"]), ("戊", ["month"])]
    assert [h["ten_god"] for h in data["candidates"]] == ["食神", "偏财"]
    assert data["peer_month"]
    assert "食神格、偏财格" in "".join(structure_lines(data, "中文"))
    assert "Eating God" in "".join(structure_lines(data, "English"))


def test_hidden_star_is_not_called_absent():
    # 辛 in 戌 is secondary and not exposed.
    c = pillars_chart("甲戌", "丙寅", "甲子", "丙寅")
    findings = rules.analyze(c, TODAY)
    hidden = next(f for f in findings if f["code"] == "category_hidden"
                  and f["params"]["category"] == "authority")
    assert hidden["params"]["hidden_at"] == [("year", "戌", "辛")]
    assert "年支戌中辛" in rules.render_sections([hidden], "中文")["personality"]
    assert "Authority stars are absent" not in str(rules.render_sections(findings, "English"))
    assert by_code(findings, "children_star_hidden")["params"]["category"] == "authority"


def test_natal_combination_requires_partner_and_does_not_assume_transformation():
    absent = pillars_chart("甲辰", "丙寅", "甲子", "辛未")
    assert rules._combination_finding(absent) is None
    present = pillars_chart("己未", "己巳", "甲子", "辛未")
    f = rules._combination_finding(present)
    assert f["params"]["positions"] == ["year", "month"]
    assert "暂不论化" in rules.render_sections([f], "中文")["guidance"]
    assert not any(t.startswith("transforms_to_") for t in f["evidence"])


@pytest.mark.parametrize("day", [dt.date(2000, 2, 4), dt.date(2000, 2, 16)])
def test_uncertain_hour_withholds_pattern(day):
    data = natal_structure(make(day, None))
    assert "暂不取格" in "".join(structure_lines(data, "中文"))
    assert "Pattern candidates" not in "".join(structure_lines(data, "English"))


def test_report_batch_reuses_analysis_but_keeps_audiences_separate():
    day = dt.date(2000, 2, 16)
    client = dict(name="Sample", gender="Male", birth_date=day, birth_time=dt.time(12),
                  time_unknown=False, birthplace="", tz="Asia/Shanghai", fact_notes="Internal only")
    profiles = [("client", "guarded"), ("internal", "guarded"), ("internal", "unfiltered")]
    c = make(day)
    with patch.object(report_builder, "analyze", wraps=rules.analyze) as analyze:
        out = report_builder.build_drafts(client, "中文", "2026-06-01", c, profiles)
        analyze.assert_called_once()
    for a, m in profiles:
        text = out[a, m]
        assert text == report_builder.build_draft(client, "中文", "2026-06-01", c, a, "detailed", m)
        assert ("Internal only" in text) == (a == "internal")
        assert ("日主通根" in text) == (a == "internal")
        assert "强弱与取用待复核" in text


def test_solar_clock_same_instant_rollover_and_longitude():
    noon = dt.datetime(2024, 2, 11, 12, tzinfo=dt.timezone.utc)
    greenwich, meta = apparent_clock(noon, 0)
    assert -15 < meta["equation_minutes"] < -13
    assert apparent_clock(noon.astimezone(dt.timezone(dt.timedelta(hours=11))), 0)[0] == greenwich
    assert apparent_clock(noon, 15)[0] - greenwich == dt.timedelta(hours=1)
    assert apparent_clock(noon.replace(hour=0), 0)[0].date() < noon.date()
    assert apparent_clock(noon.replace(month=11, day=3), 0)[1]["equation_minutes"] > 15
    for bad in (181, -181, float("nan"), True, "100"):
        with pytest.raises(ValueError):
            apparent_clock(noon, bad)


def test_solar_correction_changes_local_pillars_only():
    day, hour = dt.date(2000, 2, 4), dt.time(20, 41)
    civil = calculate_bazi(day, hour, "Asia/Shanghai", "Male")
    west = calculate_bazi(day, hour, "Asia/Shanghai", "Male", longitude=87.6)
    assert west["meta"]["solar"]["solar_time"].startswith("2000-02-04 18:")
    assert civil["pillars"]["hour"]["branch"] != west["pillars"]["hour"]["branch"]
    assert civil["meta"]["birth_term"] == west["meta"]["birth_term"]
    assert civil["luck"]["start_solar_date"] == west["luck"]["start_solar_date"]
    assert [west["pillars"][k]["ganzhi"] for k in ("year", "month")] == ["庚辰", "戊寅"]
    with pytest.raises(ValueError, match="known birth"):
        calculate_bazi(day, None, "Asia/Shanghai", "Male", longitude=87.6)


def test_solar_rollover_recalculates_day_master_and_ten_gods():
    from bazi_engine import ten_god
    c = calculate_bazi(dt.date(2024, 2, 11), dt.time(0, 10), "Asia/Shanghai", "Male",
                       longitude=120)
    assert c["meta"]["solar"]["solar_time"].startswith("2024-02-10 23:")
    prior = make(dt.date(2024, 2, 10))
    assert c["day_master"] == prior["day_master"]
    for role, p in c["pillars"].items():
        if role != "day":
            assert p["ten_god"] == ten_god(c["day_master"]["stem"], p["stem"])
    assert "近似真太阳时" in report_builder._chart_block(c, "中文")
    assert "solar time" in report_builder._chart_block(c, "English")


def test_partial_year_clips_the_month_and_day_lists_without_polluting_cache():
    from cycle_periods import days_in_cycle, months_in_cycle
    from bazi_engine import liu_yue
    c = make(dt.date(1990, 6, 15))
    first, second = c["luck"]["da_yun"][:2]
    before, after = first["liu_nian"][-1], second["liu_nian"][0]
    stem = c["day_master"]["stem"]
    left, right = months_in_cycle(before, stem), months_in_cycle(after, stem)
    i = left[-1]["index"]
    assert i == right[0]["index"]
    assert left[-1]["end"] == right[0]["start"] == second["start_date"]
    assert days_in_cycle(before, i, stem)[-1]["date"] == "2007-11-14"
    assert days_in_cycle(after, i, stem)[0]["date"] == "2007-11-15"
    assert liu_yue(2007, stem)[i]["start"] < second["start_date"]


def test_fast_terms_and_daily_sequence_against_backend():
    import bazi_engine as engine
    from lunar_python import Solar
    for year in (1600, 1900, 1990, 2000, 2026, 2100, 2200):
        table = Solar.fromYmd(year, 6, 1).getLunar().getJieQiTable()
        for name in engine._JIE_ORDER:
            assert engine._jie_moment(year, name) == engine._naive(table[name])
    for year, month in ((1999, 11), (2000, 0), (2026, 5)):
        for item in engine.liu_ri(year, month, "甲"):
            day = dt.date.fromisoformat(item["date"])
            expected = Solar.fromYmdHms(day.year, day.month, day.day, 12, 0, 0).getLunar().getEightChar()
            assert item["ganzhi"] == expected.getDay()


def test_utc_offset_applied_once_on_dst_transition():
    day = dt.date(2024, 11, 3)
    solar = [calculate_bazi(day, dt.time(1, 30), "America/New_York", "Male",
                            fold=fold, longitude=-74)["meta"]["solar"] for fold in (0, 1)]
    clocks = [dt.datetime.fromisoformat(x["solar_time"]) for x in solar]
    assert abs((clocks[1] - clocks[0]).total_seconds() - 3600) <= 2


def test_natural_year_end_keeps_li_chun_morning():
    from cycle_periods import days_in_cycle, months_in_cycle
    c = make(dt.date(1990, 6, 15))
    year = next(x for x in c["luck"]["da_yun"][0]["liu_nian"] if x["year"] == 1999)
    month = months_in_cycle(year, "辛")[-1]
    day = days_in_cycle(year, 11, "辛")[-1]
    assert (month["end"], month["end_time"]) == ("2000-02-04", "20:40")
    assert (day["date"], day["start_time"], day["end_time"]) == ("2000-02-04", "00:00", "20:40")
