"""Trace natal generating chains through real positions, never through totals.

Each step in a chain occupies one position, which must both receive and pass
on. Constraints apply per chain, since a controller may itself be a link.
A closed cycle earns no extra grade.
"""
from functools import lru_cache

from bazi_engine import (BRANCH_ELEMENT, CONTROLS, GENERATES, STEM_ELEMENT,
                         branch_relations, stem_relations)
from bazi_forces import ROLES

PERIODS = ("decade", "annual")
POSITIONS = tuple(f"{r}.{layer}" for r in (*ROLES, *PERIODS) for layer in ("stem", "branch"))
GRADES = ("blocked", "limited", "effective")
_ELEMENTS = tuple(GENERATES)
_ZH = dict(zip(_ELEMENTS, "木火土金水"))
_PILLAR_ZH = dict(zip(ROLES, "年月日时"), decade="大运", annual="流年")
_REASONS = {
    "redirected": ("合化牵引原气", "transformation redirects this position"),
    "period_clash": ("岁运冲支", "clash with a period branch"),
    "period_check": ("岁运与原局干相制", "control involving a period stem"),
    "disputed": ("争合待定", "competing combinations"),
    "continuous": ("位置相接，未见明显阻隔", "adjacent positions without a clear obstruction"),
    "missing_element": ("原局缺此五行", "element absent from the chart"),
    "fixed_unavailable": ("指定位置无此五行", "element absent from the requested position"),
    "rootless": ("天干无根", "rootless stem"),
    "weak_root": ("根气微弱", "weak root"),
    "hidden_qi": ("仅取藏气", "secondary hidden qi only"),
    "commanding_qi": ("藏气当令司权", "commanding hidden qi"),
    "stem_control": ("邻干克制", "controlled by an adjacent stem"),
    "pillar_control": ("同柱干支相克", "controlled within its pillar"),
    "stem_bound": ("邻干合绊", "bound to an adjacent stem"),
    "branch_bound": ("邻支合绊", "bound to an adjacent branch"),
    "frame_shift": ("会合牵向他行", "drawn toward another element by a full frame"),
    "adjacent_clash": ("邻支相冲", "adjacent clash"),
    "distant_clash": ("隔位相冲", "distant clash"),
    "control_mediated": ("克制经链中一节转生", "control passes through a link in the chain"),
    "constraint_in_chain": ("制约源也在链中，不径断为中断", "the constraint is itself in the chain, not an automatic break"),
    "combination_in_flow": ("相合两支正好相生", "the paired branches generate in sequence"),
    "same_branch": ("同支藏气内转", "within one branch's hidden qi"),
    "separated": ("隔位相生", "separated positions"),
    "too_distant": ("相隔过远", "positions too far apart"),
}


def _near(a, b):
    return abs(ROLES.index(a) - ROLES.index(b)) == 1


def _limit(code, by, element, cap):
    return dict(code=code, by=by, by_element=element, cap=cap)


def _stem_node(role, pillars, forces):
    stem, force = pillars[role]["stem"], forces[role]
    element, root = STEM_ELEMENT[stem], force["root_level"]
    level = 2 if root in ("firm", "limited") else 1
    # The day master stands for the self, so pressure limits but never removes it.
    cap = 1 if root != "none" or role == "day" else 0
    limits = [_limit("stem_control", f"{r}.stem", STEM_ELEMENT[pillars[r]["stem"]], cap)
              for r in force["checked_by"] if r != "day"]
    # Pairing with the day master is not a binding away of either stem.
    limits += [_limit("stem_bound", f"{r}.stem", STEM_ELEMENT[pillars[r]["stem"]], cap)
               for r in force["bound_by"] if "day" not in (role, r) and _near(role, r)]
    below = BRANCH_ELEMENT[pillars[role]["branch"]]
    if CONTROLS[below] == element:
        limits.append(_limit("pillar_control", f"{role}.branch", below, cap))
    reasons = {"none": ["rootless"], "fragile": ["weak_root"]}.get(root, [])
    return dict(position=f"{role}.stem", element=element, char=stem, level=level,
                reasons=reasons, limits=limits)


def _branch_node(item, pillars, forces, command, frames):
    role, branch, element = item["role"], item["branch"], item["element"]
    main = item["rank"] == 0
    commanding = role == "month" and command["stem"] == item["stem"]
    limits = []
    for other in ROLES:
        if other == role:
            continue
        b = pillars[other]["branch"]
        relations = branch_relations([branch, b])
        near, by = _near(role, other), BRANCH_ELEMENT[b]
        if any("相冲" in r for r in relations):
            broken = near and role != "month" and (not main or CONTROLS[by] == element)
            limits.append(_limit("adjacent_clash" if near else "distant_clash",
                                 f"{other}.branch", by, 0 if broken else 1))
        if near and any("六合" in r for r in relations):
            limits.append(_limit("branch_bound", f"{other}.branch", by, 1))
    above = STEM_ELEMENT[pillars[role]["stem"]]
    if (main and role != "day" and CONTROLS[above] == element
            and forces[role]["root_level"] in ("firm", "limited")):
        limits.append(_limit("pillar_control", f"{role}.stem", above, 1))
    if any(branch in group and to != element for group, to in frames):
        limits.append(_limit("frame_shift", None, None, 1))
    reasons = [] if main else ["commanding_qi" if commanding else "hidden_qi"]
    return dict(position=f"{role}.branch", element=element, char=item["stem"],
                level=2 if main or commanding else 1, reasons=reasons, limits=limits)


def _node_state(nodes, i, index):
    """Recheck constraints whose source also takes part in this chain."""
    node = nodes[i]
    level, reasons = node["level"], list(node["reasons"])
    for limit in node["limits"]:
        code, cap = limit["code"], limit["cap"]
        at = index.get((limit["by"], limit["by_element"]))
        if at is not None:
            if code == "branch_bound" and abs(at - i) == 1:
                reasons.append("combination_in_flow")
                continue
            if code in ("stem_control", "pillar_control") and at == i - 2 and nodes[i - 1]:
                reasons.append("control_mediated")
                continue
            reasons.append("constraint_in_chain")
            cap = 1
        reasons.append(code)
        level = min(level, cap)
    return level, reasons


@lru_cache(maxsize=64)
def _link_state(a, b):
    (r1, l1), (r2, l2) = a.split("."), b.split(".")
    # A period interacts with every natal pillar. It is not a fifth neighbour.
    if r1 in PERIODS or r2 in PERIODS:
        distance = int(r1 != r2) + (l1 != l2)
    else:
        distance = abs(ROLES.index(r1) - ROLES.index(r2)) + (l1 != l2)
    if distance > 2:
        return 0, ["too_distant"], distance
    if distance == 1:
        return 2, [], distance
    return 1, ["separated" if distance else "same_branch"], distance


def _path(elements, nodes, missing):
    steps, links = [], []
    index = {(n["position"], n["element"]): k for k, n in enumerate(nodes) if n}
    for i, node in enumerate(nodes):
        if node:
            level, reasons = _node_state(nodes, i, index)
            grade = GRADES[level]
        else:
            grade, reasons = "missing", [missing[i]]
        steps.append(dict(element=elements[i], position=node and node["position"],
                          char=node and node["char"], grade=grade,
                          reasons=list(dict.fromkeys(reasons))))
    for a, b in zip(nodes, nodes[1:]):
        if a and b:
            level, reasons, _ = _link_state(a["position"], b["position"])
            links.append(dict(grade=GRADES[level], reasons=reasons))
        else:
            links.append(dict(grade="missing", reasons=[]))
    grades = {x["grade"] for x in steps + links}
    grade = next(g for g in ("missing", *GRADES) if g in grades)
    reasons = list(dict.fromkeys(r for x in steps + links for r in x["reasons"]))
    return dict(elements=list(elements), grade=grade,
                reasons=(["continuous"] if grade == "effective" else []) + reasons,
                positions=[s["position"] for s in steps], steps=steps, links=links)


# The rank is lexicographic (blocked, limited, distance, position order).
# At most 9 grades and 16 units of distance per path. Missing steps are
# identical across all choices and need no ranking cost.
_COST = (1000, 100, 0)


def _best(choices):
    """Prune by unavoidable link costs. Materialise only the winning path."""
    best = None
    least = float("inf")
    chosen = []
    index = {}

    def visit(i, cost):
        nonlocal best, least
        if i == len(choices):
            for k, n in enumerate(chosen):
                if n and n["limits"]:
                    cost += _COST[_node_state(chosen, k, index)[0]]
                    if cost >= least:
                        return
            least, best = cost, chosen.copy()
            return
        for node in choices[i]:
            score = cost
            if not node:
                chosen.append(None)
                visit(i + 1, cost)
                chosen.pop()
                continue
            pos = node["position"]
            if not node["limits"]:
                score += _COST[node["level"]]
            if i and chosen[-1]:
                level, _, distance = _link_state(chosen[-1]["position"], pos)
                score += _COST[level] + distance
            if score >= least:
                continue
            key = pos, node["element"]
            index[key] = i
            chosen.append(node)
            visit(i + 1, score)
            chosen.pop()
            del index[key]

    visit(0, 0)
    return best


def trace(flow, elements, *, fixed=None):
    """Return the best single chain, keeping gaps. ``fixed`` maps index to position."""
    if flow["status"] == "withheld":
        return None
    elements, fixed = list(elements), fixed or {}
    if not 2 <= len(elements) <= 5 or any(e not in GENERATES for e in elements) or any(
            GENERATES[a] != b for a, b in zip(elements, elements[1:])):
        raise ValueError("elements must be 2 to 5 consecutive generating steps")
    for i, position in fixed.items():
        if type(i) is not int or not 0 <= i < len(elements) or position not in POSITIONS:
            raise ValueError(f"invalid fixed position: {i!r}: {position!r}")
    choices, missing = [], {}
    for i, element in enumerate(elements):
        present = [n for n in flow["nodes"] if n["element"] == element]
        usable = [n for n in present if i not in fixed or n["position"] == fixed[i]]
        if not usable:
            missing[i] = "fixed_unavailable" if present else "missing_element"
        choices.append(sorted(usable, key=lambda n: POSITIONS.index(n["position"])) or [None])
    return _path(elements, _best(choices), missing)


def analyze_flow(chart, structure):
    """Assess all 20 open chains of two to five elements."""
    meta = chart["meta"]
    reasons = [code for code, hit in (
        ("unknown_hour", structure["unknown_hour"]),
        ("multiple_charts", structure["multiple_charts"]),
        ("clock_edge", meta.get("solar", {}).get("near_boundary"))) if hit]
    if reasons:
        return dict(status="withheld", reasons=reasons, nodes=[], paths=[])
    pillars, forces = chart["pillars"], structure["forces"]
    to_element = {zh: e for e, zh in _ZH.items()}
    frames = [(r[:3], to_element[r[-1]])
              for r in branch_relations([pillars[r]["branch"] for r in ROLES])
              if r[3:5] in ("三合", "三会")]
    nodes = [_stem_node(r, pillars, forces) for r in ROLES]
    nodes += [_branch_node(h, pillars, forces, structure["command"], frames)
              for h in structure["hidden"]]
    return paths_for(nodes)


def paths_for(nodes):
    flow = dict(status="assessed", reasons=[], nodes=nodes, paths=[])
    for size in range(2, 6):
        for start in range(5):
            elements = [_ELEMENTS[(start + k) % 5] for k in range(size)]
            flow["paths"].append(trace(flow, elements))
    return flow


def _place(step, zh):
    if not step["position"]:
        return _ZH[step["element"]] + "（缺）" if zh else f"{step['element']} (missing)"
    role, layer = step["position"].split(".")
    if zh:
        where = _PILLAR_ZH[role] + ("干" if layer == "stem" else "支藏")
        return f"{_ZH[step['element']]}（{where}{step['char']}）"
    label = "stem" if layer == "stem" else "branch, hidden stem"
    return f"{step['element']} ({role} {label} {step['char']})"


def path_line(path, zh):
    chain = " → ".join(_place(s, zh) for s in path["steps"])
    why = ("、" if zh else ", ").join(_REASONS[r][0 if zh else 1] for r in path["reasons"])
    return f"{chain} · {why}"


def _contains(outer, inner):
    a, b = outer["elements"], inner["elements"]
    return any(a[i:i + len(b)] == b for i in range(len(a) - len(b) + 1))


def flow_lines(flow, lang):
    """Show the longest workable chains, then every place where flow stops."""
    zh = lang == "中文"
    if flow["status"] == "withheld":
        return ["时柱或盘面未定，暂不判断五行流通。" if zh else
                "Hour or chart unsettled. Elemental flow withheld."]
    rank = GRADES.index
    works = sorted((p for p in flow["paths"] if p["grade"] in ("effective", "limited")),
                   key=lambda p: (-len(p["elements"]), -rank(p["grade"])))
    shown = []
    for path in works:
        whole = len(path["elements"]) == 5 and any(len(p["elements"]) == 5 for p in shown)
        if not whole and not any(_contains(p, path) and rank(p["grade"]) >= rank(path["grade"])
                                 for p in shown):
            shown.append(path)
    labels = {"effective": ("流通有力", "Effective flow"), "limited": ("流通受限", "Limited flow"),
              "blocked": ("流通中断", "Flow blocked"), "missing": ("流通缺节", "Missing link")}
    stops = []
    for path in flow["paths"]:
        # A longer stop is news only when each shorter part still works.
        # A part that works within a longer chain, such as mediated control, is no stop.
        if (path["grade"] in ("blocked", "missing") and not any(_contains(path, p) for p in stops)
                and not any(_contains(p, path) for p in shown)):
            stops.append(path)
    if shown and len(shown[0]["elements"]) == 5:
        stops = [p for p in stops if len(p["elements"]) < 5]
    lines = [f"{labels[p['grade']][0 if zh else 1]} · {path_line(p, zh)}" for p in shown + stops]
    if not shown:
        lines.insert(0, "未见可用的连续相生。" if zh else "No workable generating sequence found.")
    return lines
