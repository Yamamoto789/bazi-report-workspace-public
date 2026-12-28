"""Offline calibration of agreement with two reviewers. No change to live decisions."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

from expert_ledger import CALIBRATION_CASES, REVIEW_CASES, FINGERPRINT, ROOT, plan
from validate_cases import ENGINE_VERSION, read_decision, read_json

FIELDS = ("strength", "pattern", "climate", "decision", "school")
MIN_FIT = 5
MIN_TEST = 5


def blind_form():
    """Reuse the offline UI. No predictions, split flags, or answers."""
    template = (ROOT / "docs/yongshen-review.html").read_text(encoding="utf-8")
    cases = sorted(CALIBRATION_CASES | REVIEW_CASES, key=lambda s: hashlib.sha256(s.encode()).digest())
    if len(cases) != 84 or len(CALIBRATION_CASES) != 48 or len(REVIEW_CASES) != 36:
        raise ValueError("Unexpected calibration split")
    html = re.sub(r"const charts = .*?;", "const charts = " + json.dumps(cases, ensure_ascii=False) + ";", template)
    return html.replace('max="36"', 'max="84"').replace("36 組合成", "84 組合成").replace(
        'link.download="yongshen-', 'link.download="review84-')


def _fit(rows):
    # Beta(1,1) smoothing. Sparse groups shrink to the pooled training estimate.
    if len(rows) < MIN_FIT:
        return None
    def estimate(group):
        matched = sum(r["match"] for r in group)
        return dict(n=len(group), matched=matched, probability=(matched+1)/(len(group)+2))
    groups = defaultdict(list)
    for row in rows:
        groups[row["group"]].append(row)
    return dict(pooled=estimate(rows), groups={k:estimate(v) for k,v in sorted(groups.items()) if len(v)>=MIN_FIT})


def _score(rows, profile):
    pairs = Counter((r["expected"], r["actual"]) for r in rows)
    result = dict(n=len(rows), matched=sum(r["match"] for r in rows),
                  confusion=[dict(expected=a, actual=b, count=n) for (a,b),n in sorted(pairs.items())],
                  answered=sum(r["actual"] not in ("defer","review","unresolved","blocked") for r in rows),
                  brier=None, baseline_brier=None)
    if not profile or len(rows) < MIN_TEST:
        return result
    baseline = profile["pooled"]["probability"]
    loss, base_loss = [], []
    for r in rows:
        group = profile["groups"].get(r["group"])
        p = group["probability"] if group else baseline
        r.update(estimated_agreement=p, fallback=group is None)
        loss.append((p-r["match"])**2)
        base_loss.append((baseline-r["match"])**2)
    result.update(brier=sum(loss)/len(rows), baseline_brier=sum(base_loss)/len(rows))
    return result


def evaluate(sheets):
    agreement = plan(sheets)
    if any(r["kind"] != "professional_self_reported" for r in agreement["reviewers"]):
        raise ValueError("Calibration requires two self-declared professional reviewers")
    if any(" ".join(r["pillars"].split()) not in REVIEW_CASES | CALIBRATION_CASES
           for sheet in sheets for r in sheet["cases"]):
        raise ValueError("Use only the calibration and reserved review cases")
    rows, metrics = [], {}
    isolated = {(x["pillars"], x["field"]):x["status"] for x in agreement["isolated"]}
    for pillars, consensus in sorted(agreement["targets"].items()):
        if not set(FIELDS).intersection(consensus):
            continue
        engine = read_decision(pillars)
        outputs = dict(engine["layers"], decision=engine["primary"] or "defer")
        for field in FIELDS:
            if field not in consensus:
                continue
            group = (engine["tier"] if field == "decision" else
                     engine["arbitration"]["status"] if field == "school" else outputs[field])
            rows.append(dict(pillars=pillars, field=field, group=group, expected=consensus[field],
                             actual=outputs[field], match=outputs[field] == consensus[field],
                             split="fit" if pillars in CALIBRATION_CASES else "test"))
    for field in FIELDS:
        subset = [r for r in rows if r["field"] == field]
        fit = [r for r in subset if r["split"] == "fit"]
        test = [r for r in subset if r["split"] == "test"]
        profile = _fit(fit)
        score = _score(test, profile)
        train = _score(fit, None)
        for cases, sample, stats in [(CALIBRATION_CASES, fit, train),
                                      (REVIEW_CASES, test, score)]:
            disputed = sum(isolated.get((p,field))=="reviewer_conflict" for p in cases)
            stats.update(disputed=disputed, missing=len(cases)-len(sample)-disputed)
        metrics[field] = dict(fit=train, profile=profile, test=score,
                              status="insufficient_fit" if not profile else
                              "insufficient_test" if score["brier"] is None else "evaluated")
    return dict(schema="bazi-calibration-v1", engine_version=ENGINE_VERSION, fingerprint=FINGERPRINT,
                source="professional_self_reported", credentials_verified=False, independence_verified=False,
                reviewers=agreement["reviewers"], identical_labels=agreement["identical_labels"],
                fit_cases=len(CALIBRATION_CASES), test_cases=len(REVIEW_CASES), min_fit=MIN_FIT, min_test=MIN_TEST,
                metrics=metrics, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sheets", type=Path, nargs="*")
    parser.add_argument("--form", action="store_true")
    parser.add_argument("-o", type=Path, required=True)
    args = parser.parse_args()
    if len(args.sheets) != (0 if args.form else 2):
        parser.error("Use --form alone or supply two review files")
    try:
        data = blind_form() if args.form else json.dumps(
            evaluate([read_json(p) for p in args.sheets]), ensure_ascii=False, indent=2)
        with args.o.open("x", encoding="utf-8") as output:
            output.write(data)
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
