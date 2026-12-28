"""Correction ledger for two independent blind sheets on the published synthetic cases.

Only labels shared by both reviewers become items. Each engine run is appended, never replaced.
Closed codes and pseudonyms only. Nothing here verifies credentials or edits the engine.
"""
import argparse
from collections import Counter
import copy
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import sys

from bazi_engine import ENGINE_VERSION
from review_layers import LAYERS
from validate_cases import ELEMENTS, FORM, REVIEWER_IDS, SAMPLE, read_decision, read_json, read_sheet, unique_keys

SCHEMA = "expert-ledger-v1"
ROOT = Path(__file__).parent
FIELDS = {"decision": (*ELEMENTS, "defer"), **LAYERS}
# Whether a confirmed reason expects the engine to change. The others keep the difference on record.
REASONS = {"calculation": True, "threshold": True, "priority": True, "mapping": True,
           "school": False, "label_error": False, "insufficient": False}
HUMAN_IDS = (REVIEWER_IDS["professional_self_reported"], r"maint-[0-9]{2,3}")
STATUSES = ("regression", "not_evaluated", "unresolved", "fixed", "waived", "stable")
VERSION = r"[0-9]{1,3}(\.[0-9]{1,3}){1,3}([-.+]?(a|b|rc|dev)[0-9]{0,3})?"


def _review_cases():
    html = (ROOT / "docs" / "yongshen-review.html").read_text(encoding="utf-8")
    return tuple(json.loads(re.search(r"const charts = (\[.*?\]);", html).group(1)))


# Any other four pillars could belong to a client, so the ledger refuses them.
REVIEW_CASES = frozenset(_review_cases())
CALIBRATION_CASES = frozenset(read_json(ROOT / "docs" / "calibration-cases.json"))
CASES = REVIEW_CASES | CALIBRATION_CASES | set(SAMPLE) | {row["pillars"] for row in read_json(FORM)}


def _fingerprint():
    """Hash the engine source, since edits can land before ENGINE_VERSION changes."""
    digest = hashlib.sha256()
    skip = {"bazi_agent.py", "bazi_period.py", "bazi_period_schools.py"}  # not used by the four-pillar decision
    for path in sorted(p for p in ROOT.glob("bazi_*.py") if p.name not in skip) + [ROOT / "review_layers.py"]:
        digest.update(path.name.encode() + b"\0" + path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()[:12]


# Taken at import, together with the engine code that is loaded.
FINGERPRINT = _fingerprint()


def today():
    return dt.date.today().isoformat()


def _date(value):
    try:
        day = dt.date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError("Expected a record date as YYYY-MM-DD") from None
    # Tomorrow is allowed for time zones. Early dates are more likely a birth date than a record.
    if value != day.isoformat() or not dt.date(2024, 1, 1) <= day <= dt.date.today() + dt.timedelta(days=1):
        raise ValueError("Record date is out of range")


def _person(value, human):
    patterns = HUMAN_IDS if human else (*HUMAN_IDS, REVIEWER_IDS["model"], REVIEWER_IDS["rule"])
    if (not isinstance(value, str) or not any(re.fullmatch(p, value) for p in patterns)
            or re.search(r"[0-9]{7}", value)):
        raise ValueError("Confirmation needs a human pseudonym, pro-01 or maint-01" if human
                         else "Expected a pseudonym such as pro-01, maint-01 or model-a")


def plan(sheets):
    """Split two sheets into shared labels and an isolated list that is never scored."""
    if not isinstance(sheets, (list, tuple)) or len(sheets) != 2:
        raise ValueError("A ledger needs exactly two sheets")
    parsed = [read_sheet(sheet) for sheet in sheets]
    reviewers = [reviewer for reviewer, _ in parsed]
    if reviewers[0]["id"] == reviewers[1]["id"]:
        raise ValueError("Two sheets need two different reviewers")
    targets, isolated = {}, []
    for text in dict.fromkeys(p for _, rows in parsed for p in rows):
        if text not in CASES:
            raise ValueError("The ledger accepts only the published synthetic cases")
        labels = [rows.get(text) or {} for _, rows in parsed]
        for field in FIELDS:
            values = [("defer" if x.get("decision") == "defer" else x.get("primary")) if field == "decision"
                      else x.get("layers", {}).get(field) for x in labels]
            if field != "decision" and not any(values):
                continue
            if None in values or values[0] != values[1]:
                isolated.append(dict(pillars=text, field=field, values=values,
                                     status="incomplete" if None in values else "reviewer_conflict"))
            else:
                targets.setdefault(text, {})[field] = values[0]
    return dict(reviewers=reviewers, targets=targets, isolated=isolated,
                identical_labels=parsed[0][1] == parsed[1][1])


def _digest(ledger):
    body = {k: v for k, v in ledger.items() if k != "digest"}
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _keys(value, names, where):
    if not isinstance(value, dict) or set(value) != set(names):
        raise ValueError(f"{where} must contain only " + ", ".join(names))


def _index(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("Invalid run number")


def _value(ledger, run, pillars, field):
    return ledger["runs"][run - 1]["results"][pillars][field]


def _check(ledger):
    """Recompute every derived fact, so an edited file cannot contradict its own sheets."""
    base = plan(ledger["sheets"])
    targets, runs = base["targets"], ledger["runs"]
    if not isinstance(runs, list) or not runs or not isinstance(ledger["corrections"], list):
        raise ValueError("Ledger needs at least one run and a list of corrections")
    for run in runs:
        _keys(run, ("on", "engine_version", "fingerprint", "results"), "Run")
        _date(run["on"])
        if (not isinstance(run["engine_version"], str) or not re.fullmatch(VERSION, run["engine_version"])
                or not isinstance(run["fingerprint"], str) or not re.fullmatch(r"[0-9a-f]{12}", run["fingerprint"])):
            raise ValueError("Invalid engine version or fingerprint")
        _keys(run["results"], tuple(targets), "Run results")
        for text, row in run["results"].items():
            _keys(row, tuple(targets[text]), "Run row")
            if any(v is not None and (not isinstance(v, str) or v not in FIELDS[k]) for k, v in row.items()):
                raise ValueError("Invalid engine value in run")
    for n, item in enumerate(ledger["corrections"], 1):
        _keys(item, ("id", "pillars", "field", "reason", "before", "target", "run", "by", "on", "confirmations"),
              "Correction")
        text, field = item["pillars"], item["field"]
        if item["id"] != f"c-{n:03}" or not isinstance(text, str) or not isinstance(field, str):
            raise ValueError("Invalid correction")
        if field not in targets.get(text, {}):
            raise ValueError("Corrections need a label shared by both reviewers")
        if not isinstance(item["reason"], str) or item["reason"] not in REASONS:
            raise ValueError("Reason must be one of " + ", ".join(REASONS))
        _index(item["run"], 1, len(runs))
        _person(item["by"], human=False)
        _date(item["on"])
        before, target = _value(ledger, item["run"], text, field), targets[text][field]
        if item["before"] != before or item["target"] != target or before in (None, target):
            raise ValueError("Correction does not match a difference in its run")
        signed, previous = item["confirmations"], item["run"]
        if not isinstance(signed, list) or len(signed) > 2:
            raise ValueError("Invalid confirmations")
        for stage, row in zip(("reason", "fix"), signed):
            _keys(row, ("stage", "by", "on", "run"), "Confirmation")
            if row["stage"] != stage:
                raise ValueError("Confirm the reason once, then the fix once")
            _person(row["by"], human=True)
            _date(row["on"])
            _index(row["run"], previous, len(runs))
            previous = row["run"]
            if stage == "fix" and (not REASONS[item["reason"]] or _value(ledger, row["run"], text, field) != target):
                raise ValueError("Only an engine correction that now matches the shared label can be closed")
    return base


def _seal(ledger):
    _check(ledger)
    ledger["digest"] = _digest(ledger)
    return ledger


def loads(text):
    ledger = json.loads(text, object_pairs_hook=unique_keys)
    _keys(ledger, ("schema", "sheets", "runs", "corrections", "digest"), "Ledger")
    if ledger["schema"] != SCHEMA:
        raise ValueError(f"Expected schema {SCHEMA}")
    if ledger["digest"] != _digest(ledger):
        raise ValueError("Ledger content does not match its digest")
    _check(ledger)
    return ledger


def dumps(ledger):
    return json.dumps(ledger, ensure_ascii=False, indent=2)


def _observe(targets, on):
    results = {}
    for text, fields in targets.items():
        try:
            engine = read_decision(text)
            found = dict(engine.get("layers", {}), decision=engine["primary"] or "defer")
        except Exception:  # one broken case must not hide the results of the others
            found = {}
        results[text] = {k: found.get(k) if found.get(k) in FIELDS[k] else None for k in fields}
    return dict(on=on or today(), engine_version=ENGINE_VERSION, fingerprint=FINGERPRINT, results=results)


def create(sheets, on=None):
    targets = plan(sheets)["targets"]
    return _seal(dict(schema=SCHEMA, sheets=copy.deepcopy(list(sheets)), runs=[_observe(targets, on)],
                      corrections=[]))


def engine_changed(ledger):
    last = ledger["runs"][-1]
    return (last["engine_version"], last["fingerprint"]) != (ENGINE_VERSION, FINGERPRINT)


def rerun(ledger, on=None):
    """Append a run. The same engine with the same results adds nothing."""
    new = copy.deepcopy(ledger)
    run, last = _observe(plan(new["sheets"])["targets"], on), new["runs"][-1]
    if all(run[k] == last[k] for k in ("engine_version", "fingerprint", "results")):
        return new
    new["runs"].append(run)
    return _seal(new)


def open_correction(ledger, pillars, field, reason, by, on=None):
    new = copy.deepcopy(ledger)
    target = plan(new["sheets"])["targets"].get(pillars, {}).get(field)
    if target is None:
        raise ValueError("Corrections need a label shared by both reviewers")
    run = len(new["runs"])
    if any((c["pillars"], c["field"], c["reason"], c["run"]) == (pillars, field, reason, run)
           for c in new["corrections"]):
        raise ValueError("This correction is already recorded")
    new["corrections"].append(dict(
        id=f"c-{len(new['corrections']) + 1:03}", pillars=pillars, field=field, reason=reason,
        before=_value(new, run, pillars, field), target=target, run=run, by=by, on=on or today(), confirmations=[]))
    return _seal(new)


def confirm(ledger, correction, stage, by, on=None):
    """Record a human confirmation of the reason, or later of the observed fix."""
    new = copy.deepcopy(ledger)
    item = next((c for c in new["corrections"] if c["id"] == correction), None)
    if item is None:
        raise ValueError("Unknown correction")
    item["confirmations"].append(dict(stage=stage, by=by, on=on or today(), run=len(new["runs"])))
    return _seal(new)


def status(target, values, accepted=None):
    """Classify the last value. Earlier runs decide whether a match or difference is new."""
    now, earlier = values[-1], [v for v in values[:-1] if v is not None]
    if now is None:
        return "not_evaluated"
    if now == target:
        return "fixed" if any(v != target for v in earlier) else "stable"
    if now == accepted:
        return "waived"
    return "regression" if target in earlier else "unresolved"


def correction_state(item, now):
    if not item["confirmations"]:
        return "pending"
    if len(item["confirmations"]) == 1:
        return "confirmed"
    return "closed" if now == item["target"] else "reopened"


def summarize(ledger):
    base, runs = _check(ledger), ledger["runs"]
    items, corrections = [], []
    for text, fields in base["targets"].items():
        for field, target in fields.items():
            values = [run["results"][text][field] for run in runs]
            linked = [c for c in ledger["corrections"] if (c["pillars"], c["field"]) == (text, field)]
            signed = [c for c in linked if c["confirmations"]]
            # A kept difference covers only the value that was reviewed. A new value needs a new look.
            accepted = signed[-1]["before"] if signed and not REASONS[signed[-1]["reason"]] else None
            items.append(dict(pillars=text, field=field, target=target, history=values,
                              status=status(target, values, accepted), corrections=[c["id"] for c in linked],
                              case_set="review_36" if text in REVIEW_CASES else
                              "calibration_48" if text in CALIBRATION_CASES else "development"))
    for c in ledger["corrections"]:
        now = _value(ledger, len(runs), c["pillars"], c["field"])
        corrections.append(dict(c, after=now, state=correction_state(c, now),
                                engine_before=runs[c["run"] - 1]["engine_version"],
                                engine_after=runs[-1]["engine_version"]))
    layers = {}
    for field in FIELDS:
        found = Counter(x["status"] for x in items if x["field"] == field)
        held = Counter(x["status"] for x in base["isolated"] if x["field"] == field)
        if found or held:
            layers[field] = dict(agreed=found.total(), **{k: found[k] for k in STATUSES},
                                 reviewer_conflict=held["reviewer_conflict"], incomplete=held["incomplete"])
    counts = Counter(x["status"] for x in items)
    kinds = sorted({r["kind"] for r in base["reviewers"]})
    return dict(
        schema="expert-report-v1", source_kind="mixed:" + "+".join(kinds) if len(kinds) > 1 else kinds[0],
        self_reported_professionals=kinds == ["professional_self_reported"],
        credentials_verified=False, independence_verified=False, identical_labels=base["identical_labels"],
        reviewers=base["reviewers"],
        runs=[dict(run=n, on=r["on"], engine_version=r["engine_version"], fingerprint=r["fingerprint"],
                   matched=sum(r["results"][x["pillars"]][x["field"]] == x["target"] for x in items))
              for n, r in enumerate(runs, 1)],
        summary=dict(agreed=len(items), **{k: counts[k] for k in STATUSES}, isolated=len(base["isolated"])),
        layers=layers, items=sorted(items, key=lambda x: STATUSES.index(x["status"])),
        isolated=base["isolated"], corrections=corrections)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    add = {name: commands.add_parser(name, help=text) for name, text in (
        ("new", "Start a ledger from two labelled sheets and run the engine once."),
        ("rerun", "Append a run of the current engine."), ("report", "Show statuses without running the engine."),
        ("open", "Record a correction for a current difference."),
        ("confirm", "Add a human confirmation."))}
    add["new"].add_argument("sheets", nargs=2, type=Path, metavar="SHEET")
    for name in ("rerun", "report", "open", "confirm"):
        add[name].add_argument("ledger", type=Path)
    add["report"].add_argument("--check", action="store_true",
                               help="Exit with 1 on a regression or an item the engine could not evaluate.")
    add["open"].add_argument("--pillars", required=True)
    add["open"].add_argument("--field", required=True, choices=FIELDS)
    add["open"].add_argument("--reason", required=True, choices=REASONS)
    add["confirm"].add_argument("--id", required=True)
    add["confirm"].add_argument("--stage", required=True, choices=("reason", "fix"))
    for name in ("open", "confirm"):
        add[name].add_argument("--by", required=True, help="Pseudonym such as pro-01 or maint-01.")
    for command in add.values():
        command.add_argument("-o", "--output", type=Path, help="New file. An existing file is never overwritten.")
    args = parser.parse_args(argv)
    failed = False
    try:
        if args.command == "new":
            result = create([read_json(path) for path in args.sheets])
        else:
            ledger = loads(args.ledger.read_text(encoding="utf-8-sig"))
            if args.command == "rerun":
                result = rerun(ledger)
                if len(result["runs"]) == len(ledger["runs"]):
                    print("Engine and results unchanged. No run added.", file=sys.stderr)
            elif args.command == "open":
                result = open_correction(ledger, " ".join(args.pillars.split()), args.field, args.reason, args.by)
            elif args.command == "confirm":
                result = confirm(ledger, args.id, args.stage, args.by)
            else:
                result = summarize(ledger)
                failed = args.check and bool(result["summary"]["regression"] or result["summary"]["not_evaluated"])
        if args.output:
            with args.output.open("x", encoding="utf-8") as file:
                file.write(dumps(result) + "\n")
        else:
            print(dumps(result))
    except (ValueError, OSError, RecursionError) as error:
        parser.error(str(error))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
