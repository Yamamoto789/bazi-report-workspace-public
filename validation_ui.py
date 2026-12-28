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
    if st.toggle(tr("三套取用盲評", "Blind comparison of three decisions"), key="show_benchmark"):
        _blind_panel(tr)
        return
    sheets = _comparison(tr)
    if st.toggle(tr("專業評測與校準", "Professional calibration"), key="show_calibration"):
        _calibration_panel(tr, sheets)
    if st.toggle(tr("纠错纪录与重跑", "Corrections and engine reruns"), key="show_expert_ledger"):
        ledger_panel(tr, sheets)
    if st.toggle(tr("雙引擎分歧覆核", "Paired engine review"), key="show_dual_review"):
        _dual_panel()


def _blind_panel(tr):
    from expert_ui import FIELD_NAMES
    from blind_evaluation import PRO, PILOT, evaluate, freeze
    kind = st.radio(tr("覆核來源", "Review source"), [PRO, PILOT], horizontal=True,
                    format_func=lambda k: tr("專業覆核者自報", "Self-declared professionals") if k == PRO
                    else tr("雙模型預演", "Model pilot"), key="bench_kind")
    if kind == PRO:
        from professional_calibration import blind_form
        st.download_button(tr("下載 84 例空白盲表", "Download 84-case blind form"), blind_form(),
                           file_name="review84.html", mime="text/html", on_click="ignore")
    else:
        from pilot_review import questions
        st.download_button(tr("下載模型空白題單", "Download model questions"), questions(),
                           file_name="blind.txt", mime="text/plain", on_click="ignore")
        st.caption(tr("模型預演使用另一批合成四柱，不能當作專業驗證。", "Separate synthetic pilot. No professional labels."))
    st.caption(tr("交卷前先封存預測，僅交付空白盲表。兩份答案都收齊後再上傳。",
                  "Freeze predictions before review. Share only blank forms. Upload after both reviews."))
    with st.expander(tr("主辦人封存 · 請勿交給覆核者", "Organizer only · keep from reviewers")):
        st.download_button(tr("下載本版預測", "Freeze predictions"), json.dumps(freeze(kind), ensure_ascii=False),
                           file_name=f"{kind}-predictions.json", mime="application/json", on_click="ignore")
    saved = st.file_uploader(tr("封存預測", "Frozen predictions"), type="json", max_upload_size=1,
                             key="bench_frozen_" + kind)
    files = st.file_uploader(tr("兩份完整題單，未判讀可留白", "Two full sheets, blanks allowed"),
                             type="json", accept_multiple_files=True, max_upload_size=1, key="bench_files_" + kind)
    if not saved or not files:
        return
    if len(files) != 2:
        st.info(tr("請一次提交兩份獨立標註。", "Upload two independent sheets."))
        return
    scope = "all" if st.checkbox(tr("揭露保留組與全組結果", "Reveal held-out and combined results"),
                                 key=f"bench_reveal_{kind}_{saved.file_id}_" + "_".join(f.file_id for f in files)) else "fit"
    try:
        report = evaluate(read_files(files), kind=kind, scope=scope, frozen=read_files([saved])[0])
    except (ValueError, RecursionError):
        st.error(tr("請核對封存版本、來源、兩個不同代號和 84 例題單。", "Check frozen version, source, distinct IDs and 84 cases."))
        return
    if report["identical_labels"]:
        st.warning(tr("這批標註完全相同，請核對獨立性。", "Identical labels. Check independence."))
    st.caption(tr("相符僅指與兩人共識相同。僅在雙方同選五行時計算作答率與方向相符率。分歧或並列不算暫緩相符。",
                  "Only shared element choices count towards coverage and precision. Conflicts and ties are not deferrals."))
    names = dict(baseline=tr("原引擎", "Original"), schools=tr("四法裁決", "Four methods"), final=tr("綜合結論", "Final"))
    for part, stats in report["metrics"].items():
        st.markdown("**" + dict(fit=tr("校準組", "Fit"), test=tr("保留組", "Test"), all=tr("全組", "All"))[part] + "**")
        st.write(tr("共識選行 {selected} · 共識暫緩 {deferred} · 意見不同 {disputed} · 缺標 {missing}",
                    "Shared choices {selected} · Both deferred {deferred} · Disputed {disputed} · Missing {missing}").format(**stats))
        table = []
        for key, m in stats["methods"].items():
            answered = m["hit"] + m["wrong"]
            table.append({tr("取用結果", "Method"): names[key], tr("作答 / 共識選行", "Answered / selected"): f'{answered}/{stats["selected"]}' if stats["selected"] else "—",
                          tr("同向 / 作答", "Matched / answered"): f'{m["hit"]}/{answered}' if answered else "—",
                          tr("異向", "Wrong"): m["wrong"], tr("未單選", "No single choice"): m["abstain"],
                          tr("同暫緩", "Both deferred"): m["both_defer"], tr("仍給方向", "Overcalled"): m["overcall"],
                          tr("暫緩時分歧或並列", "Unresolved on defer"): m["unresolved_on_defer"]})
        st.dataframe(table, hide_index=True)
        change = stats["vs_baseline"]["final"]
        st.caption(tr("綜合結論相較原引擎新增 {gained} 例同向，失去 {lost} 例。原引擎另有 {alt} 例次選同向，未計入首選。",
                      "Final versus original · {gained} gained, {lost} lost. {alt} alternative matches excluded.")
                   .format(**change, alt=stats["baseline_alternative_hit"]))
        with st.expander(tr("分層相符與分歧", "Layer agreement and disputes")):
            st.dataframe([{tr("項目", "Layer"): tr(*FIELD_NAMES[k]), tr("相符", "Matched"): v["matched"],
                           tr("不同", "Different"): v["different"], tr("分歧", "Disputed"): v["disputed"],
                           tr("缺標", "Missing"): v["missing"]} for k,v in stats["layers"].items()], hide_index=True)
    st.download_button(tr("下載三套取用逐例報告", "Download paired results"), json.dumps(report, ensure_ascii=False, indent=2),
                       file_name=f"{kind}-{scope}.json", mime="application/json", on_click="ignore")


def _comparison(tr):
    """Show the comparison and return the sheets that passed validation."""
    st.caption(tr("下方用神比对只看原引擎。要比较综合结论或保留验证组，请先开启「三套取用盲評」。",
                  "Below, element scoring uses the original decision. For final conclusions or a holdout, enable blind comparison first."))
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


def _calibration_panel(tr, sheets):
    from professional_calibration import blind_form
    st.download_button(tr("下載校準盲表 · 84 例", "Download calibration form · 84 cases"),
                       blind_form(), file_name="review84.html", mime="text/html", on_click="ignore")
    from expert_ui import FIELD_NAMES
    from professional_calibration import evaluate
    st.caption(tr("請兩位覆核者各自填寫一份 84 例盲表。48 例估計相符率，另 36 例保留驗證。每項只計雙方共識。",
                  "Use two independent 84-case sheets. Fit on 48, test on 36. Only shared labels count."))
    if len(sheets) != 2:
        return
    try:
        report = evaluate(sheets)
    except ValueError:
        st.warning(tr("限兩份自報專業覆核者的校準盲表，模型或規則標註不納入。", "Use two self-declared professional sheets only."))
        return
    st.caption(tr("資歷及獨立性未驗證。相符包含雙方暫緩，請一併看作答數。估計只用於離線評測，不更改用神。",
                  "Credentials and independence unverified. Agreement includes deferrals. Offline evaluation only."))
    rows = []
    for key, stats in report["metrics"].items():
        test = stats["test"]
        rows.append({tr("項目","Field"):tr(*FIELD_NAMES[key]), tr("校準共識","Fit"):stats["fit"]["n"],
                     tr("驗證共識","Test"):test["n"], tr("驗證相符","Matched"):test["matched"],
                     tr("作答","Answered"):test["answered"], tr("分歧","Disputed"):test["disputed"],
                     tr("缺標","Missing"):test["missing"], "Brier":test["brier"],
                     tr("基準 Brier","Baseline Brier"):test["baseline_brier"]})
    st.dataframe(rows, hide_index=True)
    st.caption(tr("兩組各至少 5 例共識才計 Brier。越低代表相符率估計越接近保留組結果。基準採校準組整體估計。",
                  "Brier requires 5 consensus cases per split. Lower is better. Baseline uses pooled fit data."))
    with st.expander(tr("查看保留組差異", "Inspect held-out differences")):
        for row in report["rows"]:
            if row["split"]=="test" and not row["match"]:
                st.text(f"{row['pillars']} · {tr(*FIELD_NAMES[row['field']])} · {row['expected']} / {row['actual']}")
    st.download_button(tr("下載校準與逐例驗證報告", "Download calibration results"),
                       json.dumps(report, ensure_ascii=False, indent=2), file_name="calibration.json",
                       mime="application/json", on_click="ignore")


def _dual_panel():
    from disagreement_audit import METHODS, audit, blind_form, calibrate
    from bazi_agent import ZH
    report = audit()
    st.caption("獨立 55 例合成四柱。兩位覆核者各自填寫後再查看引擎答案。只計相同首選或同意暫緩，次選不抵分。")
    st.download_button("下載 55 例離線盲表", blind_form(report), file_name="dual55.html",
                       mime="text/html", on_click="ignore")
    files = st.file_uploader("另行匯入兩份 55 例結果", type="json", accept_multiple_files=True,
                             max_upload_size=1, key="dual_sheets")
    if files:
        try:
            result = calibrate(report, read_files(files))
        except (ValueError, RecursionError):
            st.error("請檢查是否為同一批 55 例、兩份有效的不同專業覆核代號及完整的命盤清單。")
            return
        if result["identical_labels"]:
            st.warning("兩份標註完全相同，請另行確認獨立填寫。")
        st.caption("代號與專業資格均為自報。相符數僅表示與共識相同，不能推斷準確率。")
        for k, title in (("fit","校準組 37 例"),("test","保留組 18 例")):
            r = result[k]
            st.text(f'{title} · 共識 {r["n"]}，分歧 {r["disputed"]}，缺答 {r["missing"]}\n'
                    f'與共識相符　原引擎 {r["baseline"]}，裁決 {r["arbitration"]}，模擬調整 {r["shadow"]}\n'
                    f'模擬改選 {r["switches"]}，新增相符 {r["gains"]}，失去相符 {r["losses"]}')
        states = dict(insufficient_fit="校準組共識不足", insufficient_test="保留組共識不足",
                      insufficient_switches="保留組改選案例不足", retain="保留原判斷", evaluated="已完成保留組對照")
        st.info(states[result["status"]] + "。僅離線模擬，不修改引擎。")
        st.download_button("下載逐案對照 JSON", json.dumps(result, ensure_ascii=False, indent=2),
                           file_name="dual-calibration.json", mime="application/json", on_click="ignore")
    if not st.checkbox("已完成盲審或只作診斷，展開引擎答案", key="dual_reveal"):
        return
    st.caption("　".join(f'{name} {report["methods"].get(k,0)}' for k,name in METHODS.items()))
    method = st.selectbox("按裁決優先取法篩選", [None, *METHODS], format_func=lambda k: METHODS.get(k,"全部"))
    rows = [r for r in report["rows"] if not method or r["method"]==method]
    if not rows:
        st.caption("此法沒有可比較案例。")
        return
    def label(i):
        r = rows[i]
        return f'{r["id"]} · {r["pillars"]} · {ZH.get(r["baseline"],"暫緩")} → ' + (
            "、".join(ZH[e] for e in r["candidates"]) or "暫緩")
    item = rows[st.selectbox("原引擎與裁決", range(len(rows)), format_func=label)]
    st.text("原引擎　" + "。".join(item["explanation"]))
    st.text("綜合取用　" + item["conclusion"]["summary"])
    st.text("四法依據　" + item["ruling"])
    for title, key in (("逐法", "assessments"), ("反證", "counter"), ("翻案條件", "conditions")):
        if item[key]:
            st.text(title+"　"+"\n".join(item[key]))
