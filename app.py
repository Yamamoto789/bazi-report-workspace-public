"""Bilingual Streamlit workspace for chart calculation, draft review and export."""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import re

import streamlit as st

from bazi_engine import (TEN_GOD_EN, branch_relations, calculate_bazi,
                         derive_column, liu_ri, liu_yue, stem_relations)
from knowledge_base import get_kb
from llm_provider import TASK_CODES, load_provider
from pdf_export import PDF_AVAILABLE, draft_to_pdf
from report_renderer import draft_to_html_document, draft_to_html_fragment
from rule_engine import (CLASSICAL_MODES, analyze, classical_risk_section,
                         dayun_details, findings_table, render_sections,
                         source_appendix, source_details, strip_rule_ids)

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

APP_TITLE = "Bazi Report Workspace"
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
        "client_info_caption": "信息仅保存在当前浏览器会话中。",
        "name_label": "客户姓名 *",
        "name_placeholder": "例:陈伟 / Chen Wei",
        "sex_label": "性别(排盘约定)",
        "sex_help": "用于第二阶段确定大运顺逆。",
        "sex_male": "男",
        "sex_female": "女",
        "birth_date_label": "出生日期",
        "time_unknown_label": "出生时辰未知",
        "time_unknown_help": "命盘将省略时柱。",
        "birth_time_label": "出生时间(当地)",
        "birthplace_label": "出生地",
        "birthplace_placeholder": "城市, 国家——例:广州, 中国",
        "tz_label": "时区",
        "tz_help": "用于第二阶段的真太阳时与节气分界计算。",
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
        "planned_caption": "后续计划:流月流日流时、真太阳时(需出生地经度)。",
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
        "subj_dm": "日主", "subj_truesolar": "真太阳时", "subj_term": "出生节气",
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
                      "空亡按各柱自身旬空。",
        "shensha_note": "神煞为精选古法子集(天乙/天德/月德/文昌/禄神/羊刃/将星/华盖/"
                        "驿马/桃花/孤辰/寡宿),口径见引擎文档。",
        "prosperity_label": "旺相休囚死(按月令)",
        "dayun_hint": "点选一步大运下方展开流年;选中即作为柱卡并入上方四柱,再点一次取消。",
        "liunian_hint": "点选流年查看流月;选中即作为柱卡并入上方四柱。",
        "engine_caption": "确定性排盘 · {engine} · {backend} · 年/月柱按节气瞬时(换算东八区 {bj})划分,"
                          "日/时柱按出生地当地时间;不使用 LLM。",
        "approx_note": "时辰未知:年/月柱按正午 12:00 估算(极近节气分界时可能有偏差),时柱从缺。",
        "chart_error": "排盘失败:{err}",
        "card_client": "客户", "card_sex": "性别", "card_born": "出生",
        "card_birthplace": "出生地", "card_tz": "时区", "card_report_lang": "报告语言",
        "time_unknown_short": "未知",
        "editor_empty": "尚无草稿。请在侧栏填写客户信息、选择报告语言,然后点击**生成客户报告**。",
        "meta_caption": "语言:**{lang}** · 生成:{at} · 来源:本地模板(未使用 AI)",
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
        "footer": "工作流:客户信息 → 确定性排盘(第二阶段)→ 本地规则草稿(第三阶段)→ "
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
        "client_info_caption": "Details stay in this browser session only.",
        "name_label": "Client name *",
        "name_placeholder": "e.g. Chen Wei / 陈伟",
        "sex_label": "Sex (chart convention)",
        "sex_help": "Determines the luck-cycle direction in Phase 2.",
        "sex_male": "Male",
        "sex_female": "Female",
        "birth_date_label": "Birth date",
        "time_unknown_label": "Birth time unknown",
        "time_unknown_help": "The hour pillar will be omitted from the chart.",
        "birth_time_label": "Birth time (local)",
        "birthplace_label": "Birthplace",
        "birthplace_placeholder": "City, Country — e.g. Guangzhou, China",
        "tz_label": "Time zone",
        "tz_help": "Used for true-solar-time and solar-term boundaries in Phase 2.",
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
        "planned_caption": "Coming next: monthly/daily/hourly cycles and true solar "
                           "time (needs birthplace longitude).",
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
        "subj_dm": "Day master", "subj_truesolar": "True solar time",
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
                      "Void 空亡 uses each pillar's own decade.",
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
                          "pillars follow the birthplace local clock; no LLM involved.",
        "approx_note": "Birth time unknown: year/month pillars estimated at 12:00 noon (may "
                       "shift if the birth was very close to a solar-term boundary); the hour "
                       "pillar is omitted.",
        "chart_error": "Chart calculation failed: {err}",
        "card_client": "Client", "card_sex": "Sex", "card_born": "Born",
        "card_birthplace": "Birthplace", "card_tz": "Time zone",
        "card_report_lang": "Report language",
        "time_unknown_short": "Unknown",
        "editor_empty": "No draft yet. Fill in the client details in the sidebar, choose a "
                        "report language, then click **Generate Client Report**.",
        "meta_caption": "Language: **{lang}** · Generated: {at} · Source: local templates (no LLM)",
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
        "footer": "Workflow: client details → deterministic chart (Phase 2) → local "
                  "rule-based draft (Phase 3) → practitioner edit & approval → export. The "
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
# Five-element reference data + static sample chart (replaced in Phase 2)
# ---------------------------------------------------------------------------

ELEMENTS = {
    "wood":  {"zh": "木", "en": "Wood",  "css": "var(--el-wood)"},
    "fire":  {"zh": "火", "en": "Fire",  "css": "var(--el-fire)"},
    "earth": {"zh": "土", "en": "Earth", "css": "var(--el-earth)"},
    "metal": {"zh": "金", "en": "Metal", "css": "var(--el-metal)"},
    "water": {"zh": "水", "en": "Water", "css": "var(--el-water)"},
}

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

ELEMENT_ORDER = ["wood", "fire", "earth", "metal", "water"]


STAGE_EN = {
    "长生": "Growth", "沐浴": "Bath", "冠带": "Capping", "临官": "Establish",
    "帝旺": "Peak", "衰": "Decline", "病": "Illness", "死": "Death",
    "墓": "Tomb", "绝": "Severing", "胎": "Conception", "养": "Nurture",
}


def tg_label(ten_god_zh: str) -> str:
    """Bilingual Ten God label, e.g. '比肩 · Friend'."""
    return f"{ten_god_zh} · {TEN_GOD_EN.get(ten_god_zh, ten_god_zh)}"


def compute_chart(client: dict) -> tuple[dict | None, str | None]:
    """Run the deterministic engine for the current sidebar inputs."""
    try:
        return calculate_bazi(
            client["birth_date"],
            None if client["time_unknown"] else client["birth_time"],
            client["tz"],
            client["gender"],
        ), None
    except Exception as exc:  # surfaced in the UI; engine is deterministic
        return None, str(exc)


# ---------------------------------------------------------------------------
# Local draft templates (deterministic, bilingual — refined in Phase 3/4)
# ---------------------------------------------------------------------------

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

    if zh:
        hour_s = p["hour"]["ganzhi"] if p["hour"] else "(时柱从缺)"
        dist = " ".join(f"{e_zh[k]}{counts[k]}" for k in ELEMENT_ORDER)
        dy_s = "、".join(f"{d['ganzhi']}({d['start_age']}岁)" for d in dy4)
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
            lines.append("- 注:时辰未知,年/月柱按正午 12:00 估算,时柱从缺。")
        return "\n".join(lines)

    hour_s = p["hour"]["ganzhi"] if p["hour"] else "(hour pillar omitted)"
    dist = ", ".join(f"{e_en[k]} {counts[k]}" for k in ELEMENT_ORDER)
    dy_s = ", ".join(f"{d['ganzhi']} (age {d['start_age']})" for d in dy4)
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
        lines.append("- Note: birth time unknown — year/month pillars estimated "
                     "at 12:00 noon; hour pillar omitted.")
    return "\n".join(lines)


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

AUDIENCES = ("internal", "client")
DEPTHS = ("detailed",)


def effective_classical_mode(audience: str, mode: str) -> str:
    """Client delivery is always protected by the guarded reading mode."""
    if audience == "client":
        return "guarded"
    return mode if mode in CLASSICAL_MODES else "guarded"


def build_draft(client: dict, lang: str, generated_at: str,
                chart: dict | None = None, audience: str = "internal",
                depth: str = "detailed",
                classical_mode: str = "guarded") -> str:
    """Assemble one full report for an audience × classical-risk profile.

    audience: "internal" keeps rule IDs, the review note and the source
              appendix; "client" strips rule IDs, drops the appendix and
              opens with a warm greeting instead.
    depth is retained as a backwards-compatible argument but all generated
    reports now use the complete detailed structure.
    classical_mode: "guarded" softens harsh source wording;
                    "unfiltered" is an internal historical-context mode.

    All content is deterministic local rendering — no LLM.
    """
    zh = lang == "中文"
    depth = "detailed"
    if classical_mode not in CLASSICAL_MODES:
        raise ValueError(f"unknown classical mode: {classical_mode}")
    classical_mode = effective_classical_mode(audience, classical_mode)
    name = client["name"].strip()
    place = client["birthplace"].strip() or ("未填写" if zh else "not provided")
    date_s = client["birth_date"].strftime("%Y-%m-%d")
    time_s = _birth_time_text(client, lang)
    tz = client["tz"]

    findings = analyze(chart) if chart else []
    if chart:
        secs = render_sections(findings, lang)
    else:
        pending = ("(排盘不可用,本节待补。)" if zh
                   else "(Chart unavailable — section pending.)")
        secs = {k: pending for k in
                ("personality", "wealth", "marriage", "family_origin",
                 "career", "children", "guidance")}

    dm = next((f for f in findings if f["rule_id"] == "R-DM-01"), None)
    if dm is None:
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
    focus = client.get("consultation_focus", "").strip()
    if focus:
        overview += (f"\n- 本次咨询重点:{focus}" if zh
                     else f"\n- Consultation focus: {focus}")
    if dm_line:
        overview += "\n" + dm_line
    sections = [("overview", overview)]
    for key in ("personality", "wealth", "marriage", "family_origin",
                "career", "children", "guidance"):
        sections.append((key, secs[key]))
    if chart:
        sections.append(("dayun", dayun_details(chart, lang)))
        sections.append(("classical", classical_risk_section(
            chart, findings, lang, classical_mode,
            client_safe=(audience == "client"))))
    else:
        sections.append(("classical", "(排盘不可用,古籍风险层待补。)" if zh else
                         "(Chart unavailable — classical risk layer pending.)"))
    sections.append(("disclaimer", _DISCLAIMER_ZH if zh else _DISCLAIMER_EN))

    for i, (key, body) in enumerate(sections):
        t_zh, t_en = REPORT_SECTION_TITLES[key]
        heading = f"## {_ZH_NUMS[i]}、{t_zh}" if zh else f"## {i + 1}. {t_en}"
        parts.append(f"{heading}\n{body}")

    # --- tail: appendix + signature (internal) or plain signature (client) --
    if audience == "internal":
        pairs = source_appendix(findings)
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
                         "reviewed, approved and owned by the practitioner.")
    else:
        parts.append("—\n本报告由您的执业顾问依传统四柱体系整理并审定。" if zh else
                     "—\nPrepared and reviewed for you by your consulting "
                     "practitioner.")

    text = "\n\n".join(parts)
    if audience == "client":
        text = strip_rule_ids(text)
    return text


# ---------------------------------------------------------------------------
# Session state + callbacks
# ---------------------------------------------------------------------------

_STATE_DEFAULTS = {
    "draft_text": "",
    "draft_lang": "English",
    "draft_meta": None,      # dict: client snapshot + generated_at
    "approved_hash": None,   # sha256 of the approved draft text
    "versions": [],          # list of dicts: saved_at, lang, text, approved
    "ui_lang": "中文",
    "ai_result": None,       # pending AI output awaiting review
    "review_notes": "",      # practitioner-only review context
}

for _k, _v in _STATE_DEFAULTS.items():
    st.session_state.setdefault(_k, _v)


def _text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _current_client() -> dict:
    s = st.session_state
    return {
        "name": s.get("client_name", ""),
        "gender": s.get("client_gender", "Male"),
        "birth_date": s.get("client_birth_date", dt.date(1990, 6, 15)),
        "birth_time": s.get("client_birth_time", dt.time(12, 0)),
        "time_unknown": s.get("client_time_unknown", False),
        "birthplace": s.get("client_birthplace", ""),
        "tz": s.get("client_tz", DEFAULT_TZ),
        "consultation_focus": s.get("consultation_focus", ""),
        "fact_notes": s.get("fact_notes", ""),
        "review_notes": s.get("review_notes", ""),
    }


def _profile() -> tuple[str, str]:
    return (st.session_state.get("report_audience", "internal"),
            st.session_state.get("classical_mode", "guarded"))


def _append_version(text: str, lang: str, audience: str, depth: str,
                    approved: bool = False,
                    classical_mode: str = "guarded") -> None:
    st.session_state.versions.append({
        "saved_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "lang": lang, "text": text, "approved": approved,
        "audience": audience, "depth": depth, "classical_mode": classical_mode,
    })


def cb_generate_draft() -> None:
    client = _current_client()
    if not client["name"].strip():
        st.session_state["flash_warning"] = True
        return
    lang = st.session_state.get("report_lang", "English")
    audience, classical_mode = _profile()
    classical_mode = effective_classical_mode(audience, classical_mode)
    generated_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    chart_data, _err = compute_chart(client)
    text = build_draft(client, lang, generated_at, chart_data, audience,
                       "detailed", classical_mode)
    st.session_state.draft_text = text
    st.session_state.draft_lang = lang
    st.session_state.draft_meta = {"client": client, "generated_at": generated_at,
                                   "audience": audience, "depth": "detailed",
                                   "classical_mode": classical_mode}
    st.session_state.approved_hash = None
    _append_version(text, lang, audience, "detailed",
                    classical_mode=classical_mode)
    st.toast(_t()["toast_generated"].format(lang=lang), icon="📝")


def cb_generate_matrix() -> None:
    """Generate all safe audience × classical-mode detailed versions."""
    client = _current_client()
    if not client["name"].strip():
        st.session_state["flash_warning"] = True
        return
    lang = st.session_state.get("report_lang", "English")
    sel_audience, sel_mode = _profile()
    sel_mode = effective_classical_mode(sel_audience, sel_mode)
    generated_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    chart_data, _err = compute_chart(client)
    profiles = (("internal", "guarded"), ("internal", "unfiltered"),
                ("client", "guarded"))
    for audience, classical_mode in profiles:
        text = build_draft(client, lang, generated_at, chart_data,
                           audience, "detailed", classical_mode)
        _append_version(text, lang, audience, "detailed",
                        classical_mode=classical_mode)
        if (audience, classical_mode) == (sel_audience, sel_mode):
            st.session_state.draft_text = text
    st.session_state.draft_lang = lang
    st.session_state.draft_meta = {"client": client, "generated_at": generated_at,
                                   "audience": sel_audience, "depth": "detailed",
                                   "classical_mode": sel_mode}
    st.session_state.approved_hash = None
    st.toast(_t()["toast_matrix"], icon="🧩")


def cb_approve() -> None:
    st.session_state.approved_hash = _text_hash(st.session_state.draft_text)
    st.toast(_t()["toast_approved"], icon="✅")


def cb_revoke_approval() -> None:
    st.session_state.approved_hash = None
    st.toast(_t()["toast_revoked"], icon="↩️")


def cb_save_version() -> None:
    meta = st.session_state.draft_meta or {}
    _append_version(st.session_state.draft_text, st.session_state.draft_lang,
                    meta.get("audience", ""), meta.get("depth", ""),
                    approved=_is_approved(),
                    classical_mode=meta.get("classical_mode", "guarded"))
    st.toast(_t()["toast_saved"].format(n=len(st.session_state.versions)), icon="💾")


def cb_restore_version(idx: int) -> None:
    v = st.session_state.versions[idx]
    st.session_state.draft_text = v["text"]
    st.session_state.draft_lang = v["lang"]
    meta = dict(st.session_state.draft_meta or {})
    meta["audience"] = v.get("audience", "")
    meta["depth"] = v.get("depth", "")
    meta["classical_mode"] = v.get("classical_mode", "guarded")
    st.session_state.draft_meta = meta
    st.session_state.approved_hash = None
    st.toast(_t()["toast_restored"].format(n=idx + 1), icon="🔄")


def cb_delete_version(idx: int) -> None:
    st.session_state.versions.pop(idx)
    st.toast(_t()["toast_deleted"].format(n=idx + 1), icon="🗑️")


def cb_apply_ai() -> None:
    st.session_state.draft_text = st.session_state.ai_result
    st.session_state.ai_result = None
    st.session_state.approved_hash = None
    st.toast(_t()["toast_ai_applied"], icon="🤖")


def cb_discard_ai() -> None:
    st.session_state.ai_result = None


def _is_approved() -> bool:
    return (bool(st.session_state.draft_text.strip())
            and st.session_state.approved_hash == _text_hash(st.session_state.draft_text))


def _edited_after_approval() -> bool:
    return (st.session_state.approved_hash is not None) and not _is_approved()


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
    "muted": "#978A73", "line": "#E6DAC3", "line-strong": "#D8C7A6",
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
    "muted": "#8A7D65", "line": "#352D20", "line-strong": "#463A28",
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

    st.text_input(T["name_label"], key="client_name",
                  placeholder=T["name_placeholder"])
    st.radio(T["sex_label"], ["Male", "Female"], key="client_gender",
             horizontal=True, help=T["sex_help"],
             format_func=lambda v: T["sex_male"] if v == "Male" else T["sex_female"])
    st.date_input(T["birth_date_label"], key="client_birth_date",
                  value=dt.date(1990, 6, 15),
                  min_value=dt.date(1900, 1, 1), max_value=dt.date.today(),
                  format="YYYY-MM-DD")
    st.checkbox(T["time_unknown_label"], key="client_time_unknown",
                help=T["time_unknown_help"])
    st.time_input(T["birth_time_label"], key="client_birth_time",
                  value=dt.time(12, 0), step=300,
                  disabled=st.session_state.get("client_time_unknown", False))
    st.text_input(T["birthplace_label"], key="client_birthplace",
                  placeholder=T["birthplace_placeholder"])
    st.selectbox(T["tz_label"], TZ_OPTIONS, key="client_tz",
                 index=TZ_OPTIONS.index(DEFAULT_TZ) if DEFAULT_TZ in TZ_OPTIONS else 0,
                 help=T["tz_help"])
    st.text_area(T["consult_focus_label"], key="consultation_focus",
                 height=72, help=T["consult_focus_help"])
    st.text_area(T["fact_notes_label"], key="fact_notes",
                 height=90, help=T["fact_notes_help"])

    st.divider()
    st.markdown(f"### {T['report_draft_header']}")
    st.radio(T["report_lang_label"], ["English", "中文"], key="report_lang",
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
    st.button(T["generate_btn"], type="primary", width="stretch",
              on_click=cb_generate_draft)
    st.button(T["matrix_btn"], width="stretch",
              on_click=cb_generate_matrix)
    if st.session_state.pop("flash_warning", None):
        st.warning(T["name_warning"])
    st.caption(T["sidebar_caption"])

T = _t()

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

client_now = _current_client()
client_ready = bool(client_now["name"].strip())
draft_ready = bool(st.session_state.draft_text.strip())
approved = _is_approved()
edited_after = _edited_after_approval()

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
    + chip(draft_ready, T["chip2_on"] if draft_ready else T["chip2_off"])
    + approval_chip
    + '</div><hr class="rule">',
    unsafe_allow_html=True,
)

tab_chart, tab_editor, tab_export = st.tabs(
    [T["tab_chart"], T["tab_editor"], T["tab_export"]]
)


# ---------------------------------------------------------------------------
# Tab 1 — chart placeholder
# ---------------------------------------------------------------------------

def render_client_card(client: dict) -> None:
    if not client["name"].strip():
        st.info(T["empty_client_info"])
        return
    e = html.escape
    time_s = (T["time_unknown_short"] if client["time_unknown"]
              else client["birth_time"].strftime("%H:%M"))
    sex_s = T["sex_male"] if client["gender"] == "Male" else T["sex_female"]
    items = [
        (T["card_client"], e(client["name"])),
        (T["card_sex"], e(sex_s)),
        (T["card_born"], f'{client["birth_date"]:%Y-%m-%d} · {time_s}'),
        (T["card_birthplace"], e(client["birthplace"]) or "—"),
        (T["card_tz"], e(client["tz"])),
        (T["card_report_lang"], e(st.session_state.get("report_lang", "English"))),
    ]
    cells = "".join(
        f'<div class="cc-item"><div class="k">{k}</div><div class="v">{v}</div></div>'
        for k, v in items
    )
    st.markdown(f'<div class="client-card"><div class="cc-grid">{cells}</div></div>',
                unsafe_allow_html=True)


def render_subject_header(client: dict, chart: dict) -> None:
    """命主 header (design mockup): name · sex · 日主 chip · 真太阳时/节气/出生地."""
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
        (T["subj_truesolar"], meta["local_time"], ""),
        (T["subj_term"], e(term["name"]), after),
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
        f'<div class="p-hidden"><div class="hh">藏干</div>{hidden}</div>'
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
        cards.append(_pillar_card(
            derive_column(item["ganzhi"], day_stem),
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
    chain.append(("dayun", d, (f'{d["start_year"]} · age {d["start_age"]}' if en
                               else f'{d["start_age"]}岁 · {d["start_year"]}')))

    ln_list = d["liu_nian"]
    li = st.session_state.get("sel_liunian_idx")
    if not isinstance(li, int) or not (0 <= li < len(ln_list)):
        return chain
    ln = ln_list[li]
    chain.append(("liunian", ln, (f'{ln["year"]} · age {ln["age"]}' if en
                                  else f'{ln["year"]} · {ln["age"]}岁')))

    ly_list = liu_yue(ln["year"], day_stem)
    yi = st.session_state.get("sel_liuyue_idx")
    if not isinstance(yi, int) or not (0 <= yi < len(ly_list)):
        return chain
    ly = ly_list[yi]
    chain.append(("liuyue", ly, f'{int(ly["start"][5:7])}月 · {ly["start"]}'))

    lr_list = liu_ri(ln["year"], yi, day_stem)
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


def render_chart_table(chart: dict, luck_chain: list) -> None:
    """Professional row-aligned chart table (+ selected 大运/流年/流月/流日)."""
    en_ui = _ui_code() == "en"
    day_stem = chart["day_master"]["stem"]

    cols = []
    for role in ("year", "month", "day", "hour"):
        r_en, r_zh = PILLAR_ROLES[role]
        cols.append({"head": r_en if en_ui else r_zh,
                     "sub": r_zh if en_ui else r_en.upper(),
                     "p": chart["pillars"][role],
                     "cls": "bz-day" if role == "day" else ""})
    for kind, item, sub in luck_chain:
        cols.append({"head": T[_LUCK_HEAD[kind]], "sub": sub,
                     "p": derive_column(item["ganzhi"], day_stem),
                     "cls": "bz-luck"})

    def tengod_cell(p: dict) -> str:
        en = (f'<span class="bz-en">{TEN_GOD_EN.get(p["ten_god"], "")}</span>'
              if en_ui else "")
        return f'<span class="bz-tg">{p["ten_god"]}{en}</span>'

    def stem_cell(p: dict) -> str:
        css = ELEMENTS[p["stem_element"]]["css"]
        return f'<span class="bz-glyph2" style="color:{css}">{p["stem"]}</span>'

    def branch_cell(p: dict) -> str:
        css = ELEMENTS[p["branch_element"]]["css"]
        void_tag = (f'<span class="void-tag">{T["void_short"]}</span>'
                    if p.get("is_void") else "")
        return f'<span class="bz-glyph2" style="color:{css}">{p["branch"]}</span>{void_tag}'

    def hidden_cell(p: dict) -> str:
        return '<div class="bz-lines">' + "<br>".join(
            f'<span class="hs" style="color:{ELEMENTS[h["element"]]["css"]}">'
            f'{h["stem"]}</span>·{h["ten_god"]}' for h in p["hidden"]) + "</div>"

    def stage_cell(key: str):
        return lambda p: (f'<span title="{STAGE_EN.get(p[key], "")}">'
                          f'{p[key]}</span>')

    def shensha_cell(p: dict) -> str:
        names = p.get("shensha") or []
        if not names:
            return '<span class="bz-muted">—</span>'
        return ('<div class="bz-stars">'
                + "".join(f'<span class="star">{n}</span>' for n in names)
                + "</div>")

    def psub_cell(c: dict) -> str:
        """拼音·五行 sub-row; the natal day column also carries the 命主·元 mark."""
        p = c["p"]
        if p is None:
            return '<span class="bz-muted">—</span>'
        s_py = STEMS.get(p["stem"], ("", ""))[0]
        b_py = BRANCHES.get(p["branch"], ("", ""))[0]
        s_zh = ELEMENTS[p["stem_element"]]["zh"]
        b_zh = ELEMENTS[p["branch_element"]]["zh"]
        mark = (f'<br><span class="daymark">{T["daymark"]}</span>'
                if c["cls"] == "bz-day" else "")
        return (f'<div class="psub"><span class="py">{s_py}·{b_py}</span> · '
                f'{s_zh}·{b_zh}{mark}</div>')

    rows = [
        ("row_tengod", tengod_cell),
        ("row_stem", stem_cell),
        ("row_branch", branch_cell),
        ("row_hidden", hidden_cell),
        ("row_nayin", lambda p: p["na_yin"]),
        ("row_void", lambda p: "".join(p["void_pair"])),
        ("row_stage_day", stage_cell("stage_day")),
        ("row_stage_self", stage_cell("stage_self")),
        ("row_shensha", shensha_cell),
    ]

    head = "".join(
        f'<th class="{c["cls"]}">{c["head"]}'
        + (f'<span class="bz-sub">{c["sub"]}</span>' if c["sub"] else "")
        + "</th>" for c in cols
    )
    body = []
    for label_key, fn in rows:
        tds = "".join(
            f'<td class="{c["cls"]}">'
            + (fn(c["p"]) if c["p"] is not None else '<span class="bz-muted">—</span>')
            + "</td>" for c in cols
        )
        body.append(f'<tr><th class="rl">{T[label_key]}</th>{tds}</tr>')
    # 拼音·五行 sub-row sits directly under 地支 (design mockup)
    psub_tds = "".join(f'<td class="{c["cls"]}">{psub_cell(c)}</td>' for c in cols)
    body.insert(3, f'<tr><th class="rl"></th>{psub_tds}</tr>')
    st.markdown(
        f'<div class="bz-wrap"><table class="bz-table">'
        f'<thead><tr><th class="rl"></th>{head}</tr></thead>'
        f'<tbody>{"".join(body)}</tbody></table></div>',
        unsafe_allow_html=True,
    )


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
            now = " ·今" if i == now_idx else ""
            label = f"{top_fn(it)}{now}\n\n{_gz_md(it)}\n\n{it['ten_god']}"
            st.button(label, key=f"lk_{level}_{i}",
                      type="primary" if sel == i else "secondary",
                      on_click=_pick_luck, args=(level, i))


def render_dayun_section(chart: dict) -> None:
    """大运 section — its own clickable ganzhi-card row."""
    luck = chart["luck"]
    this_year = dt.date.today().year
    _sec_head(T["dayun_title"])
    direction = (T["dir_forward"] if luck["direction"] == "forward"
                 else T["dir_reverse"])
    st.caption(T["qiyun_caption"].format(
        dir=direction, date=luck["start_solar_date"],
        y=luck["start_elapsed"]["years"], m=luck["start_elapsed"]["months"],
        d=luck["start_elapsed"]["days"]) + " · " + T["dayun_hint"])
    dy = luck["da_yun"]
    dy_now = next((i for i, d in enumerate(dy)
                   if d["start_year"] <= this_year < d["start_year"] + 10), -1)
    _luck_card_row("dayun", dy,
                   lambda d: f'{d["start_age"]}岁·{d["start_year"]}', dy_now)


def render_liu_section(chart: dict) -> None:
    """流年 · 流月 · 流日 — a section separate from 大运, shown after a pick."""
    luck = chart["luck"]
    day_stem = chart["day_master"]["stem"]
    this_year = dt.date.today().year
    _sec_head(T["sec_liu"])

    dy = luck["da_yun"]
    di = st.session_state.get("sel_dayun_idx")
    if not isinstance(di, int) or not (0 <= di < len(dy)):
        st.caption(T["liu_empty"])
        return

    ln = dy[di]["liu_nian"]
    ln_now = next((j for j, x in enumerate(ln) if x["year"] == this_year), -1)
    _luck_level_label("liunian", f'{dy[di]["ganzhi"]}大运 · {dy[di]["start_year"]}起')
    _luck_card_row("liunian", ln,
                   lambda x: f'{x["year"]}·{x["age"]}岁', ln_now)
    li = st.session_state.get("sel_liunian_idx")
    if not isinstance(li, int) or not (0 <= li < len(ln)):
        st.caption(T["liunian_hint"])
        return

    ly = liu_yue(ln[li]["year"], day_stem)
    _luck_level_label("liuyue", f'{ln[li]["year"]}年 {ln[li]["ganzhi"]}')
    _luck_card_row("liuyue", ly, lambda k: f'{int(k["start"][5:7])}月')
    yi = st.session_state.get("sel_liuyue_idx")
    if not isinstance(yi, int) or not (0 <= yi < len(ly)):
        st.caption(T["liuyue_hint"])
        return

    lr = liu_ri(ln[li]["year"], yi, day_stem)
    _luck_level_label(
        "liuri", f'{ln[li]["year"]}年 {int(ly[yi]["start"][5:7])}月 '
                 f'(公历 {ly[yi]["start"]} 起) {ly[yi]["ganzhi"]}')
    _luck_card_row("liuri", lr, lambda k: k["md"])
    st.caption(T["liuri_hint"])


def render_dayun(chart: dict) -> None:
    luck = chart["luck"]
    st.markdown(f"#### {T['dayun_title']}")
    direction = (T["dir_forward"] if luck["direction"] == "forward"
                 else T["dir_reverse"])
    st.caption(T["qiyun_caption"].format(
        dir=direction, date=luck["start_solar_date"],
        y=luck["start_elapsed"]["years"], m=luck["start_elapsed"]["months"],
        d=luck["start_elapsed"]["days"]))
    cards = []
    for d in luck["da_yun"]:
        s_css = ELEMENTS[d["stem_element"]]["css"]
        b_css = ELEMENTS[d["branch_element"]]["css"]
        age = f'{d["start_age"]}{T["sui"]}' if T["sui"] else str(d["start_age"])
        cards.append(
            f'<div class="dayun-card">'
            f'<div class="dayun-age">{age} · {d["start_year"]}</div>'
            f'<div class="dayun-gz"><span style="color:{s_css}">{d["stem"]}</span>'
            f'<span style="color:{b_css}">{d["branch"]}</span></div>'
            f'<div class="dayun-tg">{tg_label(d["ten_god"])}</div>'
            f'</div>'
        )
    st.markdown(f'<div class="dayun-row">{"".join(cards)}</div>',
                unsafe_allow_html=True)


with tab_chart:
    chart_data, chart_err = compute_chart(client_now)
    if chart_err:
        st.error(T["chart_error"].format(err=chart_err))
    else:
        if chart_data["meta"]["approximate_time"]:
            st.caption(T["approx_note"])
        if client_now["name"].strip():
            render_subject_header(client_now, chart_data)
        else:
            st.info(T["empty_client_info"])
        luck_chain = _luck_chain(chart_data)
        _sec_head(T["sec_chart"], T["sec_chart_meta"])
        render_pillar_cards(chart_data, luck_chain)
        render_relations(chart_data, luck_chain)
        st.caption(T["stage_note"] + " " + T["shensha_note"])
        _sec_head(T["sec_wuxing"])
        render_element_counts(chart_data)
        render_dayun_section(chart_data)
        render_liu_section(chart_data)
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
            rows = findings_table(analyze(chart_data), _ui_code())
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

with tab_editor:
    if not draft_ready:
        st.info(T["editor_empty"])
    else:
        meta = st.session_state.draft_meta or {}
        prof_a = T["audience_opts"].get(meta.get("audience", ""), "")
        prof_m = T["classical_mode_opts"].get(meta.get("classical_mode", ""), "")
        profile_s = f" · {prof_a}·{prof_m}" if prof_a and prof_m else ""
        st.caption(T["meta_caption"].format(
            lang=st.session_state.draft_lang,
            at=meta.get("generated_at", "—")) + profile_s)
        if meta.get("audience") == "internal":
            st.text_area(T["review_notes_label"], key="review_notes",
                         height=82, help=T["review_notes_help"])
        st.markdown(f"#### {T['preview_label']}")
        st.markdown(
            draft_to_html_fragment(
                st.session_state.draft_text,
                theme=_theme_type(),
            ),
            unsafe_allow_html=True,
        )
        with st.expander(T["source_editor_label"]):
            st.text_area(T["editor_label"], key="draft_text", height=460,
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
                          on_click=cb_approve)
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
                st.text_input(T["ai_instructions_label"], key="ai_instructions")
                if st.button(T["ai_run_btn"], key="ai_run"):
                    with st.spinner(T["ai_running"]):
                        try:
                            st.session_state.ai_result = LLM.assist(
                                task, st.session_state.draft_text,
                                st.session_state.draft_lang,
                                st.session_state.get("ai_instructions", ""))
                        except Exception as exc:
                            st.session_state.ai_result = None
                            st.error(str(exc))
                if st.session_state.ai_result:
                    st.caption(T["ai_result_caption"])
                    st.text_area("ai_preview", value=st.session_state.ai_result,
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

def _safe_filename(client: dict) -> str:
    stem = re.sub(r"[^\w\-]+", "_", client["name"].strip(), flags=re.UNICODE) or "client"
    return f"bazi_report_{stem}_{dt.date.today():%Y%m%d}"


with tab_export:
    st.markdown(f"#### {T['versions_header']}")
    if not st.session_state.versions:
        st.caption(T["versions_empty"])
    else:
        for idx in range(len(st.session_state.versions) - 1, -1, -1):
            v = st.session_state.versions[idx]
            badge = T["badge_approved"] if v["approved"] else T["badge_draft"]
            v_a = T["audience_opts"].get(v.get("audience", ""), "")
            v_m = T["classical_mode_opts"].get(v.get("classical_mode", "guarded"), "")
            v_label = f" · {v_a}·{v_m}" if v_a and v_m else ""
            with st.expander(f"v{idx + 1} · {v['saved_at']} · {v['lang']}"
                             f"{v_label} · {badge}"):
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
    fname = _safe_filename(client_now)
    e1, e2, e3 = st.columns(3)
    report_html = draft_to_html_document(
        st.session_state.draft_text,
        st.session_state.draft_lang,
        theme=_theme_type(),
    )
    e1.download_button(T["dl_html"], data=report_html,
                       file_name=f"{fname}.html", mime="text/html",
                       width="stretch", disabled=not approved)
    e2.download_button(T["dl_txt"], data=st.session_state.draft_text,
                       file_name=f"{fname}.txt", mime="text/plain",
                       width="stretch", disabled=not approved)
    with e3:
        if approved and PDF_AVAILABLE:
            try:
                pdf_bytes = draft_to_pdf(st.session_state.draft_text)
                st.download_button(T["dl_pdf"], data=pdf_bytes,
                                   file_name=f"{fname}.pdf",
                                   mime="application/pdf",
                                   width="stretch")
            except Exception as exc:
                st.button(T["pdf_btn"], disabled=True, width="stretch")
                st.caption(T["pdf_error"].format(err=exc))
        else:
            st.button(T["pdf_btn"], disabled=True, width="stretch",
                      help=T["pdf_help"])

st.markdown("---")
st.caption(T["footer"])
