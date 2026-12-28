"""Day-stem/month climate checks, independent of strength and pattern.

Project-specific shortlist, not an edition of the text. See docs/bazi-p1.md.
The stem shortlist and an acute thermal/moisture constraint serve different
purposes. A missing shortlisted stem is never a recommendation by itself.
"""
from collections import Counter

from bazi_engine import CONTROLS, STEM_ELEMENT, branch_relations
from bazi_structure import ROLES, ROLE_ZH

MONTHS = "寅卯辰巳午未申酉戌亥子丑"
# Lead stem then supporting checks. Keep each row in solar-month order.
_ROWS = {
    "甲": "丙癸 庚丁 庚丁壬 癸庚 癸丁 丁癸庚 庚丁壬 丁丙 庚甲壬 庚丙 丁庚丙 丁丙",
    "乙": "丙癸 丙癸 癸丙 癸 癸丙 癸丙 丙癸 癸丙 癸辛 丙戊 丙 丙",
    "丙": "壬庚 壬 壬甲 壬 壬庚 壬庚 壬戊 壬 甲壬 甲壬 壬戊 壬甲",
    "丁": "甲庚 庚甲 甲庚 甲庚 壬庚 甲壬 甲庚 甲庚 甲戊 甲庚 甲庚 甲庚",
    "戊": "丙甲癸 丙甲 甲丙 甲癸 壬甲 癸甲 丙癸 丙癸 甲癸 甲丙 丙甲 丙甲",
    "己": "丙甲 甲癸 丙癸 癸丙 癸丙 癸丙 丙癸 丙癸 甲癸 丙甲 丙甲 丙甲",
    "庚": "戊甲丙 丁甲 甲丁 壬戊 壬癸 丁甲 丁甲 丁甲 甲壬 丁丙 丁丙甲 丙丁",
    "辛": "己壬 壬甲 壬甲 壬癸 壬己 壬庚 壬甲 壬甲 壬甲 壬丙 丙壬 丙壬",
    "壬": "庚丙 戊辛 甲庚 壬辛 癸庚 辛甲 戊丁 甲庚 甲丙 戊丙 戊丙 丙甲",
    "癸": "辛丙 庚辛 丙 辛 庚辛 庚辛 丁 辛丙 辛甲 庚辛 丙辛 丙丁",
}
PROFILES = {(stem, month): stems for stem, row in _ROWS.items()
            for month, stems in zip(MONTHS, row.split(), strict=True)}
SPLITS = {("乙", "酉"): ("秋分", "丙癸"), ("癸", "辰"): ("谷雨", "丙辛甲")}
CONDITIONS = {
    "cold": ("寒", "cold"), "heat": ("热", "heat"), "dry": ("燥", "dry"),
    "damp": ("湿", "damp"), "mild": ("寒热燥湿未偏", "no marked extreme"),
}
STATE = {"exposed": ("透干", "exposed"), "constrained": ("透而受限", "exposed but limited"),
         "hidden": ("仅藏", "hidden only"), "absent": ("未见", "absent")}


def _presence(stem, structure):
    force = structure["forces"]
    visible = [r for r in ROLES if r != "day" and r in force and force[r]["stem"] == stem]
    hidden = [h["role"] for h in structure["hidden"] if h["stem"] == stem]
    effective = [r for r in visible if force[r]["effective"] in ("firm", "limited")]
    state = ("exposed" if effective else "constrained" if visible else
             "hidden" if hidden else "absent")
    return dict(stem=stem, element=STEM_ELEMENT[stem], state=state, visible=visible,
                effective=effective, hidden=hidden)


THERMAL = {
    "met": ("有未受冲的本气或有根透干，回到扶抑与格局", "An intact main root or rooted stem meets the climate need. Return to balance and pattern"),
    "blocked": ("所需五行受制或合绊，先核能否解制", "Control or binding impedes the required element. Check for relief"),
    "unsupported": ("透而根弱，生源不足，不能据此定用", "An exposed element lacks roots and independent supply"),
    "supplied": ("透而根弱，但有独立生源，须核实能否持续", "An exposed element lacks roots but has a separate source. Verify its endurance"),
    "unmet": ("未见能发挥作用的透干或本气，须核对调候", "No effective stem or main root meets the seasonal need"),
}


def _thermal_check(chart, structure, conditions, counts, order):
    """Check acute heat/dryness or cold/dampness separately from raw visibility."""
    if {"heat", "dry"} <= set(conditions) and counts["fire"] >= 3:
        target, source = "water", "metal"
    elif {"cold", "damp"} <= set(conditions) and counts["water"] >= 3:
        target, source = "fire", "wood"
    else:
        return None
    forces = structure["forces"]
    pillars = chart["pillars"]
    relations = branch_relations([p["branch"] for p in pillars.values()])
    struck = {b for x in relations if "相冲" in x for b in x[:2]}

    def main(e):
        return [r for r in ROLES if pillars[r]["branch_element"] == e and pillars[r]["branch"] not in struck]

    def bound(r):
        return bool(forces[r]["checked_by"]) or any(
            abs(ROLES.index(r) - ROLES.index(k)) == 1 for k in forces[r]["bound_by"])

    def rooted(r):
        return forces[r]["effective"] in ("limited", "firm") and not bound(r)

    stems = [r for r in ROLES if r != "day" and pillars[r]["stem_element"] == target]
    effective = [r for r in stems if rooted(r)]
    sources = [r for r in ROLES if pillars[r]["stem_element"] == source and rooted(r)]
    controls = [r for r in ROLES if r != "day" and CONTROLS[pillars[r]["stem_element"]] == target
                and rooted(r)]
    branches = main(target)
    if branches or effective:
        state = "met"
    elif controls or (stems and all(bound(r) for r in stems)):
        state = "blocked"
    elif stems:
        state = "supplied" if main(source) or sources else "unsupported"
    else:
        state = "unmet"
    return dict(target=target, source=source, state=state, lead=STEM_ELEMENT[order[0]] == target,
                stems=stems, effective=effective, branches=branches, source_stems=sources,
                source_branches=main(source), controls=controls)


def analyze_climate(chart, structure):
    if (structure["unknown_hour"] or structure["multiple_charts"]
            or chart["meta"].get("solar", {}).get("near_boundary")):
        return dict(status="withheld", checks=[], constraints=[], direction=[], conditions=[])
    stem = chart["pillars"]["day"]["stem"]
    month = structure["month_branch"]
    key = stem, month
    order = PROFILES[key]
    split, phase = None, None
    if key in SPLITS:
        split, after = SPLITS[key]
        term = chart["meta"].get("birth_term", {}).get("name")
        cmd = structure["command"]
        if cmd["status"] != "known" or term not in (cmd["jie"], split):
            phase = "unknown"
            order = "".join(dict.fromkeys(order + after))
        elif term == split:
            phase, order = "after", after
        else:
            phase = "before"
    counts = Counter(p[k] for p in chart["pillars"].values()
                     for k in ("stem_element", "branch_element"))
    branches = [p["branch"] for p in chart["pillars"].values()]
    # Weather words refer to traditional chart symbolism, not physical climate.
    conditions, constraints = [], []
    if month in "亥子丑" or (month == "寅" and counts["water"] >= 3):
        conditions.append("cold")
        constraints.append("fire")
    elif month in "巳午未" or (month == "申" and counts["fire"] >= 3):
        conditions.append("heat")
        constraints.append("water")
    dry = sum(b in "巳午未戌" for b in branches)
    damp = sum(b in "亥子丑辰" for b in branches)
    if dry >= 2 and dry > damp and counts["fire"] >= 2:
        conditions.append("dry")
        constraints.append("water")
    if damp >= 2 and damp > dry and counts["water"] >= 2:
        conditions.append("damp")
        constraints.append("fire")
    constraints = list(dict.fromkeys(constraints))
    # Opposite needs (heat with damp, cold with dryness) name no single direction.
    # An acute thermal state never coexists with them, as it needs a matching pair.
    direction = constraints if len(constraints) == 1 else []
    missing = [e for e in direction if not counts[e]]
    return dict(status="review" if phase == "unknown" else "assessed", day=stem, month=month,
                split=split, phase=phase, conditions=conditions or ["mild"],
                checks=[_presence(s, structure) for s in order],
                constraints=constraints, direction=direction, visible={e: counts[e] for e in constraints},
                thermal=None if phase == "unknown" else _thermal_check(chart, structure, conditions, counts, order),
                missing=missing, priority=None if phase == "unknown" else order[0])


def climate_lines(result, lang):
    zh = lang == "中文"
    if result["status"] == "withheld":
        return ["调候 · 先核对出生时刻。" if zh else "Climate · Confirm the birth time first."]
    idx = 0 if zh else 1
    join = ("、" if zh else ", ").join
    condition = join(CONDITIONS[k][idx] for k in result["conditions"])
    day, month = result["day"], result["month"]
    label = f"{day}日{month}月" if zh else f"{day} day, {month} month"
    if result["split"]:
        phase = {"before": ("前", "before "), "after": ("起", "from "),
                 "unknown": ("前后待核", "verify timing around ")}[result["phase"]][idx]
        label += " · " + (result["split"] + phase if zh else phase + result["split"])
    lines = [label + " · " + condition]
    if len(result["constraints"]) > 1:
        lines.append("寒热与燥湿所需五行相反，调候不单独定向" if zh else
                     "Thermal and moisture needs point in opposite directions. Climate names no single element")
    for i, item in enumerate(result["checks"]):
        prefix = (("先查" if zh else "First check ") if not i and result["priority"]
                  else ("参看" if zh else "Also check "))
        at = [ROLE_ZH[r] + "干" if zh else r + " stem" for r in item["visible"]]
        at.extend(ROLE_ZH[r] + "支" if zh else r + " branch" for r in item["hidden"])
        lines.append(prefix + item["stem"] + " · " + STATE[item["state"]][idx]
                     + (" · " + join(at) if at else ""))
    if thermal := result.get("thermal"):
        name = {"water": "水", "fire": "火"}[thermal["target"]] if zh else thermal["target"]
        lines.append(("寒热与燥湿并重 · 查" if zh else "Acute seasonal check · ") + name +
                     " · " + THERMAL[thermal["state"]][idx])
        for key, labels in (("effective", ("有力透干", "Effective stems")), ("branches", ("本气", "Main roots")),
                            ("source_stems", ("生源干", "Source stems")), ("source_branches", ("生源支", "Source branches")),
                            ("controls", ("制约干", "Controlling stems"))):
            if thermal[key]:
                lines.append(labels[idx] + " · " + join(ROLE_ZH[r] if zh else r for r in thermal[key]))
    return lines
