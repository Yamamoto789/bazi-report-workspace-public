"""Bilingual report templates, independent of Streamlit."""
import datetime as dt

from bazi_core import core_sections
from bazi_period import period_indices_on
from bazi_conclusion import describe, period_assessment, period_summary
from rule_engine import (CLASSICAL_MODES, analyze, classical_risk_section, dayun_details,
                         render_sections, source_appendix, source_details, strip_rule_ids)

APP_TITLE = "Bazi Report Workspace"
ELEMENTS = {
    "wood":  {"zh": "木", "en": "Wood",  "css": "var(--el-wood)"},
    "fire":  {"zh": "火", "en": "Fire",  "css": "var(--el-fire)"},
    "earth": {"zh": "土", "en": "Earth", "css": "var(--el-earth)"},
    "metal": {"zh": "金", "en": "Metal", "css": "var(--el-metal)"},
    "water": {"zh": "水", "en": "Water", "css": "var(--el-water)"},
}

ELEMENT_ORDER = ["wood", "fire", "earth", "metal", "water"]

FOCUS_QUESTIONS = {
    "career": ("哪些工作方式适合我？", "Which working styles might suit me?"),
    "cycle": ("如何理解当前大运？", "What does my current cycle mean?"),
    "elements": ("五行分布有什么特点？", "What stands out in the element counts?"),
}


def focus_reading(question, chart, findings, lang):
    """Local answers only for explicit presets. Leave free text to the practitioner."""
    zh = lang == "中文"
    topic = next((key for key, pair in FOCUS_QUESTIONS.items() if question in pair), None)
    if topic is None:
        return question, ""
    label = FOCUS_QUESTIONS[topic][0 if zh else 1]
    meta = chart["meta"]
    if meta["ambiguous_pillars"]:
        return label, ("当天有多个候选命盘，请先核对出生时段。" if zh else
                       "Several charts are possible. Check the birth time first.")
    if topic == "elements":
        counts = chart["element_counts"]
        top = max(counts.values())
        names = [ELEMENTS[k]["zh" if zh else "en"] for k in ELEMENT_ORDER if counts[k] == top]
        total = sum(counts.values())
        answer = (f"不计藏干，共 {total} 个字，{'、'.join(names)}出现最多（{top} 次）。次数不能直接判定旺衰。"
                  if zh else f"Of {total} visible stems and branches, {', '.join(names)} "
                  f"occur most often ({top}). Counts alone do not determine strength.")
        if meta["approximate_time"]:
            answer += " 时柱未计入。" if zh else " The hour pillar is excluded."
    elif topic == "cycle":
        cycle = [f for f in findings if f["code"] == "current_luck_cycle"]
        if meta["approximate_time"]:
            answer = ("时辰未知，交运日期只能估算。请参阅大运范围。" if zh else
                      "The birth hour is unknown. Check the estimated cycle range.")
        elif not cycle:
            answer = ("今天不在列出的大运范围内。" if zh else
                      "Today is outside the listed cycles.")
        else:
            answer = render_sections(cycle, lang)["guidance"]
    else:
        answer = render_sections(findings, lang)["career"].split("\n\n")[0]
        answer += (" 回想最近做得顺手的一项任务，哪些条件可以再创造？" if zh else
                   " Think of a recent task that went well. Which conditions could you recreate?")
    return label, strip_rule_ids(answer)


def _birth_time_text(client: dict, lang: str) -> str:
    if client["time_unknown"]:
        return ("时辰未知(时柱将从缺)" if lang == "中文"
                else "time unknown (hour pillar omitted)")
    return client["birth_time"].strftime("%H:%M")


def _chart_block(chart: dict | None, lang: str) -> str:
    """Deterministic chart summary lines for the report overview section."""
    zh = lang == "中文"
    if chart is None:
        return "(排盘暂不可用,请检查出生信息。)" if zh else \
            "(Chart unavailable — please check the birth details.)"
    p = chart["pillars"]
    dm = chart["day_master"]
    counts = chart["element_counts"]
    luck = chart["luck"]
    e_zh = {k: ELEMENTS[k]["zh"] for k in ELEMENT_ORDER}
    e_en = {k: ELEMENTS[k]["en"] for k in ELEMENT_ORDER}
    dy4 = luck["da_yun"][:4]
    boundary = "23:00" if chart["meta"]["sect"] == 1 else "00:00"
    clock_lines = [f"- 日柱换日：{boundary}。" if zh else f"- Day boundary: {boundary}."]
    note = chart["meta"]["time_note_zh" if zh else "time_note_en"]
    if note:
        clock_lines.append("- " + note)

    if zh:
        hour_s = p["hour"]["ganzhi"] if p["hour"] else "(时柱从缺)"
        dist = " ".join(f"{e_zh[k]}{counts[k]}" for k in ELEMENT_ORDER)
        dy_s = "、".join(f"{d['ganzhi']}(虚岁{d['start_age']})" for d in dy4)
        pol = "阳" if dm["polarity"] == "yang" else "阴"
        lines = [
            f"- 四柱:{p['year']['ganzhi']} {p['month']['ganzhi']} "
            f"{p['day']['ganzhi']} {hour_s}",
            f"- 日主:{dm['stem']}({pol}{e_zh[dm['element']]});"
            f"旬空(日柱):{''.join(chart['day_void_branches'])}",
            f"- 纳音:年 {p['year']['na_yin']} · 月 {p['month']['na_yin']} · "
            f"日 {p['day']['na_yin']}"
            + (f" · 时 {p['hour']['na_yin']}" if p["hour"] else ""),
            f"- 五行分布(不含藏干):{dist}",
            f"- 大运:{'顺行' if luck['direction'] == 'forward' else '逆行'},"
            f"{luck['start_solar_date']} 起运;前四步:{dy_s}",
            f"- 排盘口径:出生地当地时间 {chart['meta']['local_time']}"
            f"({chart['meta']['tz']});年/月柱按节气瞬时划分"
            f"(东八区 {chart['meta']['beijing_time']})。",
        ]
        if chart["meta"]["approximate_time"]:
            lines = [line for line in lines if not line.startswith(("- 大运:", "- 排盘口径:"))]
        return "\n".join(lines + clock_lines)

    hour_s = p["hour"]["ganzhi"] if p["hour"] else "(hour pillar omitted)"
    dist = ", ".join(f"{e_en[k]} {counts[k]}" for k in ELEMENT_ORDER)
    dy_s = ", ".join(f"{d['ganzhi']} (nominal age {d['start_age']})" for d in dy4)
    lines = [
        f"- Four Pillars: {p['year']['ganzhi']} {p['month']['ganzhi']} "
        f"{p['day']['ganzhi']} {hour_s}",
        f"- Day master: {dm['stem']} ({dm['polarity']} {e_en[dm['element']]}); "
        f"void branches (day decade): {''.join(chart['day_void_branches'])}",
        f"- Na Yin: year {p['year']['na_yin']} · month {p['month']['na_yin']} · "
        f"day {p['day']['na_yin']}"
        + (f" · hour {p['hour']['na_yin']}" if p["hour"] else ""),
        f"- Element distribution (hidden stems excluded): {dist}",
        f"- Luck cycles: {luck['direction']}, starting {luck['start_solar_date']}; "
        f"first four: {dy_s}",
        f"- Basis: birthplace local time {chart['meta']['local_time']} "
        f"({chart['meta']['tz']}); year/month pillars cut at exact solar-term "
        f"instants (UTC+8 {chart['meta']['beijing_time']}).",
    ]
    if chart["meta"]["approximate_time"]:
        lines = [line for line in lines if not line.startswith(("- Luck cycles:", "- Basis:"))]
    return "\n".join(lines + clock_lines)


REPORT_SECTION_TITLES = {
    "overview": ("命盘总览", "Chart Overview"),
    "key_points": ("核心要点", "Key Points"),
    "personality": ("个人性格", "Personality"),
    "wealth": ("财富", "Wealth"),
    "marriage": ("婚姻", "Marriage"),
    "family_origin": ("原生家庭", "Family of Origin"),
    "career": ("事业发展", "Career Development"),
    "children": ("后代发展", "Children & Legacy"),
    "guidance": ("实用建议", "Practical Guidance"),
    "dayun": ("大运详解", "Luck Cycle Details"),
    "classical": ("古籍峻烈白话解读", "Plain-Language Classical Risks"),
    "disclaimer": ("免责声明", "Disclaimer"),
}

_ZH_NUMS = ("一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二")

_DISCLAIMER_ZH = ("本报告基于中国传统四柱八字体系,仅供文化参考与个人反思之用,"
                  "不构成医疗、法律、财务或心理建议,亦不对健康、寿命或任何具体"
                  "未来事件作出确定性断言。请将其作为决策时的参考视角之一。")
_DISCLAIMER_EN = ("This report is based on the traditional Chinese Four Pillars "
                  "of Destiny (Bazi) framework and is provided for cultural "
                  "reference and personal reflection only. It is not medical, "
                  "legal, financial or psychological advice, and it makes no "
                  "deterministic claims about health, lifespan or specific "
                  "future events. Please treat it as one perspective among many "
                  "when making decisions.")

AUDIENCES = ("client", "internal")
DEPTHS = ("detailed",)


def effective_classical_mode(audience: str, mode: str) -> str:
    """Client delivery is always protected by the guarded reading mode."""
    if audience == "client":
        return "guarded"
    return mode if mode in CLASSICAL_MODES else "guarded"


def build_drafts(client: dict, lang: str, generated_at: str, chart: dict,
                 profiles) -> dict[tuple[str, str], str]:
    """One analysis per batch. Never reuse evidence across birth records."""
    if not chart:
        raise ValueError("A calculated chart is required / 请先完成排盘")
    as_of = dt.date.fromisoformat(generated_at[:10])
    findings = analyze(chart, as_of)
    secs = render_sections(findings, lang)
    cycles = dayun_details(chart, lang, as_of)
    return {(a, m): _render_draft(client, lang, generated_at, chart, a, m,
                                  as_of, findings, secs, cycles) for a, m in profiles}


def build_draft(client: dict, lang: str, generated_at: str,
                chart: dict | None = None, audience: str = "internal",
                depth: str = "detailed",
                classical_mode: str = "guarded") -> str:
    """Single-report compatibility entry point. All reports are detailed."""
    profile = (audience, classical_mode)
    return build_drafts(client, lang, generated_at, chart, [profile])[profile]


def _render_draft(client, lang, generated_at, chart, audience, classical_mode,
                  as_of, findings, secs, cycles):
    """Assemble one full report for an audience × classical-risk profile.

    audience: "internal" keeps rule IDs, the review note and the source
              appendix; "client" strips rule IDs, drops the appendix and
              opens with a warm greeting instead.
    classical_mode: "guarded" softens harsh source wording;
                    "unfiltered" is an internal historical-context mode.

    All content is deterministic local rendering — no LLM.
    """
    zh = lang == "中文"
    if audience not in AUDIENCES:
        raise ValueError("Unknown report audience")
    if classical_mode not in CLASSICAL_MODES:
        raise ValueError(f"unknown classical mode: {classical_mode}")
    classical_mode = effective_classical_mode(audience, classical_mode)
    name = client["name"].strip()
    place = client["birthplace"].strip() or ("未填写" if zh else "not provided")
    date_s = client["birth_date"].strftime("%Y-%m-%d")
    time_s = _birth_time_text(client, lang)
    tz = client["tz"]

    dm = next((f for f in findings if f["rule_id"] == "R-DM-01"), None)
    if dm is not None and dm.get("provisional"):
        dm_line = ("- 时辰未知，日主强弱与取用待复核。" if zh else
                   "- Birth time unknown. Review strength and preferences.")
    elif dm and dm["code"] == "day_master_review":
        dm_line = ("- 日主强弱与取用待复核。" if zh else
                   "- Day-master strength and element preferences require review.")
    elif dm is None:
        dm_line = ""
    elif zh:
        label = {"day_master_strong": "身强", "day_master_weak": "身弱",
                 "day_master_balanced": "中和"}[dm["code"]]
        ref = "(R-DM-01,分析详见后文)" if audience == "internal" else ""
        dm_line = f"- 日主强弱(简判):{label}{ref}"
    else:
        label = {"day_master_strong": "strong", "day_master_weak": "light",
                 "day_master_balanced": "balanced"}[dm["code"]]
        ref = (" (R-DM-01; details in the sections below)"
               if audience == "internal" else "")
        dm_line = f"- Day-master assessment (simplified): {label}{ref}"

    # --- header: title, meta, internal warning or client greeting ----------
    parts = []
    if zh:
        sex = "男" if client["gender"] == "Male" else "女"
        meta = [f"# 八字命理咨询报告 — {name}", "",
                f"**客户:** {name}({sex})",
                f"**出生:** {date_s} {time_s}",
                f"**出生地 / 时区:** {place} · {tz}",
                "**报告语言:** 中文",
                f"**古籍阅读模式:** {'限制器版' if classical_mode == 'guarded' else '历史语境版(内部)'}"]
        if audience == "internal":
            meta.append(f"**草稿生成:** {generated_at} · 本地模板引擎(确定性生成,未使用 AI)")
            if client.get("fact_notes", "").strip():
                meta.append(f"**事实互证备注:** {client['fact_notes'].strip()}")
            if client.get("review_notes", "").strip():
                meta.append(f"**执业者审核备注:** {client['review_notes'].strip()}")
            meta += ["", "> 执业者内部草稿——请审阅并编辑后再交付客户,切勿直接发送。"]
        else:
            meta.append(f"**编制日期:** {generated_at[:10]}")
            meta += ["", f"{name} 您好:", "",
                     "这份报告以传统四柱八字体系为框架,依据您提供的出生信息整理而成。"
                     "请以从容的心态阅读——取其有益,存乎一心。"]
        parts.append("\n".join(meta))
    else:
        sex = "male" if client["gender"] == "Male" else "female"
        meta = [f"# Bazi Consultation Report — {name}", "",
                f"**Client:** {name} ({sex})",
                f"**Born:** {date_s}, {time_s}",
                f"**Birthplace / time zone:** {place} · {tz}",
                "**Report language:** English",
                f"**Classical reading mode:** {'Limiter' if classical_mode == 'guarded' else 'Historical context (internal)'}"]
        if audience == "internal":
            meta.append(f"**Draft generated:** {generated_at} · local template "
                        "engine (deterministic, no LLM)")
            if client.get("fact_notes", "").strip():
                meta.append(f"**Fact-check notes:** {client['fact_notes'].strip()}")
            if client.get("review_notes", "").strip():
                meta.append(f"**Practitioner review notes:** {client['review_notes'].strip()}")
            meta += ["", "> Internal practitioner draft — review and edit "
                         "before delivery. Do not send as-is."]
        else:
            meta.append(f"**Prepared:** {generated_at[:10]}")
            meta += ["", f"Dear {name},", "",
                     "This report is prepared from your birth details within "
                     "the traditional Four Pillars (Bazi) framework. Please "
                     "read it at ease — take what serves you, and hold it "
                     "lightly."]
        parts.append("\n".join(meta))

    # --- complete detailed report ------------------------------------------
    overview = _chart_block(chart, lang)
    if chart and chart["meta"]["approximate_time"]:
        overview += ("\n- 以下解读及岁运仅为正午代算示例，不能确定交运日期。"
                     if zh else "\n- Readings and cycles are provisional noon estimates. The start date is uncertain.")
    if client.get("fold") is not None and not client["time_unknown"]:
        occurrence = client["fold"] + 1
        overview += (f"\n- 重复时段：第 {occurrence} 次。" if zh else
                     f"\n- Repeated local time: occurrence {occurrence}.")
    focus = client.get("consultation_focus", "").strip()
    if focus:
        focus, answer = focus_reading(focus, chart, findings, lang)
        overview += (f"\n- 本次咨询重点:{focus}" if zh
                     else f"\n- Consultation focus: {focus}")
        if answer:
            overview += ("\n- 初步解读：" if zh else "\n- Initial reading: ") + answer
    if dm_line:
        overview += "\n" + dm_line
    if dm and (audience == "internal" or dm.get("provisional")):
        overview += ("\n- 原局用神：" if zh else "\n- Natal selection · ") + describe(dm["conclusion"], lang)
    if dm and audience == "internal":
        for heading, lines in core_sections(dm["core"], lang):
            overview += f"\n\n### {heading}" + "".join("\n- " + line for line in lines)
        period, _, final = period_assessment(chart, dm["core"], period_indices_on(chart, as_of))
        heading = "报告当期岁运取用" if zh else "Period assessment at report date"
        overview += f"\n\n### {heading}" + "".join("\n- " + line for line in period_summary(period, final, lang))
    sections = [("overview", overview)]
    for key in ("personality", "wealth", "marriage", "family_origin",
                "career", "children", "guidance"):
        sections.append((key, secs[key]))
    sections.append(("dayun", cycles))
    sections.append(("classical", classical_risk_section(
        chart, findings, lang, classical_mode, as_of_year=as_of.year,
        client_safe=(audience == "client"))))
    sections.append(("disclaimer", _DISCLAIMER_ZH if zh else _DISCLAIMER_EN))

    for i, (key, body) in enumerate(sections):
        t_zh, t_en = REPORT_SECTION_TITLES[key]
        if key == "classical" and classical_mode == "guarded":
            t_zh, t_en = "内置规则与文化性提醒", "Rule-based observations"
        heading = f"## {_ZH_NUMS[i]}、{t_zh}" if zh else f"## {i + 1}. {t_en}"
        parts.append(f"{heading}\n{body}")

    # --- tail: appendix + signature (internal) or plain signature (client) --
    if audience == "internal":
        pairs = source_appendix(findings, lang)
        details = source_details(findings)
        pending = sum(1 for f in findings
                      if f.get("review_state") == "needs_practitioner_review")
        if zh:
            appendix = ("\n".join(f"- {rid} → {a}" for rid, a in pairs)
                        or "-(本次无古籍出处条目)")
            parts.append("### 附:结论出处(执业者备查)\n" + appendix + "\n\n"
                         "正文中的编号(如 R-DM-01)为本地规则引擎的规则号,"
                         f"可在工作台“结论明细”面板核对证据与出处。\n"
                         f"待执业者复核的解释性结论：{pending} 条。")
            if details:
                parts.append("### 附:来源短引文(内部复核)\n" + "\n".join(
                    f"- {d['anchor']}（{d['edition']} · {d['source_file']} "
                    f"L{d['start_line']}）\n  - {d['passage']}"
                    for d in details))
            parts.append("—\n由 " + APP_TITLE +
                         " 辅助生成;最终内容由执业者审定并负责。")
        else:
            appendix = ("\n".join(f"- {rid} → {a}" for rid, a in pairs)
                        or "- (no classical source entries this time)")
            parts.append("### Appendix: finding sources (for practitioner "
                         "review)\n" + appendix + "\n\n"
                         "IDs in the text (e.g. R-DM-01) are local rule-engine "
                         "rule numbers; evidence and sources can be checked in "
                         f"the workspace \"Findings\" panel.\n"
                         f"Interpretive findings pending practitioner review: {pending}.")
            if details:
                parts.append("### Appendix: source excerpts (internal review)\n"
                             + "\n".join(
                                 f"- {d['anchor']} ({d['edition']} · "
                                 f"{d['source_file']} L{d['start_line']})\n"
                                 f"  - {d['passage']}"
                                 for d in details))
            parts.append("—\nPrepared with " + APP_TITLE + "; final content "
                         "subject to practitioner review.")
    else:
        parts.append("—\n本报告由您的执业顾问依传统四柱体系整理。" if zh else
                     "—\nPrepared for you by your consulting "
                     "practitioner.")

    text = "\n\n".join(parts)
    if audience == "client":
        text = strip_rule_ids(text)
    return text


def verify_report(meta, lang, text):
    """Check selected, locally generated facts, never infer accuracy of prose."""
    zh = lang == "中文"
    client, chart = meta["client"], meta["chart"]
    name = client["name"].strip()
    header = f"# 八字命理咨询报告 — {name}" if zh else f"# Bazi Consultation Report — {name}"
    sex = ("男" if client["gender"] == "Male" else "女") if zh else client["gender"].lower()
    identity = f"**客户:** {name}({sex})" if zh else f"**Client:** {name} ({sex})"
    born = f"{client['birth_date']:%Y-%m-%d}"
    time = _birth_time_text(client, lang)
    when = f"**出生:** {born} {time}" if zh else f"**Born:** {born}, {time}"
    place = client["birthplace"].strip() or ("未填写" if zh else "not provided")
    where = ("**出生地 / 时区:** " if zh else "**Birthplace / time zone:** ") + f"{place} · {client['tz']}"
    lines = text.splitlines()
    problems = []
    if (not lines or lines[0] != header
            or not {identity, when, where}.issubset(lines)):
        problems.append("身份与出生资料" if zh else "Identity and birth details")
    if _chart_block(chart, lang) not in text:
        problems.append("命盘总览" if zh else "Chart overview")
    if (_DISCLAIMER_ZH if zh else _DISCLAIMER_EN) not in text:
        problems.append("免责声明" if zh else "Disclaimer")
    if meta["audience"] == "client" and any(mark in text for mark in (
            "**事实互证备注:**", "**执业者审核备注:**", "**Fact-check notes:**",
            "**Practitioner review notes:**", "Internal practitioner draft", "执业者内部草稿")):
        problems.append("内部备注" if zh else "Internal notes")
    return problems
