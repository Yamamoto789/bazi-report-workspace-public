"""Bilingual Streamlit workspace for chart calculation, draft review and export."""

from __future__ import annotations

import datetime as dt
import uuid
import html
from urllib.parse import urlsplit

import ai_edit
import birthplace

import streamlit as st

from bazi_engine import (TEN_GOD_EN, branch_relations, calculate_bazi,
                         current_luck_index, flow_year, local_time_status, derive_column, stem_relations)
from knowledge_base import get_kb
from llm_provider import TASK_CODES, load_provider, user_prompt
from pdf_export import draft_to_pdf
from report_renderer import draft_to_html_document, draft_to_html_fragment
from rule_engine import CLASSICAL_MODES, analyze, findings_table
from bazi_core import core_sections
from bazi_period import period_indices_on
from bazi_transform import transform_lines
from bazi_conclusion import describe, period_assessment, period_summary
from cycle_periods import months_in_cycle, days_in_cycle
from report_builder import (APP_TITLE, AUDIENCES, ELEMENTS, ELEMENT_ORDER, build_drafts,
                            effective_classical_mode, verify_report, FOCUS_QUESTIONS, focus_reading)
import report_workflow as workflow
import lunar_input

try:
    import zoneinfo

    TZ_OPTIONS = sorted(zoneinfo.available_timezones())
except Exception:  # pragma: no cover — minimal fallback if tzdata is missing
    TZ_OPTIONS = [
        "Asia/Shanghai", "Asia/Hong_Kong", "Asia/Taipei", "Asia/Singapore",
        "Asia/Kuala_Lumpur", "Asia/Tokyo", "Asia/Seoul", "Asia/Bangkok",
        "Australia/Sydney", "Europe/London", "Europe/Paris", "Europe/Berlin",
        "America/New_York", "America/Chicago", "America/Denver",
        "America/Los_Angeles", "America/Vancouver", "America/Toronto", "UTC",
    ]

DEFAULT_TZ = "Asia/Shanghai"


# ---------------------------------------------------------------------------
# LLM provider (Phase 4) — configured via .env; Null provider when absent
# ---------------------------------------------------------------------------

LLM = load_provider()


# ---------------------------------------------------------------------------
# UI translations (interface language; report language is separate)
# ---------------------------------------------------------------------------

STR = {
    "zh": {
        "ui_lang_label": "界面语言 · UI Language",
        "brand_html": '<span class="zh">八字</span>报告工作台',
        "subtitle": "执业者版 · 内容可追溯与安全交付",
        "client_info_header": "客户信息",
        "client_info_caption": "本次会话临时保存，刷新可能丢失。仅点击并授权 AI 时外送预览内容。",
        "name_label": "客户姓名 *",
        "name_placeholder": "例:陈伟 / Chen Wei",
        "sex_label": "性别(排盘约定)",
        "sex_help": "用于确定大运顺逆。",
        "sex_male": "男",
        "sex_female": "女",
        "birth_date_label": "出生日期",
        "time_unknown_label": "出生时辰未知",
        "time_unknown_help": "命盘将省略时柱。",
        "birth_time_label": "出生时间(当地)",
        "birthplace_label": "出生地",
        "birthplace_placeholder": "城市, 国家——例:广州, 中国",
        "tz_label": "时区",
        "tz_help": "按出生地钟表时间输入。交节按固定 UTC+8 比较。",
        "report_draft_header": "报告草稿",
        "report_lang_label": "报告语言",
        "audience_label": "受众",
        "audience_opts": {"internal": "内部版", "client": "客户版"},
        "audience_help": "内部版含规则编号与出处附录;客户版去除编号、以致辞开篇,适合直接交付。",
        "depth_opts": {"detailed": "详批版"},
        "classical_mode_label": "古籍阅读模式",
        "classical_mode_opts": {"guarded": "限制器版", "unfiltered": "历史语境版(仅内部)"},
        "classical_mode_help": "限制器版适用于客户交付;历史语境版保留古籍判断强度,仅供内部研究与复核,客户版会自动回到限制器版。",
        "mode_locked_caption": "客户版已锁定为限制器版;历史语境版仅可生成内部草稿。",
        "consult_focus_label": "本次咨询重点(可选)",
        "consult_focus_help": "帮助执业者在报告中保留客户当前关注方向,不改变排盘计算。",
        "fact_notes_label": "事实互证备注(内部)",
        "fact_notes_help": "记录客户已确认、待核实或不采用的现实信息,仅保留在内部工作流。",
        "review_notes_label": "执业者审核备注(内部)",
        "review_notes_help": "审批前记录需要复核的结论、措辞或客户事实。",
        "generate_btn": "生成客户报告",
        "matrix_btn": "🧩 生成安全版本矩阵(3 版)",
        "toast_matrix": "版本矩阵已生成:3 个安全详批版本已存入“版本与导出”,当前选中版本已载入编辑器。",
        "name_warning": "请先填写客户姓名。",
        "sidebar_caption": "本地确定性模板——离线、可复现、不调用 LLM。",
        "chip1_on": "1 · 客户信息", "chip1_off": "1 · 待填客户信息",
        "chip2_on": "2 · 草稿已生成", "chip2_off": "2 · 尚无草稿",
        "chip3_approved": "3 · 已审批", "chip3_pending": "3 · 待审批",
        "chip3_edited": "3 · 已修改——需重审",
        "tab_chart": "🀄 八字命盘",
        "tab_editor": "📝 报告编辑器",
        "tab_export": "🗂️ 版本与导出",
        "empty_client_info": "请在左侧边栏输入客户信息。手机上可点击左上角 » 箭头展开侧栏。",
        "planned_caption": "流月及流日按 UTC+8 显示。换日时刻与经度校正见侧栏排盘设置。",
        "nayin_label": "纳音",
        "void_short": "空",
        "hour_unknown_card": "时辰未知<br>时柱从缺",
        "element_dist": "五行分布(天干 + 地支主气,不含藏干)",
        "dayun_title": "大运",
        "qiyun_caption": "{dir} · {date} 起运(出生后 {y} 年 {m} 个月 {d} 天)",
        "dir_forward": "顺行",
        "dir_reverse": "逆行",
        "sui": "岁",
        "view_table": "表格视图",
        "view_cards": "卡片视图",
        "sec_chart": "四柱命盘", "sec_chart_meta": "旬空以各柱本旬计",
        "sec_wuxing": "五行气象",
        "daymark": "命主 · 元",
        "subj_dm": "日主", "subj_local": "当地钟表时间", "subj_term": "出生节气",
        "subj_place": "出生地", "subj_after": "后 {d} 天 {h} 时",
        "polarity_yang": "阳", "polarity_yin": "阴",
        "row_tengod": "主星", "row_stem": "天干", "row_branch": "地支",
        "row_hidden": "藏干", "row_nayin": "纳音", "row_void": "空亡",
        "row_stage_day": "地势", "row_stage_self": "自坐", "row_shensha": "神煞",
        "col_dayun": "大运", "col_liunian": "流年",
        "col_liuyue": "流月", "col_liuri": "流日",
        "sec_liu": "流年 · 流月 · 流日",
        "liu_empty": "请先在上方点选一步大运,再逐级下钻流年 → 流月 → 流日。",
        "liuyue_hint": "点选流月查看流日;选中即作为柱卡并入上方四柱。",
        "liuri_hint": "点选流日并入上方四柱(真实日柱)。",
        "rel_natal_stem": "本命 · 天干", "rel_natal_branch": "本命 · 地支",
        "rel_luck_stem": "运势 · 天干", "rel_luck_branch": "运势 · 地支",
        "rel_none": "无",
        "stage_note": "地势=日主在各支的十二长生;自坐=柱干在本支的十二长生;"
                      "空亡行按各柱自身旬空，支旁标记按命主日柱旬空。",
        "shensha_note": "神煞为精选古法子集(天乙/天德/月德/文昌/禄神/羊刃/将星/华盖/"
                        "驿马/桃花/孤辰/寡宿),口径见引擎文档。",
        "prosperity_label": "旺相休囚死(按月令)",
        "dayun_hint": "点选一步大运下方展开流年;选中即作为柱卡并入上方四柱,再点一次取消。",
        "liunian_hint": "点选流年查看流月;选中即作为柱卡并入上方四柱。",
        "engine_caption": "确定性排盘 · {engine} · {backend} · 年/月柱按节气瞬时(换算东八区 {bj})划分,"
                          "日/时柱按所选口径计算。",
        "chart_error": "排盘失败:{err}",
        "card_client": "客户", "card_sex": "性别", "card_born": "出生",
        "card_birthplace": "出生地", "card_tz": "时区", "card_report_lang": "报告语言",
        "time_unknown_short": "未知",
        "editor_empty": "尚无草稿。请在侧栏填写客户信息、选择报告语言,然后点击**生成客户报告**。",
        "meta_caption": "语言:**{lang}** · 生成:{at}",
        "editor_label": "报告草稿(可编辑)",
        "preview_label": "成品预览",
        "source_editor_label": "编辑报告文字",
        "count_caption": "{chars} 字符 · {words} 词",
        "save_version_btn": "💾 保存版本",
        "approve_btn": "✅ 审批报告",
        "revoke_btn": "↩️ 撤销审批",
        "approved_msg": "已审批——导出已在下一个标签页解锁。",
        "edited_msg": "审批后内容已被修改——请重新审阅并审批。",
        "approval_caption": "审批表示您已审阅内容,并对交付前的报告负责。",
        "ai_expander": "🤖 AI 辅助(可选)",
        "ai_task_label": "任务",
        "ai_task_labels": {"rewrite": "改写(语气与流畅度)", "expand": "扩写薄弱章节",
                           "translate": "翻译 中 ⇄ 英", "summarize": "生成客户摘要"},
        "ai_instructions_label": "补充指示(可选)",
        "ai_run_btn": "用 AI 运行",
        "ai_running": "正在调用 AI……",
        "ai_result_caption": "AI 结果预览——请审阅后再应用;应用将替换当前草稿并重置审批。",
        "ai_apply": "应用到草稿",
        "ai_discard": "放弃",
        "ai_ready_caption": "提供方:`{provider}` · AI 仅辅助文字,不参与排盘;输出交付前必须经您审阅。",
        "ai_caption": "提供方:`{provider}`(未配置)。在 `.env` 中设置 OPENAI_API_KEY "
                      "即可启用 OpenAI 兼容的文字辅助(参见 `.env.example`);"
                      "AI 输出交付前必须经您审阅,且永不用于排盘计算。",
        "toast_ai_applied": "已应用 AI 结果(审批已重置)。",
        "findings_expander": "🔎 结论明细(规则 · 强度 · 证据 · 出处)",
        "findings_caption": "本地规则引擎生成;报告正文中的编号(如 R-DM-01)可在此核对。",
        "th_rule": "规则", "th_finding": "结论", "th_strength": "强度",
        "th_evidence": "命盘证据", "th_source": "出处", "th_excerpt": "出处短引",
        "th_review": "复核状态",
        "strength_high": "高", "strength_medium": "中", "strength_low": "低",
        "dl_pdf": "⬇️ PDF (.pdf)",
        "pdf_error": "PDF 生成失败:{err}",
        "versions_header": "已保存版本",
        "versions_empty": "尚未保存版本——请在报告编辑器中使用**保存版本**。",
        "badge_approved": "✅ 已审批", "badge_draft": "📝 草稿",
        "restore_btn": "恢复到编辑器", "delete_btn": "删除",
        "export_header": "导出",
        "export_no_draft": "请先生成草稿。",
        "export_locked": "导出将在报告编辑器中审批通过后解锁,以防未审阅的草稿流向客户。",
        "dl_html": "⬇️ 精美网页 (.html)", "dl_txt": "⬇️ 纯文本 (.txt)",
        "pdf_btn": "📄 PDF(待审批)",
        "pdf_help": "PDF 导出将在报告审批通过后可用。",
        "footer": "工作流:客户信息 → 确定性排盘→ 本地规则草稿→ "
                  "执业者编辑与审批 → 导出。最终报告由执业者负责;系统不会自动外发任何内容。",
        "toast_generated": "草稿已生成({lang})——请打开“报告编辑器”标签页。",
        "toast_approved": "报告已审批——导出已解锁。",
        "toast_revoked": "已撤销审批。",
        "toast_saved": "已保存版本 v{n}。",
        "toast_restored": "已将 v{n} 恢复到编辑器(审批已重置)。",
        "toast_deleted": "已删除 v{n}。",
    },
    "en": {
        "ui_lang_label": "界面语言 · UI Language",
        "brand_html": f'<span class="zh">八字</span>{APP_TITLE}',
        "subtitle": "Practitioner Edition · traceable, safe delivery",
        "client_info_header": "Client Information",
        "client_info_caption": "Session only. Refresh may clear data. AI sends the reviewed content on request.",
        "name_label": "Client name *",
        "name_placeholder": "e.g. Chen Wei / 陈伟",
        "sex_label": "Sex (chart convention)",
        "sex_help": "Determines the luck-cycle direction.",
        "sex_male": "Male",
        "sex_female": "Female",
        "birth_date_label": "Birth date",
        "time_unknown_label": "Birth time unknown",
        "time_unknown_help": "The hour pillar will be omitted from the chart.",
        "birth_time_label": "Birth time (local)",
        "birthplace_label": "Birthplace",
        "birthplace_placeholder": "City, Country — e.g. Guangzhou, China",
        "tz_label": "Time zone",
        "tz_help": "Enter local civil time. Solar terms use fixed UTC+8.",
        "report_draft_header": "Report Draft",
        "report_lang_label": "Report language",
        "audience_label": "Audience",
        "audience_opts": {"internal": "Internal", "client": "Client"},
        "audience_help": "Internal keeps rule IDs and the source appendix; "
                         "Client strips IDs and opens with a greeting, ready "
                         "for delivery.",
        "depth_opts": {"detailed": "Detailed"},
        "classical_mode_label": "Classical reading mode",
        "classical_mode_opts": {"guarded": "Limiter", "unfiltered": "Historical context (internal only)"},
        "classical_mode_help": "Limiter is for client delivery; Historical context keeps the severity of the classical material for internal research and review. Client reports automatically use Limiter.",
        "mode_locked_caption": "Client reports are locked to Limiter; Historical context is internal-only.",
        "consult_focus_label": "Consultation focus (optional)",
        "consult_focus_help": "Keeps the client's current question visible without changing chart calculation.",
        "fact_notes_label": "Fact-check notes (internal)",
        "fact_notes_help": "Record confirmed, pending or rejected real-world facts; kept in the internal workflow.",
        "review_notes_label": "Practitioner review notes (internal)",
        "review_notes_help": "Record findings, wording or client facts to verify before approval.",
        "generate_btn": "Generate Client Report",
        "matrix_btn": "🧩 Generate safe matrix (3 versions)",
        "toast_matrix": "Matrix generated: 3 safe detailed versions saved to Versions & "
                         "Export; the selected profile is now in the editor.",
        "name_warning": "Please enter the client's name first.",
        "sidebar_caption": "Deterministic local templates — offline, repeatable, no LLM call.",
        "chip1_on": "1 · Client info", "chip1_off": "1 · Client info needed",
        "chip2_on": "2 · Draft generated", "chip2_off": "2 · No draft yet",
        "chip3_approved": "3 · Approved", "chip3_pending": "3 · Approval pending",
        "chip3_edited": "3 · Edited — re-approve",
        "tab_chart": "🀄 Bazi Chart",
        "tab_editor": "📝 Report Editor",
        "tab_export": "🗂️ Versions & Export",
        "empty_client_info": "Enter the client's details in the left sidebar to begin. "
                             "On a phone, open the sidebar with the » arrow at the top left.",
        "planned_caption": "Months and days use UTC+8. See chart settings for birth clock options.",
        "nayin_label": "Na Yin",
        "void_short": "Void",
        "hour_unknown_card": "Birth time unknown<br>hour pillar omitted",
        "element_dist": "Element distribution (stems + branch main qi; hidden stems excluded)",
        "dayun_title": "Luck Cycles 大运",
        "qiyun_caption": "{dir} · cycles begin {date} ({y}y {m}m {d}d after birth)",
        "dir_forward": "Forward",
        "dir_reverse": "Reverse",
        "sui": "",
        "view_table": "Table view",
        "view_cards": "Card view",
        "sec_chart": "Four Pillars 四柱", "sec_chart_meta": "void by each pillar's own decade",
        "sec_wuxing": "Five Elements 五行",
        "daymark": "Day Master",
        "subj_dm": "Day master", "subj_local": "Local civil time",
        "subj_term": "Birth term", "subj_place": "Birthplace",
        "subj_after": "+{d}d {h}h", "polarity_yang": "yang", "polarity_yin": "yin",
        "row_tengod": "Ten God 主星", "row_stem": "Stem 天干",
        "row_branch": "Branch 地支", "row_hidden": "Hidden 藏干",
        "row_nayin": "Na Yin 纳音", "row_void": "Void 空亡",
        "row_stage_day": "Stage 地势", "row_stage_self": "Self 自坐",
        "row_shensha": "Stars 神煞",
        "col_dayun": "Luck 大运", "col_liunian": "Year 流年",
        "col_liuyue": "Month 流月", "col_liuri": "Day 流日",
        "sec_liu": "Annual · Monthly · Daily 流",
        "liu_empty": "Pick a luck cycle above first, then drill down "
                     "year → month → day.",
        "liuyue_hint": "Pick a month to see its days; the pick joins the four "
                       "pillars above as a card.",
        "liuri_hint": "Pick a day to join the four pillars above (a real day pillar).",
        "rel_natal_stem": "Natal · Stems", "rel_natal_branch": "Natal · Branches",
        "rel_luck_stem": "Luck · Stems", "rel_luck_branch": "Luck · Branches",
        "rel_none": "none",
        "stage_note": "Stage 地势 = day master's growth stage on each branch; "
                      "Self 自坐 = each pillar stem's stage on its own branch; "
                      "Void pairs use each pillar’s decade. Branch badges use the natal day’s void pair.",
        "shensha_note": "Stars 神煞 are a curated classical subset (天乙/天德/月德/"
                        "文昌/禄神/羊刃/将星/华盖/驿马/桃花/孤辰/寡宿); see the "
                        "engine docs for conventions.",
        "prosperity_label": "Seasonal states 旺相休囚死 (by month branch)",
        "dayun_hint": "Pick a luck cycle to reveal its years below; the pick joins "
                      "the four pillars above as a card — click again to clear.",
        "liunian_hint": "Pick a year to see its months; the pick joins the four "
                        "pillars above as a card.",
        "engine_caption": "Deterministic chart · {engine} · {backend} · year/month pillars cut "
                          "at exact solar-term instants (converted to UTC+8: {bj}); day/hour "
                          "pillars use the selected birth clock.",
        "chart_error": "Chart calculation failed: {err}",
        "card_client": "Client", "card_sex": "Sex", "card_born": "Born",
        "card_birthplace": "Birthplace", "card_tz": "Time zone",
        "card_report_lang": "Report language",
        "time_unknown_short": "Unknown",
        "editor_empty": "No draft yet. Fill in the client details in the sidebar, choose a "
                        "report language, then click **Generate Client Report**.",
        "meta_caption": "Language: **{lang}** · Generated: {at}",
        "editor_label": "Report draft (editable)",
        "preview_label": "Designed preview",
        "source_editor_label": "Edit report text",
        "count_caption": "{chars} characters · {words} words",
        "save_version_btn": "💾 Save version",
        "approve_btn": "✅ Approve report",
        "revoke_btn": "↩️ Revoke approval",
        "approved_msg": "Approved — exports are unlocked in the next tab.",
        "edited_msg": "Edited since approval — please review and approve again.",
        "approval_caption": "Approval confirms you reviewed the content and take "
                            "responsibility for it before delivery.",
        "ai_expander": "🤖 AI assistance (optional)",
        "ai_task_label": "Task",
        "ai_task_labels": {"rewrite": "Rewrite (tone & flow)",
                           "expand": "Expand thin sections",
                           "translate": "Translate 中 ⇄ EN",
                           "summarize": "Summarize for client"},
        "ai_instructions_label": "Extra instructions (optional)",
        "ai_run_btn": "Run with AI",
        "ai_running": "Calling the AI…",
        "ai_result_caption": "AI preview — review before applying; applying replaces "
                             "the draft and resets approval.",
        "ai_apply": "Apply to draft",
        "ai_discard": "Discard",
        "ai_ready_caption": "Provider: `{provider}` · The AI only assists with text, "
                            "never chart calculation; review its output before delivery.",
        "ai_caption": "Provider: `{provider}` (not configured). Set OPENAI_API_KEY in "
                      "`.env` to enable OpenAI-compatible text assistance (see "
                      "`.env.example`); AI output always requires your review and is "
                      "never used to calculate the chart.",
        "toast_ai_applied": "AI result applied (approval reset).",
        "findings_expander": "🔎 Findings (rule · strength · evidence · source)",
        "findings_caption": "Generated by the local rule engine; the IDs cited in the "
                            "report (e.g. R-DM-01) can be checked here.",
        "th_rule": "Rule", "th_finding": "Finding", "th_strength": "Strength",
        "th_evidence": "Chart evidence", "th_source": "Source", "th_excerpt": "Excerpt",
        "th_review": "Review",
        "strength_high": "High", "strength_medium": "Medium", "strength_low": "Low",
        "dl_pdf": "⬇️ PDF (.pdf)",
        "pdf_error": "PDF generation failed: {err}",
        "versions_header": "Saved versions",
        "versions_empty": "No versions saved yet — use **Save version** in the Report Editor.",
        "badge_approved": "✅ approved", "badge_draft": "📝 draft",
        "restore_btn": "Restore to editor", "delete_btn": "Delete",
        "export_header": "Export",
        "export_no_draft": "Generate a draft first.",
        "export_locked": "Exports unlock after you approve the report in the Report Editor "
                         "tab. This keeps unreviewed drafts from reaching clients.",
        "dl_html": "⬇️ Designed webpage (.html)", "dl_txt": "⬇️ Plain text (.txt)",
        "pdf_btn": "📄 PDF (pending approval)",
        "pdf_help": "PDF export unlocks after the report is approved.",
        "footer": "Workflow: client details → deterministic chart → local "
                  "rule-based draft → practitioner edit & approval → export. The "
                  "practitioner owns the final report; nothing is sent anywhere automatically.",
        "toast_generated": "Draft generated in {lang}. Open the Report Editor tab.",
        "toast_approved": "Report approved — exports unlocked.",
        "toast_revoked": "Approval revoked.",
        "toast_saved": "Saved version v{n}.",
        "toast_restored": "Restored v{n} into the editor (approval reset).",
        "toast_deleted": "Deleted v{n}.",
    },
}


def _ui_code() -> str:
    return "zh" if st.session_state.get("ui_lang", "中文") == "中文" else "en"


def _t() -> dict:
    return STR[_ui_code()]


# ---------------------------------------------------------------------------
# Five-element reference data
# ---------------------------------------------------------------------------

STEMS = {
    "甲": ("Jiǎ", "wood"), "乙": ("Yǐ", "wood"),
    "丙": ("Bǐng", "fire"), "丁": ("Dīng", "fire"),
    "戊": ("Wù", "earth"), "己": ("Jǐ", "earth"),
    "庚": ("Gēng", "metal"), "辛": ("Xīn", "metal"),
    "壬": ("Rén", "water"), "癸": ("Guǐ", "water"),
}

BRANCHES = {
    "子": ("Zǐ", "water"), "丑": ("Chǒu", "earth"), "寅": ("Yín", "wood"),
    "卯": ("Mǎo", "wood"), "辰": ("Chén", "earth"), "巳": ("Sì", "fire"),
    "午": ("Wǔ", "fire"), "未": ("Wèi", "earth"), "申": ("Shēn", "metal"),
    "酉": ("Yǒu", "metal"), "戌": ("Xū", "earth"), "亥": ("Hài", "water"),
}

PILLAR_ROLES = {"year": ("Year", "年柱"), "month": ("Month", "月柱"),
                "day": ("Day", "日柱"), "hour": ("Hour", "时柱")}

def tg_label(ten_god_zh: str) -> str:
    """Bilingual Ten God label, e.g. '比肩 · Friend'."""
    return f"{ten_god_zh} · {TEN_GOD_EN.get(ten_god_zh, ten_god_zh)}"


def compute_chart(client: dict) -> tuple[dict | None, str | None]:
    """Run the deterministic engine for the current sidebar inputs."""
    if client["birth_date"] is None:
        return None, _birth_date()[1]
    try:
        key = (client["birth_date"], client["birth_time"], client["time_unknown"],
               client["tz"], client["gender"], client["fold"], client["sect"], client["longitude"])
        cache = st.session_state.get("chart_cache")
        if cache and cache[0] == key:
            return cache[1], None
        chart = calculate_bazi(
            client["birth_date"],
            None if client["time_unknown"] else client["birth_time"],
            client["tz"],
            client["gender"], sect=client["sect"], fold=client["fold"], longitude=client["longitude"],
        )
        st.session_state.chart_cache = (key, chart)
        return chart, None
    except Exception as exc:  # surfaced in the UI; engine is deterministic
        return None, str(exc)


# ---------------------------------------------------------------------------
# Session state + callbacks
# ---------------------------------------------------------------------------

_STATE_DEFAULTS = {
    "case_id": uuid.uuid4().hex,
    "last_name": "",
    "draft_text": "",
    "draft_lang": "English",
    "draft_meta": None,      # dict: client snapshot + generated_at
    "approved_hash": None,   # hash of the entire approved snapshot
    "versions": [],          # list of dicts: saved_at, lang, text, approved
    "ui_lang": "中文",
    "ai_result": None,       # pending AI output awaiting review
    "review_notes": "",      # practitioner-only review context
}

for _k, _v in _STATE_DEFAULTS.items():
    st.session_state.setdefault(_k, _v)


def tr(zh: str, en: str) -> str:
    return zh if _ui_code() == "zh" else en


def _lunar_date() -> tuple[dt.date | None, str | None]:
    """Convert the lunar fields. Return (date, None) or (None, localized error)."""
    s = st.session_state
    try:
        day = lunar_input.to_solar(s.client_lunar_year, s.client_lunar_month,
                                   s.client_lunar_day, s.client_lunar_leap)
    except lunar_input.LunarDateError as exc:
        return None, tr(exc.zh, exc.en)
    if day > dt.date.today():
        return None, tr(f"换算公历 {day} 晚于今天", f"The Gregorian date {day} is in the future")
    return day, None


def _birth_date() -> tuple[dt.date | None, str | None]:
    """Gregorian birth date in force. An invalid lunar entry never falls back to an older date."""
    s = st.session_state
    if s.get("client_calendar") == "lunar":
        return _lunar_date()
    return s.get("client_birth_date", dt.date(1990, 6, 15)), None


def _fill_lunar(day: dt.date) -> None:
    s = st.session_state
    (s.client_lunar_year, s.client_lunar_month,
     s.client_lunar_day, s.client_lunar_leap) = lunar_input.from_solar(day)


def _current_client() -> dict:
    s = st.session_state
    return {
        "case_id": s.case_id,
        "name": s.get("client_name", ""),
        "gender": s.get("client_gender", "Male"),
        "birth_date": _birth_date()[0],
        "birth_time": s.get("client_birth_time", dt.time(12, 0)),
        "time_unknown": s.get("client_time_unknown", False),
        "birthplace": s.get("client_birthplace", ""),
        "tz": s.get("client_tz", DEFAULT_TZ),
        "fold": s.get("client_fold"),
        "sect": s.get("client_sect", 2),
        "longitude": None if s.get("client_time_unknown") else s.get("client_longitude"),
        "consultation_focus": s.get("consultation_focus", ""),
        "fact_notes": s.get("fact_notes", ""),
        "review_notes": s.get("review_notes", ""),
    }


def _profile():
    s = st.session_state
    audience = s.get("report_audience", "client")
    return (s.get("report_lang", "中文"), audience,
            effective_classical_mode(audience, s.get("classical_mode", "guarded")))


def _matches():
    return workflow.matches(st.session_state, _current_client(), *_profile())


def _can_approve():
    s = st.session_state
    if not (_matches() and s.draft_text.strip()):
        return False
    if verify_report(s.draft_meta, s.draft_lang, s.draft_text):
        return False
    meta = s.draft_meta["chart"]["meta"]
    return (not meta.get("ambiguous_pillars") or s.get("confirmed_time", False))


def _is_approved():
    s = st.session_state
    return bool(s.approved_hash and _can_approve() and s.approved_hash == workflow.fingerprint(s))


def _reset_context():
    s = st.session_state
    workflow.invalidate(s)
    for key in ("sel_dayun_idx", "sel_liunian_idx", "sel_liuyue_idx", "sel_liuri_idx",
                "ai_instructions", "ai_task"):
        s.pop(key, None)


def cb_name_change():
    s = st.session_state
    if s.last_name and s.last_name != s.client_name:
        workflow.preserve_edits(s)
        s.case_id = uuid.uuid4().hex
        for key in ("fact_notes", "review_notes", "consultation_focus"):
            s[key] = ""
        _reset_context()
    s.last_name = s.client_name


def _clear_city_search():
    s = st.session_state
    for key in ("client_city_query", "client_city_choice", "client_selected_city"):
        s.pop(key, None)


def _select_city(options):
    s = st.session_state
    city = options.get(s.client_city_choice)
    if city:
        s.client_selected_city = city
        s.client_birthplace = city.label
        s.client_tz = city.zone
        # Do not apply solar time silently, or reuse another place's longitude.
        s.client_longitude = None
        s.client_city_query = ""
        s.client_city_choice = None


def _manual_place():
    s = st.session_state
    if s.pop("client_selected_city", None):
        s.client_longitude = None


def _birthplace_fields(T):
    s = st.session_state
    query = st.text_input(tr("搜索出生城市", "Find birth city"), key="client_city_query",
                          placeholder=tr("成都、雪梨、London…", "Chengdu, Sydney, London…"),
                          max_chars=80)
    if query.strip():
        options = {city.label: city for city in birthplace.search(query) if city.zone in TZ_OPTIONS}
        if options:
            st.selectbox(tr("选择城市以填入出生地和时区", "Select to fill birthplace and time zone"),
                         list(options), index=None, key="client_city_choice",
                         format_func=lambda label: f"{label} · {options[label].zone}",
                         on_change=_select_city, args=(options,))
        else:
            st.caption(tr("未找到城市，请手动填写下方两项。", "No match. Enter the place and zone below."))
        st.caption(tr("仅选择后套用。", "Applied only after selection.") + " [GeoNames](https://www.geonames.org/)")
    st.text_input(T["birthplace_label"], key="client_birthplace", on_change=_manual_place,
                  placeholder=T["birthplace_placeholder"])
    st.selectbox(T["tz_label"], TZ_OPTIONS, key="client_tz",
                 index=TZ_OPTIONS.index(DEFAULT_TZ) if DEFAULT_TZ in TZ_OPTIONS else 0,
                 help=T["tz_help"])
    if city := s.get("client_selected_city"):
        if s.client_tz != city.zone:
            st.caption(tr("已手动修改时区，城市建议为 ", "Manual override. Suggested zone is ") + city.zone)
        if not s.client_time_unknown:
            def use_city_longitude():
                s.client_longitude = city.longitude

            st.button(tr("用城市经度启用近似真太阳时", "Use city longitude for solar time") +
                      f" · {city.longitude}°", key="client_apply_longitude", on_click=use_city_longitude)


def cb_calendar():
    """Switch the entry calendar and keep the same birth day."""
    s = st.session_state
    if s.client_calendar == "lunar":
        try:
            _fill_lunar(s.client_birth_date)
        except lunar_input.LunarDateError as exc:
            s.client_calendar = "solar"
            s.calendar_notice = tr(f"此日期无法用农历输入：{exc.zh}。", f"Lunar entry unavailable for this date. {exc.en}.")
        return
    day, error = _lunar_date()
    if error:
        s.calendar_notice = tr(f"农历日期无效，已恢复上一个有效日期 {s.client_birth_date}，请核对。",
                               f"Invalid lunar date. Restored the last valid date, {s.client_birth_date}. Please check it.")
    else:
        s.client_birth_date = day


def cb_new_client():
    s = st.session_state
    workflow.preserve_edits(s)
    _reset_context()
    for key in list(s):
        if key.startswith("client_") or key in ("fact_notes", "review_notes", "consultation_focus",
                                            "report_audience", "classical_mode", "chart_cache"):
            del s[key]
    s.case_id = uuid.uuid4().hex
    s.last_name = s.draft_text = ""
    s.draft_meta = None
    s.report_lang = s.ui_lang


def cb_generate_draft(matrix=False):
    s = st.session_state
    client = _current_client()
    if not client["name"].strip():
        s.flash_warning = True
        return
    chart, error = compute_chart(client)
    if chart is None:
        workflow.invalidate(s)
        s.generation_error = error
        return
    lang, audience, mode = _profile()
    selected = (audience, mode)
    profiles = (("internal", "guarded"), ("internal", "unfiltered"),
                ("client", "guarded")) if matrix else (selected,)
    generated_at = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M UTC+8")
    batch = {}
    drafts = build_drafts(client, lang, generated_at, chart, profiles)
    for (a, m), text in drafts.items():
        meta = workflow.make_meta(client, chart, a, m, generated_at)
        # Entry calendar only. It stays outside the client comparison, so switching keeps approval.
        meta["calendar"] = s.get("client_calendar", "solar")
        city = s.get("client_selected_city")
        if city and city.label == client["birthplace"]:
            meta["city_label"] = city.label
        batch[a, m] = workflow.snapshot(meta, lang, text)
    workflow.preserve_edits(s)
    s.versions.extend(batch.values())
    workflow.load_draft(s, batch[selected])
    st.toast(_t()["toast_matrix"] if matrix else _t()["toast_generated"].format(lang=lang))


def cb_approve():
    s = st.session_state
    if _can_approve():
        s.edited_after = False
        s.approved_hash = workflow.fingerprint(s)
        st.toast(_t()["toast_approved"], icon="✅")


def cb_revoke_approval():
    workflow.invalidate(st.session_state)
    st.toast(_t()["toast_revoked"], icon="↩️")


def cb_save_version():
    s = st.session_state
    s.versions.append(workflow.snapshot(s.draft_meta, s.draft_lang, s.draft_text, _is_approved()))
    s.saved_fingerprint = workflow.fingerprint(s)
    st.toast(_t()["toast_saved"].format(n=len(s.versions)), icon="💾")


def cb_restore_version(idx: int):
    s = st.session_state
    version = s.versions[idx]
    workflow.preserve_edits(s)
    _reset_context()
    workflow.load_draft(s, version)
    _clear_city_search()
    client = s.draft_meta["client"]
    for k, value in client.items():
        key = k if k in ("case_id", "fact_notes", "review_notes", "consultation_focus") else "client_" + k
        s[key] = value
    if label := s.draft_meta.get("city_label"):
        s.client_selected_city = next((p for p in birthplace.places() if p.label == label), None)
    s.client_calendar = s.draft_meta.get("calendar", "solar")
    if s.client_calendar == "lunar":
        _fill_lunar(client["birth_date"])
    s.clock_key = (client["birth_date"], client["birth_time"], client["tz"], client["time_unknown"])
    s.last_name = client["name"]
    s.report_audience = version["audience"]
    s.report_lang = version["lang"]
    s.classical_mode = version["classical_mode"]
    st.toast(_t()["toast_restored"].format(n=idx + 1), icon="🔄")


def cb_delete_version(idx: int):
    st.session_state.versions.pop(idx)
    st.toast(_t()["toast_deleted"].format(n=idx + 1), icon="🗑️")


def cb_apply_ai():
    s = st.session_state
    pending = s.ai_result
    if not pending or not _matches() or pending["source"] != workflow.fingerprint(s):
        s.ai_result = None
        return
    workflow.preserve_edits(s)
    workflow.invalidate(s)
    s.draft_meta = dict(s.draft_meta, id=uuid.uuid4().hex, ai_used=True)
    s.draft_text = pending["text"]
    s.report_lang = s.draft_lang = pending["lang"]
    st.toast(_t()["toast_ai_applied"], icon="🤖")


def cb_discard_ai():
    st.session_state.ai_result = None


def cb_edit():
    s = st.session_state
    s.edited_after = bool(s.approved_hash) or s.get("edited_after", False)
    s.approved_hash = None
    s.ai_result = s.pdf_cache = None


# ---------------------------------------------------------------------------
# Page setup + theme-aware styling
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="八字报告工作台 · Bazi Report Workspace",
    page_icon="☯",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _theme_type() -> str:
    """Resolved Streamlit theme ('light'|'dark') at script-run time.

    Streamlit 1.59 reruns the app when the active native theme changes. The
    project defines matching light/dark variants in ``.streamlit/config.toml``
    so native widgets and custom report cards share the same mode.
    """
    try:
        kind = st.context.theme.type
        return kind if kind in ("light", "dark") else "light"
    except Exception:
        return "light"


# Refined warm-classical palette (ported from the design mockup): 朱砂 (cinnabar)
# accent, 区分土/金 element hues, warmer rice-paper ground, and support tokens
# for the seal, section rules and 神煞 tags.
_LIGHT = {
    "paper": "#F6F0E4", "paper-2": "#FBF6EC", "card": "#FFFDF8",
    "card-2": "#FBF5E9", "ink": "#2A2317", "ink-soft": "#6E6353",
    "muted": "#716248", "line": "#E6DAC3", "line-strong": "#D8C7A6",
    "accent": "#B23A28", "accent-soft": "#F1DED6", "cinnabar-ink": "#8C2E20",
    "gold": "#A67C1A", "seal-fg": "#FBF6EC",
    "banner-fg": "#8C2E20", "ok": "#3A7D5C", "ok-soft": "#EEF5F0",
    "warn": "#8A6D00", "warn-border": "#C9A227", "warn-soft": "#FBF4DC",
    "side": "#F1EADC", "glow": "#F3ECDD", "shadow": "rgba(90,68,30,.10)",
    "texture-blend": "multiply", "texture-opacity": ".40",
    "el-wood": "#43804E", "el-fire": "#BE402C", "el-earth": "#95712C",
    "el-metal": "#C39B24", "el-water": "#2C6E92",
}

_DARK = {
    "paper": "#16120C", "paper-2": "#1C1710", "card": "#221C13",
    "card-2": "#1E1810", "ink": "#EDE4D2", "ink-soft": "#B6A788",
    "muted": "#B6A788", "line": "#352D20", "line-strong": "#463A28",
    "accent": "#DA6349", "accent-soft": "#38201A", "cinnabar-ink": "#E7876F",
    "gold": "#D6B45A", "seal-fg": "#F6EEDC",
    "banner-fg": "#E7876F", "ok": "#7FC49E", "ok-soft": "#22312A",
    "warn": "#E3C86A", "warn-border": "#A8862C", "warn-soft": "#332C1C",
    "side": "#1C1710", "glow": "#262017", "shadow": "rgba(0,0,0,.40)",
    "texture-blend": "screen", "texture-opacity": ".22",
    "el-wood": "#6FB483", "el-fire": "#E27C64", "el-earth": "#C6A160",
    "el-metal": "#DBBB4E", "el-water": "#6FA6CE",
}

def _css_vars(palette: dict) -> str:
    return "".join(f"--{k}:{v};" for k, v in palette.items())


# The native active theme selects the flash-free initial custom-card palette.
_PALETTE = _DARK if _theme_type() == "dark" else _LIGHT
_VARS_CSS = (
    ":root{" + _css_vars(_PALETTE) + "}"
    ':root[data-bz-theme="light"]{' + _css_vars(_LIGHT) + "}"
    ':root[data-bz-theme="dark"]{' + _css_vars(_DARK) + "}"
)

# Streamlit updates its native theme in the browser without necessarily
# rerunning Python. A CCv2 component (no iframe) mirrors that live state onto
# one document attribute so the custom card palette switches at the same time.
#
# Detection reads Streamlit's own signals — the persisted theme pick in
# localStorage, then the system preference. It must never measure surfaces
# painted by our own CSS (e.g. the stAppViewContainer background follows
# --paper): that feeds the component's previous decision back to itself and
# can permanently lock the wrong mode after a browser restart.
_THEME_SYNC_JS = """
export default function(component) {
  const { parentElement } = component;
  const doc = parentElement.ownerDocument;
  const win = doc.defaultView || window;
  parentElement.style.display = "none";

  function parseColor(value) {
    if (!value) return null;
    const raw = value.trim();
    const hex = raw.match(/^#([0-9a-f]{3,8})$/i);
    if (hex) {
      let h = hex[1];
      if (h.length === 3 || h.length === 4) h = h.split("").map(x => x + x).join("");
      const alpha = h.length === 8 ? parseInt(h.slice(6, 8), 16) / 255 : 1;
      if (alpha === 0) return null;
      return { r: parseInt(h.slice(0, 2), 16), g: parseInt(h.slice(2, 4), 16),
               b: parseInt(h.slice(4, 6), 16) };
    }
    const rgb = raw.match(/rgba?\\(\\s*(\\d+(?:\\.\\d+)?)\\s*,\\s*(\\d+(?:\\.\\d+)?)\\s*,\\s*(\\d+(?:\\.\\d+)?)(?:\\s*,\\s*([\\d.]+))?\\s*\\)/i);
    if (!rgb || (rgb[4] !== undefined && Number(rgb[4]) === 0)) return null;
    return { r: Number(rgb[1]), g: Number(rgb[2]), b: Number(rgb[3]) };
  }

  // Explicit Light/Dark pick from Streamlit's settings menu; null means the
  // app follows the system setting (or the value was unrecognized).
  function storedTheme() {
    try {
      const raw = win.localStorage.getItem(
        "stActiveTheme-" + win.location.pathname + "-v2");
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      const name = typeof parsed === "string" ? parsed : parsed && parsed.name;
      if (typeof name !== "string") return null;
      if (/dark/i.test(name)) return "dark";
      if (/light/i.test(name)) return "light";
    } catch (err) { /* ignore and fall through */ }
    return null;
  }

  function detectTheme() {
    const stored = storedTheme();
    if (stored) return stored;
    // Streamlit-owned theme variable, when the frontend exposes one.
    const rootVar = getComputedStyle(doc.documentElement)
      .getPropertyValue("--background-color");
    const rgb = parseColor(rootVar);
    if (rgb) {
      const lum = (0.299 * rgb.r + 0.587 * rgb.g + 0.114 * rgb.b) / 255;
      return lum < 0.5 ? "dark" : "light";
    }
    return win.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark" : "light";
  }

  function applyTheme() {
    const next = detectTheme();
    if (doc.documentElement.getAttribute("data-bz-theme") !== next) {
      doc.documentElement.setAttribute("data-bz-theme", next);
    }
    doc.querySelectorAll(".bz-report").forEach(report => {
      if (report.getAttribute("data-bz-theme") !== next) {
        report.setAttribute("data-bz-theme", next);
      }
      report.classList.toggle("theme-dark", next === "dark");
      report.classList.toggle("theme-light", next !== "dark");
    });
  }

  applyTheme();
  const media = win.matchMedia("(prefers-color-scheme: dark)");
  const onSignal = () => applyTheme();
  if (media.addEventListener) media.addEventListener("change", onSignal);
  win.addEventListener("storage", onSignal);
  const timer = win.setInterval(applyTheme, 500);
  return () => {
    if (media.removeEventListener) media.removeEventListener("change", onSignal);
    win.removeEventListener("storage", onSignal);
    win.clearInterval(timer);
  };
}
"""

_THEME_SYNC = st.components.v2.component(
    "bazi_theme_sync",
    js=_THEME_SYNC_JS,
    isolate_styles=False,
)

_STATIC_CSS = """
:root {
  --serif: "Noto Serif SC", "Source Han Serif SC", "Songti SC", "SimSun",
           Georgia, "Times New Roman", serif;
}

[data-testid="stAppViewContainer"] {
  background:
    radial-gradient(1100px 420px at 88% -8%,
      color-mix(in oklab, var(--gold) 12%, transparent) 0%, transparent 60%),
    radial-gradient(900px 500px at -10% 110%,
      color-mix(in oklab, var(--el-water) 8%, transparent) 0%, transparent 55%),
    var(--paper);
  color: var(--ink);
}
[data-testid="stAppViewContainer"] [data-testid="stMarkdownContainer"],
[data-testid="stAppViewContainer"] [data-testid="stMarkdownContainer"] p,
[data-testid="stAppViewContainer"] [data-testid="stMarkdownContainer"] li,
[data-testid="stAppViewContainer"] label,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
[data-testid="stSidebar"] label {
  color: var(--ink) !important;
}
[data-testid="stAppViewContainer"] [data-testid="stCaptionContainer"],
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
  color: var(--muted) !important;
}
[data-testid="stTextInput"] input,
[data-testid="stDateInput"] input,
[data-testid="stTimeInput"] input,
[data-testid="stSelectbox"] [data-baseweb="select"] > div,
[data-testid="stSelectbox"] input {
  background: var(--card) !important;
  color: var(--ink) !important;
  border-color: var(--line) !important;
}
[data-testid="stSelectbox"] svg { fill: var(--muted) !important; }
/* faint woven-paper texture over the ground */
[data-testid="stAppViewContainer"]::before {
  content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 0;
  opacity: var(--texture-opacity); mix-blend-mode: var(--texture-blend);
  background-image:
    repeating-linear-gradient(0deg,
      color-mix(in oklab, var(--ink) 3%, transparent) 0 1px, transparent 1px 3px),
    repeating-linear-gradient(90deg,
      color-mix(in oklab, var(--ink) 3%, transparent) 0 1px, transparent 1px 3px);
  background-size: 3px 3px;
}
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] {
  background: var(--side);
  border-right: 1px solid var(--line);
}
footer, [data-testid="stAppDeployButton"] { visibility: hidden; }

h1, h2, h3 { font-family: var(--serif); color: var(--ink); }

[data-testid="stBaseButton-primary"],
.stButton button[kind="primary"] {
  background: var(--accent) !important;
  border: 1px solid var(--accent) !important;
  color: #FFFFFF !important;
}
[data-testid="stBaseButton-primary"]:hover,
.stButton button[kind="primary"]:hover { filter: brightness(1.08); }

.brand-row { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
.brand-seal {
  width: 44px; height: 44px; border-radius: 9px; flex: 0 0 auto;
  display: grid; place-items: center;
  font-family: var(--serif); font-weight: 700; font-size: 1.5rem;
  color: var(--seal-fg); letter-spacing: .02em;
  background: linear-gradient(160deg, var(--accent), var(--cinnabar-ink));
  box-shadow: 0 2px 10px color-mix(in oklab, var(--accent) 40%, transparent),
              inset 0 0 0 1px color-mix(in oklab, #fff 22%, transparent);
}
.brand-title {
  font-family: var(--serif);
  font-size: 1.9rem; font-weight: 700; letter-spacing: .02em; color: var(--ink);
}
.brand-title .zh { color: var(--accent); margin-right: 6px; }
.brand-sub { color: var(--muted); font-size: .92rem; }

.chip-row { display: flex; gap: 8px; flex-wrap: wrap; margin: 10px 0 2px; }
.chip {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 3px 12px; border-radius: 999px; font-size: .78rem;
  border: 1px solid var(--line); background: var(--card); color: var(--muted);
}
.chip.on { border-color: var(--ok); color: var(--ok); background: var(--ok-soft); }
.chip.warn { border-color: var(--warn-border); color: var(--warn); background: var(--warn-soft); }

.rule {
  height: 3px; border: 0; margin: 10px 0 4px;
  background: linear-gradient(90deg, var(--accent) 0 56px, var(--line) 56px 100%);
}

/* 古籍双线 section header: 朱砂 tick · serif label · double rule */
.sec-head {
  display: flex; align-items: center; gap: 12px; margin: 26px 0 12px;
}
.sec-head .tick {
  width: 8px; height: 8px; background: var(--accent);
  transform: rotate(45deg); flex: 0 0 auto;
}
.sec-head h4 {
  font-family: var(--serif); font-size: 1.16rem; font-weight: 700;
  letter-spacing: .14em; margin: 0; white-space: nowrap; color: var(--ink);
}
.sec-head .line {
  flex: 1; height: 0; border-top: 1px solid var(--line-strong); position: relative;
}
.sec-head .line::after {
  content: ""; position: absolute; left: 0; right: 0; top: 2px;
  border-top: 1px solid var(--line);
}
.sec-head .meta {
  font-size: .78rem; color: var(--muted); white-space: nowrap;
}

.sample-banner {
  border: 1px dashed var(--accent); background: var(--accent-soft);
  color: var(--banner-fg); border-radius: 12px;
  padding: 9px 14px; font-size: .85rem; margin: 6px 0 14px;
}

.client-card {
  background: var(--card); border: 1px solid var(--line); border-radius: 14px;
  padding: 14px 18px; margin-bottom: 14px;
  box-shadow: 0 1px 3px var(--shadow);
}
.client-card .cc-grid {
  display: grid; grid-template-columns: repeat(3, minmax(140px, 1fr));
  gap: 8px 20px;
}
@media (max-width: 720px) {
  .client-card .cc-grid { grid-template-columns: 1fr 1fr; }
}
.cc-item .k {
  font-size: .7rem; text-transform: uppercase; letter-spacing: .1em;
  color: var(--muted);
}
.cc-item .v { font-size: .95rem; color: var(--ink); }

.pillar-grid {
  display: flex; gap: 12px; overflow-x: auto; padding: 2px 2px 10px;
}
.pillar-card {
  flex: 1 0 132px; min-width: 132px;
  background: var(--card); border: 1px solid var(--line); border-radius: 16px;
  padding: 13px 10px 11px; text-align: center;
  box-shadow: 0 1px 4px var(--shadow);
}
.pillar-card.day {
  border-color: var(--accent);
  background: color-mix(in oklab, var(--accent) 6%, var(--card));
  box-shadow: 0 2px 8px var(--shadow);
}
.pillar-card.luck { border-style: dashed; border-color: var(--line-strong); }
.p-role {
  font-size: .72rem; letter-spacing: .14em; text-transform: uppercase;
  color: var(--muted);
}
.p-role .zh { font-family: var(--serif); letter-spacing: .3em; margin-left: 4px; }
.p-role .lsub { display: block; font-size: .6rem; letter-spacing: .04em; margin-top: 1px; }
.pillar-card.day .p-role { color: var(--accent); }
.p-tengod { font-size: .8rem; color: var(--accent); font-family: var(--serif); margin: 3px 0 8px; }
.p-glyph {
  font-family: var(--serif); font-size: 2.7rem; line-height: 1.1; font-weight: 700;
}
.p-sub { font-size: .7rem; color: var(--muted); margin: 0 0 5px; }
.p-daymark {
  display: inline-block; margin: 2px 0 4px; font-family: var(--serif);
  font-size: .62rem; color: var(--seal-fg); background: var(--accent);
  border-radius: 4px; padding: 1px 6px; letter-spacing: .1em;
}
.p-hidden {
  border-top: 1px dashed var(--line); margin-top: 8px; padding-top: 7px;
  font-size: .74rem; color: var(--muted); text-align: center;
}
.p-hidden .hh {
  font-size: .64rem; letter-spacing: .1em; text-transform: uppercase;
  margin-bottom: 3px;
}
.p-hidden .h-stem { font-weight: 700; font-family: var(--serif); }
/* 纳音 / 空亡 / 地势·自坐 / 神煞 rows inside a pillar card */
.p-meta {
  border-top: 1px dashed var(--line); margin-top: 7px; padding-top: 7px;
  font-size: .72rem; color: var(--muted); display: flex; flex-direction: column; gap: 3px;
}
.p-meta .mk { color: var(--muted); }
.p-meta .mv { color: var(--ink-soft); font-family: var(--serif); }
.p-stars { display: flex; flex-wrap: wrap; gap: 3px; justify-content: center; margin-top: 2px; }
.p-stars .star {
  font-size: .66rem; color: var(--cinnabar-ink); background: var(--accent-soft);
  border-radius: 5px; padding: 1px 6px; font-family: var(--serif); white-space: nowrap;
}

.legend-row { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 12px; }
.legend-chip {
  display: inline-flex; align-items: center; gap: 7px;
  border: 1px solid var(--line); background: var(--card);
  border-radius: 999px; padding: 3px 12px; font-size: .78rem; color: var(--ink);
}
.legend-dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }
.legend-chip .n { color: var(--muted); }

.void-tag {
  display: inline-block; font-size: .58rem; line-height: 1.35;
  border: 1px solid var(--warn-border); color: var(--warn);
  background: var(--warn-soft); border-radius: 6px; padding: 0 5px;
  margin-left: 5px; vertical-align: super;
}
.p-nayin {
  border-top: 1px dashed var(--line); margin-top: 8px; padding-top: 7px;
  font-size: .72rem; color: var(--muted);
}
.pillar-card.empty {
  display: flex; flex-direction: column; justify-content: flex-start;
  border-style: dashed;
}
.p-empty {
  margin: auto 0; padding: 28px 4px; color: var(--muted); font-size: .85rem;
  line-height: 1.7;
}

.bz-wrap {
  overflow-x: auto; border: 1px solid var(--line); border-radius: 14px;
  background: var(--card); box-shadow: 0 1px 4px var(--shadow);
  margin-bottom: 12px;
}
.bz-table { border-collapse: collapse; width: 100%; min-width: 620px; }
.bz-table th, .bz-table td {
  padding: 7px 10px; text-align: center; vertical-align: middle;
  border-bottom: 1px solid var(--line); font-size: .84rem; color: var(--ink);
}
.bz-table tr:last-child th, .bz-table tr:last-child td { border-bottom: 0; }
.bz-table thead th {
  font-size: .8rem; color: var(--muted); letter-spacing: .08em;
  font-family: var(--serif); padding-top: 10px;
}
.bz-table thead .bz-sub {
  display: block; font-size: .68rem; letter-spacing: 0; font-family: inherit;
}
.bz-table .rl {
  text-align: left; white-space: nowrap; width: 1%;
  font-size: .74rem; color: var(--muted); letter-spacing: .18em;
  font-family: var(--serif); background: var(--card-2);
  border-right: 1px solid var(--line); padding-left: 16px;
}
.bz-table td.bz-luck, .bz-table thead th.bz-luck {
  border-left: 1px dashed var(--line-strong);
}
.bz-table .bz-day {
  background: color-mix(in oklab, var(--accent) 6%, var(--card));
}
.bz-table thead th.bz-day { color: var(--accent); border-top: 2px solid var(--accent); }
.bz-glyph2 {
  font-family: var(--serif); font-weight: 700; line-height: 1.06;
  font-size: clamp(2.1rem, 5.2vw, 2.9rem);
}
.bz-tg { color: var(--accent); font-family: var(--serif); }
.bz-tg .bz-en { display: block; font-size: .68rem; color: var(--muted); }
.bz-lines { font-size: .78rem; line-height: 1.7; }
.bz-lines .hs { font-weight: 700; font-family: var(--serif); }
.bz-stars { display: flex; flex-direction: column; gap: 3px; align-items: center; }
.bz-stars .star {
  font-size: .7rem; color: var(--cinnabar-ink); background: var(--accent-soft);
  border-radius: 5px; padding: 1px 7px; font-family: var(--serif);
  letter-spacing: .03em; white-space: nowrap;
}
.bz-muted { color: var(--muted); }
/* 拼音·五行 sub-row + 命主·元 daymark (design mockup) */
.psub { font-size: .68rem; color: var(--muted); }
.psub .py { font-family: var(--serif); }
.daymark {
  display: inline-block; margin-top: 4px; font-family: var(--serif);
  font-size: .62rem; color: var(--seal-fg); background: var(--accent);
  border-radius: 4px; padding: 1px 6px; letter-spacing: .1em;
}

/* 命主 header (design mockup subject card) */
.subject {
  background: var(--card); border: 1px solid var(--line); border-radius: 16px;
  padding: 14px 20px; box-shadow: 0 1px 4px var(--shadow);
  display: flex; flex-wrap: wrap; align-items: center; gap: 9px 16px;
  margin-bottom: 6px;
}
.subject .name {
  font-family: var(--serif); font-size: 1.5rem; font-weight: 700; letter-spacing: .04em;
}
.subject .tag {
  display: inline-flex; align-items: center; gap: 5px; font-size: .82rem;
  border: 1px solid var(--line-strong); border-radius: 999px;
  padding: 2px 11px; color: var(--ink-soft);
}
.subject .tag.sex { border-color: var(--accent); color: var(--accent); }
.subject .tag.dm { font-family: var(--serif); }
.subject .facts {
  display: flex; flex-wrap: wrap; gap: 4px 22px; margin-left: auto;
}
.subject .fact { display: flex; flex-direction: column; }
.subject .fact .k {
  font-size: .64rem; letter-spacing: .14em; text-transform: uppercase; color: var(--muted);
}
.subject .fact .v { font-size: .9rem; font-family: var(--serif); }
.subject .fact .v small { color: var(--muted); font-size: .76rem; }
@media (max-width: 560px) { .subject .facts { margin-left: 0; width: 100%; } }

.rel-block {
  background: var(--card); border: 1px solid var(--line); border-radius: 14px;
  padding: 10px 16px; margin-bottom: 12px; box-shadow: 0 1px 3px var(--shadow);
  font-size: .84rem; line-height: 2;
}
.rel-block .rk {
  display: inline-block; min-width: 92px; margin-right: 10px;
  font-size: .72rem; letter-spacing: .08em; color: var(--muted);
}
.rel-block .rv { font-family: var(--serif); }

.prosp-chip {
  display: inline-flex; align-items: center; gap: 6px;
  border: 1px solid var(--line); background: var(--card-2);
  border-radius: 999px; padding: 3px 12px 3px 10px; font-size: .78rem;
  font-family: var(--serif);
}
.prosp-chip .st { font-size: 1.02rem; font-weight: 700; }
.prosp-chip .lab { color: var(--ink-soft); }

/* 五行 distribution bar — proportional, element-colored */
.wx-bar {
  display: flex; height: 15px; border-radius: 8px; overflow: hidden;
  border: 1px solid var(--line); box-shadow: inset 0 1px 2px var(--shadow);
  margin-bottom: 12px;
}
.wx-bar span { display: block; }
.wx-counts { display: flex; flex-wrap: wrap; gap: 6px 16px; }
.wx-count { display: inline-flex; align-items: baseline; gap: 5px; font-family: var(--serif); }
.wx-count .el { font-size: 1.02rem; font-weight: 700; }
.wx-count .n { font-size: .82rem; color: var(--ink-soft); }
.wx-count.zero { opacity: .55; }

/* 大运/流年/流月/流日 clickable card timeline (st.button rows, design mockup).
   Streamlit stacks buttons vertically; flip the keyed block to a scrolling row
   and restyle the buttons as ganzhi cards. */
[class*="st-key-luckrow"] {
  flex-direction: row !important; flex-wrap: nowrap !important;
  overflow-x: auto !important; gap: 8px !important; padding: 4px 2px 8px !important;
}
[class*="st-key-luckrow"] > [data-testid="stElementContainer"] {
  width: auto !important; flex: 0 0 auto !important;
}
[class*="st-key-luckrow"] button {
  border: 1px solid var(--line) !important; border-radius: 12px !important;
  background: var(--card) !important; min-height: 76px; min-width: 84px;
  padding: 8px 10px !important; box-shadow: 0 1px 3px var(--shadow-2) !important;
  transition: border-color .12s, transform .1s;
}
[class*="st-key-luckrow"] button:hover {
  border-color: var(--line-strong) !important; transform: translateY(-1px);
}
[class*="st-key-luckrow"] button p { margin: 0 !important; line-height: 1.35; }
[class*="st-key-luckrow"] button p:first-child { font-size: .68rem; color: var(--muted); }
[class*="st-key-luckrow"] button p:nth-of-type(2) {
  font-size: 1.5rem; font-weight: 700; font-family: var(--serif); margin: 1px 0 !important;
}
[class*="st-key-luckrow"] button p:last-child {
  font-size: .7rem; color: var(--accent); font-family: var(--serif);
}
/* Exact five-element ganzhi colors: override Streamlit's named-color inline
   styles to the app palette. Streamlit resolves :green[]/:red[]/… to different
   rgb per context/theme, so both observed sets (light button + bright) map to
   our hex; anything unmatched still falls back to an element-appropriate hue. */
[class*="st-key-luckrow"] .stMarkdownColoredText[style*="21, 130, 55"],
[class*="st-key-luckrow"] .stMarkdownColoredText[style*="92, 228, 136"] { color: var(--el-wood) !important; }
[class*="st-key-luckrow"] .stMarkdownColoredText[style*="189, 64, 67"],
[class*="st-key-luckrow"] .stMarkdownColoredText[style*="255, 108, 108"] { color: var(--el-fire) !important; }
[class*="st-key-luckrow"] .stMarkdownColoredText[style*="226, 102, 12"],
[class*="st-key-luckrow"] .stMarkdownColoredText[style*="255, 189, 69"] { color: var(--el-earth) !important; }
[class*="st-key-luckrow"] .stMarkdownColoredText[style*="146, 108, 5"],
[class*="st-key-luckrow"] .stMarkdownColoredText[style*="255, 255, 194"] { color: var(--el-metal) !important; }
[class*="st-key-luckrow"] .stMarkdownColoredText[style*="0, 84, 163"],
[class*="st-key-luckrow"] .stMarkdownColoredText[style*="61, 157, 243"] { color: var(--el-water) !important; }
/* selected card = primary button → cinnabar frame + wash (higher specificity
   than the global solid-accent primary rule, so ganzhi colors stay readable) */
[class*="st-key-luckrow"] button[data-testid="stBaseButton-primary"] {
  border: 1px solid var(--accent) !important;
  background: color-mix(in oklab, var(--accent) 9%, var(--card)) !important;
  color: var(--ink) !important;
  box-shadow: 0 2px 10px color-mix(in oklab, var(--accent) 22%, transparent) !important;
}
[class*="st-key-luckrow"] button[data-testid="stBaseButton-primary"] p:last-child {
  color: var(--accent);
}
.luck-now-tag {
  font-size: .58rem; color: var(--seal-fg); background: var(--accent);
  border-radius: 4px; padding: 0 4px; margin-left: 3px; font-family: var(--serif);
}
/* per-level row label (大运 / 流年 / 流月 / 流日) */
.luck-level {
  display: flex; align-items: center; gap: 8px; margin: 12px 0 2px;
}
.luck-level .lv {
  font-family: var(--serif); font-size: .92rem; font-weight: 700;
  letter-spacing: .1em; color: var(--accent);
}
.luck-level .lv::before {
  content: ""; display: inline-block; width: 6px; height: 6px; margin-right: 7px;
  background: var(--accent); transform: rotate(45deg); vertical-align: middle;
}
.luck-level .ctx { font-size: .76rem; color: var(--muted); }

.dayun-row {
  display: flex; gap: 10px; overflow-x: auto; padding: 6px 2px 12px;
}
.dayun-card {
  flex: 0 0 auto; min-width: 84px; text-align: center;
  background: var(--card); border: 1px solid var(--line); border-radius: 12px;
  padding: 9px 8px 8px; box-shadow: 0 1px 3px var(--shadow);
}
.dayun-age { font-size: .68rem; color: var(--muted); }
.dayun-gz {
  font-family: var(--serif); font-size: 1.45rem; font-weight: 700;
  line-height: 1.25; margin: 2px 0;
}
.dayun-tg { font-size: .7rem; color: var(--accent); }
"""

st.markdown(f"<style>{_VARS_CSS}\n{_STATIC_CSS}</style>", unsafe_allow_html=True)
_THEME_SYNC(key="bazi-theme-sync")


# ---------------------------------------------------------------------------
# Sidebar — UI language, client intake + generation controls
# ---------------------------------------------------------------------------

with st.sidebar:
    st.radio(STR["zh"]["ui_lang_label"], ["中文", "English"], key="ui_lang",
             horizontal=True, label_visibility="collapsed")
    T = _t()

    st.markdown(f"### {T['client_info_header']}")
    st.caption(T["client_info_caption"])
    if not get_kb().available:
        st.caption("未加载本地古籍。报告使用内置规则，不附原文引证。"
                   if _ui_code() == "zh" else
                   "No local texts loaded. Reports use built-in rules without source excerpts.")

    if get_kb().skipped:
        st.warning(tr("无法读取，已跳过：", "Unreadable texts skipped: ") + ", ".join(get_kb().skipped))
    st.button(tr("＋ 新客户", "＋ New client"), on_click=cb_new_client, key="new_client")
    st.text_input(T["name_label"], key="client_name", on_change=cb_name_change,
                  placeholder=T["name_placeholder"])
    st.radio(T["sex_label"], ["Male", "Female"], key="client_gender",
             horizontal=True, help=T["sex_help"],
             format_func=lambda v: T["sex_male"] if v == "Male" else T["sex_female"])
    st.session_state.setdefault("client_birth_date", dt.date(1990, 6, 15))
    calendar_labels = {"solar": tr("公历", "Gregorian"), "lunar": tr("农历", "Lunar")}
    st.radio(tr("出生日期历法", "Birth date calendar"), list(calendar_labels), key="client_calendar",
             horizontal=True, on_change=cb_calendar, format_func=calendar_labels.get)
    if notice := st.session_state.pop("calendar_notice", None):
        st.warning(notice)
    if st.session_state.client_calendar == "lunar":
        st.number_input(tr("农历年", "Lunar year"), min_value=lunar_input.MIN_YEAR,
                        max_value=min(lunar_input.MAX_YEAR, dt.date.today().year),
                        step=1, key="client_lunar_year")
        lc1, lc2 = st.columns(2)
        lc1.selectbox(tr("农历月", "Lunar month"), list(range(1, 13)), key="client_lunar_month")
        lc2.selectbox(tr("农历日", "Lunar day"), list(range(1, 31)), key="client_lunar_day")
        st.checkbox(tr("闰月", "Leap month"), key="client_lunar_leap")
        lunar_day, lunar_error = _lunar_date()
        if lunar_error:
            st.error(lunar_error)
        else:
            st.caption(tr(f"换算公历：{lunar_day}。按日期直接换算，不作时区调整。",
                          f"Gregorian date: {lunar_day}. Converted by date only, with no time zone shift."))
        # Reassigning also keeps the hidden Gregorian value across reruns.
        st.session_state.client_birth_date = lunar_day or st.session_state.client_birth_date
    else:
        st.date_input(T["birth_date_label"], key="client_birth_date",
                      min_value=dt.date(1900, 1, 1), max_value=dt.date.today(),
                      format="YYYY-MM-DD")
    st.checkbox(T["time_unknown_label"], key="client_time_unknown",
                help=T["time_unknown_help"])
    st.time_input(T["birth_time_label"], key="client_birth_time",
                  value=dt.time(12, 0), step=60,
                  disabled=st.session_state.get("client_time_unknown", False))
    _birthplace_fields(T)
    s = st.session_state
    # A previous fold belongs to one specific date, clock time and zone.
    clock_key = (s.client_birth_date, s.client_birth_time, s.client_tz, s.client_time_unknown)
    if s.get("clock_key") != clock_key:
        s.client_fold = None
        s.clock_key = clock_key
    # Offer a fold choice only for a repeated wall time. Gaps are rejected by the engine.
    wall = dt.datetime.combine(s.client_birth_date, s.client_birth_time)
    tz = zoneinfo.ZoneInfo(s.client_tz)
    options = [wall.replace(tzinfo=tz, fold=i) for i in (0, 1)]
    if not s.client_time_unknown and local_time_status(s.client_birth_date, s.client_birth_time, s.client_tz) == "ambiguous":
        st.selectbox(tr("重复时刻，选择实际时段", "Repeated time — select occurrence"),
                     [None, 0, 1], key="client_fold",
                     format_func=lambda i: tr("请选择", "Select") if i is None else
                     f"{i + 1} · UTC{options[i]:%z}")
    else:
        s.client_fold = None
    with st.expander(tr("排盘设置 · 换日与真太阳时", "Chart settings · Day boundary and solar clock")):
        st.selectbox(tr("日柱换日", "Day pillar changes at"), [2, 1], key="client_sect",
                     format_func=lambda k: tr("子正 00:00（默认）", "00:00 (default)") if k == 2
                     else tr("子初 23:00", "23:00"))
        if s.client_time_unknown:
            s.client_longitude = None
        st.number_input(tr("出生地经度（选填）", "Birth longitude (optional)"),
                        min_value=-180.0, max_value=180.0, value=None, step=0.01,
                        format="%.4f", key="client_longitude", disabled=s.client_time_unknown)
        st.caption(tr("留空使用当地钟表时间。填入经度后按近似真太阳时排日柱、时柱。东经为正，西经为负。时辰未知时停用。",
                      "Leave blank for civil time. Enter longitude (east positive, west negative) for approximate solar day and hour. Disabled for unknown hours."))
    if not s.get("consultation_focus") or any(
            s.consultation_focus in pair for pair in FOCUS_QUESTIONS.values()):
        st.caption(tr("从问题开始（可选）", "Start with a question (optional)"))
        for i, pair in enumerate(FOCUS_QUESTIONS.values()):
            prompt_text = tr(*pair)
            if st.button(prompt_text, key=f"focus_{i}", width="stretch"):
                s.consultation_focus = prompt_text
    st.text_area(T["consult_focus_label"], key="consultation_focus",
                 height=72, help=T["consult_focus_help"])
    with st.expander(tr("内部备注 · 不进入客户版", "Private notes · excluded from client versions")):
        st.text_area(T["fact_notes_label"], key="fact_notes", height=90, help=T["fact_notes_help"])
        st.text_area(T["review_notes_label"], key="review_notes", height=82, help=T["review_notes_help"])
    st.divider()
    st.markdown(f"### {T['report_draft_header']}")
    st.radio(T["report_lang_label"], ["中文", "English"], key="report_lang",
             horizontal=True)
    pc1, pc2 = st.columns(2)
    pc1.selectbox(T["audience_label"], list(AUDIENCES), key="report_audience",
                  format_func=lambda c: T["audience_opts"][c],
                  help=T["audience_help"])
    allowed_modes = (("guarded",) if st.session_state.get("report_audience") == "client"
                     else CLASSICAL_MODES)
    if st.session_state.get("classical_mode") not in allowed_modes:
        st.session_state["classical_mode"] = "guarded"
    pc2.selectbox(T["classical_mode_label"], list(allowed_modes),
                  key="classical_mode",
                  format_func=lambda c: T["classical_mode_opts"][c],
                  help=T["classical_mode_help"])
    if st.session_state.get("report_audience") == "client":
        st.caption(T["mode_locked_caption"])
    generate_label = T["generate_btn"] if s.report_audience == "client" else tr("生成内部草稿", "Generate internal draft")
    st.button(generate_label, key="generate", type="primary", width="stretch",
              on_click=cb_generate_draft)
    st.button(T["matrix_btn"], width="stretch",
              on_click=cb_generate_draft, args=(True,))
    if st.session_state.pop("flash_warning", None):
        st.warning(T["name_warning"])
    if error := s.pop("generation_error", None):
        st.error(T["chart_error"].format(err=error))
    st.caption(T["sidebar_caption"])
    if st.toggle(tr("用神独立验证", "Independent element review"), key="show_blind_review"):
        from validation_ui import review_panel
        review_panel(tr)

T = _t()

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

client_now = _current_client()
client_ready = bool(client_now["name"].strip())
draft_ready = bool(st.session_state.draft_text.strip())
chart_data, chart_err = compute_chart(client_now)
stale = bool(s.draft_meta and (not _matches() or chart_data != s.draft_meta["chart"]))
if stale:
    workflow.invalidate(s)
approved = _is_approved() and not stale
edited_after = s.get("edited_after", False) and not approved

st.markdown(
    '<div class="brand-row">'
    '<div class="brand-seal">命</div>'
    '<div>'
    f'<div class="brand-title">{T["brand_html"]}</div>'
    f'<div class="brand-sub">{T["subtitle"]}</div>'
    '</div>'
    '</div>',
    unsafe_allow_html=True,
)

chip = lambda on, label, warn=False: (
    f'<span class="chip {"warn" if warn else ("on" if on else "")}">'
    f'{"●" if on or warn else "○"} {label}</span>'
)
approval_chip = (
    chip(False, T["chip3_edited"], warn=True) if edited_after
    else chip(approved, T["chip3_approved"] if approved else T["chip3_pending"])
)
st.markdown(
    '<div class="chip-row">'
    + chip(client_ready, T["chip1_on"] if client_ready else T["chip1_off"])
    + chip(draft_ready and not stale, tr("2 · 需重新生成", "2 · Regenerate") if stale
           else T["chip2_on"] if draft_ready else T["chip2_off"], stale)
    + approval_chip
    + '</div><hr class="rule">',
    unsafe_allow_html=True,
)

tab_chart, tab_agent, tab_editor, tab_export = st.tabs(
    [T["tab_chart"], tr("命盤問答", "Chart assistant"), T["tab_editor"], T["tab_export"]]
)


# ---------------------------------------------------------------------------
# Tab 1 — chart
# ---------------------------------------------------------------------------

def render_subject_header(client: dict, chart: dict) -> None:
    """命主 header (design mockup): name · sex · 日主 chip · 当地钟表时间/节气/出生地."""
    e = html.escape
    dm = chart["day_master"]
    dm_css = ELEMENTS[dm["element"]]["css"]
    pol = (T["polarity_yang"] if dm["polarity"] == "yang" else T["polarity_yin"])
    sex_s = T["sex_male"] if client["gender"] == "Male" else T["sex_female"]
    meta = chart["meta"]
    term = meta["birth_term"]
    after = T["subj_after"].format(d=term["days_after"], h=term["hours_after"])
    place = e(client["birthplace"].strip()) or "—"
    facts = [
        (T["subj_local"], T["time_unknown_short"] if meta["approximate_time"] else meta["local_time"], ""),
        (T["subj_term"], e(term["name"]), tr("正午暂估", "noon estimate") if meta["approximate_time"] else after),
        (T["subj_place"], place, e(client["tz"])),
    ]
    facts_html = "".join(
        f'<div class="fact"><span class="k">{k}</span>'
        f'<span class="v">{v}{f" <small>{s}</small>" if s else ""}</span></div>'
        for k, v, s in facts
    )
    st.markdown(
        f'<div class="subject">'
        f'<span class="name">{e(client["name"])}</span>'
        f'<span class="tag sex">{e(sex_s)}</span>'
        f'<span class="tag dm">{T["subj_dm"]} '
        f'<b style="color:{dm_css}">{dm["stem"]}</b> {pol}'
        f'{ELEMENTS[dm["element"]]["zh"]}</span>'
        f'<div class="facts">{facts_html}</div>'
        f'</div>',
        unsafe_allow_html=True)


def _pillar_card(p: dict, role_label: str, role_sub: str,
                 is_day: bool = False, is_luck: bool = False) -> str:
    """One design-styled pillar card with the full field set."""
    s_pinyin = STEMS.get(p["stem"], ("", ""))[0]
    b_pinyin = BRANCHES.get(p["branch"], ("", ""))[0]
    s_meta = ELEMENTS[p["stem_element"]]
    b_meta = ELEMENTS[p["branch_element"]]
    void_tag = (f'<span class="void-tag">{T["void_short"]}</span>'
                if p.get("is_void") else "")
    hidden = "".join(
        f'<div class="hidden-item">'
        f'<span class="h-stem" style="color:{ELEMENTS[h["element"]]["css"]}">'
        f'{h["stem"]}</span> {tg_label(h["ten_god"])}</div>'
        for h in p["hidden"]
    )
    daymark = f'<div class="p-daymark">{T["daymark"]}</div>' if is_day else ""
    stars = p.get("shensha")
    stars_html = ("".join(f'<span class="star">{n}</span>' for n in stars)
                  if stars else "")
    stars_row = (f'<div class="p-stars">{stars_html}</div>' if stars_html else "")
    cls = "pillar-card" + (" day" if is_day else "") + (" luck" if is_luck else "")
    sub = f'<span class="lsub">{role_sub}</span>' if role_sub else ""
    return (
        f'<div class="{cls}">'
        f'<div class="p-role">{role_label}{sub}</div>'
        f'<div class="p-tengod">{tg_label(p["ten_god"])}</div>'
        f'<div class="p-glyph" style="color:{s_meta["css"]}">{p["stem"]}</div>'
        f'<div class="p-sub">{s_pinyin} · {s_meta["zh"]}</div>'
        f'<div class="p-glyph" style="color:{b_meta["css"]}">{p["branch"]}{void_tag}</div>'
        f'<div class="p-sub">{b_pinyin} · {b_meta["zh"]}</div>'
        f'{daymark}'
        f'<div class="p-hidden"><div class="hh">{tr("藏干", "Hidden stems")}</div>{hidden}</div>'
        f'<div class="p-meta">'
        f'<div><span class="mk">{T["nayin_label"]}</span> '
        f'<span class="mv">{p["na_yin"]}</span></div>'
        f'<div><span class="mk">{T["row_void"]}</span> '
        f'<span class="mv">{"".join(p["void_pair"])}</span></div>'
        f'<div><span class="mk">{T["row_stage_day"]}</span> '
        f'<span class="mv">{p["stage_day"]}</span> · '
        f'<span class="mk">{T["row_stage_self"]}</span> '
        f'<span class="mv">{p["stage_self"]}</span></div>'
        f'{stars_row}'
        f'</div></div>'
    )


def render_pillar_cards(chart: dict, luck_chain: list) -> None:
    """四柱 as design-styled cards; selected 大运/流年/流月/流日 append as cards."""
    day_stem = chart["day_master"]["stem"]
    cards = []
    for role in ("year", "month", "day", "hour"):
        r_en, r_zh = PILLAR_ROLES[role]
        p = chart["pillars"][role]
        if p is None:
            cards.append(
                f'<div class="pillar-card empty">'
                f'<div class="p-role">{r_en}<span class="zh">{r_zh}</span></div>'
                f'<div class="p-empty">{T["hour_unknown_card"]}</div></div>')
            continue
        cards.append(_pillar_card(
            p, f'<span class="zh">{r_zh}</span>', r_en.upper(),
            is_day=(role == "day")))
    for kind, item, sub in luck_chain:
        column = derive_column(item["ganzhi"], day_stem)
        column["is_void"] = column["branch"] in chart["day_void_branches"]
        cards.append(_pillar_card(
            column,
            T[_LUCK_HEAD[kind]], sub, is_luck=True))
    st.markdown(f'<div class="pillar-grid">{"".join(cards)}</div>',
                unsafe_allow_html=True)


def render_element_counts(chart: dict) -> None:
    counts = chart["element_counts"]
    total = sum(counts.values()) or 1
    # proportional distribution bar (zero-count elements drop out)
    segs = "".join(
        f'<span style="flex:{counts[k]};background:{ELEMENTS[k]["css"]}" '
        f'title="{ELEMENTS[k]["zh"]} {counts[k]}"></span>'
        for k in ELEMENT_ORDER if counts[k] > 0
    )
    chips = "".join(
        f'<span class="wx-count{"" if counts[k] else " zero"}">'
        f'<span class="el" style="color:{ELEMENTS[k]["css"]}">{ELEMENTS[k]["zh"]}</span>'
        f'<span class="n">{counts[k]}</span></span>'
        for k in ELEMENT_ORDER
    )
    state_rank = {"旺": 0, "相": 1, "休": 2, "囚": 3, "死": 4}
    pchips = "".join(
        f'<span class="prosp-chip">'
        f'<span class="st" style="color:{ELEMENTS[k]["css"]}">{v}</span>'
        f'<span class="lab">{ELEMENTS[k]["zh"]}</span></span>'
        for k, v in sorted(chart["prosperity"].items(),
                           key=lambda kv: state_rank[kv[1]])
    )
    st.markdown(
        f'<div class="wx-bar">{segs}</div>'
        f'<div class="wx-counts">{chips}</div>'
        f'<div class="legend-row" style="margin-top:12px">{pchips}</div>',
        unsafe_allow_html=True)
    st.caption(T["element_dist"] + " · " + T["prosperity_label"])


_LUCK_KEY = {"dayun": "sel_dayun_idx", "liunian": "sel_liunian_idx",
             "liuyue": "sel_liuyue_idx", "liuri": "sel_liuri_idx"}
# element → Streamlit markdown color directive (recolored to exact hex via CSS)
ELEM_ST = {"wood": "green", "fire": "red", "earth": "orange",
           "metal": "yellow", "water": "blue"}



def _gz_md(item: dict) -> str:
    """Colored ganzhi for a button label, e.g. ':green[**甲**]:water...'."""
    return (f':{ELEM_ST[item["stem_element"]]}[**{item["stem"]}**]'
            f':{ELEM_ST[item["branch_element"]]}[**{item["branch"]}**]')


def _reset_luck_below(level: str) -> None:
    """Clear child selections when a parent luck level changes."""
    below = {"dayun": ("sel_liunian_idx", "sel_liuyue_idx", "sel_liuri_idx"),
             "liunian": ("sel_liuyue_idx", "sel_liuri_idx"),
             "liuyue": ("sel_liuri_idx",)}
    for k in below.get(level, ()):  # 流日 is the deepest level — nothing below
        st.session_state[k] = None


def _pick_luck(level: str, idx: int) -> None:
    """Card-button callback: toggle the pick and reset the levels below it."""
    key = _LUCK_KEY[level]
    st.session_state[key] = None if st.session_state.get(key) == idx else idx
    _reset_luck_below(level)


def _luck_chain(chart: dict) -> list[tuple[str, dict, str]]:
    """Selected 大运→流年→流月→流日 chain as (kind, item, sub-label) tuples.

    Each level appears only if the level above it is selected. The `item` of
    every level carries ganzhi/stem/branch, so table columns and relations can
    be derived uniformly. Stops at the deepest selected level.
    """
    en = _ui_code() == "en"
    day_stem = chart["day_master"]["stem"]
    chain: list[tuple[str, dict, str]] = []

    dy = chart["luck"]["da_yun"]
    di = st.session_state.get("sel_dayun_idx")
    if not isinstance(di, int) or not (0 <= di < len(dy)):
        return chain
    d = dy[di]
    chain.append(("dayun", d, (f'{d["start_year"]} · nominal age {d["start_age"]}' if en
                               else f'{d["start_age"]}虚岁 · {d["start_year"]}')))

    ln_list = d["liu_nian"]
    li = st.session_state.get("sel_liunian_idx")
    if not isinstance(li, int) or not (0 <= li < len(ln_list)):
        return chain
    ln = ln_list[li]
    chain.append(("liunian", ln, (f'{ln["year"]} · nominal age {ln["age"]}' if en
                                  else f'{ln["year"]} · {ln["age"]}虚岁')))

    ly_list = months_in_cycle(ln, day_stem)
    yi = st.session_state.get("sel_liuyue_idx")
    if not isinstance(yi, int) or not (0 <= yi < len(ly_list)):
        return chain
    ly = ly_list[yi]
    chain.append(("liuyue", ly, ly["start"]))

    lr_list = days_in_cycle(ln, ly["index"], day_stem)
    ri = st.session_state.get("sel_liuri_idx")
    if not isinstance(ri, int) or not (0 <= ri < len(lr_list)):
        return chain
    chain.append(("liuri", lr_list[ri], lr_list[ri]["date"]))
    return chain


def _sec_head(title: str, meta: str = "") -> None:
    """Classical double-rule section header (朱砂 tick · serif · rule)."""
    meta_html = f'<span class="meta">{html.escape(meta)}</span>' if meta else ""
    st.markdown(
        f'<div class="sec-head"><span class="tick"></span>'
        f'<h4>{html.escape(title)}</h4><span class="line"></span>{meta_html}</div>',
        unsafe_allow_html=True)


_LUCK_HEAD = {"dayun": "col_dayun", "liunian": "col_liunian",
              "liuyue": "col_liuyue", "liuri": "col_liuri"}


def render_relations(chart: dict, luck_chain: list) -> None:
    """本命 (and, with a luck selection, 运势) stem/branch relation lines."""
    rel = chart["relations"]
    rows = [(T["rel_natal_stem"], rel["stems"]),
            (T["rel_natal_branch"], rel["branches"])]
    extra_s = [item["stem"] for _, item, _ in luck_chain]
    extra_b = [item["branch"] for _, item, _ in luck_chain]
    if extra_s:
        natal_s = [p["stem"] for p in chart["pillars"].values() if p]
        natal_b = [p["branch"] for p in chart["pillars"].values() if p]
        luck_s = [r for r in stem_relations(natal_s + extra_s)
                  if r not in rel["stems"]]
        luck_b = [r for r in branch_relations(natal_b + extra_b)
                  if r not in rel["branches"]]
        rows += [(T["rel_luck_stem"], luck_s), (T["rel_luck_branch"], luck_b)]
    lines = "".join(
        f'<div><span class="rk">{k}</span><span class="rv">'
        + (" · ".join(v) if v else f'<span class="bz-muted">{T["rel_none"]}</span>')
        + "</span></div>" for k, v in rows
    )
    st.markdown(f'<div class="rel-block">{lines}</div>', unsafe_allow_html=True)


def _luck_level_label(level: str, ctx: str = "") -> None:
    """Row heading before a luck card row, e.g. '流月 · 2022年 壬午'."""
    ctx_html = f'<span class="ctx">· {html.escape(ctx)}</span>' if ctx else ""
    st.markdown(
        f'<div class="luck-level"><span class="lv">{T[_LUCK_HEAD[level]]}</span>'
        f'{ctx_html}</div>', unsafe_allow_html=True)


def _luck_card_row(level: str, items: list, top_fn, now_idx: int = -1) -> None:
    """One horizontal row of clickable ganzhi cards for a luck level.

    top_fn(item) → the small first line (age/year/月/date). The selected card
    renders as a primary button; `now_idx` marks the current period.
    """
    sel = st.session_state.get(_LUCK_KEY[level])
    with st.container(key=f"luckrow_{level}"):
        for i, it in enumerate(items):
            now = tr(" ·今", " ·now") if i == now_idx else ""
            god = it["ten_god"] if _ui_code() == "zh" else TEN_GOD_EN[it["ten_god"]]
            label = f"{top_fn(it)}{now}\n\n{_gz_md(it)}\n\n{god}"
            st.button(label, key=f"lk_{level}_{i}",
                      type="primary" if sel == i else "secondary",
                      on_click=_pick_luck, args=(level, i))


def render_dayun_section(chart: dict) -> None:
    """大运 section — its own clickable ganzhi-card row."""
    luck = chart["luck"]
    _sec_head(T["dayun_title"])
    direction = (T["dir_forward"] if luck["direction"] == "forward"
                 else T["dir_reverse"])
    if chart["meta"]["approximate_time"]:
        st.caption(tr("下列大运以正午暂估，实际范围见上方。", "Noon estimates only. See the range above."))
    else:
        st.caption(T["qiyun_caption"].format(
            dir=direction, date=luck["start_solar_date"],
            y=luck["start_elapsed"]["years"], m=luck["start_elapsed"]["months"],
            d=luck["start_elapsed"]["days"]) + " · " + T["dayun_hint"])
    dy = luck["da_yun"]
    dy_now = current_luck_index(chart) if not chart["meta"]["approximate_time"] else -1
    _luck_card_row("dayun", dy,
                   lambda d: f'{d["start_age"]}{tr("虚岁", " nominal")}·{d["start_year"]}', dy_now)


def render_liu_section(chart: dict) -> None:
    """流年 · 流月 · 流日 — a section separate from 大运, shown after a pick."""
    luck = chart["luck"]
    day_stem = chart["day_master"]["stem"]
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    this_year = flow_year(today)
    _sec_head(T["sec_liu"])

    dy = luck["da_yun"]
    di = st.session_state.get("sel_dayun_idx")
    if not isinstance(di, int) or not (0 <= di < len(dy)):
        st.caption(T["liu_empty"])
        return

    ln = dy[di]["liu_nian"]
    ln_now = -1
    if not chart["meta"]["approximate_time"] and di == current_luck_index(chart):
        ln_now = next((j for j, x in enumerate(ln) if x["year"] == this_year), -1)
    start = dy[di]["start_date"]
    if chart["meta"]["approximate_time"]:
        start = tr("约 ", "about ") + str(dy[di]["start_year"])
    _luck_level_label("liunian", f'{dy[di]["ganzhi"]} · {start}')
    _luck_card_row("liunian", ln,
                   lambda x: f'{x["year"]}·{x["age"]}{tr("虚岁", " nominal")}', ln_now)
    li = st.session_state.get("sel_liunian_idx")
    if not isinstance(li, int) or not (0 <= li < len(ln)):
        st.caption(T["liunian_hint"])
        return

    year_item = ln[li]
    if year_item["partial"] and not chart["meta"]["approximate_time"]:
        last = dt.date.fromisoformat(year_item["end_date"]) - dt.timedelta(days=1)
        st.caption(tr("交运流年 · 本步大运适用日期", "Shared year · Dates in this cycle")
                   + f' {year_item["start_date"]} – {last}')
    ly = months_in_cycle(year_item, day_stem)
    _luck_level_label("liuyue", f'{ln[li]["year"]} · {ln[li]["ganzhi"]}')
    _luck_card_row("liuyue", ly, lambda k: k["start"][:7])
    yi = st.session_state.get("sel_liuyue_idx")
    if not isinstance(yi, int) or not (0 <= yi < len(ly)):
        st.caption(T["liuyue_hint"])
        return

    lr = days_in_cycle(year_item, ly[yi]["index"], day_stem)
    _luck_level_label("liuri", f'{ly[yi]["start"]} {ly[yi]["start_time"]} UTC+8 · {ly[yi]["ganzhi"]}')
    _luck_card_row("liuri", lr, lambda k: k["md"])
    ri = st.session_state.get("sel_liuri_idx")
    if isinstance(ri, int) and 0 <= ri < len(lr):
        st.caption(f'{lr[ri]["date"]} · {lr[ri]["start_time"]}–{lr[ri]["end_time"]} UTC+8')
    st.caption(T["liuri_hint"])


with tab_chart:
    if chart_err:
        st.error(T["chart_error"].format(err=chart_err))
    else:
        if note := chart_data["meta"].get("time_note_" + _ui_code()):
            if chart_data["meta"]["approximate_time"] or chart_data["meta"].get("solar", {}).get("near_boundary"):
                st.warning(note)
            else:
                st.caption(note)
        if client_now["name"].strip():
            render_subject_header(client_now, chart_data)
        else:
            st.info(T["empty_client_info"])
        findings = analyze(chart_data)
        if question := client_now["consultation_focus"].strip():
            label, answer = focus_reading(question, chart_data, findings, s.ui_lang)
            with st.container(border=True):
                st.caption(tr("本次咨询重点", "Consultation focus"))
                st.text(label)
                if answer:
                    st.write(answer)
                    st.caption(tr("本地规则初读 · 仅供文化参考", "Local rules · For cultural reflection only"))
                else:
                    st.caption(tr("问题已记录，供顾问撰写答复。", "Question saved for the practitioner to address."))
        uncertain = chart_data["meta"]["ambiguous_pillars"]
        luck_chain = [] if uncertain else _luck_chain(chart_data)
        _sec_head(T["sec_chart"], T["sec_chart_meta"])
        render_pillar_cards(chart_data, luck_chain)
        render_relations(chart_data, luck_chain)
        dm = next(f for f in findings if f["rule_id"] == "R-DM-01")
        selection = dm["conclusion"]
        st.markdown(tr("**用神取舍**　", "**Element selection**　") + describe(selection, s.ui_lang))
        if selection["status"] == "conditional":
            st.caption(tr("须先核实成立条件，不据此补益。", "Confirm the underlying conditions before drawing any conclusion."))
        with st.expander(tr("旺衰、格局与用神 · 核对依据", "Strength, pattern and element selection")):
            for heading, lines in core_sections(dm["core"], s.ui_lang):
                st.markdown(f"**{heading}**")
                for line in lines:
                    st.write(line)
            st.caption(tr("仅分析原局。月支单独看，同五行藏干计根，日干不计透出。合会配对不自动作化。",
                          "Natal chart only. The month branch is separate. Roots share the day element. Exposure excludes the day stem."))
        st.caption(T["stage_note"] + " " + T["shensha_note"])
        _sec_head(T["sec_wuxing"])
        render_element_counts(chart_data)
        if not uncertain:
            render_dayun_section(chart_data)
            render_liu_section(chart_data)
            if luck_chain:
                segment = (s.sel_dayun_idx, s.sel_liunian_idx if len(luck_chain) > 1 else None)
                period_title = tr("所选岁运取用", "Selected period assessment")
            else:
                today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
                segment = period_indices_on(chart_data, today)
                period_title = tr("当前岁运取用", "Current period assessment")
            period, dynamic, final = period_assessment(chart_data, dm["core"], segment)
            lines = period_summary(period, final, s.ui_lang)
            st.markdown(f"**{period_title}**　{lines[0]}")
            if period["status"] != "withheld":
                st.write(lines[2])
                with st.expander(tr("岁运流通与合化依据", "Period flow and combination evidence")):
                    st.caption(tr("仅看大运和流年。内部报告按生成日期取当期。",
                                  "Decade and year only. Internal reports use the generation date."))
                    for line in [lines[1], *lines[3:], *transform_lines(period["transform"], s.ui_lang)]:
                        st.write(line)
            if dynamic:
                with st.expander(tr("歲運四法 · 逐法覆核", "Period methods · Chinese analysis")):
                    st.caption(f'{dynamic["start"]} 至 {dynamic["end"]}（不含末日） · 以下是四法依據')
                    st.text(dynamic["summary"])
                    for line in dynamic["changes"]:
                        st.text(line)
                    for method in dynamic["methods"]:
                        st.markdown("**" + method["name"] + "**")
                        st.text(method["summary"])
                        for field, title in (("evidence","依據"),("counter","反證"),("conditions","條件")):
                            if method[field]:
                                st.text(title + "　" + "　".join(method[field]))
                    for line in dynamic["counter"] + dynamic["conditions"]:
                        st.caption(line)
        with st.expander(T["findings_expander"]):
            st.caption(T["findings_caption"])
            strength_label = {"high": T["strength_high"],
                              "medium": T["strength_medium"],
                              "low": T["strength_low"]}
            review_label = {
                "system_generated": "系统生成" if _ui_code() == "zh" else "System",
                "needs_practitioner_review": "待复核" if _ui_code() == "zh" else "Review needed",
                "confirmed": "已确认" if _ui_code() == "zh" else "Confirmed",
                "rejected": "不采用" if _ui_code() == "zh" else "Rejected",
            }
            rows = findings_table(findings, _ui_code())
            lines = [
                f"| {T['th_rule']} | {T['th_finding']} | {T['th_strength']} "
                f"| {T['th_evidence']} | {T['th_source']} | {T['th_excerpt']} "
                f"| {T['th_review']} |",
                "| --- | --- | --- | --- | --- | --- | --- |",
            ]
            for r in rows:
                excerpt = str(r["source_excerpt"]).replace("|", "/")
                lines.append(
                    f"| `{r['rule_id']}` | {r['finding']} "
                    f"| {strength_label.get(r['strength'], r['strength'])} "
                    f"| {r['evidence']} | {r['source']} | {excerpt} "
                    f"| {review_label.get(r['review_state'], r['review_state'])} |"
                )
            st.markdown("\n".join(lines))
        st.caption(T["engine_caption"].format(
            engine=chart_data["meta"]["engine"],
            backend=chart_data["meta"]["backend"],
            bj=chart_data["meta"]["beijing_time"]))
        st.caption(T["planned_caption"])


# ---------------------------------------------------------------------------
# Tab 2 — editable report draft
# ---------------------------------------------------------------------------

with tab_agent:
    from agent_ui import agent_panel
    agent_panel(chart_data, (s.case_id, client_now["name"], s.get("chart_cache", (None,))[0]), LLM, tr)


with tab_editor:
    if not s.draft_meta:
        st.info(T["editor_empty"])
    elif stale:
        st.warning(tr("资料或报告选项已更改。请重新生成，或在版本页恢复原案。", "Inputs changed. Regenerate or restore the original case in Versions."))
        workflow.preserve_edits(s)
        # Keep the editor's widget value when Streamlit removes the hidden widget.
        s.draft_text = s.draft_text
    else:
        meta = st.session_state.draft_meta or {}
        prof_a = T["audience_opts"].get(meta.get("audience", ""), "")
        prof_m = T["classical_mode_opts"].get(meta.get("classical_mode", ""), "")
        profile_s = f" · {prof_a}·{prof_m}" if prof_a and prof_m else ""
        st.caption(T["meta_caption"].format(
            lang=st.session_state.draft_lang,
            at=meta.get("generated_at", "—")) + profile_s)
        problems = verify_report(meta, s.draft_lang, s.draft_text)
        if problems:
            st.error(tr("核对未通过，已暂停审批。请还原版本或修正：", "Approval paused. Restore or correct: ") + " · ".join(problems))
        else:
            st.caption(tr("✓ 已核对客户、出生资料、命盘总览及免责声明。解读内容仍须人工复核。",
                          "✓ Client, birth data, chart overview and disclaimer checked. Review the interpretation manually."))
        if meta["audience"] == "internal":
            st.warning(tr("内部版含审核资料，请勿直接交付。", "Internal review only. Do not send to clients."))
        if meta["ai_used"]:
            st.info(tr("此版本使用过 AI 文字辅助。", "AI-assisted text in this version."))
        if chart_data["meta"].get("ambiguous_pillars"):
            st.warning(chart_data["meta"]["time_note_" + _ui_code()])
            st.checkbox(tr("已核对候选命盘，接受正午暂估的局限", "I reviewed the alternatives and accept the noon estimate."), key="confirmed_time")
        st.markdown(f"#### {T['preview_label']}")
        st.markdown(
            draft_to_html_fragment(
                st.session_state.draft_text,
                theme=_theme_type(),
            ),
            unsafe_allow_html=True,
        )
        with st.expander(T["source_editor_label"]):
            st.text_area(T["editor_label"], key="draft_text", height=460, on_change=cb_edit,
                         label_visibility="collapsed")
        text = st.session_state.draft_text
        st.caption(T["count_caption"].format(chars=len(text), words=len(text.split())))

        c1, c2, c3 = st.columns([1, 1, 2])
        with c1:
            st.button(T["save_version_btn"], width="stretch",
                      on_click=cb_save_version, disabled=not draft_ready)
        with c2:
            if approved:
                st.button(T["revoke_btn"], width="stretch",
                          on_click=cb_revoke_approval)
            else:
                st.button(T["approve_btn"], type="primary", width="stretch",
                          on_click=cb_approve, disabled=not _can_approve())
        with c3:
            if approved:
                st.success(T["approved_msg"])
            elif edited_after:
                st.warning(T["edited_msg"])
            else:
                st.caption(T["approval_caption"])

        with st.expander(T["ai_expander"]):
            if LLM.available:
                task = st.selectbox(
                    T["ai_task_label"], list(TASK_CODES), key="ai_task",
                    format_func=lambda c: T["ai_task_labels"][c])
                instructions = st.text_input(T["ai_instructions_label"], key="ai_instructions")
                st.warning(tr("只外送下方七节叙述及指示。请检查手写内容是否含个人资料，取得授权再发送。",
                              "Only the seven narrative sections and instructions below leave this device. Check edits for private data and obtain consent."))
                if task == "translate":
                    st.caption(tr("翻译第 2–8 节，其他章节按原始命盘以目标语言重新生成。原稿保存在版本页。",
                                  "Translate sections 2–8. Other sections are rebuilt locally in the target language. The original draft is saved."))
                try:
                    payload, target, extra = ai_edit.prepare(meta, text, s.draft_lang, task, instructions)
                    host = urlsplit(LLM.base_url).hostname
                    prompt = user_prompt(task, payload, target, extra)
                    st.text(f"{host} · {LLM.model} · {target}")
                    st.code(prompt, language=None, wrap_lines=True)
                    source = workflow.fingerprint(s)
                    request_id = workflow.digest(source, prompt, LLM.base_url, LLM.model)
                    consent = st.checkbox(tr("已核对外送内容并获授权", "I reviewed and authorized this request"),
                                          key="consent_" + request_id)
                    if st.button(T["ai_run_btn"], key="ai_run", disabled=not consent):
                        s.ai_result = None
                        with st.spinner(T["ai_running"]):
                            result = LLM.assist(task, payload, target, extra)
                            revised = ai_edit.assemble(meta, text, task, payload, target, result)
                            s.ai_result = dict(text=revised, lang=target, source=source, request=request_id)
                    if s.ai_result and s.ai_result["request"] != request_id:
                        s.ai_result = None
                except (ValueError, RuntimeError) as exc:
                    s.ai_result = None
                    st.error(str(exc))
                if s.ai_result:
                    st.caption(T["ai_result_caption"])
                    st.text_area("ai_preview", value=s.ai_result["text"],
                                 height=240, disabled=True,
                                 label_visibility="collapsed")
                    a1, a2, _ = st.columns([1, 1, 2])
                    a1.button(T["ai_apply"], key="ai_apply_btn", type="primary",
                              on_click=cb_apply_ai)
                    a2.button(T["ai_discard"], key="ai_discard_btn",
                              on_click=cb_discard_ai)
                st.caption(T["ai_ready_caption"].format(provider=LLM.name))
            else:
                st.selectbox(T["ai_task_label"],
                             list(T["ai_task_labels"].values()), disabled=True)
                st.button(T["ai_run_btn"], disabled=True)
                st.caption(T["ai_caption"].format(provider=LLM.name))


# ---------------------------------------------------------------------------
# Tab 3 — versions + export
# ---------------------------------------------------------------------------

with tab_export:
    st.markdown(f"#### {T['versions_header']}")
    st.caption(tr("版本只保留在本次会话中。新建客户不会清空版本，刷新页面可能丢失记录。",
                  "Versions last for this session. New client keeps them. Reloading may discard them."))
    if not st.session_state.versions:
        st.caption(T["versions_empty"])
    else:
        query = st.text_input(tr("查找姓名或咨询问题", "Find a name or question"), key="version_query").strip().casefold()
        for idx in range(len(st.session_state.versions) - 1, -1, -1):
            v = st.session_state.versions[idx]
            saved_client = v["meta"]["client"]
            if query and query not in (saved_client["name"] + " " + saved_client["consultation_focus"]).casefold():
                continue
            badge = T["badge_approved"] if v["approved"] else T["badge_draft"]
            v_a = T["audience_opts"].get(v.get("audience", ""), "")
            v_m = T["classical_mode_opts"].get(v.get("classical_mode", "guarded"), "")
            v_label = f" · {v_a}·{v_m}" if v_a and v_m else ""
            name = saved_client["name"].replace("[", "［").replace("]", "］")
            with st.expander(f"v{idx + 1} · {name} · {v['saved_at']} · {v['lang']}"
                             f"{v_label} · {badge}"):
                st.text(f'{saved_client["birth_date"]} · {saved_client["tz"]} · {saved_client["consultation_focus"]}')
                st.text(v["text"][:1200] + ("\n…" if len(v["text"]) > 1200 else ""))
                b1, b2, _ = st.columns([1, 1, 3])
                b1.button(T["restore_btn"], key=f"restore_{idx}",
                          on_click=cb_restore_version, args=(idx,))
                b2.button(T["delete_btn"], key=f"delete_{idx}",
                          on_click=cb_delete_version, args=(idx,))

    st.markdown(f"#### {T['export_header']}")
    if not draft_ready:
        st.caption(T["export_no_draft"])
    elif not approved:
        st.warning(T["export_locked"])
    if approved:
        meta = s.draft_meta
        if meta["audience"] == "internal":
            st.warning(tr("内部复核专用 · 含内部信息", "Internal review only · includes private notes"))
        st.text(f"{meta['client']['name']} · {s.draft_lang} · {T['audience_opts'][meta['audience']]} · {meta['generated_at']}")
        fname = workflow.filename(meta, s.draft_lang, s.approved_hash)
        e1, e2, e3 = st.columns(3)
        e1.download_button(T["dl_html"], data=draft_to_html_document(s.draft_text, s.draft_lang),
                           file_name=f"{fname}.html", mime="text/html", width="stretch")
        e2.download_button(T["dl_txt"], data=s.draft_text, file_name=f"{fname}.txt",
                           mime="text/plain", width="stretch")
        with e3:
            try:
                cache = s.get("pdf_cache")
                if not cache or cache[0] != s.approved_hash:
                    s.pdf_cache = (s.approved_hash, draft_to_pdf(s.draft_text))
                e3.download_button(T["dl_pdf"], data=s.pdf_cache[1],
                                   file_name=f"{fname}.pdf", mime="application/pdf", width="stretch")
            except Exception as exc:
                error = str(exc) if isinstance(exc, ValueError) and str(exc).startswith("Unsupported PDF") else type(exc).__name__
                st.error(T["pdf_error"].format(err=error))

st.markdown("---")
st.caption(T["footer"])
