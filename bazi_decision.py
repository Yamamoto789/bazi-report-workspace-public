"""Prioritise review hypotheses separately from strict reinforcement eligibility."""
from bazi_engine import GENERATES, TEN_GOD_CATEGORY

ZH = dict(zip(GENERATES, "木火土金水"))
TIERS = {
    "supported": ("交叉支持", "Supported"),
    "provisional": ("条件性首选", "Conditional preference"),
    "contested": ("取法未决", "Unresolved"),
    "withheld": ("暂缓判断", "Withheld"),
}
WHY = {
    "time": ("先确认时柱与换日边界", "Confirm the hour and date boundary"),
    "phase": ("先确认节气分段", "Confirm the solar-term phase"),
    "outside": ("仅在外格成立时顺其主势，格局不成立即撤回", "Follow the dominant direction only if the exceptional reading holds"),
    "outside_open": ("外格仍有反证或多种取法并存", "Competing or disputed exceptional readings"),
    "roots": ("根力或旺衰未定，先核对冲合与司令", "Resolve roots, clashes and seasonal strength first"),
    "converged": ("扶抑与格局相合，其他有效条件未排除", "Balance and pattern agree under the active constraints"),
    "season": ("寒暖燥湿有明确方向", "The seasonal imbalance points this way"),
    "summer_metal": ("夏金火燥，水透无强根，先以金为生源核水，土虽能扶身也可能制水", "In severe summer heat, water lacks strong roots. Check its metal supply before earth, which can control water"),
    "thermal_priority": ("寒湿或炎燥并重，所需五行作用不足，先核调候", "Acute heat or cold remains unresolved. Check the seasonal direction first"),
    "thermal_blocked": ("调候方向受制或缺生源，须先核实能否发挥作用", "The seasonal element is constrained or lacks supply. Resolve this first"),
    "source": ("可作调候生源，须保留其根力", "Can supply the seasonal element while its root holds"),
    "winter_wood": ("冬木偏强，查火暖局泄秀", "Strong winter wood calls for warming output"),
    "summer_wood": ("夏木偏弱，查水润木生身", "Light summer wood calls for nourishing water"),
    "remedy": ("原局有可达失衡处的制化路径", "An effective route reaches the imbalance"),
    "limited_remedy": ("制化路径受限，须另有佐证", "The route is limited and requires independent support"),
    "possible_feed": ("官杀生印的路径虽受限，仍须核对是否助长印势", "A limited supply into excess resource remains a concern"),
    "feeds_pressure": ("此方向会生助已偏重的印星，先核财能否制印", "This direction feeds excess resource. Check whether wealth can restrain it"),
    "remedy_missing": ("原局未见所需的制化位置，缺行不足以定用", "The required position is absent. Absence alone cannot justify a choice"),
    "remedy_blocked": ("原局制化受阻，先核根气、冲合与位置", "The route is blocked. Check roots, clashes and position"),
    "remedy_limited": ("制化路径受限，仍缺独立佐证", "The limited route lacks independent support"),
    "separate_relief": ("此处仅论扶抑，同一五行的格局救应仍受阻", "Balance only. Pattern relief of the same element remains blocked"),
    "blocked_bridge": ("中间五行虽见，未能接通两端", "The visible bridge cannot connect both sides"),
    "bridge": ("两强相克，查中间相生的一行", "Consider the bridge between the two controlling forces"),
    "weak_wealth": ("身弱财重，先查比劫分财", "Wealth dominates a light chart. Check peers"),
    "weak_resource": ("身弱而官杀或食伤集中，先查印星", "Authority or output dominates a light chart. Check resource"),
    "strong_peers": ("身强比劫集中，查食伤泄秀", "Strong with abundant peers. Check output"),
    "strong_resource": ("身强印多，查财制印", "Strong with abundant resource. Check wealth"),
    "effective_helper": ("有力相辅或救应经逐星核实", "Effective support or relief verified for this exact star"),
    "impaired": ("此方向的相辅透干受破，不据此取用", "The exposed helper is impaired and cannot justify this direction"),
    "limited_helper": ("相辅或救应有据但作用受限，须复核根力与位置", "The helper is limited. Verify its root and position"),
    "helpers": ("格局相辅方向，须复核成破与救应", "Pattern assistance, subject to checking damage and relief"),
    "common": ("未排除的普通格有共同辅助方向，仍须定格", "Surviving ordinary patterns share a helper. Resolve the pattern first"),
    "usable": ("年、月或时干有根且作用至少有限", "A rooted non-day stem retains effective support"),
    "profile": ("同等条件下参考日干月令调候次序", "Use the seasonal shortlist to separate compatible options"),
    "peer": ("按禄刃劫比专核的取用顺序", "Follow the independently checked peer-month route"),
    "dispute": ("有效条件互斥，不能强定先后", "The active constraints conflict"),
    "tie": ("现有证据不足以区分先后", "The evidence does not distinguish a first choice"),
    "thin": ("缺少可相互印证的取用依据", "Insufficient corroboration for a preference"),
    "balance": ("符合扶抑方向", "Compatible with strength"),
}


def helper_check(y, pattern, rel):
    """Intersect *exact gods* before converting to elements. Never pool rival reliefs."""
    selection = y["selection"]
    candidates = [c for c in pattern["candidates"] if
                  c.get("ruling", {}).get("verdict") in ("clear", "relieved", "limited")
                  and (selection == "unresolved" or
                       (selection in ("single", "preferred") and c["god"] == y["pattern_god"]))]

    def elements(gods):
        return sorted({rel[TEN_GOD_CATEGORY[g]] for g in gods})

    def common(sets):
        return set.intersection(*sets) if sets else set()

    eligible = common([set(c["support_gods"]) for c in candidates])
    effective = common([set(c["ruling"].get("effective_helpers", ())) for c in candidates])
    available = common([set(c["ruling"].get("effective_helpers", ())) |
                        set(c["ruling"].get("limited_helpers", ())) for c in candidates])
    # Distinguish a hypothetical helper from one actually exposed and impaired.
    exposed = {row["god"] for c in candidates for row in c["ruling"].get("helper_audit", ())
               if row["layer"] == "stem" and row["god"] in eligible}
    weak = set(elements(exposed)) - set(elements(effective & eligible))
    limited_stems = common([{r["god"] for r in c["ruling"].get("helper_audit", ())
                             if r["layer"] == "stem" and r["grade"] in ("effective", "limited")}
                            for c in candidates]) & eligible
    return dict(patterns=[c["god"] for c in candidates], eligible=sorted(eligible),
                effective=sorted(effective), limited=sorted(available - effective),
                restricted=sorted(weak), limited_stems=sorted(limited_stems - effective))


def seasonal_policy(strength, climate, rel):
    """Separate urgent but unfulfilled adjustment from ordinary seasonal preference."""
    t = climate.get("thermal")
    if t and t["state"] != "met":
        if t["state"] in ("blocked", "unsupported"):
            return "thermal_blocked", t["target"]
        if t["lead"] and t["target"] == "water" and rel["peers"] == "metal" and (
                strength["month_branch"] in "巳午未" and t["state"] == "supplied"):
            return "summer_metal", "water"
        if t["lead"]:
            return "thermal_priority", t["target"]
    if rel["peers"] == "wood" and len(climate["constraints"]) < 2:
        if strength["status"] == "strong" and strength["month_branch"] in "亥子丑":
            return "winter_wood", "fire"
        if strength["status"] == "weak" and strength["month_branch"] in "巳午未":
            return "summer_wood", "water"
    return None, None


def decide(y, strength, pattern, climate, exceptional, rel):
    """Each choice records the independent checks behind it, including ties."""
    evidence = {e: [] for e in GENERATES}

    def note(code, elements):
        for e in elements:
            evidence[e].append(code)

    def result(tier, why, primary=None, alternatives=()):
        reasons = list(dict.fromkeys([why, *evidence.get(primary, [])]))
        return dict(tier=tier, primary=primary, alternatives=list(alternatives),
                    reasons=reasons, blockers=list(y["review_reasons"]),
                    evidence={e: v for e, v in evidence.items() if v})

    if y["status"] == "withheld":
        return result("withheld", "time")
    if climate["status"] != "assessed":
        return result("withheld", "phase")
    if exceptional["status"] == "candidate":
        return result("provisional", "outside", exceptional["focus"])
    if exceptional["status"] == "review" or "one_sided" in y["review_reasons"]:
        return result("contested", "outside_open")
    if strength["status"] == "review" or "root_clash_check" in y["review_reasons"]:
        return result("withheld", "roots")

    check = y["helper_check"]
    helper_code = "common" if len(check["patterns"]) > 1 else "helpers"

    def elements(key):
        return {rel[TEN_GOD_CATEGORY[g]] for g in check[key]}

    helpers = set(y["pattern_support"]) or elements("eligible")
    effective = elements("effective")
    limited = elements("limited") - effective
    balance = set(y["balance"])
    usable = {x["element"] for x in strength["support"] + strength["pressure"]
              if x.get("effective") in ("firm", "limited")}
    # A stem's generic root score cannot override the pattern-specific audit.
    restricted = set(check["restricted"])
    impaired = restricted - elements("limited_stems")
    qualified = {x["element"] for x in strength["support"] + strength["pressure"]
                 if x["god"] in check["limited_stems"] and x.get("effective") in ("firm", "limited")}
    usable -= restricted
    note("impaired", impaired)
    note("effective_helper", effective)
    note("limited_helper", limited)
    note("balance", balance)
    note(helper_code, helpers)
    note("usable", usable)
    remedy = y["remedy"]
    adverse = set(remedy["adverse"])
    note("feeds_pressure", adverse)
    for pressure in remedy["pressures"]:
        counter = pressure["counter"]
        if pressure["path"] == "resource" and counter and counter["grade"] == "limited":
            note("possible_feed", [counter["elements"][0]])
    bridge_grade = (remedy["bridge"] or {}).get("grade")
    bridge = set(y["bridge"]) if bridge_grade == "effective" else set()
    if bridge_grade == "limited":
        # Only independent pattern assistance can corroborate a limited bridge.
        bridge = set(y["bridge"]) & helpers
        note("limited_remedy", bridge)
    if bridge_grade == "blocked":
        note("blocked_bridge", y["bridge"])
        adverse.update(y["bridge"])
    note("bridge", bridge)
    note("season", climate["direction"])
    dominant = None
    pending = None
    if len(remedy["pressures"]) == 1:
        route = remedy["pressures"][0]
        if route["grade"] != "effective":
            pending = "remedy_" + route["grade"]
        if route["grade"] in ("effective", "limited"):
            if route["separate_relief"]:
                note("separate_relief", [route["element"]])
            note(route["reason"], [route["element"]])
            note("remedy" if remedy["preferred"] else "limited_remedy", [route["element"]])
            if remedy["preferred"] or (route["trigger"] == "concentration" and (
                    route["element"] in helpers | effective | usable | set(climate["direction"])
                    or route["element"] == (climate.get("thermal") or {}).get("source")
                    or route["anchored"])):
                dominant = (route["reason"], route["element"])
                pending = None

    # Missing climate/bridge requirements constrain ordinary preferences.
    required = set(climate["missing"])
    if "bridge" in y["active_methods"]:
        required.update(y["bridge"])
    season_code, seasonal = y["seasonal_policy"]
    if seasonal:
        note(season_code, [seasonal])
        if season_code == "thermal_blocked":
            # A blocked target may still have an independently justified source.
            t = climate["thermal"]
            source = t["source"]
            if (t["state"] == "blocked" and (t["source_branches"] or t["source_stems"])
                    and source in balance and source not in impaired | adverse and not required - {source}
                    and (source in effective or (dominant and dominant[1] == source))
                    and y["selection"] != "peer" and "control_route" not in y["review_reasons"]):
                note("source", [source])
                return result("provisional", "source", source)
            return result("contested", season_code)
        if seasonal in adverse:
            return result("contested", "feeds_pressure" if seasonal in remedy["adverse"] else "blocked_bridge")
        if seasonal in impaired:
            # The seasonal direction remains visible, but that same damaged
            # helper cannot be reintroduced as the first choice by a shortcut.
            return result("contested", "impaired")
        if season_code == "summer_metal":
            if required - {seasonal} or "control_route" in y["review_reasons"] or y["selection"] == "peer":
                return result("contested", "dispute")
            note("source", ["metal"])
            return result("provisional", season_code, seasonal, ["metal"] if "metal" in balance - impaired - adverse else [])
        required.add(seasonal)
    if len(required) > 1 or (balance and required - balance):
        return result("contested", "dispute")

    strict = set(y["elements"])
    if strict:
        pool = strict
    elif seasonal and (season_code != "thermal_priority" or
                       (y["selection"] != "peer" and "control_route" not in y["review_reasons"]
                        and seasonal in (balance or helpers))):
        # A seasonal reading may differ from ordinary pattern assistance.
        # This exception is conditional and never creates reinforcement advice.
        return result("provisional", season_code, seasonal)
    elif y["selection"] == "peer" or "control_route" in y["review_reasons"]:
        return result("contested", "thin")
    else:
        # An unresolved pattern may inform a direction without authorising it.
        # In a balanced chart, presence alone is insufficient without another route.
        pool = set(y.get("review_pool", ())) - adverse
        for e in GENERATES:
            if e in impaired | adverse or (balance and e not in balance) or (required and e not in required):
                continue
            specific = e in climate["missing"] or e in bridge or (dominant and dominant[1] == e)
            seasonal_fit = e in climate["direction"]
            if e in qualified and e in helpers:
                # Limited but independently rooted assistance may only inform a hypothesis.
                pool.add(e)
            elif e in effective and (balance or specific or seasonal_fit or e in helpers):
                pool.add(e)
            elif balance and (specific or (e in helpers and (e in usable or seasonal_fit))):
                pool.add(e)
            elif not balance and e in helpers and (specific or seasonal_fit or e in usable):
                pool.add(e)
        if not pool and "feeds_pressure" in y["review_reasons"]:
            return result("contested", "feeds_pressure")
        if not pool and bridge_grade == "blocked":
            return result("contested", "blocked_bridge")
        if not pool:
            return result("contested", "dispute" if y["conflicts"] else pending or "thin")

    # Refine by one criterion at a time. A tie never falls through to list order.
    remaining = pool.copy()
    order = [(season_code, {seasonal})] if seasonal else []
    order.extend([("bridge", bridge), ("season", set(climate["direction"]))])
    if y.get("peer_route"):
        order.append(("peer", set(y["pattern_support"][:1])))
    if dominant:
        order.append((dominant[0], {dominant[1]}))
    order.extend([("effective_helper", effective), (helper_code, helpers), ("usable", usable)])
    if y.get("climate_first"):
        order.append(("profile", {y["climate_first"]}))
    reason = "converged" if strict else None
    for code, direction in order:
        narrowed = remaining & direction
        if narrowed and narrowed != remaining:
            remaining, reason = narrowed, code
    if len(remaining) != 1:
        return result("contested", "tie")
    primary, = remaining
    if not reason:
        reason = next((k for k, values in order if primary in values), "balance")
        if reason == helper_code and primary in qualified:
            reason = "limited_helper"
    alternatives = [e for e in GENERATES if e in pool and e != primary]
    return result("supported" if strict else "provisional", reason, primary, alternatives)


def summary(d, lang):
    zh = lang == "中文"
    idx = 0 if zh else 1
    label = TIERS[d["tier"]][idx]
    if not d["primary"]:
        return label + " · " + WHY[d["reasons"][0]][idx]
    first = ZH[d["primary"]] if zh else d["primary"]
    line = label + (" · 首选" if zh else " · First choice ") + first
    if d["alternatives"]:
        line += (" · 次选" if zh else " · Alternative ") + " / ".join(
            ZH[e] if zh else e for e in d["alternatives"])
    return line


def decision_lines(d, lang):
    zh = lang == "中文"
    idx = 0 if zh else 1
    lines = [summary(d, lang)]
    if d["primary"]:
        lines.append(("依据 · " if zh else "Basis · ") + " / ".join(WHY[k][idx] for k in d["reasons"]))
    for e in d["alternatives"]:
        lines.append((f"次选{ZH[e]} · " if zh else f"Alternative {e} · ") +
                     " / ".join(WHY[k][idx] for k in d["evidence"][e]))
    if d["tier"] == "provisional":
        lines.append("仅供复核。若前提不成立，撤回此首选，不作补益建议。" if zh else
                     "For review only. Withdraw if the premise fails. No reinforcement is advised.")
    return lines
