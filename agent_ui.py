"""Local chart conversations. Never attach a conversation to the report workflow."""
from __future__ import annotations

import datetime as dt
import json
from zipfile import BadZipFile

import streamlit as st

from bazi_agent import ask, ZH
from bazi_conclusion import conclude, comparison, TIERS
from bazi_schools import analyze_schools
from chart_model import CHECKS, providers
from private_library import current, index_path
from source_review import LABEL, review
from rule_graph import STATUS, neighborhood, new_graph

SUGGESTIONS = ("為什麼這樣取用神？", "格局有何反證？", "四法比較", "綜合報告")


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
        if "period" in turn["tools"]:
            periods = turn.get("period_conclusions", [])
            data.update(primary=None, tier="withheld")
            if len(periods) == 1:
                result = periods[0]
                data.update(primary=ZH.get(result["primary"]), tier=TIERS[result["status"]])
        else:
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
        graph = new_graph()
        checks, rejected = review(chart, result, library, book, graph=graph)
        result["graph"] = graph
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


def _period_prompt(chart, state):
    cycles = chart["luck"]["da_yun"]
    di, yi = state.get("sel_dayun_idx"), state.get("sel_liunian_idx")
    if not isinstance(di, int) or not 0 <= di < len(cycles):
        return "尚未選擇歲運", "今年流年如何影響用神？"
    cycle = cycles[di]
    label, ref = cycle["ganzhi"] + "大運", f"第{di+1}步大運"
    segment = cycle
    if isinstance(yi, int) and 0 <= yi < len(cycle["liu_nian"]):
        segment = cycle["liu_nian"][yi]
        label += f" · {segment['year']} 年 {segment['ganzhi']}流年"
        ref = f"{segment['year']}年流年（按 {segment['start_date']} 所在分段）"
    return (f"{label} · {segment['start_date']} 至 {segment['end_date']}（不含末日）",
            ref + "如何影響用神？")


def _lines(rows):
    if rows:
        st.text("\n".join("・" + row for row in dict.fromkeys(rows)))


def _schools_panel(result, ruling=None):
    if ruling:
        st.markdown("**分歧裁決**")
        final = conclude(ruling)
        st.text(final["summary"])
        with st.expander("裁決依據與翻案條件"):
            st.text(comparison(final))
            st.text("四法依據 · " + ruling["summary"])
            st.text(ruling["engine"]["note"])
            _lines([a["reason"] for a in ruling["assessments"]])
            _lines(ruling["evidence"])
            st.caption("反證與限制")
            _lines([x for x in ruling["counter"] if x != ruling["engine"]["note"]])
            _lines(ruling["conditions"])
    st.markdown("**原局四法**　" + result["summary"])
    st.caption(f"有 {len(result['compared'])} 法提出方向。各法共用命盤資料，交集不代表獨立驗證。")
    names = {m["id"]:m["name"] for m in result["methods"]}
    for item in result["overlaps"]:
        st.text(f"{names[item['left']]}與{names[item['right']]}同取" + "、".join(ZH[e] for e in item["elements"]))
    for clash in result["conflicts"]:
        st.warning(clash["reason"])
    for method in result["methods"]:
        choice = "、".join(ZH[e] for e in method["candidates"])
        direction = choice or ("暫緩" if method["status"] == "withheld" else "無偏向")
        with st.expander(f"{method['name']} · {direction}　{method['summary']}"):
            if method["avoid"]:
                st.caption("此法所忌 · " + "、".join(ZH[e] for e in method["avoid"]))
            for label, key in (("命盤依據","evidence"),("反證","counter"),("成立條件","conditions")):
                if method[key]:
                    st.caption(label)
                    _lines(method[key])


def _show_turn(turn, tr):
    st.text(turn["headline"])
    _lines(turn["notes"])
    for item in turn["sections"]:
        if item["title"] in ("分歧裁決","原局分歧裁決"):
            continue
        _lines(item["rows"])
        _lines(item["limits"])
    basis, objections, sources = st.tabs([tr("命盤依據","Evidence"), tr("反證","Counterevidence"),
                                        tr("古籍核對","Source review")])
    with basis:
        if turn.get("schools"):
            _schools_panel(turn["schools"], turn["arbitration"])
        for item in turn["sections"]:
            if item["title"] in ("四法比較", "分歧裁決", "原局四法比較", "原局分歧裁決"):
                continue
            with st.expander(item["title"] + " · " + item["conclusion"], expanded=item is turn["sections"][0]):
                _lines(item["evidence"])
    with objections:
        against = [item for item in turn["sections"] if item["counter"]]
        if not against:
            st.caption("這一輪未列出明確反證。可追問「哪些前提可能推翻結論？」")
        for item in against:
            st.caption(item["title"])
            _lines(item["counter"])
    with sources:
        if turn.get("review"):
            st.text(turn["answer"].partition("【來源】")[2].strip())
            _graph_panel(turn["graph"])
            _review_panel(turn["review"], tr)
        else:
            st.caption(tr("本輪未查書。啟用本機書庫後重新提問即可核對。", "No books consulted this turn."))
        if turn["citations"]:
            with st.expander(tr("相關段落 · 供人工對照", "Retrieved passages")):
                for n, row in enumerate(turn["citations"], 1):
                    _show_passage(row, f"B{n} ")


def agent_panel(chart, identity, provider, tr):
    state = st.session_state
    if state.get("qa_identity") != identity or not chart:
        _reset()
        state.qa_identity = identity
    if not chart:
        st.info(tr("請先核對排盤資料。", "Check chart inputs first."))
        return
    period, prompt = _period_prompt(chart, state)
    heading, action = st.columns([3, 1], vertical_alignment="center")
    pillars = "　".join(f"{label} {p['ganzhi'] if p else '未知'}" for label,p in
                        zip("年月日時", chart["pillars"].values()))
    heading.subheader(pillars)
    heading.caption(period + "　·　在排盤頁切換大運與流年")
    use_period = action.button("分析今年" if period == "尚未選擇歲運" else "分析所選歲運",
                               key="qa_period", width="stretch")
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
    if not library and any(t.get("review") for t in state.get("qa_history", [])):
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
    from rule_ledger_ui import panel as rule_panel
    if use or not index_path().is_file():
        rule_panel(library, book)
    history = state.setdefault("qa_history", [])
    cols = st.columns(len(SUGGESTIONS))
    question = prompt if use_period else None
    for i, suggestion in enumerate(SUGGESTIONS):
        if cols[i].button(suggestion, key=f"qa_quick_{i}", width="stretch"):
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
        if history:
            history[-1].pop("graph", None)
        for key in ("qa_graph_topic", "qa_graph_item", "qa_graph_filter"):
            state.pop(key, None)
        history.append(turn)
        del history[:-12]
        state.pop("qa_passages", None)
    if not history:
        from bazi_arbitration import arbitrate
        from bazi_core import analyze_core
        core = analyze_core(chart)
        methods = analyze_schools(chart, core)
        _schools_panel(methods, arbitrate(chart, core, methods))
        return
    if len(history) > 1:
        with st.expander(f"先前對話 · {len(history)-1} 輪"):
            for old in history[:-1]:
                st.text(old["question"])
                st.text(old["answer"])
                if old.get("review"):
                    _review_panel(old["review"], tr)
                if old.get("model"):
                    st.text(old["model"]["explanation"])
    latest = history[-1]
    with st.chat_message("user"):
        st.text(latest["question"])
    with st.chat_message("assistant"):
        _show_turn(latest, tr)
        _model_panel(latest, provider, tr, chart)
    st.button(tr("清除對話", "Clear conversation"), key="qa_clear", on_click=_reset_history)


def _graph_panel(graph):
    rules, mentions, nodes = graph["rules"], graph["mentions"], graph["nodes"]
    with st.expander(f"古籍知識圖譜 · {len(rules)} 條規則 · {len(mentions)} 處關係片語"):
        st.caption("限本輪已核對的書籍。關係片語只供查閱，喜忌和通則均不能直接證明本盤首選。")
        if not rules and not mentions:
            st.text("未辨認出可追溯的規則或關係。")
            return
        opposite = [rid for c in graph["conflicts"] for rid in c["positive"] + c["negative"]]
        groups = {"所有規則":rules, "正反並見":opposite, "關係片語":mentions}
        mode = st.selectbox("查看範圍", [k for k,v in groups.items() if v], key="qa_graph_topic")
        word = st.text_input("搜尋術語或條件", key="qa_graph_filter", max_chars=40)
        from private_library import normalize
        term = normalize(word)
        items = [rid for rid in groups[mode] if not term or term in normalize(
            nodes[nodes[rid]["source"]]["quote"] + nodes.get("topic-"+nodes[rid]["topic"],{}).get("label",""))]
        if not items:
            st.text("沒有符合的原文。")
            return
        position = {key: n for n, key in enumerate(items, 1)}
        def label(rid):
            node = nodes[rid]
            topic = nodes.get("topic-"+node["topic"],node)["label"]
            return f"{position[rid]} · {topic} · {STATUS[node['status']]} · {nodes[node['source']]['label']}"
        rid = st.selectbox("規則與出處", items, format_func=label, key="qa_graph_item")
        item = nodes[rid]
        st.graphviz_chart(neighborhood(graph, rid))
        st.text(item["reason"])
        _lines(item["checks"])
        if item["override"]:
            st.text("例外後句 · " + item["override"])
        for key in [rid] + [e["end"] for e in graph["edges"]
                            if e["start"] == rid and e["relation"] == "contradicts"]:
            src = nodes[nodes[key]["source"]]
            p = src["provenance"]
            st.text(("出處" if key == rid else "相反論述") +
                    f" · 《{p['book']}》{p['title']} · {p['edition']} · L{p['line']}–{p['end']} · " +
                    " / ".join(p["ids"]))
            st.text(src["quote"])


def _review_panel(checks, tr):
    st.markdown(tr("**古籍一致性核對**", "**Source comparison**"))
    st.caption(tr("只核對可辨認的完整句。通則與個案分開，日干月支相似不足以證明個案。請對照原文覆核。",
                  "Recognized statements only. A shared day stem and month cannot verify an individual chart."))
    for check in checks:
        label = LABEL[check["status"]]
        st.text(f"{check['scope']} · {check['claim']}  ·  {label}")
        for hit in check["evidence"]:
            st.text(f"{LABEL[hit['status']]} · 《{hit['book']}》{hit['title']} · {hit['edition']} · "
                       f"L{hit['line']}–{hit['end']} · {' / '.join(hit['ids'])}")
            st.text(" · ".join([hit["reason"], *hit["conditions"]]))
            st.text(hit["quote"])


def _show_passage(row, prefix=""):
    st.text(f"{prefix}《{row['book']}》{row['title']} · {row['school']} · {row['edition']} · "
            f"L{row['line']}–{row['end']} · {row['id']}")
    st.text(row["excerpt"])


def _reset_history():
    for key in ("qa_history", "qa_passages", "qa_question", "qa_lookup", "qa_graph_topic", "qa_graph_item", "qa_graph_filter"):
        st.session_state.pop(key, None)
