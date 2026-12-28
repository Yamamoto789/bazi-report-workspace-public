"""Local, explicit opt-in. Never attach the ledger to a consultation or an export."""
import sqlite3
import streamlit as st
import rule_ledger as ledger
from private_library import normalize

ACTIONS = dict(revise="修訂並送審", approve="核准目前版本", reject="駁回", revoke="撤回核准")


def panel(library, book):
    if library is None:
        try:
            if not ledger.path().is_file():
                return
        except (ValueError, OSError):
            return
    if not st.toggle("私人規則庫 · 人工覆核", key="qa_ledger"):
        return
    st.caption("僅存於本機。只收錄所選書籍的通則、原文與修訂紀錄。請勿輸入個資。核准不會改寫排盤或傳給模型。")
    try:
        if library and st.button("核對並收錄所選書籍的候選規則", key="rule_collect"):
            new, refs, skipped = ledger.collect(library, book)
            st.success(f"新增 {new} 條規則、{refs} 處出處，排除 {skipped} 個無法核實的段落。")
        if msg := st.session_state.pop("rule_result", None):
            st.success(msg)
        live = ledger.scan(library, book)[0] if library else {}
        _browse(ledger.catalog(live), library, book)
    except ValueError as error:
        st.warning(str(error))
    except (sqlite3.Error, OSError):
        st.warning("本機規則庫無法讀寫，請檢查目錄權限與資料庫。")


def _browse(rows, library, book):
    if not rows:
        st.caption("尚未收錄規則。")
        return
    cols = st.columns(3)
    state = cols[0].selectbox("審批狀態", ["全部", *ledger.STATES.values(), "已核准且原文相符"])
    group = cols[1].selectbox("規則分類", ["全部", *ledger.CATEGORIES])
    term = normalize(cols[2].text_input("搜尋規則與出處", max_chars=60))
    keys = [k for k,r in rows.items()
            if (group == "全部" or group == r["category"])
            and (state in ("全部",ledger.STATES[r["state"]]) or (state == "已核准且原文相符" and r["active"]))
            and term in normalize(r["wording"] + ledger.dump(r["original"]) + ledger.dump(r["sources"]))]
    if not keys:
        st.caption("沒有符合的規則。")
        return
    def label(k):
        r = rows[k]
        return f'{ledger.STATES[r["state"]]} · {r["category"]} · {r["original"]["premise"]} {r["wording"]} · {k[:7]}'
    key = st.selectbox("本機規則", keys, format_func=label, key="rule_item")
    r = rows[key]
    orig = r["original"]
    st.text(f'v{r["version"]} · {r["wording"]}\n前提　{orig["premise"] or "未另列"}\n'
            f'例外　{orig["exception"] or "未另列"}　{orig["override"]}')
    if r["state"] == "approved" and not r["active"]:
        st.warning("本次範圍內無法核對核准時的出處，暫停引用。請檢查書籍範圍和版本。")
    for sid, src in r["sources"].items():
        status = "本次相符" if sid in r["matches"] else "本次未核實"
        st.text(f'{status} · 《{src["book"]}》{src["edition"]} · {src["title"]} L{src["line"]}–{src["end"]}\n{src["quote"]}')
    with st.expander("修訂與審批歷程"):
        for v in reversed(r["history"]):
            st.text(f'v{v["version"]} · {v["at"]} UTC · {v["actor"]} · {ledger.STATES[v["state"]]}\n'
                    f'{v["category"]} · {v["wording"]}\n{v["note"]}')
    tag = f'{key}_{r["version"]}'
    action = st.selectbox("處理方式", ["revise", *ledger.TRANSITIONS[r["state"]]],
                          format_func=ACTIONS.get, key="rule_action_"+tag)
    with st.form("rule_form_"+tag+action):
        edits = {}
        if action == "revise":
            edits["category"] = st.selectbox("修訂分類", ledger.CATEGORIES, index=ledger.CATEGORIES.index(r["category"]))
            edits["wording"] = st.text_area("人工釋義（原文保留）", r["wording"], max_chars=300)
        actor = st.text_input("覆核代號", placeholder="pro-01", max_chars=9)
        note = st.text_input("覆核理由", max_chars=240)
        if st.form_submit_button(ACTIONS[action]):
            ledger.decide(key, r["version"], action, actor, note, library=library, book=book, **edits)
            st.session_state.rule_result = f'已記錄 {ACTIONS[action]} · v{r["version"]+1}'
            st.rerun()
