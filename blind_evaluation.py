"""Offline paired benchmark. Only synthetic, fixed cohorts are accepted."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from bazi_arbitration import arbitrate
from bazi_conclusion import conclude
from bazi_core import analyze_core
from bazi_engine import ENGINE_VERSION
from blind_metrics import summarize
from expert_ledger import CALIBRATION_CASES, CASES, FINGERPRINT, REVIEW_CASES, ROOT
from review_layers import assessment, compare_layers
from validate_cases import read_json, read_sheet, synthetic_chart

PRO = "professional_self_reported"
PILOT = "model"
LAYERS = ("strength", "pattern", "climate", "school")
SCOPES = ("fit", "test", "all")


def cohort(kind):
    if kind == PRO:
        fit, test = CALIBRATION_CASES, REVIEW_CASES
    elif kind == PILOT:
        # File order is the blind prompt order. Split independently of answers.
        cases = read_json(ROOT / "docs/pilot-cases.json")
        if len(cases) != 84 or set(cases) & CASES:
            raise ValueError("Pilot must use 84 fresh cases")
        order = sorted(cases, key=lambda p: hashlib.sha256(("split-01/" + p).encode()).digest())
        fit, test = set(order[:48]), set(order[48:])
    else:
        raise ValueError("Unsupported review source")
    if len(fit) != 48 or len(test) != 36 or fit & test:
        raise ValueError("Invalid review split")
    return {p: "fit" if p in fit else "test" for p in sorted(fit | test)}


def _predict(pillars):
    chart = synthetic_chart(pillars)
    core = analyze_core(chart)
    ruling = arbitrate(chart, core)
    final = conclude(ruling)
    choices = ruling["elements"]
    return dict(baseline=ruling["engine"]["primary"] or "defer",
                baseline_status=ruling["engine"]["tier"], alternatives=ruling["engine"]["alternatives"],
                schools="multiple" if len(choices) > 1 else next(iter(choices), "defer"),
                school_candidates=choices, school_status=ruling["status"],
                final=final["primary"] or "defer", final_status=final["status"],
                final_reason=final["reason"], layers=assessment(core, ruling))


def _digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def freeze(kind):
    predictions = [dict(pillars=p, split=split, **_predict(p)) for p, split in cohort(kind).items()]
    return dict(schema="blind-predictions-v1", source=kind, version=ENGINE_VERSION,
                fingerprint=FINGERPRINT, predictions=predictions)


def _label(r):
    return "defer" if r["decision"] == "defer" else r["primary"]


def _summarize(rows):
    stats = summarize(rows)
    for m in stats["methods"].values():
        m["selection_match_rate"] = m["hit"] / stats["selected"] if stats["selected"] else None
        m["overcall_rate"] = m["overcall"] / stats["deferred"] if stats["deferred"] else None
        m["defer_on_selected"] = m["abstain"] - m["unresolved_on_selected"]
        m["defer_rate"] = m["defer_on_selected"] / stats["selected"] if stats["selected"] else None
    stats["baseline_with_alternative"] = stats["methods"]["baseline"]["hit"] + stats["baseline_alternative_hit"]
    stats["layers"] = {}
    for key in LAYERS:
        c = Counter(r["layer_results"][key] for r in rows)
        stats["layers"][key] = dict(matched=c["matched"], different=c["different"],
                                   consensus=c["matched"] + c["different"],
                                   disputed=c["reviewer_conflict"], missing=c["incomplete"])
    return stats


def evaluate(sheets, *, kind, scope="fit", frozen=None):
    """Score only requested partitions. Never pool model and professional labels."""
    if scope not in SCOPES or len(sheets) != 2:
        raise ValueError("Choose a valid scope and exactly two fully indexed sheets")
    (a, left), (b, right) = map(read_sheet, sheets)
    if a["id"] == b["id"] or a["kind"] != kind or b["kind"] != kind:
        raise ValueError("Expected two distinct reviewers of the selected kind")
    cases = set(cohort(kind))
    if set(left) != cases or set(right) != cases:
        raise ValueError("Both sheets must list the same 84 cases, including unanswered rows")
    expected = freeze(kind)
    if frozen is not None and _digest(frozen) != _digest(expected):
        raise ValueError("Predictions or engine changed since freeze. Restore the pinned version.")
    frozen = expected if frozen is None else frozen
    rows = []
    identical = True
    for r in frozen["predictions"]:
        if scope != "all" and r["split"] != scope:
            continue
        p = r["pillars"]
        pair = [left[p], right[p]]
        identical &= left[p] == right[p]
        labels = [_label(item) for item in pair]
        status = "missing" if None in labels else "consensus" if labels[0] == labels[1] else "disputed"
        checks = compare_layers(pair, r["layers"])
        rows.append(dict(r, labels=labels, review=status,
                         layer_labels=[item.get("layers", {}) for item in pair],
                         layer_results={k: checks[k]["status"] if k in checks else "incomplete" for k in LAYERS}))
    splits = SCOPES if scope == "all" else (scope,)
    metrics = {s: _summarize([r for r in rows if s == "all" or r["split"] == s]) for s in splits}
    return dict(schema="blind-comparison-v1", source=kind, scope=scope, version=ENGINE_VERSION,
                fingerprint=FINGERPRINT, predictions_digest=_digest(frozen), reviewers=[a, b],
                credentials_verified=False, independence_verified=False,
                identical_labels=identical, metrics=metrics, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=[PILOT, PRO], required=True)
    parser.add_argument("--scope", choices=SCOPES, default="fit")
    parser.add_argument("--frozen", type=Path, help="Previously frozen predictions. Omit to create them.")
    parser.add_argument("sheets", nargs="*", type=Path)
    parser.add_argument("-o", type=Path, required=True)
    a = parser.parse_args()
    if len(a.sheets) != (2 if a.frozen else 0):
        parser.error("Use no sheets to freeze or --frozen with two review files to score")
    try:
        data = (evaluate([read_json(p) for p in a.sheets], kind=a.source, scope=a.scope,
                         frozen=read_json(a.frozen)) if a.frozen else freeze(a.source))
        with a.o.open("x", encoding="utf-8") as out:
            json.dump(data, out, ensure_ascii=False, indent=2)
            out.write("\n")
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
