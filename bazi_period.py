"""Re-evaluate natal routes against one exact luck period, without rewriting birth data."""
from copy import deepcopy
from datetime import date

from bazi_engine import (CONTROLS, GENERATES, TEN_GOD_CATEGORY, branch_relations,
                         current_luck_index, derive_column)
from bazi_flow import analyze_flow, paths_for, path_line
from bazi_interactions import resolve_nodes
from bazi_remedy import analyze_remedy, ZH
from bazi_structure import ROLE_ZH
from bazi_transform import analyze_transform

LABELS = {
    "retained": ("沿用原方向", "Natal preference retained"),
    "restored": ("岁运接通制化", "Period opens a route"),
    "changed": ("条件性改选", "Conditional change"),
    "withdrawn": ("原方向受阻", "Natal preference suspended"),
    "unresolved": ("仍有分歧", "Unresolved"),
    "withheld": ("暂缓岁运取用", "Period assessment withheld"),
}
WHY = {
    "outside_range": ("不在所列大运内", "Outside the listed cycles"),
    "guard": ("先核原局、外格与时刻", "Resolve the natal chart, exceptional form and time first"),
    "weak": ("制化受阻或反助失衡", "Relief is obstructed or feeds an excess"),
    "conflict": ("调候、格局或多路取法尚未协调", "Season, pattern or competing routes remain open"),
    "new": ("岁运使制化有力，仍须复核", "The period makes a route effective. Review required"),
    "same": ("未见足以改选的证据", "Insufficient evidence to change the preference"),
}
GRADE = {"effective": ("有力","effective"), "limited": ("受限","limited"),
         "blocked": ("受阻","blocked"), "missing": ("缺位","missing")}


def _clash(a, b):
    return any("相冲" in x for x in branch_relations([a["branch"], b["branch"]]))


def _overlay(chart, core, extra, transform):
    """Copy the natal network. Root and clash checks use both period columns."""
    pillars = {**chart["pillars"], **extra}
    structure = deepcopy(core["structure"])
    forces = structure["forces"]
    strength = deepcopy(core["strength"])
    nodes = analyze_flow(chart, core["structure"])["nodes"]
    struck = {r: [k for k, q in pillars.items() if k != r and _clash(p, q)]
              for r, p in pillars.items()}
    for role, p in pillars.items():
        e = p["stem_element"]
        roots = [2 if not i else 1 for k, q in pillars.items() if not struck[k]
                 for i, h in enumerate(q["hidden"]) if h["element"] == e]
        rank = max(roots, default=0)
        if role in extra:
            forces[role] = dict(checked_by=[], bound_by=[], effective="none", root_level="none")
            nodes.append(dict(position=role+".stem", char=p["stem"], element=e, level=1,
                              limits=[], reasons=[]))
            for i, h in enumerate(p["hidden"]):
                nodes.append(dict(position=role+".branch", element=h["element"], char=h["stem"],
                                  level=1 if i else 2, reasons=["hidden_qi"] if i else [], limits=[]))
        f = forces[role]
        # Recheck a natal anchor only when a new root or clash affects that element.
        affected = any(any(h["element"] == e for h in q["hidden"])
                       for k, q in pillars.items() if k in extra or any(x in extra for x in struck[k]))
        if role in extra or affected:
            f["root_level"] = ("none", "limited", "firm")[rank]
            node = next(n for n in nodes if n["position"] == role+".stem")
            node.update(level=2 if rank else 1, reasons=[] if rank else ["rootless"])
    for event in transform["events"]:
        if not all(pos.endswith(".stem") for pos in event["positions"]):
            continue
        for pos in event["positions"]:
            role = pos.split(".")[0]
            bound = forces[role]["bound_by"]
            for other in event["positions"]:
                k = other.split(".")[0]
                if k == role:
                    continue
                if event["state"] == "released" and k in bound:
                    bound.remove(k)
                if event["state"] in ("bound", "transformed") and k not in bound:
                    bound.append(k)
    for n in nodes:
        role, part = n["position"].split(".")
        f = forces[role]
        if part == "branch":
            for other in struck[role]:
                if role in extra or other in extra:
                    n["limits"].append(dict(code="period_clash", by=other+".branch",
                                            by_element=pillars[other]["branch_element"], cap=1))
            continue
        for k, q in pillars.items():
            if k == role or (role not in extra and k not in extra):
                continue
            if k in f["bound_by"] and "day" not in (role, k):
                code = "stem_bound"
            elif (k != "day" and CONTROLS[q["stem_element"]] == n["element"]
                  and forces[k]["root_level"] in ("firm", "limited")):
                f["checked_by"].append(k)
                code = "period_check"
            else:
                continue
            n["limits"].append(dict(code=code, by=k+".stem", by_element=q["stem_element"],
                                    cap=0 if f["root_level"] == "none" and role != "day" else 1))
        f["effective"] = "fragile" if f["checked_by"] or f["bound_by"] else f["root_level"]
    for role, p in extra.items():
        for part, god in (("stem", p["ten_god"]), ("branch", p["hidden"][0]["ten_god"])):
            path = TEN_GOD_CATEGORY[god]
            item = dict(role=role, part=part, glyph=p[part], god=god, element=p[part+"_element"], path=path)
            strength["support" if path in ("peers","resource") else "pressure"].append(item)
    for item in strength["support"] + strength["pressure"]:
        if item["part"] == "stem":
            item["effective"] = forces[item["role"]]["effective"]
    return structure, strength, paths_for(resolve_nodes(nodes, transform))


def _choose(y, r, flow):
    d = y["decision"]
    natal = d["primary"]
    original = {p["path"]: p for p in y["remedy"]["pressures"]}
    blocked = set(r["adverse"])
    new = set()
    for p in r["pressures"]:
        before = original.get(p["path"], {})
        if p["grade"] == "effective" and before.get("grade") != "effective":
            new.add(p["element"])
        if (p["grade"] in ("blocked","missing") and before.get("grade") in ("limited","effective")):
            blocked.add(p["element"])
    bridge = r["bridge"]
    if bridge and bridge["grade"] == "effective" and y["remedy"]["bridge"]["grade"] != "effective":
        new.update(y["bridge"])
    elif bridge and bridge["grade"] == "blocked":
        blocked.update(y["bridge"])
    # A clash with the day root or one damaged star alone does not decide.
    # Require all available positions of the candidate to lose their footing.
    for element in [natal, *d["alternatives"]]:
        if not element:
            continue
        positions = [n for n in flow["nodes"] if n["element"] == element and n["position"] != "day.stem"]
        if positions and all(any(x["code"] in ("period_clash", "period_check", "redirected", "stem_bound")
                                 for x in n["limits"]) for n in positions):
            blocked.add(element)
    allowed = set(y["balance"]) - set(y["helper_check"]["restricted"]) - blocked
    for key in ("bridge", "climate"):
        if key in y["active_methods"]:
            allowed &= set(y[key])
    if y["seasonal_policy"][1]:
        allowed &= {y["seasonal_policy"][1]}
    if y["pattern_support"]:
        allowed &= set(y["pattern_support"])
    if (y["selection"] == "peer" or set(y["review_reasons"]) & {"control_route", "thermal_review"}
            or len(r["pressures"]) > 1):
        allowed.clear()
    proposals = new & allowed
    if natal and natal not in blocked:
        return "retained", natal, "same"
    if len(proposals) == 1:
        return "changed" if natal else "restored", next(iter(proposals)), "new"
    if natal:
        return "withdrawn", None, "weak"
    return "unresolved", None, "conflict"


def analyze_period(chart, core, decade_index, annual_index=None):
    """Use the selected cycle's own clipped year. No search by bare year."""
    cycles = chart["luck"]["da_yun"]
    if type(decade_index) is not int or not 0 <= decade_index < len(cycles):
        raise ValueError("Invalid decade")
    cycle = cycles[decade_index]
    selected = {"decade": cycle}
    if annual_index is not None:
        if type(annual_index) is not int or not 0 <= annual_index < len(cycle["liu_nian"]):
            raise ValueError("Invalid annual period")
        selected["annual"] = cycle["liu_nian"][annual_index]
    span = selected.get("annual", cycle)
    y = core["yongshen"]
    result = dict(status="withheld", reason="guard", primary=None, natal=y["decision"]["primary"],
                  start=span["start_date"], end=span["end_date"], changes=[], transform=None,
                  columns={k:v["ganzhi"] for k,v in selected.items()}, remedy=None)
    if core["flow"]["status"] == "withheld" or chart["meta"].get("approximate_time"):
        return result
    extra = {k: derive_column(v["ganzhi"], chart["day_master"]["stem"], k) for k,v in selected.items()}
    transform = result["transform"] = analyze_transform(chart, core["structure"], extra=extra)
    if y["remedy"]["hold"] or transform["status"] == "withheld":
        return result
    structure, strength, flow = _overlay(chart, core, extra, transform)
    day = chart["day_master"]["element"]
    rel = dict(peers=day, output=GENERATES[day], wealth=CONTROLS[day],
               authority=next(e for e in CONTROLS if CONTROLS[e] == day),
               resource=next(e for e in GENERATES if GENERATES[e] == day))
    r = analyze_remedy(strength, core["pattern"], structure, flow, rel, y)
    result["remedy"] = r
    for before, after in zip(core["flow"]["paths"], flow["paths"], strict=True):
        if before["grade"] != after["grade"]:
            result["changes"].append(dict(before=before["grade"], after=after))
    result["status"], result["primary"], result["reason"] = _choose(y, r, flow)
    return result


def period_indices_on(chart, day: date):
    i = current_luck_index(chart, day)
    if i < 0:
        return None
    for j, year in enumerate(chart["luck"]["da_yun"][i]["liu_nian"]):
        if year["start_date"] <= day.isoformat() < year["end_date"]:
            return i, j
    raise ValueError("No annual segment in cycle")


def period_on(chart, core, day: date):
    segment = period_indices_on(chart, day)
    if segment is None:
        return dict(status="withheld", reason="outside_range", primary=None)
    return analyze_period(chart, core, *segment)


def period_lines(result, lang):
    zh = lang == "中文"
    idx = 0 if zh else 1
    lines = [LABELS[result["status"]][idx] + " · " + WHY[result["reason"]][idx]]
    if result["status"] == "withheld":
        return lines
    def name(e):
        return (ZH[e] if zh else e) if e else ("未定" if zh else "open")
    span = " / ".join(result["columns"].values())
    lines.append(f'{span} · {result["start"]} – {result["end"]}' + ("（不含末日）" if zh else " (end excluded)"))
    lines.append((f'原局 {name(result["natal"])} · 本期 {name(result["primary"])}' if zh else
                  f'Natal {name(result["natal"])} · Period {name(result["primary"])}'))
    for p in result["remedy"]["pressures"]:
        line = ("制化方向 " if zh else "Possible relief · ") + name(p["element"]) + " · " + GRADE[p["grade"]][idx]
        if p["chain"]:
            line += " · " + path_line(p["chain"], zh)
        elif p["actor"]:
            role, part = p["actor"].split(".")
            where = {**ROLE_ZH, "decade": "大运", "annual": "流年"}[role]
            line += " · " + (where + ("干" if part == "stem" else "支") if zh else role + " " + part)
        lines.append(line)
        if p["counter"] and p["counter"]["elements"][0] in result["remedy"]["adverse"]:
            lines.append(("反助印势 · " if zh else "Feeds excess resource · ") + path_line(p["counter"], zh))
    for item in result["changes"][:3]:
        path = item["after"]
        lines.append(GRADE[item["before"]][idx] + " → " + GRADE[path["grade"]][idx] + " · " + path_line(path, zh))
    lines.append("仅供本期复核，不改变原局或补益建议。" if zh else
                 "For this period only. Natal selection and reinforcement advice remain unchanged.")
    return lines
