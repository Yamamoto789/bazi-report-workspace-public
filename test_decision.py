"""Decision trace, cross-method conflicts and blind import on synthetic inputs."""
import datetime as dt
import io
import json
from pathlib import Path
import re

import pytest
from pypdf import PdfReader

from bazi_core import analyze_core
from bazi_decision import TIERS, WHY, decision_lines
from bazi_engine import ENGINE_VERSION, GAN, ZHI, calculate_bazi
from pdf_export import draft_to_pdf
from report_builder import build_drafts
from validate_cases import SAMPLE, FORM, blind_sheet, read_json, synthetic_chart
from validation_ui import REVIEW_FORM, evaluate_files


def read(text):
    return analyze_core(synthetic_chart(text))["yongshen"]


@pytest.mark.parametrize("gz,tier,first,reason", [
    ("庚申 甲申 乙丑 庚辰", "supported", "water", "converged"),
    ("甲子 乙亥 甲午 丁卯", "provisional", "fire", "winter_wood"),
    ("丙戌 乙未 乙巳 乙酉", "provisional", "water", "summer_wood"),
    ("辛未 丁酉 甲子 癸酉", "provisional", "water", "weak_resource"),
    ("庚申 辛酉 丁酉 庚申", "provisional", "metal", "outside"),
    ("壬子 癸亥 壬辰 庚申", "provisional", "water", "outside"),
    ("丙午 己未 甲午 丁巳", "contested", None, "outside_open"),
    ("丙午 壬子 丙午 壬子", "withheld", None, "roots"),
    ("甲子 辛酉 乙卯 庚午", "withheld", None, "phase"),
    ("壬申 庚申 乙卯 壬辰", "contested", None, "thin"),
])
def test_decision_contract(gz, tier, first, reason):
    y = read(gz)
    d = y["decision"]
    assert (d["tier"], d["primary"], d["reasons"][0]) == (tier, first, reason)
    assert d["blockers"] == y["review_reasons"]
    assert y["elements"] == ([first, *d["alternatives"]] if tier == "supported" else [])
    assert json.loads(json.dumps(y)) == y


@pytest.mark.parametrize("text,primary,alternative,why", [
    ("癸卯 庚申 庚辰 甲申", "water", "wood", "peer"),
    ("丁巳 壬子 戊戌 丙辰", "wood", "metal", "profile"),
])
def test_alternatives_have_separate_evidence(text, primary, alternative, why):
    d = read(text)["decision"]
    assert d["primary"] == primary and d["alternatives"] == [alternative]
    assert why in d["reasons"] and d["evidence"][alternative]
    assert "次选" in decision_lines(d, "中文")[0]
    assert "Alternative" in decision_lines(d, "English")[0]


@pytest.mark.parametrize("text,expected", [
    ("甲寅 戊辰 甲寅 戊辰", "fire"), ("丙午 庚申 丙午 庚申", "earth"),
    ("戊辰 壬子 戊辰 壬子", "metal"), ("庚申 甲寅 庚申 甲寅", "water"),
    ("壬子 丙午 壬子 丙午", "wood"),
])
def test_five_bridge_relationships_do_not_overrule_all_other_checks(text, expected):
    y = read(text)
    assert y["bridge"] == [expected]
    assert y["decision"]["tier"] != "supported"


def test_incomplete_charts_produce_no_decision_or_secondary_choices():
    for clock, longitude in [(None, None), (dt.time(13, 14), 0)]:
        chart = calculate_bazi(dt.date(2024, 2, 11), clock, "UTC", "Male", longitude=longitude)
        d = analyze_core(chart)["yongshen"]["decision"]
        assert d["tier"] == "withheld" and d["reasons"] == ["time"]
        assert d["primary"] is None and not d["alternatives"] and not d["evidence"]


@pytest.mark.parametrize("lang,heading,warning,forbidden", [
    ("中文", "条件性首选", "不据此补益", "温和补益"),
    ("English", "Conditional preference", "No reinforcement is advised", "gently reinforced"),
])
def test_conditional_decision_survives_real_pdf_without_authorising_supplements(lang, heading, warning, forbidden):
    day, clock = dt.date(1940, 2, 8), dt.time(2, 17)
    client = dict(name="Synthetic", gender="Male", birth_date=day, birth_time=clock,
                  time_unknown=False, birthplace="", tz="Asia/Shanghai")
    chart = calculate_bazi(day, clock, client["tz"], client["gender"])
    core = analyze_core(chart)
    assert core["yongshen"]["decision"]["tier"] == "provisional"
    assert not core["roles"]["scenarios"]
    drafts = build_drafts(client, lang, "2026-12-28", chart, [("internal","guarded"), ("client","guarded")])
    for draft in drafts.values():
        assert heading in draft and warning in draft and forbidden not in draft
        pdf = PdfReader(io.BytesIO(draft_to_pdf(draft)))
        text = "".join(page.extract_text() for page in pdf.pages)
        assert heading in text


def test_held_out_blind_form_has_no_reused_cases_or_answer_key():
    html = REVIEW_FORM.read_text(encoding="utf-8")
    charts = json.loads(re.search(r"const charts = (\[.*?\]);", html).group(1))
    old = set(SAMPLE) | {r["pillars"] for r in read_json(FORM)}
    assert len(charts) == len(set(charts) - old) == 36
    assert {t.split()[2][0] for t in charts} == set(GAN)
    for n in [1, 3]:
        assert {t.split()[n][1] for t in charts} == set(ZHI)
    assert len({(t.split()[1][1], t.split()[3][1]) for t in charts}) == 36
    assert "default-src 'none'" in html and "fetch(" not in html
    form = blind_sheet([{"pillars": p} for p in charts])
    assert all(r["decision"] is None for r in form["cases"])


def test_real_model_comparison_and_file_import():
    data = Path("docs/validation-model-24.json").read_bytes()
    r = evaluate_files([io.BytesIO(data)])
    assert r["engine_version"] == ENGINE_VERSION and r["source_kind"] == "model"
    assert r["coverage"]["compared"] == 24
    assert sum(r["summary"]["outcomes"].values()) == 24
    assert all(item["engine"]["tier"] in TIERS and set(item["engine"]["reasons"]) <= WHY.keys()
               for item in r["attention"] + r["matched"])
    assert not r["credentials_verified"] and not r["independence_verified"]
    with pytest.raises(ValueError):
        evaluate_files([io.BytesIO(data), io.BytesIO(data)])
    with pytest.raises(ValueError):
        evaluate_files([io.BytesIO(b'{"schema":"x","schema":"y"}')])
