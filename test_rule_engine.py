"""Rule-engine and knowledge-base tests on synthetic births and made-up texts."""

import datetime as dt

import pytest

import knowledge_base as kb
import rule_engine as rules
from bazi_engine import calculate_bazi, derive_column

TODAY = dt.date(2026, 6, 1)


def make(date, time=dt.time(12, 0), gender="Male"):
    return calculate_bazi(date, time, "Asia/Shanghai", gender)


def pillars_chart(year, month, day, hour):
    """A chart reduced to what the natal rules read, from four ganzhi."""
    c = make(dt.date(1990, 6, 15))
    c["pillars"] = {r: derive_column(gz, day[0], r) for r, gz in
                    zip(("year", "month", "day", "hour"), (year, month, day, hour))}
    c["day_master"] = {"stem": day[0], "element": c["pillars"]["day"]["stem_element"]}
    c["element_counts"] = dict.fromkeys(rules.ELEM_ZH, 0)
    for p in c["pillars"].values():
        c["element_counts"][p["stem_element"]] += 1
        c["element_counts"][p["branch_element"]] += 1
    return c


def by_code(findings, code):
    return next(f for f in findings if f["code"] == code)


@pytest.fixture(autouse=True)
def no_books(monkeypatch):
    monkeypatch.setattr(rules, "get_kb", lambda: kb.KnowledgeBase(books=[]))


def book(tmp_path, title, text, encoding="utf-8"):
    prefix, matcher = {"渊海子平": ("YHZP", kb._match_yhzp),
                       "千里命稿": ("QLMG", kb._match_qlmg)}[title]
    path = tmp_path / f"{title}.txt"
    path.write_bytes(text.encode(encoding))
    return kb.BookConfig(title, path, prefix, matcher, "前言")


# --- wording agrees with the evidence ----------------------------------------

@pytest.mark.parametrize("gz, code, in_command, zh, en", [
    # strong on support alone, born in a controlling month
    (("甲寅", "庚申", "甲寅", "乙亥"), "day_master_strong", False, "月令虽不得令", "out of season"),
    (("甲寅", "丙寅", "甲寅", "乙亥"), "day_master_strong", True, "月令得令", "in season"),
    # weak although the month supports it
    (("庚申", "庚寅", "甲申", "庚午"), "day_master_weak", True, "月令虽得令", "in season"),
    (("庚申", "庚申", "甲申", "庚午"), "day_master_weak", False, "月令不得令", "out of season"),
])
def test_season_wording_matches_month_evidence(gz, code, in_command, zh, en):
    f = rules.analyze(pillars_chart(*gz), TODAY)[0]
    assert (f["code"], f["params"]["in_command"]) == (code, in_command)
    assert zh in rules.render_sections([f], "中文")["personality"]
    assert en in rules.render_sections([f], "English")["personality"]


def test_life_theme_reads_relations_in_both_directions():
    order = ["wood", "fire", "earth", "metal", "water"]
    for gz in (("庚申", "壬子", "甲子", "庚午"), ("戊辰", "庚申", "甲戌", "戊辰"),
               ("丙午", "戊戌", "甲午", "戊辰"), ("庚申", "戊辰", "甲申", "庚午")):
        f = rules._life_theme_finding(pillars_chart(*gz))
        p = f["params"]
        gap = (order.index(p["el2"]) - order.index(p["el1"])) % 5
        assert p["relation"] == {1: "gen", 4: "gen_rev", 2: "ctrl", 3: "ctrl_rev"}[gap]
        text = rules.render_sections([f], "中文")["guidance"]
        acting, acted = ((p["el2"], p["el1"]) if p["relation"].endswith("_rev")
                         else (p["el1"], p["el2"]))
        verb = "生" if p["relation"].startswith("gen") else "制"
        assert f"{rules.ELEM_ZH[acting]}{verb}{rules.ELEM_ZH[acted]}" in text
        assert not any(t.startswith("relation_") for t in map(rules.evidence_zh, f["evidence"]))


def test_missing_element_advice_follows_the_favorable_elements():
    for date in (dt.date(1980, 1, 1) + dt.timedelta(days=37 * i) for i in range(120)):
        findings = rules.analyze(make(date), TODAY)
        wanted = by_code(findings, "favorable_elements")["params"]["elements"]
        for f in findings:
            if f["code"] != "element_missing":
                continue
            text = rules.render_sections([f], "中文")["guidance"]
            assert ("温和补益" in text) == (f["params"]["element"] in wanted)
            en = rules.render_sections([f], "English")["guidance"]
            assert ("gently reinforced" in en) == (f["params"]["element"] in wanted)


# --- unknown birth time ------------------------------------------------------

@pytest.mark.parametrize("date", [dt.date(1990, 6, 15), dt.date(2000, 2, 4)])
def test_unknown_time_findings_hold_for_every_hour_or_are_provisional(date):
    findings = rules.analyze(make(date, None), TODAY)
    known = [rules.analyze(make(date, dt.time(h, 30)), TODAY) for h in range(24)]
    codes = [{(f["rule_id"], f["code"]) for f in k} for k in known]
    for f in findings:
        if not f["provisional"]:
            assert all((f["rule_id"], f["code"]) in c for c in codes)
        else:
            assert f["strength"] == "low"
            assert f["review_state"] == "needs_practitioner_review"
    # An unseen element or star can always arrive with the hour.
    assert all(f["provisional"] for f in findings
               if f["code"] == "element_missing" or f["code"].endswith("_absent"))
    text = "\n".join(rules.render_sections(findings, "中文").values())
    assert "暂判" in text and "温和补益" not in text
    assert not any(f["provisional"] for k in known for f in k)


def test_unknown_time_lists_no_exact_luck_dates_or_risk_years():
    c = make(dt.date(1990, 6, 15), None)
    findings = rules.analyze(c, TODAY)
    luck = by_code(findings, "current_luck_cycle")
    assert "约 2017 年起" in rules.render_sections([luck], "中文")["guidance"]
    assert "2017-11-15" not in rules.dayun_details(c, "中文", TODAY)
    for lang, marker in (("中文", "不列具体年份"), ("English", "no years are listed")):
        assert marker in rules.classical_risk_section(c, findings, lang, as_of_year=2026)
    ambiguous = make(dt.date(2000, 2, 4), None)
    walkthrough = rules.dayun_details(ambiguous, "中文", TODAY)
    assert "己卯" in walkthrough and "庚辰" in walkthrough and "- **" not in walkthrough


# --- luck cycles and risk windows ----------------------------------------------

def test_current_cycle_changes_on_the_exact_date():
    c = make(dt.date(1990, 6, 15))
    start = dt.date.fromisoformat(c["luck"]["da_yun"][3]["start_date"])
    for day, i in ((start - dt.timedelta(days=1), 2), (start, 3)):
        gz = c["luck"]["da_yun"][i]["ganzhi"]
        assert by_code(rules.analyze(c, day), "current_luck_cycle")["params"]["ganzhi"] == gz
        current = [line for line in rules.dayun_details(c, "English", day).splitlines()
                   if "(current)" in line]
        assert len(current) == 1 and gz in current[0]


def test_tied_elements_are_all_named_and_none_is_scored():
    assert rules._element_extremes(
        {"wood": 3, "fire": 0, "earth": 3, "metal": 2, "water": 0}
    ) == (["wood", "earth"], ["fire", "water"])
    assert rules._element_extremes({}) == ([], [])
    c = make(dt.date(1990, 6, 15))
    c["element_counts"] = {"wood": 3, "fire": 0, "earth": 3, "metal": 2, "water": 0}
    text = rules.classical_risk_section(c, [], "中文", as_of_year=2026)
    assert "木、土气较显、火、水气较弱" in text
    assert "偏旺一端" not in text and "克泄压力" not in text


def test_change_over_year_names_the_part_its_cycle_covers():
    c = make(dt.date(1990, 6, 15))                   # 乙酉 → 丙戌 on 2027-11-15
    [w] = [w for w in rules._classical_risk_windows(c, "fire", "earth", 2026)
           if w["year"] == 2027]
    assert (w["dayun"], w["dayun_from"], w["dayun_until"]) in {
        ("乙酉", "", "2027-11-14"), ("丙戌", "2027-11-15", "")}
    text = rules.classical_risk_section(
        {**c, "element_counts": {"fire": 4, "metal": 2, "water": 2, "wood": 1, "earth": 0}},
        [], "English", as_of_year=2026)
    assert "2027-11-1" in text


def test_windows_are_not_padded_below_the_threshold(monkeypatch):
    c = make(dt.date(1990, 6, 15))
    windows = rules._classical_risk_windows(c, "fire", "earth", 2026)
    assert windows and all(w["score"] >= 3 for w in windows)
    assert len({w["year"] for w in windows}) == len(windows)
    monkeypatch.setattr(rules, "_RISK_THRESHOLD", 99)
    assert rules._classical_risk_windows(c, "fire", "earth", 2026) == []
    for lang, marker in (("中文", "没有年份达到列示门槛"), ("English", "none is listed")):
        assert marker in rules.classical_risk_section(c, [], lang, as_of_year=2026)


# --- sources -------------------------------------------------------------------

def test_rules_without_books_are_labelled_built_in():
    findings = rules.analyze(make(dt.date(1990, 6, 15)), TODAY)
    assert {r["source"] for r in rules.findings_table(findings)} == {rules.BUILTIN_SOURCE["zh"]}
    assert {r["source"] for r in rules.findings_table(findings, "en")} == {rules.BUILTIN_SOURCE["en"]}
    [(ids, label)] = rules.source_appendix(findings)
    assert "R-DM-01" in ids and all(v in label for v in rules.BUILTIN_SOURCE.values())


def test_citation_never_borrows_another_book_or_section(tmp_path, monkeypatch):
    base = kb.KnowledgeBase([book(
        tmp_path, "渊海子平", "《论食神》\n合成测试句，讲食神。\n《论财》\n合成测试句，讲财。\n")])
    monkeypatch.setattr(rules, "get_kb", lambda: base)
    assert rules._resolve_anchor("子平真诠·论食神") is None
    assert rules._resolve_anchor("渊海子平·论食神") == "《渊海子平·论食神》"
    assert base.find("论财取运") is None


def test_historical_context_needs_a_matching_passage(tmp_path, monkeypatch):
    c = make(dt.date(1990, 6, 15))
    unrelated = kb.KnowledgeBase([book(
        tmp_path, "渊海子平", "《论大运》\n合成测试句，与主题无关。\n")])
    monkeypatch.setattr(rules, "get_kb", lambda: unrelated)
    assert "内置规则" in rules.classical_risk_section(c, [], "中文", "unfiltered", 2026)

    illness_only = kb.KnowledgeBase([book(
        tmp_path, "千里命稿", "第一节 疾病\n合成测试句，火太过者宜静养。\n")])
    monkeypatch.setattr(rules, "get_kb", lambda: illness_only)
    text = rules.classical_risk_section(c, [], "中文", "unfiltered", 2026)
    assert "《千里命稿·疾病》" in text and "火气偏显" in text
    assert "土气偏弱" not in text                    # no sentence about 土
    assert "生死风险" not in text                    # 论大运 is not loaded


def test_non_utf8_books_degrade_without_crashing(tmp_path):
    text = "第一节 疾病\n合成测试句，火太过者宜静养。\n"
    gbk = kb.KnowledgeBase([book(tmp_path, "千里命稿", text, "gb18030")])
    assert gbk.anchor("疾病") == "《千里命稿·疾病》" and gbk.skipped == []

    broken = tmp_path / "broken.txt"
    broken.write_bytes(b"\xff\xfe\x00\xd8" * 9)
    cfg = kb.BookConfig("子平真诠", broken, "ZPZQ", kb._match_zpzq, "前言")
    good = book(tmp_path, "千里命稿", text)
    base = kb.KnowledgeBase([cfg, good])
    assert base.skipped == ["子平真诠"] and base.books == ["千里命稿"]

    absent = kb.BookConfig("子平真诠", tmp_path / "absent.txt", "ZPZQ", kb._match_zpzq, "前言")
    assert kb.KnowledgeBase([absent]).skipped == []
