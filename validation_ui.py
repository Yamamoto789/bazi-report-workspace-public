"""Local blind review imports. This panel never consumes the active client chart."""
import json
from pathlib import Path

import streamlit as st

from expert_ui import ledger_panel
from review_layers import LAYERS, NAMES
from validate_cases import compare_yongshen, unique_keys

REVIEW_FORM = Path(__file__).with_name("docs") / "yongshen-review.html"


def read_files(files):
    if not 1 <= len(files) <= 2:
        raise ValueError("Expected one or two review files")
    return [json.loads(f.getvalue().decode("utf-8-sig"), object_pairs_hook=unique_keys) for f in files]


def evaluate_files(files):
    return compare_yongshen(read_files(files))


def review_panel(tr):
    sheets = _comparison(tr)
    if st.toggle(tr("纠错纪录与重跑", "Corrections and engine reruns"), key="show_expert_ledger"):
        ledger_panel(tr, sheets)


def _comparison(tr):
    """Show the comparison and return the sheets that passed validation."""
    st.caption(tr("独立合成案例，与当前客户无关。两位顾问分别离线填写后，再导入 JSON。",
                  "Synthetic cases only. Each reviewer fills a separate offline form before importing JSON."))
    st.download_button(tr("下载繁体中文盲表 · 36 例", "Download blind form · 36 cases (Traditional Chinese)"),
                       REVIEW_FORM.read_bytes(), file_name=REVIEW_FORM.name, mime="text/html", on_click="ignore")
    files = st.file_uploader(tr("导入一至两份盲表结果", "Import one or two review sheets"),
                             type="json", accept_multiple_files=True, max_upload_size=1, key="blind_sheets")
    if not files:
        return []
    try:
        sheets = read_files(files)
        report = compare_yongshen(sheets)
    except (ValueError, RecursionError) as exc:
        st.error(tr("无法比对，请检查盲表格式及覆核者编号。", "Check sheet format and reviewer IDs."))
        st.caption(str(exc))
        return []
    cov, scores = report["coverage"], report["summary"]
    st.caption(tr("来源类型由填表人申报，未验证资历与独立性。相符数不代表准确率。",
                  "Source and independence unverified. Agreement does not measure accuracy."))
    st.text(report["source_kind"])
    if len(files) == 1:
        st.info(tr("单份比对，尚无双人共识。", "One sheet only. No reviewer consensus."))
    elif report["identical_labels"]:
        st.warning(tr("两份标注完全相同，请核查独立性。", "Labels are identical. Verify independent review."))
    conflicts = cov["primary_conflict"] + cov["select_defer_conflict"]
    st.write(tr(f"共 {cov['cases']} 例 · 已比对 {cov['compared']} · 分歧 {conflicts} · 缺标 {cov['incomplete']}",
                f"{cov['cases']} cases · {cov['compared']} compared · {conflicts} conflicts · {cov['incomplete']} incomplete"))
    n = scores["reference_selected"]
    if n:
        st.write(tr(f"有首选的 {n} 例中，引擎作答 {scores['engine_answered_selected']} 例，首选相同 {scores['primary_matched']} 例，含次选相符 {scores['matched_with_alternatives']} 例。",
                    f"Of {n} reference choices, the engine answered {scores['engine_answered_selected']}. First choices matched in {scores['primary_matched']}, or {scores['matched_with_alternatives']} including alternatives."))
    if scores["reference_deferred"]:
        both = scores["outcomes"]["both_deferred"]
        st.write(tr(f"标注暂缓 {scores['reference_deferred']} 例，双方均暂缓 {both} 例。",
                    f"Reference deferred {scores['reference_deferred']} times. Both deferred {both} times."))
    if report["layer_summary"]:
        st.markdown(tr("**分层覆核**", "**Layer review**"))
        st.caption(tr("分层分歧只定位意见差异。缺标或两人意见不一时，该层不评分。",
                      "Disagreement locates a difference in judgment. Missing or disputed labels are unscored."))
        names = dict(zip(LAYERS, NAMES))
        st.dataframe([{tr("项目", "Layer"): tr(names[key], key),
                       tr("可比", "Compared"): stats["compared"],
                       tr("不同", "Different"): stats.get("different", 0),
                       tr("双方分歧", "Disputed"): stats.get("reviewer_conflict", 0),
                       tr("缺标", "Missing"): stats.get("incomplete", 0)}
                      for key, stats in report["layer_summary"].items()], hide_index=True)
        for case in report["attention"] + report["matched"]:
            if case["differences"]:
                st.text(case["pillars"] + " · " + " / ".join(tr(names[k], k) for k in case["differences"]))
    st.download_button(tr("下载逐例比对报告", "Download case comparisons"),
                       json.dumps(report, ensure_ascii=False, indent=2), file_name="comparison.json",
                       mime="application/json", on_click="ignore")
    return sheets
