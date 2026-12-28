"""Conservative screening for 用神. Never equate a missing element with need.

Keep each method inspectable. 月令取格 and the element helping a pattern
are different questions. No learned scores or forced tie-breaks.
"""
from __future__ import annotations

from collections import Counter
from itertools import combinations

from bazi_engine import CONTROLS, GENERATES, TEN_GOD_CATEGORY, TEN_GOD_EN
from bazi_strength import REASONS
from bazi_transform import analyze_transform
from bazi_interactions import natal_flow
from bazi_flow import analyze_flow
from bazi_remedy import analyze_remedy
from bazi_decision import decide, decision_lines, helper_check, seasonal_policy
from bazi_structure import natal_structure
from bazi_climate import analyze_climate
from bazi_exceptional import analyze_exceptional
from bazi_peer import analyze_peer, SPECIAL

ELEMENTS = ("wood", "fire", "earth", "metal", "water")
ZH = dict(zip(ELEMENTS, "木火土金水"))
LIMITS = {
    **REASONS,
    "feeds_pressure": ("候选会生助原局过重的一方，须先核实制化", "A candidate feeds an existing excess. Check its restraint first"),
    "blocked_bridge": ("通关虽见，实际生路受阻", "The visible bridge is blocked"),
    "strength_recheck": ("旺衰经复判才有方向，仅列条件性取法", "Strength required a second pass. Keep any preference conditional"),
    "peer_review": ("禄刃劫比的独立取法尚未通过核查", "The separate peer-month checks remain open"),
    "exceptional": ("须先排除或确认外格，暂停一般扶抑取用", "Resolve the exceptional configuration before ordinary balancing"),
    "climate_split": ("节气分段未明，调候待核", "Verify the solar-term phase before seasonal selection"),
    "control_route": ("食伤制杀另核，不沿用一般生财取法", "Review control of Seven Killings before using the wealth route"),
    "competing_patterns": ("月令有多个候选，须先核对取格", "Several month patterns compete"),
    "helper_restricted": ("相辅之干虽透但受限，不能按有力取用", "Exposed assistance is impaired. It cannot authorise a firm selection"),
    "limited_relief": ("救应力量或位置受限，暂缓取用", "The position or strength of the relief is insufficient"),
    "relief_pending": ("格局救应仍须核实，暂不据此取用", "Verify the proposed relief before selecting elements"),
    "ambiguous_pattern": ("格局未定或有多种取法", "No single ordinary pattern is settled"),
    "contested_pattern": ("格局有反证，须先核成破与救应", "Resolve the pattern's counterevidence first"),
    "balanced": ("日主中和，不以强弱单独取用", "No directional preference from balanced strength"),
    "pattern_conflict": ("扶抑与格局辅助方向不一致", "Balance and pattern support point in different directions"),
    "unranked": ("相容候选尚无法排序", "The compatible candidates cannot be ranked"),
    "season_priority": ("调候优先方向与格局辅助分歧", "Seasonal priority differs from ordinary pattern support"),
    "thermal_review": ("寒热燥湿并重，透干或生源仍须核实", "Check the effectiveness and supply of the seasonal element under extreme conditions"),
    "climate_conflict": ("寒暖调候与其他取法分歧", "Seasonal adjustment conflicts with the other screens"),
    "bridge_conflict": ("通关与其他取法分歧", "The bridging element conflicts with the other screens"),
    "root_clash_check": ("唯一根支逢冲，须复核根力", "Check the clash involving the sole root"),
}


def analyze_yongshen(chart, strength, pattern, *, climate=None, peer=None, exceptional=None,
                     structure=None, flow=None):
    """Compare independently derived element sets. Preserve unresolved signals."""
    day = chart["day_master"]["element"]
    rel = {"peers": day, "output": GENERATES[day], "wealth": CONTROLS[day],
           "authority": next(e for e in ELEMENTS if CONTROLS[e] == day),
           "resource": next(e for e in ELEMENTS if GENERATES[e] == day)}
    state = strength["status"]
    reasons = list(strength["review_reasons"])
    if strength.get("second_pass") and state != "review":
        reasons.append("strength_recheck")
    result = dict(status="review", basis=state, balance=[], pattern_support=[],
                  climate=[], bridge=[], active_methods=[], conflicts=[], elements=[], caution=[],
                  review_reasons=reasons, month=strength["month_branch"],
                  pattern_status=pattern["status"], pattern_god=None, support_gods=[])
    if structure is None:
        structure = natal_structure(chart)
    if flow is None:
        flow = natal_flow(analyze_flow(chart, structure), analyze_transform(chart, structure))
    if (pattern["status"] == "withheld" or not chart["pillars"]["hour"]
            or chart["meta"].get("ambiguous_pillars") or "clock_edge" in reasons):
        result["status"] = "withheld"
        result["remedy"] = analyze_remedy(strength, pattern, structure, flow, rel, result)
        result["decision"] = decide(result, strength, pattern, climate, exceptional, rel)
        return result
    if climate is None:
        climate = analyze_climate(chart, structure)
    if peer is None:
        peer = analyze_peer(chart, structure, strength, pattern)
    if exceptional is None:
        exceptional = analyze_exceptional(chart, structure, strength)
    _screen(chart, strength, pattern, climate, peer, exceptional, rel, result)
    remedy = result["remedy"] = analyze_remedy(strength, pattern, structure, flow, rel, result)
    if remedy["bridge"] and remedy["bridge"]["grade"] == "blocked":
        reasons.append("blocked_bridge")
    if set(remedy["adverse"]).intersection(result["elements"]):
        reasons.append("feeds_pressure")
    if reasons and result["elements"]:
        result["review_pool"] = result["elements"]
        result.update(status="review", elements=[], caution=[])
    result["decision"] = decide(result, strength, pattern, climate, exceptional, rel)
    decision = result["decision"]
    if decision["tier"] == "supported":
        result["elements"] = [decision["primary"], *decision["alternatives"]]
    elif result["elements"]:
        result.update(status="review", elements=[], caution=[])
        result["review_reasons"].append("unranked")
        decision["blockers"].append("unranked")
    return result


def _screen(chart, strength, pattern, climate, peer, exceptional, rel, result):
    state = strength["status"]
    day = rel["peers"]
    reasons = result["review_reasons"]
    if state == "strong":
        result["balance"] = [rel[k] for k in ("output", "wealth", "authority")]
    elif state == "weak":
        result["balance"] = [rel["resource"], day]
    elif state == "balanced" and not reasons:
        reasons.append("balanced")
    if len(strength["roots"]) == 1 and strength["root_clashes"] and "root_clash" not in reasons:
        reasons.append("root_clash_check")

    choices = pattern["candidates"]
    decision = pattern.get("decision")
    # Legacy single-pattern callers may supply only status and candidates.
    # With an adjudication, only the named candidate can supply helpers.
    if decision:
        selection = decision["status"]
        chosen = next((c for c in choices if c["god"] == decision["god"]), None)
    else:
        selection = "single" if len(choices) == 1 and pattern["status"] in ("candidate", "supported") else "unresolved"
        chosen = choices[0] if selection == "single" else None
    result["selection"] = selection
    if exceptional["status"] in ("review", "candidate"):
        reasons.append("exceptional")
        result["selection"] = "exceptional"
        result["balance"] = []
    elif peer["god"]:
        result["selection"] = "peer"
        if peer["status"] == "candidate":
            result.update(pattern_god=peer["god"], pattern_support=list(peer["elements"]),
                          support_gods=list(peer["support_gods"]), peer_route=peer["route"])
        else:
            reasons.append("peer_review")
    elif selection == "blocked":
        reasons.append("contested_pattern")
        if len(choices) > 1:
            reasons.append("competing_patterns")
    elif selection == "unresolved" and len(choices) == 1:
        reasons.append("limited_relief")
    elif selection not in ("single", "preferred") or not chosen:
        reasons.append("competing_patterns" if len(choices) > 1 else "ambiguous_pattern")
    elif not chosen["support_gods"]:
        reasons.append("control_route")
    else:
        # Do not transfer an alternative pattern's counterevidence to the winner.
        if any(item.get("reliefs") for item in chosen.get("counterevidence", ())):
            reasons.append("relief_pending")
        result["pattern_god"] = chosen["god"]
        helpers = result["support_gods"] = list(chosen["support_gods"])
        result["pattern_support"] = list(dict.fromkeys(rel[TEN_GOD_CATEGORY[g]] for g in helpers))

    result["helper_check"] = helper_check(result, pattern, rel)
    counts = Counter(p[k] for p in chart["pillars"].values()
                     for k in ("stem_element", "branch_element"))
    if climate["status"] == "review":
        reasons.append("climate_split")
    result["climate"] = list(climate["direction"])
    if len(climate["constraints"]) > 1:
        result["climate_opposed"] = list(climate["constraints"])
    result["climate_visible"] = sum(counts[e] for e in result["climate"])
    # Two equally prominent, controlling elements. The bridge lies between
    # them in the generation cycle. Keep the actual pair for the review.
    top = max(counts.values())
    leaders = [e for e in ELEMENTS if counts[e] == top]
    if top >= 3 and len(leaders) == 2:
        for e in leaders:
            if CONTROLS[e] in leaders:
                middle = GENERATES[e]
                result.update(bridge=[middle], pair=[e, CONTROLS[e]], bridge_visible=counts[middle])
                break

    active = {k: set(result[k]) for k in ("balance", "pattern_support", "climate", "bridge")
              if result[k] and not result.get(k + "_visible")}
    result["active_methods"] = list(active)
    for earlier, key in combinations(active, 2):
        if active[key].isdisjoint(active[earlier]):
            result["conflicts"].append([earlier, key])
            reason = "pattern_conflict" if key == "pattern_support" else key + "_conflict"
            if reason not in reasons:
                reasons.append(reason)
    code, priority = seasonal_policy(strength, climate, rel)
    result["seasonal_policy"] = [code, priority]
    if code in ("summer_metal", "thermal_blocked", "thermal_priority"):
        reasons.append("thermal_review")
    if priority and result["pattern_support"] and priority not in result["pattern_support"]:
        reasons.append("season_priority")
    if reasons or not result["balance"] or not result["pattern_support"]:
        return
    common = set.intersection(*active.values())
    if not common:
        reasons.append("pattern_conflict")
        return
    check = result["helper_check"]
    if common.intersection(check["restricted"]):
        reasons.append("helper_restricted")
        # An impaired direction does not erase a different compatible option.
        common -= set(check["restricted"])
        result["review_pool"] = sorted(common)
    # Rank compatible directions only. Seasonal checks never invent a new candidate,
    # and opposite seasonal needs cannot rank one.
    lead = next((check["element"] for check in climate["checks"]
                 if check["state"] in ("absent", "hidden") and check["element"] in common
                 and len(climate["constraints"]) < 2), None)
    if lead and len(common) > 1:
        result["climate_first"] = lead
    if reasons:
        return
    result["status"] = "candidate"
    result["elements"] = sorted((e for e in ELEMENTS if e in common), key=lambda e: e != lead)
    # Caution only when further concentrating an already prominent side.
    # Suppress if another method gives a positive reason for that element.
    positive = set(result["climate"] + result["bridge"] + result["pattern_support"])
    result["caution"] = [e for e in ELEMENTS if counts[e] >= 3
                         and e not in result["balance"] and e not in positive]


def yongshen_lines(result, lang):
    zh = lang == "中文"

    def names(elements):
        return "、".join(ZH[e] for e in elements) if zh else ", ".join(elements)

    lines = decision_lines(result["decision"], lang)
    if result["balance"]:
        lines.append(("扶抑方向 · " if zh else "Balance · ") + names(result["balance"]))
    if result.get("selection") == "preferred":
        lines.append("仅按首选格局试取，其他候选仍保留待核。" if zh else
                     "Only the preferred pattern is tested. Alternatives remain open for review.")
    if result["pattern_support"]:
        god = result["pattern_god"]
        helpers = result["support_gods"]
        route = ("、".join(helpers) if zh else ", ".join(TEN_GOD_EN[g] for g in helpers))
        name = "Peer month" if god in SPECIAL else TEN_GOD_EN[god]
        lines.append((f"格局辅助 · {god}格查{route}，对应" if zh else
                      f"Pattern support · {name} via {route} → ") + names(result["pattern_support"]))
    for key, labels in (("effective", ("有力相辅或救应", "Verified support or relief")),
                        ("limited", ("受限相辅或救应", "Limited support or relief"))):
        gods = result.get("helper_check", {}).get(key, [])
        if gods:
            lines.append((labels[0] + " · " + "、".join(gods)) if zh else
                         labels[1] + " · " + ", ".join(TEN_GOD_EN[g] for g in gods))
    if result["climate"]:
        climate = names(result["climate"])
        count = result["climate_visible"]
        lines.append(f"调候 · {result['month']}月查{climate}，明见 {count} 处。" if zh else
                     f"Season · Check {climate} in {result['month']} month, {count} visible.")
    elif result.get("climate_opposed"):
        needs = names(result["climate_opposed"])
        lines.append(f"调候 · {result['month']}月所需{needs}相反，不单独定向。" if zh else
                     f"Season · {result['month']} month calls for both {needs}. No single direction is taken.")
    if result["bridge"]:
        chain = [result["pair"][0], *result["bridge"], result["pair"][1]]
        count = result["bridge_visible"]
        lines.append(("通关 · " + "生".join(ZH[e] for e in chain) + f"，中间五行明见 {count} 处。")
                     if zh else f"Bridge · {' → '.join(chain)}, {count} visible bridge positions.")
    if result["climate"] or result["bridge"]:
        lines.append("明见不等于有力，调候另核根气和生源，通关须看能否流通。" if zh else
                     "Visibility alone does not settle effectiveness. Check seasonal roots, supply and the bridge.")
    if result.get("climate_first"):
        lines.append("相容方向中优先核查调候所需而未透的五行。" if zh else
                     "Among compatible alternatives, the unexposed seasonal direction is listed first.")
    if result["elements"]:
        lines.append(("用神候选 · " if zh else "Candidate elements · ") + names(result["elements"]))
    if result["caution"]:
        lines.append(("已集中，慎再增 · " if zh else "Already prominent, review further emphasis · ")
                     + names(result["caution"]))
    if result["review_reasons"]:
        reasons = [LIMITS[k][0 if zh else 1] for k in result["review_reasons"]]
        lines.append(("一般取用限制 · " + "。".join(reasons)) if zh else
                     "Ordinary selection limits · " + ". ".join(reasons))
    return lines
