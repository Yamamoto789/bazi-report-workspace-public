"""Local chart conversations. Never attach a conversation to the report workflow."""
from __future__ import annotations

import datetime as dt
import json
from zipfile import BadZipFile

import streamlit as st

from bazi_agent import ask, ZH
from chart_model import CHECKS, providers
from private_library import current, index_path
from source_review import LABEL, review

SUGGESTIONS = ("為什麼這樣取用神？", "格局有何反證？", "今年流年如何影響用神？", "綜合報告")


def evidence_payload(turn, passages=False):
    """Allowlist the current reading. Exclude client metadata, history and source summaries."""
    blocks = turn["answer"].split("【來源】")[0].strip().split("\n\n")
    # Some audit notes repeat a solar clock reading, longitude or an alternate clock.
    blocks = ["\n".join(line for line in b.splitlines()
                        if not any(k in line for k in ("經度", "经度", "太陽時", "太阳时", "鐘面", "钟面")))
              for b in blocks]
    data = dict(question=turn["question"],
                evidence={f"E{i}": b for i, b in enumerate(blocks, 1)})
    if "state" in turn:
        data.update(pattern=turn["state"]["pattern"], tier=turn["state"]["tier"])
        if "period" not in turn["tools"]:
            data["primary"] = ZH.get(turn["state"]["primary"])
    if passages:
        data["passages"] = {f"B{i}": row["excerpt"] for i, row in enumerate(turn["citations"][:4],1)}
    return data


def consult(chart, question, past, library=None, book=None):
    def search(query, limit=4):
        return library.search(question + " " + query, limit=limit, book=book)

    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    result = ask(chart, question, past, search=search if library else None, today=today)
    if library:
        checks, rejected = review(chart, result, library, book)
        result["review"] = checks
        result["citations"] = [r for r in result["citations"] if r["id"] not in rejected]
        if rejected:
            result["answer"] = result["answer"].split("【來源】")[0].rstrip() + (
                "\n\n【來源】\n部分來源無法與轉錄檔核對，已排除。請重建索引。")
        for row in result["citations"]:
            doc = library.by_id[row["id"]]
            row.update(edition=doc["edition"], end=doc["end"])
    return result


def _reset():
    for k in list(st.session_state):
        if k.startswith("qa_"):
            del st.session_state[k]


def explain_and_check(provider, payload, chart, turn):
    reply = provider.explain(payload)
    reply["provider"] = getattr(provider, "executed_model", None) or provider.name
    reply["results"] = []
    for name in reply.get("checks", []):
        check = ask(chart, CHECKS[name], [turn])
        reply["results"].append((CHECKS[name], check["answer"]))
    return reply


def _model_panel(turn, configured, tr, chart):
    options = providers(configured)
    if not options:
        st.caption(tr("未設定模型，問答與查書仍在本機運作。", "Offline tools work without a model."))
        return
    with st.expander(tr("選用 AI 解釋 · 先確認送出內容", "Optional AI explanation · Preview first")):
        choice = st.selectbox(tr("解讀模型", "Model"), list(options), key="qa_model")
        provider = options[choice]
        st.text(f"{provider.base_url} · {provider.model}")
        st.caption(tr("模型可選最多兩項命盤工具，本機另算並列出結果。模型輸出不會改寫命盤或報告。",
                      "The model may request two local checks. It cannot edit the chart or report."))
        st.warning(tr("問題和四柱可能識別個人。只送出下方本輪內容，請先確認有權傳送。",
                      "Question and pillars may identify someone. Review this turn before sending."))
        include = provider.loopback and turn["citations"] and st.checkbox(
            tr("附上前四段短引文給本機模型", "Include four short excerpts for the local model"),
            key="qa_passages")
        payload = evidence_payload(turn, bool(include))
        st.code(json.dumps(payload, indent=2, ensure_ascii=False), language="json")
        if st.button(tr("確認並送出這一輪", "Confirm and send this turn"), key="qa_send"):
            turn.pop("model", None)
            try:
                turn["model"] = explain_and_check(provider, payload, chart, turn)
            except RuntimeError:
                st.warning(tr("未能連接模型，請確認登入、端點或用量限制。已保留本機結果。",
                              "Model unavailable. Check login, endpoint or usage limits."))
            except (ValueError, TypeError, RecursionError):
                st.warning(tr("模型回覆無法驗證，保留本機結果。", "Unverified reply discarded."))
    if reply := turn.get("model"):
        st.caption(tr("AI 解釋，需人工覆核。依據編號 ", "AI draft for review. Evidence ") + " · ".join(reply["refs"]))
        st.text(reply["provider"])
        st.text(reply["explanation"])
        for label, answer in reply["results"]:
            st.caption(tr("模型選擇，本機重新核對", "Model-selected local check"))
            st.text(label)
            st.text(answer)


def agent_panel(chart, identity, provider, tr):
    state = st.session_state
    if state.get("qa_identity") != identity or not chart:
        _reset()
        state.qa_identity = identity
    if not chart:
        st.info(tr("請先核對排盤資料。", "Check chart inputs first."))
        return
    st.subheader(tr("命盤問答", "Chart assistant"))
    st.caption(tr("依目前命盤使用本機規則，支援中文追問。保留最近 12 輪，切換個案或改盤時清除。問答不會寫入報告。",
                  "Ask in Chinese. Last 12 turns only, cleared on chart change and excluded from reports."))
    use = st.toggle(tr("查閱私有書庫", "Consult private texts"), key="qa_library",
                    disabled=not index_path().is_file(), on_change=_reset_history)
    library = book = None
    if use:
        try:
            library = current()
        except (OSError, ValueError, KeyError, BadZipFile, EOFError):
            st.warning(tr("索引無法讀取，請重新建置。", "Rebuild the unreadable index."))
    if not library and any(t.get("citations") for t in state.get("qa_history", [])):
        _reset_history()
    if library:
        options = [d["book"] for d in library.catalog]
        book = st.selectbox(tr("檢索範圍", "Sources"), [None, *options],
                            format_func=lambda x:x or tr("全部書籍", "All books"), key="qa_book",
                            on_change=_reset_history)
        st.caption("　".join(f"{d['book']} · {d['sections']} 章" for d in library.catalog))
        with st.expander(tr("獨立查書 · 不附命盤", "Search without a chart")):
            query = st.text_input(tr("章名或術語", "Chapter or term"), key="qa_lookup", max_chars=120)
            if query.strip():
                matches = library.search(query.strip(), book=book)
                if not matches:
                    st.caption(tr("未找到相關段落。", "No matching passages."))
                for row in matches:
                    _show_passage(row)
    else:
        st.caption(tr("目前只用命盤規則，沒有查閱古籍。", "Rules only. No books consulted."))
    history = state.setdefault("qa_history", [])
    cols = st.columns(len(SUGGESTIONS))
    question = None
    for i, suggestion in enumerate(SUGGESTIONS):
        if cols[i].button(suggestion, key=f"qa_quick_{i}"):
            question = suggestion
    with st.form("ask_chart", clear_on_submit=True):
        text = st.text_input(tr("你的問題", "Question"), key="qa_question", max_chars=400,
                             placeholder="例如，2028 年有哪些變化？")
        if st.form_submit_button(tr("提問", "Ask"), key="qa_ask", type="primary"):
            question = text.strip()
            if not question:
                st.warning(tr("請輸入問題。", "Enter a question."))
    if question:
        turn = consult(chart, question, history, library, book)
        history.append(turn)
        del history[:-12]
        state.pop("qa_passages", None)
    if not history:
        return
    st.button(tr("清除對話", "Clear conversation"), key="qa_clear", on_click=_reset_history)
    for i,turn in enumerate(reversed(history)):
        with st.expander(f"{len(history)-i} · " + "、".join(turn["topics"]), expanded=i==0):
            st.text(turn["question"])
            st.caption(" · ".join(turn["topics"]))
            st.text(turn["answer"])
            if turn.get("review"):
                _review_panel(turn["review"], tr)
            if turn["citations"]:
                st.caption(tr("候選原文 · 行號依本機轉錄檔，相關段落不等於命盤結論。", "Candidate texts, with transcription lines."))
            for n,row in enumerate(turn["citations"], 1):
                _show_passage(row, f"B{n} ")
            if i == 0:
                _model_panel(turn, provider, tr, chart)


def _review_panel(checks, tr):
    st.markdown(tr("**古籍一致性核對**", "**Source comparison**"))
    st.caption(tr("只核對可辨認的完整句。通則與個案分開，日干月支相似不足以證明個案。請對照原文覆核。",
                  "Recognized statements only. A shared day stem and month cannot verify an individual chart."))
    for check in checks:
        label = LABEL[check["status"]]
        st.text(f"{check['scope']} · {check['claim']}  ·  {label}")
        for hit in check["evidence"]:
            st.text(f"{LABEL[hit['status']]} · 《{hit['book']}》{hit['title']} · {hit['edition']} · "
                       f"L{hit['line']}–{hit['end']} · {hit['id']}")
            st.text(hit["quote"])


def _show_passage(row, prefix=""):
    st.text(f"{prefix}《{row['book']}》{row['title']} · {row['school']} · {row['edition']} · "
            f"L{row['line']}–{row['end']} · {row['id']}")
    st.text(row["excerpt"])


def _reset_history():
    for key in ("qa_history", "qa_passages", "qa_question", "qa_lookup"):
        st.session_state.pop(key, None)
