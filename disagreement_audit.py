"""Paired, offline review of a fixed synthetic disagreement cohort."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import re

from bazi_agent import _t
from bazi_arbitration import arbitrate
from bazi_conclusion import conclude
from bazi_core import analyze_core
from bazi_decision import decision_lines
from bazi_engine import calculate_bazi, ENGINE_VERSION
from expert_ledger import FINGERPRINT, ROOT
from validate_cases import read_json, read_sheet

# Freeze the original cohort. A later fix must not drop its own regressions.
COHORT = (21,39,104,127,146,201,324,367,427,433,444,527,528,537,548,579,587,705,708,713,
          725,767,781,791,837,846,856,863,866,958,967,978,989,1001,1085,1099,1155,1164,
          1168,1195,1197,1199,1226,1260,1267,1279,1282,1339,1349,1385,1409,1439,1459,1471,1479)
N = 1500
# Within the original four method groups take the first 13/2/2/1 by SHA256("test-v1/{i}").
# Membership stays fixed if an engine revision changes its preferred method.
HOLDOUT = frozenset([127, 427, 433, 528, 548, 579, 791, 837, 846, 978, 1001, 1085, 1155, 1197, 1226, 1260, 1282, 1349])
METHODS = dict(balance="扶抑", pattern="格局", climate="調候", remedy="病藥")
MIN_FIT, MIN_TEST, MARGIN = 5, 5, 3


def _case(i):
    return calculate_bazi(dt.date(1950,1,3) + dt.timedelta(days=i*17), dt.time(i*5%24,20), "Asia/Shanghai","Male")


def audit(*, full=False):
    counts, rows, new = Counter(), [], []
    for i in range(N) if full else COHORT:
        chart = _case(i)
        core = analyze_core(chart)
        decision = core["yongshen"]["decision"]
        ruling = arbitrate(chart, core)
        relation = ruling["engine"]["relation"]
        final = conclude(ruling)
        if relation == "different":
            assert final["primary"] is None
        counts[relation] += 1
        if i not in COHORT:
            if relation == "different":
                new.append(i)
            continue
        command = chart["meta"]["month_command"]
        rows.append(dict(id=f"D{i:04}", pillars=" ".join(p["ganzhi"] for p in chart["pillars"].values()),
                         command=command.get("stem") or "未知", split="test" if i in HOLDOUT else "fit",
                         relation=relation, conclusion=final, baseline=decision["primary"] or "defer", tier=decision["tier"],
                         reasons=decision["reasons"], explanation=[_t(line) for line in decision_lines(decision,"中文")],
                         method=ruling["method"], status=ruling["status"], candidates=ruling["elements"],
                         ruling=ruling["summary"], assessments=[a["reason"] for a in ruling["assessments"]],
                         counter=ruling["counter"], conditions=ruling["conditions"]))
    if len({r["pillars"] for r in rows}) != len(COHORT):
        raise ValueError("Duplicate cohort pillars")
    material = [(r["id"],r["pillars"],r["command"]) for r in rows]
    cohort = hashlib.sha256(json.dumps(material).encode()).hexdigest()
    return dict(schema="dual-audit-v1", cohort=cohort, engine_version=ENGINE_VERSION, fingerprint=FINGERPRINT,
                scanned=sum(counts.values()), relations=dict(counts), new_differences=new,
                methods=dict(Counter(r["method"] or "defer" for r in rows)),
                reasons=dict(Counter(code for r in rows for code in r["reasons"])),
                multiple=sum(len(r["candidates"])>1 for r in rows), rows=rows)


def blind_form(report):
    template = (ROOT / "docs/yongshen-review.html").read_text(encoding="utf8")
    rows = sorted(report["rows"], key=lambda r: hashlib.sha256(r["pillars"].encode()).digest())
    commands = {r["pillars"]:r["command"] for r in rows}
    js = "const charts = " + json.dumps(list(commands), ensure_ascii=False) + ";\n"
    js += "const commands = " + json.dumps(commands, ensure_ascii=False) + ";"
    html = re.sub(r"const charts = .*?;", js, template)
    html = html.replace('max="36"', 'max="55"').replace("36 組合成","55 組合成").replace(
        "獨立盲表 01","獨立盲表 55").replace("沒有分日司令或歲運資料。","附分日司令（按入節後日數），只看原局。")
    html = html.replace("'+row.pillars+'</b>", "'+row.pillars+'</b><small>司令 '+commands[row.pillars]+'</small>")
    html = html.replace('link.download="yongshen-', 'link.download="dual55-')
    return html.replace('return {schema:"yongshen-blind-v1"', 'return {cohort:"'+report["cohort"]+'",schema:"yongshen-blind-v1"')


def _paired(report, sheets):
    if len(sheets) != 2:
        raise ValueError("需要兩份獨立的 55 例盲表。")
    labels = {}
    for sheet in sheets:
        if not isinstance(sheet,dict) or sheet.get("cohort") != report["cohort"]:
            raise ValueError("案例版本不一致，請使用本批 55 例盲表。")
        actor, cases = read_sheet({k:v for k,v in sheet.items() if k!="cohort"})
        if actor["kind"] != "professional_self_reported" or actor["id"] in labels:
            raise ValueError("請使用兩位不同的專業覆核者代號。")
        if set(cases) != {r["pillars"] for r in report["rows"]}:
            raise ValueError("案例缺失或含非本批命盤。")
        labels[actor["id"]] = cases
    return labels


def _pick(r):
    candidates = r["candidates"]
    if len(candidates) > 1:
        return "multiple"
    return candidates[0] if candidates else "defer"


def _score(rows, policy):
    scores = Counter()
    for r in rows:
        expected = r["expected"]
        if not expected:
            scores[r["review"]] += 1
            continue
        baseline, other = r["baseline"] == expected, r["pick"] == expected
        switch = r["method"] in policy and r["relation"]=="different" and r["pick"]!="multiple"
        r["shadow"] = r["pick"] if switch else r["baseline"]
        scores.update(dict(n=1, baseline=baseline, arbitration=other, shadow=r["shadow"]==expected,
                           switches=switch, gains=switch and other and not baseline,
                           losses=switch and baseline and not other, multiple=r["pick"]=="multiple"))
    return {k:scores[k] for k in "n missing disputed baseline arbitration shadow switches gains losses multiple".split()}


def calibrate(report, sheets):
    labels = _paired(report, sheets)
    rows = []
    for r in report["rows"]:
        choices = [s[r["pillars"]]["primary"] or s[r["pillars"]]["decision"] for s in labels.values()]
        review = "missing" if None in choices else "disputed" if choices[0]!=choices[1] else "consensus"
        rows.append(dict(id=r["id"], split=r["split"], method=r["method"], relation=r["relation"],
                         baseline=r["baseline"], pick=_pick(r), review=review,
                         expected=choices[0] if review=="consensus" else None))
    fit = [r for r in rows if r["split"]=="fit"]
    test = [r for r in rows if r["split"]=="test"]
    policy, groups = [], {}
    for method in METHODS:
        eligible = [r for r in fit if r["method"]==method and r["relation"]=="different"
                    and r["pick"]!="multiple" and r["expected"]]
        a = sum(r["expected"]==r["baseline"] for r in eligible)
        b = sum(r["expected"]==r["pick"] for r in eligible)
        groups[method] = dict(n=len(eligible), baseline=a, arbitration=b)
        if len(eligible)>=MIN_FIT and b-a>=MARGIN:
            policy.append(method)
    train, score = _score(fit, policy), _score(test, policy)
    status = ("insufficient_fit" if not any(g["n"]>=MIN_FIT for g in groups.values()) else
              "insufficient_test" if score["n"]<MIN_TEST else "retain" if not policy else
              "insufficient_switches" if score["switches"]<MIN_TEST else "evaluated")
    reviewers = list(labels)
    return dict(schema="dual-calibration-v1", fingerprint=report["fingerprint"], cohort=report["cohort"],
                reviewers=reviewers, credentials_verified=False, independence_verified=False,
                identical_labels=labels[reviewers[0]]==labels[reviewers[1]], status=status,
                policy=policy, groups=groups, fit=train, test=score, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full",action="store_true")
    parser.add_argument("--form",type=Path)
    parser.add_argument("sheets",nargs="*",type=Path)
    args = parser.parse_args()
    report = audit(full=args.full)
    if args.form:
        args.form.write_text(blind_form(report), encoding="utf8")
    if args.sheets:
        report["calibration"] = calibrate(report,[read_json(p) for p in args.sheets])
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__=="__main__":
    main()
