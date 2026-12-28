"""Offline comparison of independently supplied labels on synthetic four-pillar cases.

Inputs are structural examples, without a birth date or precise month phase.
No calendar reconstruction, chart persistence or remote calls.
"""
import argparse
import json
import re
from pathlib import Path

from bazi_core import analyze_core
from review_layers import LAYERS, assessment, compare_layers, layer_summary
from bazi_engine import ENGINE_VERSION, GAN, ZHI, GENERATES, derive_column
from bazi_structure import ROLES, PATTERNS
from bazi_peer import SPECIAL
from bazi_exceptional import FOLLOW, NAMES

CYCLE = {GAN[i % 10] + ZHI[i % 12] for i in range(60)}
FIELDS = ("strength", "exceptional", "elements", "peer", "climate", "ordinary")
ALLOWED = {
    "climate": set(GAN), "peer": set(SPECIAL), "ordinary": PATTERNS,
    "exceptional": set(FOLLOW.values()) | set(NAMES.values()) |
                   {"甲己化土", "乙庚化金", "丙辛化水", "丁壬化木", "戊癸化火"},
}
SAMPLE = (
    "甲寅 丁卯 甲辰 乙亥", "庚申 辛酉 丁酉 庚申", "丙午 己未 甲午 丁巳",
    "壬申 庚申 乙卯 壬辰", "辛未 丁酉 甲子 癸酉", "壬子 癸亥 壬辰 庚申",
    "丙午 壬子 丙午 壬子", "戊辰 丙辰 戊戌 己未", "甲子 乙亥 甲午 丁卯",
    "丙寅 壬子 丁亥 庚子", "乙酉 丙戌 戊寅 己未", "辛未 戊戌 癸酉 壬子",
)


def synthetic_chart(text):
    columns = text.split() if isinstance(text, str) else []
    if len(columns) != 4 or any(c not in CYCLE for c in columns):
        raise ValueError("Expected four sexagenary pairs")
    stem = columns[2][0]
    pillars = {r: derive_column(g, stem, r) for r, g in zip(ROLES, columns)}
    return dict(pillars=pillars, day_master=dict(stem=stem, element=pillars["day"]["stem_element"]),
                meta=dict(ambiguous_pillars=False, approximate_time=False))


def read_chart(text):
    core = analyze_core(synthetic_chart(text))
    outside = core["exceptional"]
    accepted = [case["name"] for case in outside["cases"] if case["status"] == "candidate"]
    return {"strength": core["strength"]["status"],
            "exceptional": accepted[0] if outside["status"] == "candidate" else None,
            "elements": sorted(core["yongshen"]["elements"]),
            "peer": core["peer"]["god"], "climate": core["climate"].get("priority"),
            "ordinary": core["pattern"]["decision"]["god"]}


def compare(records):
    if not isinstance(records, list) or not records:
        raise ValueError("Expected a nonempty list")
    metrics = {field: {"checked": 0, "matched": 0, "different": []} for field in FIELDS}
    metrics["elements"].update(abstained=[], disagreed=[])
    for n, record in enumerate(records, 1):
        if not isinstance(record, dict) or set(record) != {"pillars", "expected"}:
            raise ValueError(f"Row {n} must contain only pillars and expected")
        expected = record["expected"]
        if not isinstance(expected, dict) or not expected or not set(expected) <= set(FIELDS):
            raise ValueError(f"Invalid expected fields at row {n}")
        actual = read_chart(record["pillars"])
        for field, value in expected.items():
            if field == "elements":
                if (not isinstance(value, list) or any(e not in tuple(GENERATES) for e in value)
                        or len(value) != len(set(value))):
                    raise ValueError(f"Invalid elements at row {n}")
                value = sorted(value)
            elif field == "strength":
                if value not in ("strong", "weak", "balanced", "review"):
                    raise ValueError(f"Invalid strength at row {n}")
            elif value is not None and (not isinstance(value, str) or value not in ALLOWED[field]):
                raise ValueError(f"Invalid label at row {n}")
            m = metrics[field]
            m["checked"] += 1
            if value == actual[field]:
                m["matched"] += 1
            else:
                m["different"].append(n)
                if field == "elements":
                    m["disagreed" if actual[field] else "abstained"].append(n)
    return {k: v for k, v in metrics.items() if v["checked"]}


SCHEMA = "yongshen-blind-v1"
FORM = Path(__file__).with_name("docs") / "validation-form.json"
ELEMENTS = tuple(GENERATES)
TIERS = ("supported", "provisional", "contested", "withheld")
# Self-declared source types. IDs are pseudonyms, and nothing here checks credentials.
REVIEWER_IDS = {"professional_self_reported": r"pro-[0-9]{2,3}",
                "model": r"model-[a-z0-9][a-z0-9.-]{0,39}",
                "rule": r"rule-[a-z0-9][a-z0-9.-]{0,39}"}
# Closed codes instead of free text, so no personal details can enter a sheet.
REASONS = ("strength", "climate", "pattern", "mediation", "exceptional", "conflict", "insufficient")
ROW = {"pillars", "decision", "primary", "alternatives", "reasons"}
OUTCOMES = ("primary_match", "alternative_match", "different", "engine_abstained",
            "both_deferred", "engine_decided_on_deferred")


def unique_keys(pairs):
    if len({k for k, _ in pairs}) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return dict(pairs)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)


def blind_sheet(records):
    """Copy pillars only. Any labels in the source stay out of the form."""
    if not isinstance(records, list) or not records or not all(isinstance(r, dict) for r in records):
        raise ValueError("Expected a nonempty list of cases")
    cases, seen = [], set()
    for n, record in enumerate(records, 1):
        synthetic_chart(record.get("pillars"))
        pillars = " ".join(record["pillars"].split())
        if pillars in seen:
            raise ValueError(f"Duplicate pillars at row {n}")
        seen.add(pillars)
        cases.append(dict(pillars=pillars, decision=None, primary=None, alternatives=[], reasons=[]))
    return dict(schema=SCHEMA, reviewer=dict(id=None, kind=None), cases=cases)


def code_list(value, allowed):
    return (isinstance(value, list) and all(isinstance(x, str) and x in allowed for x in value)
            and len(value) == len(set(value)))


def read_sheet(sheet):
    """Validate one reviewer's sheet and index its rows by pillars."""
    if not isinstance(sheet, dict) or set(sheet) != {"schema", "reviewer", "cases"}:
        raise ValueError("Sheet must contain only schema, reviewer and cases")
    if sheet["schema"] != SCHEMA:
        raise ValueError(f"Expected schema {SCHEMA}")
    reviewer = sheet["reviewer"]
    if not isinstance(reviewer, dict) or set(reviewer) != {"id", "kind"}:
        raise ValueError("Reviewer must contain only id and kind")
    kind, name = reviewer["kind"], reviewer["id"]
    if not isinstance(kind, str) or kind not in REVIEWER_IDS:
        raise ValueError("Reviewer kind must be one of " + ", ".join(REVIEWER_IDS))
    if not isinstance(name, str) or not re.fullmatch(REVIEWER_IDS[kind], name) or re.search(r"[0-9]{7}", name):
        raise ValueError(f"Reviewer id for {kind} must be a pseudonym matching {REVIEWER_IDS[kind]}")
    if not isinstance(sheet["cases"], list) or not sheet["cases"]:
        raise ValueError("Expected a nonempty list of cases")
    rows = {}
    for n, row in enumerate(sheet["cases"], 1):
        if not isinstance(row, dict) or set(row) not in (ROW, ROW | {"layers"}):
            raise ValueError(f"Row {n} must contain only " + ", ".join(sorted(ROW)))
        try:
            synthetic_chart(row["pillars"])
        except ValueError as error:
            raise ValueError(f"{error} at row {n}") from None
        pillars = " ".join(row["pillars"].split())
        if pillars in rows:
            raise ValueError(f"Duplicate pillars at row {n}")
        decision, primary = row["decision"], row["primary"]
        if decision not in (None, "select", "defer"):
            raise ValueError(f"Decision must be select, defer or null at row {n}")
        if not code_list(row["alternatives"], ELEMENTS) or not code_list(row["reasons"], REASONS):
            raise ValueError(f"Invalid alternatives or reasons at row {n}")
        if decision == "select":
            if primary not in ELEMENTS or primary in row["alternatives"]:
                raise ValueError(f"Select needs one primary, not repeated in alternatives, at row {n}")
        elif primary is not None or row["alternatives"]:
            raise ValueError(f"Only select may carry primary or alternatives at row {n}")
        elif decision is None and row["reasons"]:
            raise ValueError(f"Unlabelled row {n} must stay blank")
        layers = row.get("layers", {})
        if (not isinstance(layers, dict) or (layers and decision is None) or
                any(k not in LAYERS or not isinstance(v, str) or v not in LAYERS[k] for k, v in layers.items())):
            raise ValueError(f"Invalid layer annotation at row {n}")
        rows[pillars] = {k: row[k] for k in row if k != "pillars"}
    if not any(row["decision"] for row in rows.values()):
        raise ValueError("Sheet has no labels")
    return dict(id=name, kind=kind), rows


def read_decision(pillars):
    chart = synthetic_chart(pillars)
    core = analyze_core(chart)
    decision = core["yongshen"].get("decision")
    if not isinstance(decision, dict) or not {"tier", "primary", "alternatives", "reasons"} <= set(decision):
        raise ValueError("Engine does not provide a complete yongshen decision")
    result = {k: decision[k] for k in ("tier", "primary", "alternatives", "reasons")}
    tier, primary = result["tier"], result["primary"]
    if (tier not in TIERS or primary not in (None, *ELEMENTS) or not code_list(result["alternatives"], ELEMENTS)
            or not isinstance(result["reasons"], list)
            or (tier == "withheld" and primary is not None) or (tier == "supported" and primary is None)):
        raise ValueError(f"Invalid engine decision for {pillars}")
    result["reassessment"] = core.get("strength", {}).get("second_pass")
    result["thermal"] = core.get("climate", {}).get("thermal")
    if "transform" in core:
        from bazi_arbitration import arbitrate
        ruling = arbitrate(chart, core)
        result["arbitration"] = {k: ruling[k] for k in ("method", "element", "status")}
        result["layers"] = assessment(core, ruling)
        result["transform"] = core["transform"]
    result["remedy"] = core["yongshen"].get("remedy")
    result["helper_check"] = core["yongshen"].get("helper_check")
    result["blockers"] = decision.get("blockers", [])
    result["evidence"] = decision.get("evidence", {})
    return result


def judge(reference, engine):
    """An alternative match counts in either direction. A null engine primary is an abstention."""
    if reference["decision"] == "defer":
        return "both_deferred" if engine["primary"] is None else "engine_decided_on_deferred"
    if engine["primary"] is None:
        return "engine_abstained"
    if engine["primary"] == reference["primary"]:
        return "primary_match"
    if engine["primary"] in reference["alternatives"] or reference["primary"] in engine["alternatives"]:
        return "alternative_match"
    return "different"


def tally(outcomes):
    counts = {name: outcomes.count(name) for name in OUTCOMES}
    selected = len(outcomes) - counts["both_deferred"] - counts["engine_decided_on_deferred"]
    return dict(reference_rows=len(outcomes), reference_selected=selected,
                reference_deferred=len(outcomes) - selected,
                engine_answered_selected=selected - counts["engine_abstained"],
                primary_matched=counts["primary_match"],
                matched_with_alternatives=counts["primary_match"] + counts["alternative_match"],
                outcomes=counts)


def compare_yongshen(sheets):
    """Compare one sheet, or the agreed rows of two, with the engine decision."""
    if not isinstance(sheets, (list, tuple)) or len(sheets) not in (1, 2):
        raise ValueError("Expected one or two sheets")
    parsed = [read_sheet(sheet) for sheet in sheets]
    reviewers = [reviewer for reviewer, _ in parsed]
    if len({r["id"] for r in reviewers}) != len(reviewers):
        raise ValueError("Two sheets need two different reviewers")
    pillars = list(dict.fromkeys(p for _, rows in parsed for p in rows))
    cases, outcomes, tiers = [], [], {tier: [] for tier in TIERS}
    for text in pillars:
        labels = [rows.get(text) for _, rows in parsed]
        case = dict(pillars=text, labels={r["id"]: label for r, label in zip(reviewers, labels)})
        cases.append(case)
        detailed = any(label and label.get("layers") for label in labels)
        engine = read_decision(text) if detailed else None
        if detailed:
            case["layers"] = compare_layers(labels, engine["layers"])
        if any(label is None or label["decision"] is None for label in labels):
            case["status"] = "incomplete"
            continue
        if len({(label["decision"], label["primary"]) for label in labels}) > 1:
            case["status"] = ("primary_conflict" if all(x["decision"] == "select" for x in labels)
                              else "select_defer_conflict")
            continue
        # Only alternatives named by every reviewer belong to the shared reading.
        shared = [e for e in labels[0]["alternatives"] if all(e in x["alternatives"] for x in labels)]
        reference = dict(decision=labels[0]["decision"], primary=labels[0]["primary"], alternatives=shared)
        engine = engine or read_decision(text)
        outcome = judge(reference, engine)
        case.update(status="compared", reference=reference, engine=engine, outcome=outcome)
        outcomes.append(outcome)
        tiers[engine["tier"]].append(outcome)
    status = [case["status"] for case in cases]
    kinds = sorted({r["kind"] for r in reviewers})
    return dict(
        schema="yongshen-comparison-v1", engine_version=ENGINE_VERSION,
        reference="agreement_of_two" if len(sheets) == 2 else "single_reviewer",
        source_kind=kinds[0] if len(kinds) == 1 else "mixed:" + "+".join(kinds),
        credentials_verified=False, independence_verified=False,
        reviewers=[dict(r, cases=len(rows), **{name: sum(x["decision"] == value for x in rows.values())
                   for name, value in (("selected", "select"), ("deferred", "defer"), ("unlabelled", None))})
                   for r, rows in parsed],
        identical_labels=len(parsed) == 2 and parsed[0][1] == parsed[1][1],
        coverage=dict(cases=len(cases), fully_labelled=len(cases) - status.count("incomplete"),
                      incomplete=status.count("incomplete"), compared=status.count("compared"),
                      primary_conflict=status.count("primary_conflict"),
                      select_defer_conflict=status.count("select_defer_conflict")),
        layer_summary=layer_summary(cases), summary=tally(outcomes), by_engine_tier={tier: tally(x) for tier, x in tiers.items()},
        attention=[case for case in cases if case.get("outcome") not in ("primary_match", "both_deferred")],
        matched=[case for case in cases if case.get("outcome") in ("primary_match", "both_deferred")])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labels", nargs="?", type=Path, help="Local JSON labels. Omit to print the blind form.")
    parser.add_argument("--yongshen-form", nargs="?", type=Path, const=FORM, metavar="CASES",
                        help="Print a blank yongshen sheet. Default cases: docs/validation-form.json.")
    parser.add_argument("--yongshen", nargs="+", type=Path, metavar="SHEET",
                        help="Compare one labelled sheet, or two independent ones, with the engine.")
    args = parser.parse_args()
    if sum(x is not None for x in (args.labels, args.yongshen_form, args.yongshen)) > 1:
        parser.error("Use only one of labels, --yongshen-form and --yongshen")
    if args.yongshen_form or args.yongshen:
        try:
            report = (blind_sheet(read_json(args.yongshen_form)) if args.yongshen_form
                      else compare_yongshen([read_json(path) for path in args.yongshen]))
        except (ValueError, OSError, RecursionError) as error:
            parser.error(str(error))
    elif args.labels is None:
        report = [{"pillars": columns, "expected": {}} for columns in SAMPLE]
    else:
        try:
            report = compare(json.loads(args.labels.read_text(encoding="utf-8")))
        except (ValueError, OSError, RecursionError) as error:
            parser.error(str(error))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
