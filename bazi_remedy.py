"""Natal 病药. A pressure, its possible answer and its actual reach are distinct.

Only the five ordinary strength imbalances are compared across charts. Pattern
damage keeps its own star-specific ruling, even when two stars share an element.
"""
from collections import Counter

from bazi_engine import GENERATES, STEM_ELEMENT, TEN_GOD_EN
from bazi_flow import path_line, trace
from bazi_structure import ROLE_ZH, ROLES

ZH = dict(zip(GENERATES, "木火土金水"))
# pressure -> (answer, decision reason, Chinese and English action)
ACTIONS = {
    "authority": ("resource", "weak_resource", "身弱官杀重，查印化官杀生身",
                  "Heavy authority on a light day master. Check conversion through resource"),
    "output": ("resource", "weak_resource", "身弱泄多，查印制食伤兼生身",
               "Excess output on a light day master. Check resource for restraint and support"),
    "wealth": ("peers", "weak_wealth", "身弱财重，查比劫分财",
               "Heavy wealth on a light day master. Check peers to share the load"),
    "peers": ("output", "strong_peers", "身强比劫重，查食伤泄秀",
              "Strong day master with abundant peers. Check release through output"),
    "resource": ("wealth", "strong_resource", "身强印重，查财制印",
                 "Strong day master with abundant resource. Check wealth to restrain it"),
}
GRADES = {
    "effective": ("原局有力", "Effective in this chart"),
    "limited": ("作用受限", "Limited reach"),
    "blocked": ("受阻", "Blocked"),
    "missing": ("未见所需位置", "Required position absent"),
}
HOLD = {
    "time": ("时柱或换日待核", "Check the hour or date boundary"),
    "phase": ("节气分段待核", "Check the solar-term phase"),
    "outside": ("外格另审", "Use the exceptional review"),
    "roots": ("旺衰或根力待核", "Check strength and roots"),
}
LIMITS = {
    "redirected": ("合化或争合牵制", "redirected or disputed combination"),
    "remote": ("年时遥隔", "year and hour are far apart"),
    "branch": ("仅据支中本气", "branch principal qi only"),
    "weak": ("根弱或无根", "weak or absent root"),
    "partial": ("根气受限", "limited root"),
    "bound": ("近合牵制", "adjacent binding"),
    "checked": ("受邻干克制", "controlled by an adjacent stem"),
    "clash": ("地支逢冲", "branch clash"),
    "shared": ("尚有其他位置未制", "other positions remain unchecked"),
}


def _position(item):
    return item["role"] + "." + item["part"]


def _control(actor, targets, structure, flow):
    """A non-day position must be able to act on the pressure itself."""
    role = actor["role"]
    limits, obstacles = [], []
    node = next(n for n in flow["nodes"] if n["position"] == _position(actor)
                and n["element"] == actor["element"])
    if any(x["code"] in ("redirected", "disputed") for x in node["limits"]):
        limits.append("redirected")
    if actor["part"] == "branch":
        limits.append("branch")
        if any(x["code"] in ("adjacent_clash", "distant_clash", "period_clash") for x in node["limits"]):
            limits.append("clash")
    else:
        f = structure["forces"][role]
        if f["root_level"] in ("none", "fragile"):
            limits.append("weak")
        elif f["root_level"] == "limited":
            limits.append("partial")
        if f["checked_by"]:
            limits.append("checked")
            obstacles.extend(r + ".stem" for r in f["checked_by"])
        bound = [r for r in f["bound_by"] if r != "day" and (r not in ROLES or role not in ROLES or abs(ROLES.index(role) - ROLES.index(r)) == 1)]
        if bound:
            limits.append("bound")
            obstacles.extend(r + ".stem" for r in bound)
    near = [_position(t) for t in targets if {role, t["role"]} != {"year", "hour"}]
    if not near:
        limits.append("remote")
    elif len(near) < len(targets):
        limits.append("shared")
    blocked = {"weak", "bound", "checked", "clash", "remote"}.intersection(limits)
    return dict(position=_position(actor), god=actor["god"], glyph=actor["glyph"],
                reaches=[] if blocked else near, obstacles=obstacles,
                grade="blocked" if blocked else "limited" if limits else "effective", limits=limits)


def _through_targets(flow, elements, index, targets, fixed=None):
    # Only pressure positions counted in strength can serve as this endpoint.
    # In particular, a remote stem cannot borrow a nearby secondary hidden stem.
    allowed = set(targets)
    nodes = [n for n in flow["nodes"] if n["element"] != elements[index] or n["position"] in allowed]
    return trace({**flow, "nodes": nodes}, elements, fixed=fixed)


def _pressure(path, targets, items, rel, structure, flow, trigger):
    answer, reason, *_ = ACTIONS[path]
    element, day = rel[answer], rel["peers"]
    route = dict(path=path, trigger=trigger, reason=reason, element=element,
                 targets=[_position(t) for t in targets], controls=[], chain=None, counter=None,
                 extended=None, separate_relief=[])
    if path in ("authority", "peers"):
        # A different peer cannot stand in for the day master at either end.
        if path == "authority":
            chain = _through_targets(flow, [rel[path], element, day], 0, route["targets"], {2: "day.stem"})
        else:
            chain = trace(flow, [day, element], fixed={0: "day.stem"})
        route.update(chain=chain, grade=chain["grade"])
    else:
        options = [_control(x, targets, structure, flow) for x in items if x["path"] == answer]
        if path == "output":
            # The same resource must restrain output AND reach the day stem.
            for row in options:
                chain = trace(flow, [element, day], fixed={0: row["position"], 1: "day.stem"})
                row["chain"] = chain
                row["grade"] = max((row["grade"], chain["grade"]), key=tuple(GRADES).index)
        options.sort(key=lambda x: tuple(GRADES).index(x["grade"]))
        route.update(controls=options, grade=options[0]["grade"] if options else "missing")
        if options:
            route["chain"] = options[0].get("chain")
    # For a limited route, require a firm exposed or intact main-qi answer
    # before letting the concentration carry any independent weight.
    actor = (route["controls"][0]["position"] if route["controls"] else
             route["chain"]["positions"][1] if route["chain"] else None)
    route["actor"] = actor
    route["anchored"] = False
    if actor and route["grade"] in ("limited", "effective"):
        role, part = actor.split(".")
        if part == "stem":
            route["anchored"] = structure["forces"][role]["effective"] == "firm"
        else:
            node = next(n for n in flow["nodes"] if n["position"] == actor and n["element"] == element)
            route["anchored"] = node["level"] == 2 and not node["limits"]
    # Record an actual supply route into the pressure, never infer one from
    # the abstract generating cycle. It may argue against an alternative.
    if path in ("wealth", "authority", "resource"):
        source = next(e for e in GENERATES if GENERATES[e] == rel[path])
        chain = _through_targets(flow, [source, rel[path]], 1, route["targets"])
        if chain["grade"] != "missing":
            route["counter"] = chain
            if path == "authority":
                # Check wealth → authority → resource → day in one pass.
                # Pairwise success may depend on two different authority stars.
                route["extended"] = _through_targets(
                    flow, [source, rel[path], element, day], 1, route["targets"], {3: "day.stem"})
    return route


def _pattern_cases(pattern, selection):
    """Keep rival cases separate. An unresolved pattern is diagnostic only."""
    for candidate in pattern["candidates"]:
        if selection and selection != candidate["god"]:
            continue
        ruling = candidate.get("ruling", {})
        for b in ruling.get("breaks", []):
            if b["code"] not in ("damage", "control"):
                continue
            target = b["positions"][0]
            matches = []
            for row in ruling["helper_audit"]:
                for use in row["uses"]:
                    if use["break"] != b["code"] or not all(target[k] == v for k, v in use["target"].items()):
                        continue
                    grade = max((use["grade"], row["grade"]), key=("effective", "limited", "open").index)
                    matches.append(dict(role=row["role"], layer=row["layer"], char=row["char"],
                                        god=row["god"], element=STEM_ELEMENT[row["char"]], grade=grade,
                                        limits=list(row["limits"])))
            yield dict(pattern=candidate["god"], selected=bool(selection), kind=b["code"], grade=b["grade"],
                       eligible=b["relief_gods"],
                       targets=[{k: p[k] for k in ("role", "layer", "char", "ten_god")}
                                for p in b["positions"]], remedies=matches)


def analyze_remedy(strength, pattern, structure, flow, rel, y):
    result = dict(status="assessed", hold=None, pressures=[], breaks=[], bridge=None,
                  preferred=[], adverse=[])
    reasons = y["review_reasons"]
    if y["status"] == "withheld" or flow["status"] == "withheld":
        return {**result, "status": "withheld", "hold": "time"}
    if y["bridge"]:
        elements = [y["pair"][0], *y["bridge"], y["pair"][1]]
        result["bridge"] = next(p for p in flow["paths"] if p["elements"] == elements)
    if "climate_split" in reasons:
        return {**result, "status": "withheld", "hold": "phase"}
    if "exceptional" in reasons or "one_sided" in reasons:
        return {**result, "status": "withheld", "hold": "outside"}
    if strength["status"] == "review" or "root_clash_check" in reasons:
        return {**result, "status": "withheld", "hold": "roots"}

    if y["selection"] != "peer":
        selected = y["pattern_god"] if y["selection"] in ("single", "preferred") else None
        result["breaks"] = list(_pattern_cases(pattern, selected))
    state = strength["status"]
    if state in ("strong", "weak"):
        side = strength["support" if state == "strong" else "pressure"]
        counts = Counter(i["path"] for i in side)
        for path, count in counts.items():
            if count != max(counts.values()):
                continue
            targets = [x for x in side if x["path"] == path]
            month = any(_position(x) == "month.branch" for x in targets)
            rooted = any(x.get("effective") == "firm" for x in targets)
            if count < 3 and not (month and rooted):
                continue
            route = _pressure(path, targets, strength["support"] + strength["pressure"],
                              rel, structure, flow, "concentration" if count >= 3 else "month_root")
            # A star may be unable to answer one specific break even though
            # its element can circulate elsewhere. Name the two uses separately.
            for case in result["breaks"]:
                for row in case["remedies"]:
                    if row["element"] != route["element"] or row["grade"] != "open":
                        continue
                    pos = row["role"] + (".stem" if row["layer"] == "stem" else ".branch")
                    if pos not in route["separate_relief"]:
                        route["separate_relief"].append(pos)
            result["pressures"].append(route)
            counter = route["counter"]
            if counter and counter["grade"] == "effective" and counter["elements"][0] in y["balance"]:
                result["adverse"].append(counter["elements"][0])
    # Do not pool rival methods or assume a missing remedy is working.
    if len(result["pressures"]) == 1:
        p = result["pressures"][0]
        if p["grade"] == "effective":
            result["preferred"].append(p["element"])
    return result


def remedy_lines(result, lang):
    """Internal audit only. Do not convert an observed route into advice."""
    zh = lang == "中文"
    idx = 0 if zh else 1

    def place(position):
        role, part = position.split(".")
        label = {"decade":"大运", "annual":"流年"}.get(role, ROLE_ZH.get(role))
        return label + ("干" if part == "stem" else "支") if zh else f"{role} {part}"

    def star(item):
        pos = place(item["role"] + (".stem" if item["layer"] == "stem" else ".branch"))
        if item["layer"] != "stem":
            pos += "藏" if zh else " hidden stem"
        return pos + item["char"] + item["god"] if zh else f"{pos} {item['char']} {TEN_GOD_EN[item['god']]}"

    def describe(chain):
        return GRADES[chain["grade"]][idx] + " · " + path_line(chain, zh)

    if result["hold"]:
        return [("暂缓普通取法 · " if zh else "Ordinary remedies withheld · ") + HOLD[result["hold"]][idx]]
    lines = []
    if result["bridge"]:
        lines.append(("两强通关 · " if zh else "Bridge · ") + describe(result["bridge"]))
    for case in result["breaks"]:
        name = case["pattern"] + "格" if zh else TEN_GOD_EN[case["pattern"]] + " pattern"
        targets = " / ".join(star({**x, "god": x["ten_god"]}) for x in case["targets"])
        action = ("制化" if zh else "Check control of ") if case["kind"] == "control" else (
            "受损于" if zh else "Conflict with ")
        if not case["selected"]:
            name += "（假设）" if zh else " (hypothesis)"
        parts = [name, action + targets]
        for item in case["remedies"]:
            grade = "blocked" if item["grade"] == "open" else item["grade"]
            parts.append(star(item) + " (" + GRADES[grade][idx] + ")")
        if not case["remedies"]:
            gods = " / ".join(g if zh else TEN_GOD_EN[g] for g in case["eligible"])
            if gods:
                parts.append(("未见对应救应，待核" if zh else "No matching relief. Check ") + gods)
            else:
                parts.append("本法未列救应" if zh else "No prescribed relief for this conflict")
        lines.append(" · ".join(parts))
    if len(result["pressures"]) > 1:
        lines.append("多项并重，暂不定先后。" if zh else "Several pressures tie. No priority assigned.")
    for p in result["pressures"]:
        e = ZH[p["element"]] if zh else p["element"]
        parts = [ACTIONS[p["path"]][2 + idx], " / ".join(map(place, p["targets"])),
                 e + " · " + GRADES[p["grade"]][idx]]
        if p["controls"]:
            row = p["controls"][0]
            parts.append(place(row["position"]) + row["glyph"] + row["god"] if zh else
                         f'{place(row["position"])} {row["glyph"]} {TEN_GOD_EN[row["god"]]}')
            parts.extend(LIMITS[k][idx] for k in row["limits"])
            if row["obstacles"]:
                parts.append(("牵制来自" if zh else "Constrained by ") + " / ".join(map(place, row["obstacles"])))
        if p["chain"]:
            parts.append(path_line(p["chain"], zh))
        if p["separate_relief"] and p["grade"] in ("effective", "limited"):
            failed = " / ".join(map(place, p["separate_relief"]))
            parts.append(f"此处只论扶抑，{failed}的格局救应仍受阻" if zh else
                         f"Balance only. Pattern relief at {failed} remains blocked")
        lines.append(" · ".join(parts))
        if p["extended"]:
            lines.append(("财生官杀后能否转生 · " if zh else "Conversion of wealth-fed authority · ")
                         + describe(p["extended"]))
        elif p["counter"]:
            lines.append(("助长原势的路径 · " if zh else "Supply into the pressure · ") + describe(p["counter"]))
    if not lines:
        return ["未见符合本法的集中失衡或已定格局的制化问题。" if zh else
                "No qualifying concentration or specific conflict in a selected pattern."]
    lines.append("制化只说明原局作用，取用还须合看格局与调候。" if zh else
                 "These are natal interactions. Selection also requires pattern and seasonal checks.")
    return lines
