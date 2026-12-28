"""Closed, optional independent annotations. A mismatch localises disagreement only."""
from collections import Counter
from bazi_engine import GAN
from bazi_peer import SPECIAL
from bazi_structure import PATTERNS, ROLES

GRADES = ("effective", "limited", "blocked", "missing")
LAYERS = {
    "strength": ("weak", "strong", "balanced", "review"),
    "pattern": (*sorted(PATTERNS), *SPECIAL, "unresolved", "blocked", "exceptional"),
    "climate": (*GAN, "review"),
    "transformation": ("yes", "no", "review"),
    "pressure": ("wealth", "authority", "output", "peers", "resource", "tie", "none", "review"),
    "actor": (*(r + "." + k for r in ROLES for k in ("stem", "branch") if (r,k) != ("day","stem")),
              "none", "review"),
    "reach": (*GRADES, "none", "review"),
    "bridge": (*GRADES, "none", "review"),
    "school": ("balance", "pattern", "climate", "remedy", "defer"),
}
NAMES = ("旺衰", "格局", "调候首干", "合化成立", "主要失衡", "制化位置", "制化效力", "通关", "优先取法")


def assessment(core, ruling=None):
    y = core["yongshen"]
    r = y["remedy"]
    pressures = r["pressures"]
    selected = pressures[0] if len(pressures) == 1 else {}
    default = "review" if r["hold"] or len(pressures) > 1 else "none"
    pattern = y.get("pattern_god") or ("exceptional" if y.get("selection") == "exceptional" else
                                      "blocked" if y.get("selection") == "blocked" else "unresolved")
    events = core["transform"]["events"]
    states = {x["state"] for x in events}
    result = dict(strength=core["strength"]["status"], pattern=pattern,
                climate=core["climate"].get("priority") or "review",
                transformation="yes" if "transformed" in states else
                "review" if {"pending", "contested"} & states or core["transform"]["status"] == "withheld" else "no",
                pressure=selected.get("path", "tie" if len(pressures) > 1 else default),
                actor=selected.get("actor") or default, reach=selected.get("grade", default),
                bridge=(r["bridge"] or {}).get("grade", "review" if r["hold"] else "none"))
    if ruling is not None:
        result["school"] = ruling["method"] or "defer"
    return result


def compare_layers(labels, actual):
    result = {}
    for key in LAYERS:
        values = [label.get("layers", {}).get(key) if label else None for label in labels]
        if not any(values):
            continue
        if None in values:
            state = "incomplete"
        elif len(set(values)) > 1:
            state = "reviewer_conflict"
        else:
            state = "matched" if actual[key] == values[0] else "different"
        result[key] = dict(status=state, values=values, engine=actual.get(key))
    return result


def layer_summary(cases):
    stats = {key: Counter() for key in LAYERS}
    for case in cases:
        checks = case.get("layers", {})
        for key, row in checks.items():
            stats[key][row["status"]] += 1
        case["differences"] = [key for key, row in checks.items() if row["status"] == "different"]
    return {k: dict(v, compared=v["matched"] + v["different"]) for k, v in stats.items() if v}
