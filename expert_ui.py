"""Streamlit steps for the correction ledger. State stays apart from client drafts."""
import streamlit as st

import expert_ledger as ledger_io

FIELD_NAMES = dict(decision=("首选或暂缓", "Final choice"), strength=("旺衰", "Strength"), pattern=("格局", "Pattern"),
                   climate=("调候首干", "Climate stem"), transformation=("合化成立", "Transformation"),
                   pressure=("主要失衡", "Main imbalance"), actor=("制化位置", "Remedy position"),
                   reach=("制化效力", "Remedy reach"), bridge=("通关", "Bridge"), school=("优先取法", "Priority method"))
STATUS_NAMES = dict(regression=("回归", "Regression"), not_evaluated=("无法重跑", "Not evaluated"),
                    unresolved=("未解", "Unresolved"), fixed=("已修复", "Fixed"),
                    waived=("保留差异", "Kept difference"), stable=("一直相符", "Always matched"))
REASON_NAMES = dict(calculation=("计算错误", "Calculation error"), threshold=("门槛不当", "Threshold"),
                    priority=("取法次序", "Rule priority"), mapping=("输出对应错误", "Output mapping"),
                    school=("流派差异，保留", "School difference, keep"),
                    label_error=("标注误植，保留", "Label error, keep"),
                    insufficient=("资料不足，保留", "Insufficient evidence, keep"))
STATE_NAMES = dict(pending=("待人工确认", "Pending"), confirmed=("原因已确认", "Reason confirmed"),
                   closed=("修复已确认", "Fix confirmed"), reopened=("确认后再次不同", "Reopened"))
# Elsewhere "none" also means no imbalance or no remedy position.
NONE_NAMES = dict(pressure="无", actor="未见或不适用")
VALUE_NAMES = dict(
    wood="木", fire="火", earth="土", metal="金", water="水", defer="暂缓", strong="偏强", weak="偏弱", balanced="中和",
    review="待核", unresolved="未定", blocked="受阻", exceptional="外格另查", yes="有", no="无", wealth="财重",
    authority="官杀重", output="食伤重", peers="比劫重", resource="印重", tie="并重", none="不适用", effective="有力",
    balance="扶抑", pattern="格局", climate="调候", remedy="病药",
    limited="受限", missing="缺位",
    **{f"{r}.{k}": a + b for r, a in zip(("year", "month", "day", "hour"), "年月日时")
       for k, b in (("stem", "干"), ("branch", "支"))})


def value_name(tr, field, value):
    if value is None:
        return "—"
    zh = NONE_NAMES.get(field) if value == "none" else None
    return tr(zh or VALUE_NAMES.get(value, value), value)


def _save(ledger):
    st.session_state["expert_ledger"] = ledger


def _mark_exported(digest):
    st.session_state["expert_exported"] = digest


def _attempt(tr, action):
    """Apply one change, then redraw so every table shows the new ledger."""
    try:
        _save(action())
    except (ValueError, RecursionError) as exc:
        st.error(tr("未能更新纪录，请检查内容。", "Ledger not updated. Check the input."))
        st.caption(str(exc))
        return
    st.rerun()


def _start(tr, sheets):
    st.caption(tr("先在上方导入两份盲表再建立纪录，或导入之前导出的纠错纪录。",
                  "Import two blind sheets above to start, or import an exported ledger."))
    if st.button(tr("用两份盲表建立纠错纪录", "Start ledger from both sheets"), key="expert_new",
                 disabled=len(sheets) != 2):
        _attempt(tr, lambda: ledger_io.create(sheets))
    file = st.file_uploader(tr("导入纠错纪录", "Import ledger"), type="json", max_upload_size=5, key="expert_file")
    if st.button(tr("载入纪录", "Load ledger"), key="expert_load", disabled=file is None):
        def load():
            ledger = ledger_io.loads(file.getvalue().decode("utf-8-sig"))
            _mark_exported(ledger["digest"])
            return ledger
        _attempt(tr, load)


def _tables(tr, report):
    st.markdown(tr("**逐层结果**", "**Results by layer**"))
    st.dataframe([{tr("项目", "Layer"): tr(*FIELD_NAMES[k]), tr("共识", "Agreed"): row["agreed"],
                   **{tr(*STATUS_NAMES[s]): row[s] for s in ledger_io.STATUSES},
                   tr("双方分歧", "Disputed"): row["reviewer_conflict"], tr("缺标", "Missing"): row["incomplete"]}
                  for k, row in report["layers"].items()], hide_index=True)
    changed = [x for x in report["items"] if x["status"] != "stable"]
    if changed:
        st.markdown(tr("**逐例差异与变化**", "**Differences and changes**"))
        st.dataframe([{tr("状态", "Status"): tr(*STATUS_NAMES[x["status"]]), tr("四柱", "Pillars"): x["pillars"],
                       tr("项目", "Layer"): tr(*FIELD_NAMES[x["field"]]),
                       tr("初次引擎值", "First run"): value_name(tr, x["field"], x["history"][0]),
                       tr("目前引擎值", "Latest run"): value_name(tr, x["field"], x["history"][-1]),
                       tr("双方共识", "Shared label"): value_name(tr, x["field"], x["target"]),
                       tr("纠错编号", "Corrections"): ", ".join(x["corrections"])} for x in changed], hide_index=True)
    if report["isolated"]:
        with st.expander(tr(f"已隔离 {len(report['isolated'])} 项，不计分", f"{len(report['isolated'])} isolated, unscored")):
            first, second = (r["id"] for r in report["reviewers"])
            st.dataframe([{tr("四柱", "Pillars"): x["pillars"], tr("项目", "Layer"): tr(*FIELD_NAMES[x["field"]]),
                           tr("情况", "Status"): tr("缺标", "Missing") if x["status"] == "incomplete"
                           else tr("双方分歧", "Disputed"),
                           first: value_name(tr, x["field"], x["values"][0]),
                           second: value_name(tr, x["field"], x["values"][1])} for x in report["isolated"]],
                         hide_index=True)
    if report["corrections"]:
        st.markdown(tr("**纠错纪录**", "**Corrections**"))
        st.dataframe([{tr("编号", "ID"): c["id"], tr("进度", "State"): tr(*STATE_NAMES[c["state"]]),
                       tr("四柱", "Pillars"): c["pillars"], tr("项目", "Layer"): tr(*FIELD_NAMES[c["field"]]),
                       tr("原因", "Reason"): tr(*REASON_NAMES[c["reason"]]),
                       tr("修正前", "Before"): value_name(tr, c["field"], c["before"]),
                       tr("目前", "Now"): value_name(tr, c["field"], c["after"]),
                       tr("目标", "Target"): value_name(tr, c["field"], c["target"]),
                       tr("引擎版本", "Engine"): f"{c['engine_before']} → {c['engine_after']}",
                       tr("人工确认", "Confirmed by"): ", ".join(x["by"] for x in c["confirmations"])}
                      for c in report["corrections"]], hide_index=True)


def _open_form(tr, ledger, report):
    choices = [x for x in report["items"] if x["status"] in ("regression", "unresolved")]
    if not choices:
        return
    with st.form("expert_open"):
        st.markdown(tr("**登记纠错**", "**Record a correction**"))
        item = st.selectbox(tr("差异项目", "Difference"), choices, key="expert_item", format_func=lambda x: " · ".join((
            x["pillars"], tr(*FIELD_NAMES[x["field"]]),
            f"{value_name(tr, x['field'], x['history'][-1])} → {value_name(tr, x['field'], x['target'])}")))
        reason = st.selectbox(tr("原因", "Reason"), list(REASON_NAMES), index=None, key="expert_reason",
                              format_func=lambda x: tr(*REASON_NAMES[x]))
        by = st.text_input(tr("登记者匿名编号", "Recorder pseudonym"), placeholder="pro-01 / maint-01", key="expert_by")
        if st.form_submit_button(tr("登记", "Record")):
            _attempt(tr, lambda: ledger_io.open_correction(ledger, item["pillars"], item["field"], reason, by.strip()))


def _confirm_form(tr, ledger, report):
    def stage(c):
        return "reason" if c["state"] == "pending" else "fix"

    choices = [c for c in report["corrections"] if c["state"] == "pending" or
               c["state"] == "confirmed" and ledger_io.REASONS[c["reason"]] and c["after"] == c["target"]]
    if not choices:
        return
    with st.form("expert_confirm"):
        st.markdown(tr("**人工确认**", "**Human confirmation**"))
        item = st.selectbox(tr("待确认项目", "Awaiting confirmation"), choices, key="expert_pending",
                            format_func=lambda c: " · ".join((
                                c["id"], c["pillars"], tr(*FIELD_NAMES[c["field"]]),
                                tr("确认原因", "Confirm reason") if stage(c) == "reason" else tr("确认修复", "Confirm fix"))))
        by = st.text_input(tr("确认者匿名编号", "Confirmer pseudonym"), placeholder="pro-01 / maint-01",
                           key="expert_confirmer")
        # A new key per ledger state, so one tick never carries over to the next item.
        checked = st.checkbox(tr("我已亲自核对此项，并非由模型代为确认",
                                 "I checked this item myself. No model confirmed it for me."), key="expert_checked_" + ledger["digest"][:8])
        if st.form_submit_button(tr("确认", "Confirm")):
            if checked:
                _attempt(tr, lambda: ledger_io.confirm(ledger, item["id"], stage(item), by.strip()))
            else:
                st.error(tr("请先勾选人工核对声明。", "Tick the human check first."))


def ledger_panel(tr, sheets):
    ledger = st.session_state.get("expert_ledger")
    if ledger is None:
        _start(tr, sheets)
        return
    report = ledger_io.summarize(ledger)
    first, last = report["runs"][0], report["runs"][-1]
    st.caption(tr("只认双方共识。资历与独立性未经查证，相符不代表命理正确。",
                  "Shared labels only. Credentials and independence are unverified. A match does not prove accuracy."))
    if not report["self_reported_professionals"]:
        st.warning(tr("来源含模型或规则标注，只供测试，不是专业共识。",
                      "Model or rule labels are included. For testing only, not professional consensus."))
    if report["identical_labels"]:
        st.warning(tr("两份标注完全相同，请核查独立性。", "Labels are identical. Verify independent review."))
    st.text(f"{first['engine_version']} ({first['fingerprint']}) → {last['engine_version']} ({last['fingerprint']})")
    if ledger_io.engine_changed(ledger):
        st.info(tr("目前引擎与最近一次纪录不同，请重跑。", "The engine differs from the last recorded run. Run it again."))
    if st.button(tr("用目前引擎重跑", "Run current engine"), key="expert_rerun",
                 disabled=not ledger_io.engine_changed(ledger)):
        _attempt(tr, lambda: ledger_io.rerun(ledger))
    st.write(" · ".join(f"{tr(*STATUS_NAMES[k])} {report['summary'][k]}" for k in ledger_io.STATUSES))
    _tables(tr, report)
    _open_form(tr, ledger, report)
    _confirm_form(tr, ledger, report)
    st.download_button(tr("导出纠错纪录", "Export ledger"), ledger_io.dumps(ledger), file_name="expert-ledger.json",
                       mime="application/json", key="expert_export", on_click=_mark_exported, args=(ledger["digest"],))
    st.download_button(tr("下载状态报告", "Download status report"), ledger_io.dumps(report),
                       file_name="expert-report.json", mime="application/json", key="expert_report", on_click="ignore")
    saved = st.session_state.get("expert_exported") == ledger["digest"]
    if not saved:
        st.caption(tr("有未导出的变更。关闭页面后纪录不会保留。", "Unexported changes are lost when the page closes."))
        saved = st.checkbox(tr("放弃未导出的变更", "Discard unexported changes"), key="expert_discard_" + ledger["digest"][:8])
    if st.button(tr("关闭此纪录", "Close ledger"), key="expert_close", disabled=not saved):
        _save(None)
        st.rerun()
