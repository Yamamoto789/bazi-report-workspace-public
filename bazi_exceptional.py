"""Screen alternative structures without rewriting pillars or the day master."""
from collections import Counter

from bazi_engine import BRANCH_ELEMENT, CONTROLS, GENERATES, TEN_GOD_CATEGORY, branch_relations, stem_relations
from bazi_structure import ROLES

ELEMENTS = tuple(GENERATES)
ZH = dict(zip(ELEMENTS, "木火土金水"))
NAMES = {"wood": "曲直", "fire": "炎上", "earth": "稼穑", "metal": "从革", "water": "润下"}
FOLLOW = {"wealth": "从财", "output": "从儿", "authority": "从官杀"}
LABELS = {
    "dominant": ("专旺", "dominant element"), "follow": ("从势", "following the prevailing force"),
    "transform": ("化气", "stem transformation"),
}
REASONS = {
    "no_frame": ("未成完整三合或三会", "no complete trine or directional frame"),
    "outside_month": ("月支本气不属目标五行", "month does not carry the target element"),
    "opposition": ("明见克制目标的五行", "a visible element controls the proposed target"),
    "scattered": ("目标五行未集中", "target element is too dispersed"),
    "clash": ("关键支逢冲", "a key branch clashes"),
    "roots": ("日主仍有根", "the day master retains a root"),
    "support": ("仍有印比生扶", "resource or peer support remains"),
    "hidden": ("另有暗藏印星", "a hidden resource remains"),
    "split": ("财、官杀、食伤未形成单一主势", "no single prevailing force"),
    "remote": ("只见年干遥合", "only a distant year pairing"),
    "rival": ("多干争合", "competing stem pairs"),
    "interference": ("合干另受有根邻干制约", "rooted adjacent control impairs the pair"),
    "no_echo": ("合局以外未见化神呼应", "no independent support for transformation"),
    "command": ("分日司令与目标相克", "the commanding stem controls the target"),
    "competing": ("多种外格条件并见", "several exceptional routes compete"),
}


def analyze_exceptional(chart, structure, strength):
    result = dict(status="inactive", cases=[], focus=None, reasons=[])
    if (structure["unknown_hour"] or structure["multiple_charts"]
            or chart["meta"].get("solar", {}).get("near_boundary")):
        result["status"] = "withheld"
        return result
    pillars = chart["pillars"]
    day = pillars["day"]["stem_element"]
    month = pillars["month"]["branch_element"]
    active = structure["command"].get("element")
    branches = [pillars[r]["branch"] for r in ROLES]
    relations = branch_relations(branches)
    clashes = [x for x in relations if "相冲" in x]
    counts = Counter(p[k] for p in pillars.values() for k in ("stem_element", "branch_element"))
    other = [r for r in ROLES if r != "day"]

    def record(kind, name, target, reasons, **evidence):
        if target and active and CONTROLS[active] == target:
            reasons.append("command")
        result["cases"].append(dict(kind=kind, name=name, target=target, reasons=reasons,
                                    status="review" if reasons else "candidate", evidence=evidence))

    # A valid full frame, not just a high count, is required for 专旺.
    frames = [x for x in relations if x[3:5] in ("三合", "三会") and x[-1] == ZH[day]]
    if day == "earth" and set(branches) <= set("辰戌丑未") and len(set(branches)) >= 3:
        frames.append("".join(branches))
    if (frames and counts[day] >= 4) or counts[day] >= 6:
        why = []
        if not frames:
            why.append("no_frame")
        if month != day:
            why.append("outside_month")
        # A frame member (e.g. 辰 in 申子辰) is evidence for that
        # structure, not an independent counterexample. Consume only one
        # occurrence. An extra 辰 or a visible 戊/己 still counts against it.
        outside = [pillars[r]["stem_element"] for r in other]
        remaining = list(branches)
        if frames:
            for branch in frames[0][:3]:
                remaining.remove(branch)
        outside.extend(BRANCH_ELEMENT[b] for b in remaining)
        if any(CONTROLS[e] == day for e in outside):
            why.append("opposition")
        if counts[day] < 5 or (strength["status"] != "strong" and day != "earth"):
            why.append("scattered")
        # All four storage branches inherently include both opposite pairs.
        if clashes and day != "earth":
            why.append("clash")
        record("dominant", NAMES[day], day, why, frames=frames, count=counts[day], clashes=clashes)

    # Distinguish a trace of hidden help from a chart genuinely lacking roots.
    paths = Counter(p["path"] for p in strength["pressure"])
    if len(strength["support"]) == 0 or (len(strength["support"]) == 1 and max(paths.values(), default=0) >= 5):
        top = max(paths.values())
        leaders = [k for k in FOLLOW if paths[k] == top]
        route = leaders[0] if len(leaders) == 1 and top >= 4 else None
        target = next((p["element"] for p in strength["pressure"] if p["path"] == route), None)
        why = []
        if not route:
            why.append("split")
        elif target != month:
            why.append("outside_month")
        if strength["roots"]:
            why.append("roots")
        if strength["support"]:
            why.append("support")
        hidden = [h["role"] for h in structure["hidden"] if h["rank"] and
                  TEN_GOD_CATEGORY[h["ten_god"]] == "resource"]
        if hidden:
            why.append("hidden")
        if any(branches[1] in clash[:2] for clash in clashes):
            why.append("clash")
        record("follow", FOLLOW.get(route, "从势"), target, why, paths=dict(paths), hidden=hidden)

    # 五合 needs an adjacent unique partner and independent seasonal backing.
    stem = pillars["day"]["stem"]
    links = [(role, pair) for role in other for pair in
             stem_relations([stem, pillars[role]["stem"]]) if "合" in pair]
    if links:
        target = next(e for e in ELEMENTS if ZH[e] == links[0][1][-1])
        partners = [r for r, _ in links]
        outside = [pillars[r]["stem_element"] for r in other if r not in partners]
        rest = outside + [p["branch_element"] for r, p in pillars.items() if r != "month"]
        why = []
        if not any(r in partners for r in ("month", "hour")):
            why.append("remote")
        if len(links) != 1 or any(pillars[r]["stem"] == stem for r in other):
            why.append("rival")
        if target != month:
            why.append("outside_month")
        if target not in rest:
            why.append("no_echo")
        if day != target and any(r["quality"] != "fragile" for r in strength["roots"]):
            why.append("roots")
        if any(CONTROLS[e] == target for e in rest):
            why.append("opposition")
        # The proposed transformation element can itself control one of
        # the pair. Only independent, contrary stems count as interference.
        if any(pillars[a]["stem_element"] != target for r in ["day", *partners]
               for a in structure["forces"][r]["checked_by"] if a not in ["day", *partners]):
            why.append("interference")
        if any(branches[1] in x[:2] for x in clashes):
            why.append("clash")
        record("transform", links[0][1][:2] + "化" + ZH[target], target, why, partners=partners)

    candidates = [c for c in result["cases"] if c["status"] == "candidate"]
    if len(candidates) == 1:
        result.update(status="candidate", focus=candidates[0]["target"])
    elif candidates:
        result.update(status="review", reasons=["competing"])
    # A mere pairing is common and does not veto an ordinary reading.
    elif any(c["kind"] != "transform" or not set(c["reasons"]) &
             {"outside_month", "remote", "no_echo", "roots"} for c in result["cases"]):
        result["status"] = "review"
    return result


def exceptional_lines(result, lang):
    zh = lang == "中文"
    idx = 0 if zh else 1
    lines = []
    for case in result["cases"]:
        label = case["name"] + "格" if zh else LABELS[case["kind"]][1]
        if case["target"] and not zh:
            label += " (" + case["target"] + ")"
        why = [REASONS[k][idx] for k in case["reasons"]]
        evidence = case["evidence"]
        if case["kind"] == "dominant":
            frame = " / ".join(evidence["frames"])
            label += (f" · 明见{evidence['count']}处" if zh else f" · {evidence['count']} visible")
            if frame:
                label += " · " + frame
        elif case["kind"] == "follow":
            categories = {"wealth": "财", "authority": "官杀", "output": "食伤"}
            label += " · " + " / ".join((categories[k] if zh else k) + " " + str(v)
                                        for k, v in evidence["paths"].items())
        else:
            where = {"year": "年干", "month": "月干", "hour": "时干"}
            label += (" · 配对" if zh else " · paired with ") + " / ".join(
                where[r] if zh else r + " stem" for r in evidence["partners"])
        if why:
            if result["status"] == "inactive":
                disposition = " · 不取 · " if zh else " · ruled out · "
            else:
                disposition = " · 有反证，暂不取 · " if zh else " · counterevidence, not adopted · "
            lines.append(label + disposition + " / ".join(why))
        else:
            lines.append(label + (" · 外格候选，另核" if zh else " · candidate for separate review"))
    if result["reasons"]:
        lines.append(REASONS["competing"][idx])
    if result["focus"]:
        lines.append(("另核顺势方向 · " + ZH[result["focus"]]) if zh else
                     "Direction for independent review · " + result["focus"])
    return lines
