"""Trace roots and constraints for each natal stem without transforming pairs."""
from bazi_engine import (CONTROLS, STEM_ELEMENT, TEN_GOD_CATEGORY,
                         branch_relations, stem_relations, ten_god)

LEVELS = ("none", "fragile", "limited", "firm")
ROLES = ("year", "month", "day", "hour")


def command_evidence(chart, month_qi):
    pillars = chart["pillars"]
    meta = chart["meta"]
    raw = meta.get("month_command", {})
    if not pillars["hour"] or meta.get("approximate_time") or meta.get("ambiguous_pillars"):
        return dict(status="unknown", stem=None, possible=list(raw.get("possible", [])))
    if raw.get("status") != "known" or raw["month"] != pillars["month"]["ganzhi"]:
        return dict(status="unavailable", stem=None)
    stem = raw["stem"]
    god = ten_god(pillars["day"]["stem"], stem)
    return {**raw, "element": STEM_ELEMENT[stem], "god": god,
            "supports": TEN_GOD_CATEGORY[god] in ("resource", "peers"),
            "in_hidden": any(q["stem"] == stem for q in month_qi),
            "exposed_at": [r for r in ROLES if r != "day" and pillars[r]["stem"] == stem]}


def _root(h, role, stem, command, relations):
    b = h["branch"]
    clashes = [r for r in relations if "相冲" in r and b in r[:2]]
    pairs = [r for r in relations if "六合" in r and b in r[:2]]
    frames = [r for r in relations if r[3:5] in ("三合", "三会") and b in r[:3]]
    exact = stem == h["stem"]
    commanding = h["role"] == "month" and h["stem"] == command["stem"]
    distance = abs(ROLES.index(h["role"]) - ROLES.index(role))
    # Main qi or an actual commanding root anchors the stem. A distant,
    # unexposed secondary root is still recorded, even when very weak.
    if commanding or h["rank"] == 0:
        level = 3
    elif distance <= 1 or exact or h["exposed_at"]:
        level = 2
    else:
        level = 1
    if clashes:
        level = 1
    elif pairs or frames:
        level = min(level, 2)
    return {**h, "exact": exact, "distance": distance, "commanding": commanding,
            "quality": LEVELS[level], "clashes": clashes, "combinations": pairs + frames}


def stem_forces(pillars, hidden, command):
    """Two passes prevent cycles in assessments of competing stems."""
    present = {r: pillars[r] for r in ROLES if pillars[r]}
    relations = branch_relations([p["branch"] for p in present.values()])
    forces = {}
    for role, p in present.items():
        roots = [_root(h, role, p["stem"], command, relations) for h in hidden
                 if h["element"] == p["stem_element"]]
        level = max((LEVELS.index(h["quality"]) for h in roots), default=0)
        forces[role] = dict(stem=p["stem"], roots=roots, root_level=LEVELS[level],
                            bound_by=[], checked_by=[], indirect_checks=[])
    for role, force in forces.items():
        for other, actor in forces.items():
            if role == other:
                continue
            near = abs(ROLES.index(role) - ROLES.index(other)) == 1
            links = stem_relations([force["stem"], actor["stem"]])
            if any("合" in link for link in links):
                force["bound_by"].append(other)
            elif CONTROLS[STEM_ELEMENT[actor["stem"]]] == STEM_ELEMENT[force["stem"]]:
                direct = near and actor["root_level"] in ("firm", "limited")
                force["checked_by" if direct else "indirect_checks"].append(other)
        constrained = force["checked_by"] or any(
            abs(ROLES.index(role) - ROLES.index(o)) == 1 for o in force["bound_by"])
        level = LEVELS.index(force["root_level"])
        force["effective"] = LEVELS[max(1, level - 1) if level and constrained else level]
    return forces
