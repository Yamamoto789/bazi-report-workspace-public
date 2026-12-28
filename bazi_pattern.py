"""Month-command pattern (格局) evidence. Candidates only, never a verdict.

Reads the natal chart alone. Three layers stay separate in every position:
`stem` (visible), `main_qi` (branch principal qi) and `hidden_qi` (secondary
hidden stems). Only visible, rooted stars that are neither combined nor
controlled count as substantive support or relief. Combinations are recorded
and never transformed. Day-master strength and luck cycles are out of scope.

`status` and `counterevidence` record what is present. Each candidate's
`ruling` then grades every break, and `decision` compares the candidates. It
names a god only for review, and never on exposure alone. `helper_audit`
traces each supporting or relieving star behind `effective_helpers` and
`limited_helpers`.

Codes in the result are language-neutral. `pattern_lines` renders them.
"""
from __future__ import annotations

from bazi_engine import (GAN, TEN_GOD_EN, branch_relations, stem_relations,
                         ten_god, twelve_stage)
from bazi_structure import PATTERNS, ROLES, ROLE_ZH, natal_structure

_PEERS, _OUTPUT, _WEALTH = ("比肩", "劫财"), ("食神", "伤官"), ("正财", "偏财")
_OFFICER, _RESOURCE = ("正官", "七杀"), ("正印", "偏印")
_CYCLE = [_PEERS, _OUTPUT, _WEALTH, _OFFICER, _RESOURCE]  # each generates the next

# 子平真诠-style success and failure conditions: god -> (supports, {damage: reliefs}).
_WEALTH_RULE = (("食神", "伤官", "正官"),
                {"比肩": ("食神", "伤官", "正官"), "劫财": ("食神", "伤官", "正官"),
                 "七杀": ("食神",)})
_RESOURCE_RULE = (_OFFICER, {"正财": _PEERS, "偏财": _PEERS})
_RULES = {
    "正官": (_WEALTH + _RESOURCE, {"伤官": _RESOURCE, "七杀": ("食神",)}),
    "七杀": (("食神",) + _RESOURCE, {"正财": ("食神",) + _RESOURCE,
                                 "偏财": ("食神",) + _RESOURCE, "正官": ("伤官",)}),
    "正财": _WEALTH_RULE, "偏财": _WEALTH_RULE,
    "正印": _RESOURCE_RULE, "偏印": _RESOURCE_RULE,
    "食神": (_WEALTH, {"偏印": _WEALTH}),
    "伤官": (_WEALTH + _RESOURCE, {"正官": _WEALTH + _RESOURCE}),
}
_SPECIAL_SUPPORT = {"阳刃": _OFFICER}  # other peer months look for any outlet
_OUTLETS = _OFFICER + _WEALTH + _OUTPUT
_ELEMENT = {"木": "wood", "火": "fire", "土": "earth", "金": "metal", "水": "water"}


def _category(god: str) -> int:
    return next(i for i, gods in enumerate(_CYCLE) if god in gods)


def _controls(a: str, b: str) -> bool:
    return (_category(a) + 2) % 5 == _category(b)


def _combined(a: str, b: str) -> bool:
    return any("合" in r for r in stem_relations([a, b]))


def _rule(god: str, visible: set[str]) -> tuple[tuple, dict]:
    supports, damages = _RULES[god]
    if god in _OUTPUT and "七杀" in visible:
        # Output restrains 七杀, but wealth in between feeds it instead.
        if visible & set(_WEALTH):
            damages = {**damages, "七杀": ()}
        else:
            supports += ("七杀",)
    return supports, damages


class _Natal:
    """Positions of one confirmed four-pillar chart."""

    def __init__(self, chart: dict, structure: dict):
        self.pillars = chart["pillars"]
        self.day = self.pillars["day"]["stem"]
        self.month = self.pillars["month"]["branch"]
        self.hidden = structure["hidden"]
        self.stars = [self._star(r) for r in ROLES if r != "day"]
        self.gods = {s["ten_god"] for s in self.stars}
        self.forces = structure.get("forces") or {}
        command = structure.get("command") or {}
        self.command = command.get("stem") if command.get("status") == "known" else None

    def _star(self, role: str) -> dict:
        p = self.pillars[role]
        roots = [self.qi(h) for h in self.hidden if h["element"] == p["stem_element"]]
        return {"role": role, "layer": "stem", "char": p["stem"], "pillar": p["ganzhi"],
                "ten_god": p["ten_god"], "roots": roots}

    def qi(self, item: dict) -> dict:
        return {"role": item["role"], "layer": "hidden_qi" if item["rank"] else "main_qi",
                "char": item["stem"], "branch": item["branch"],
                "pillar": self.pillars[item["role"]]["ganzhi"], "ten_god": item["ten_god"]}

    def branch(self, role: str) -> dict:
        p = self.pillars[role]
        return {"role": role, "layer": "branch", "char": p["branch"], "pillar": p["ganzhi"]}

    def assess(self, star: dict, ignore: tuple = (), pattern: str = "") -> dict:
        """Copy a visible star with whatever limits its effect.

        `ignore` holds roles already accounted for, such as the star a relief
        acts on. The pattern god is not an outside controller of its helpers.
        """
        others = [s for s in self.stars if s["role"] != star["role"]
                  and s["role"] not in ignore]
        bound = [s["role"] for s in others if _combined(star["char"], s["char"])]
        checked = [s["role"] for s in others if s["ten_god"] != pattern
                   and _controls(s["ten_god"], star["ten_god"])]
        return {**star, "bound_by": bound, "checked_by": checked,
                "substantive": bool(star["roots"]) and not bound and not checked}

    def visible(self, gods, ignore: tuple = (), pattern: str = "") -> list[dict]:
        return [self.assess(s, ignore, pattern) for s in self.stars if s["ten_god"] in gods]

    def latent(self, gods) -> list[dict]:
        """Unexposed gods held outside the month branch, main qi first."""
        found = [self.qi(h) for h in self.hidden if h["role"] != "month"
                 and h["ten_god"] in gods and h["ten_god"] not in self.gods]
        return sorted(found, key=lambda x: x["layer"] != "main_qi")


def _support_items(n: _Natal, gods: tuple, pattern: str) -> list[dict]:
    items = [{"code": "support", "substantive": s["substantive"], "positions": [s]}
             for s in n.visible(gods, pattern=pattern)]
    hidden = n.latent(gods)
    if hidden:
        items.append({"code": "latent_support", "substantive": False, "positions": hidden})
    return items


def _damage_items(n: _Natal, god: str, damages: dict) -> list[dict]:
    items = []
    for star in n.stars:
        if star["ten_god"] not in damages:
            continue
        reliefs = [{"kind": "remedy", **s,
                    "combines_target": _combined(s["char"], star["char"])} for s in
                   n.visible(damages[star["ten_god"]], (star["role"],), god)]
        # A combination may restrain the star, but binding needs a human check.
        reliefs += [{"kind": "combination", **n.assess(s, (star["role"],)),
                     "combines_target": True, "substantive": False} for s in n.stars
                    if s["ten_god"] not in (god, *damages[star["ten_god"]])
                    and _combined(s["char"], star["char"])]
        reliefs += [{"kind": "latent_remedy", **p, "substantive": False}
                    for p in n.latent(damages[star["ten_god"]]) if p["layer"] == "main_qi"]
        items.append({"code": "damage", "severity": "major" if star["roots"] else "minor",
                      "positions": [star], "reliefs": reliefs})
    hidden = n.latent(damages)
    if hidden:
        main = any(p["layer"] == "main_qi" for p in hidden)
        items.append({"code": "latent_damage", "severity": "minor" if main else "info",
                      "positions": hidden, "reliefs": []})
    return items


def _month_items(n: _Natal) -> list[dict]:
    """Clash, punishment and combination touching the month branch."""
    items = []
    others = [r for r in ROLES if r != "month"]
    branch = {r: n.pillars[r]["branch"] for r in others}
    framed = set()
    for rel in branch_relations([n.month, *branch.values()]):
        if rel[3:5] in ("三合", "三会") and n.month in rel[:3]:
            roles = [r for r in others if branch[r] in rel[:3]]
            framed.update(roles)
            items.append({"code": "month_frame", "severity": "major", "relation": rel,
                          "element": _ELEMENT[rel[-1]], "reliefs": [],
                          "positions": [n.branch("month")] + [n.branch(r) for r in roles]})
    for role in others:
        relations = branch_relations([n.month, branch[role]])
        found = "".join(relations)
        pos = [n.branch("month"), n.branch(role)]
        if "相冲" in found:
            reliefs = []
            for r in others:
                links = [x for b in (n.month, branch[role]) if r != role
                         for x in branch_relations([b, branch[r]]) if "六合" in x or "半合" in x]
                if links:
                    reliefs.append({"kind": "branch_combination", **n.branch(r),
                                    "relations": links, "substantive": False})
            items.append({"code": "month_clash", "severity": "major",
                          "positions": pos, "reliefs": reliefs})
        elif "刑" in found:
            items.append({"code": "month_punishment", "severity": "minor",
                          "positions": pos, "reliefs": []})
        for rel in relations:
            if "六合" in rel or ("半合" in rel and role not in framed):
                # Only a trine shares the qi. 六合 ties the branch, whatever its element.
                items.append({"code": "month_combination", "severity": "minor", "relation": rel,
                              "element": _ELEMENT[rel[-1]] if "半合" in rel else None,
                              "positions": pos, "reliefs": []})
    return items


def _reinforces(item: dict, element: str) -> bool:
    return item.get("element") == element


def _open(item: dict) -> bool:
    return item["severity"] == "major" and not any(r["substantive"] for r in item["reliefs"])


def _ordinary(n: _Natal, item: dict, main_only_rival: bool, month_items: list) -> dict:
    god, exposed = item["ten_god"], item["exposed_at"]
    stars = [n.assess(s) for s in n.stars if s["role"] in exposed]
    main = not item["rank"]
    basis = ("main_exposed" if main else "secondary_exposed") if exposed else "main_unexposed"
    evidence = [{"code": basis, "substantive": bool(exposed) and main,
                 "positions": [n.qi(item)] + stars}]
    counter = []
    if not exposed:
        counter.append({"code": "main_unexposed", "severity": "minor",
                        "positions": [n.qi(item)], "reliefs": []})
    elif not main:
        counter.append({"code": "secondary_qi", "severity": "minor",
                        "positions": [n.qi(item)], "reliefs": []})
    supports, damages = _rule(god, n.gods)
    evidence += _support_items(n, supports, god)
    counter += _damage_items(n, god, damages)
    bound = [s for s in stars if s["bound_by"]]
    if bound:
        partners = sorted({r for s in bound for r in s["bound_by"]}, key=ROLES.index)
        counter.append({"code": "god_combined", "severity": "major", "positions": bound
                        + [s for s in n.stars if s["role"] in partners],
                        "reliefs": []})
    if god == "七杀" and not n.visible(supports):
        counter.append({"code": "no_control", "severity": "major", "positions": stars,
                        "reliefs": []})
    evidence += [{"code": "month_reinforced", "substantive": False, "relation": i["relation"],
                  "positions": i["positions"]}
                 for i in month_items if _reinforces(i, item["element"])]
    counter += [i for i in month_items if not _reinforces(i, item["element"])]
    if any(_open(c) for c in counter):
        status = "contested"
    elif main_only_rival:
        status = "review"
    elif basis == "main_exposed" and any(e["substantive"] for e in evidence[1:]) and \
            all(c["severity"] == "info" for c in counter):
        status = "supported"
    else:
        status = "candidate"
    # A 七杀 being restrained is not an invitation to strengthen it.
    # Wealth would feed it, so the ordinary wealth route is suspended too.
    helpers = _RULES[god][0]
    if god in _OUTPUT and "七杀" in n.gods:
        helpers = tuple(h for h in helpers if h not in _WEALTH)
    return {"god": god, "status": status, "basis": basis, "support_gods": list(helpers),
            "evidence": evidence, "counterevidence": counter}


# --- ruling: grade each break, then compare candidates -------------------------
#
# Breaks are read in this order. The worst grade decides a candidate, and the
# earliest break holding that grade is named as decisive.
_BREAKS = ("month_frame", "month_clash", "god_combined", "control", "damage", "school_split")
_GRADES = ("open", "limited", "effective")
_LEVELS = ("none", "fragile", "limited", "firm")
# These leave a relief unable to act. Any other limit only qualifies it.
_VOID = {"root_weak", "bound", "checked", "attacked", "partner_clashed", "seat_clashed"}
_AXES = ("standing", "command", "exposure")  # compared in this order


def _remote(a: str, b: str) -> bool:
    """Year and hour stand apart. Month and hour both flank the day."""
    return {a, b} == {"year", "hour"}


def _root_level(n: _Natal, star: dict) -> str:
    """Supplied root force, or main/secondary rank, fragile once clashed."""
    level = (n.forces.get(star["role"]) or {}).get("root_level")
    if level in _LEVELS:
        return level
    best = 0
    for root in star["roots"]:
        clashed = any("相冲" in x for r in ROLES if r != root["role"]
                      for x in branch_relations([root["branch"], n.pillars[r]["branch"]]))
        best = max(best, 1 if clashed else 3 if root["layer"] == "main_qi" else 2)
    return _LEVELS[best]


def _graded(star: dict, kind: str, limits: list[str]) -> dict:
    grade = "open" if _VOID & set(limits) else "limited" if limits else "effective"
    return {"kind": kind, "role": star["role"], "layer": star["layer"], "char": star["char"],
            "grade": grade, "limits": limits}


def _star_limits(n: _Natal, star: dict) -> list[str]:
    """What an assessed star suffers itself, before its position is considered.

    Only three stems are visible besides the day, so with a target and a
    relief there is at most one outside star. Longer chains cannot arise.
    """
    level = _root_level(n, star)
    limits = {"firm": [], "limited": ["root_limited"]}.get(level, ["root_weak"])
    by_role = {s["role"]: s for s in n.stars}
    if star["bound_by"]:
        far = all(_remote(star["role"], r) for r in star["bound_by"])
        limits.append("strained" if far else "bound")
    if star["checked_by"]:
        real = [r for r in star["checked_by"] if not _remote(star["role"], r)
                and _root_level(n, by_role[r]) in ("limited", "firm")]
        limits.append("checked" if real else "strained")
    return list(dict.fromkeys(limits))


def _latent_limits(n: _Natal, item: dict) -> list[str]:
    """Hidden principal qi is limited, and void once its own branch is clashed."""
    struck = any("相冲" in x for r in ROLES if r != item["role"]
                 for x in branch_relations([item["branch"], n.pillars[r]["branch"]]))
    return ["latent", "seat_clashed"] if struck else ["latent"]


def _damage_break(n: _Natal, item: dict) -> dict:
    """Grade reliefs of one rooted conflict.

    A relief standing after the conflict answers it. One standing before it is
    overtaken by the conflict (子平真诠, 论生克先后分吉凶).
    """
    target = item["positions"][0]
    reliefs = []
    for r in item["reliefs"]:
        if r["kind"] == "latent_remedy":
            far = ["remote"] if _remote(r["role"], target["role"]) else []
            reliefs.append(_graded(r, r["kind"], _latent_limits(n, r) + far))
            continue
        limits = _star_limits(n, r)
        if r["kind"] == "combination":
            limits.append("combination_only")
        else:
            if _controls(target["ten_god"], r["ten_god"]):
                limits.append("attacked")
            if ROLES.index(r["role"]) < ROLES.index(target["role"]):
                limits.append("precedes")
        if _remote(r["role"], target["role"]):
            limits.append("remote")
        reliefs.append(_graded(r, r["kind"], limits))
    return {"code": "damage", "positions": [target], "reliefs": reliefs, "notes": []}


def _control_break(n: _Natal, stars: list, supports: tuple, qi: dict) -> dict:
    """七杀 always needs control or conversion, so weak control is a break too."""
    reliefs = []
    for s in n.visible(supports, pattern="七杀"):
        limits = _star_limits(n, s)
        if stars and all(_remote(s["role"], k["role"]) for k in stars):
            limits.append("remote")
        reliefs.append(_graded(s, "remedy", limits))
    reliefs += [_graded(p, "latent_remedy", _latent_limits(n, p))
                for p in n.latent(supports) if p["layer"] == "main_qi"]
    return {"code": "control", "positions": stars or [qi], "reliefs": reliefs, "notes": [],
            "relief_gods": list(supports)}


def _binding_break(n: _Natal, stars: list) -> dict:
    """The pattern god is paired away. Never better than limited."""
    bound = [s for s in stars if s["bound_by"]]
    roles = {r for s in bound for r in s["bound_by"]}
    binders = [s for s in n.stars if s["role"] in roles]
    notes = []
    if len(bound) < len(stars):
        notes.append("free_exposure")
    if all(_remote(s["role"], r) for s in bound for r in s["bound_by"]):
        notes.append("remote")
    if all(_root_level(n, b) in ("none", "fragile") for b in binders):
        notes.append("weak_binder")
    reliefs = []
    for s in n.stars:
        if s["role"] in roles or s["role"] in {b["role"] for b in bound}:
            continue
        # One controller cannot free the god from two binders.
        if all(_controls(s["ten_god"], b["ten_god"]) for b in binders):
            assessed = n.assess(s, tuple(roles))
            reliefs.append(_graded(s, "unbinding", _star_limits(n, assessed) + ["binding_unproven"]))
    return {"code": "god_combined", "positions": bound + binders, "reliefs": reliefs, "notes": notes}


def _clash_break(n: _Natal, item: dict) -> dict:
    """贪合忘冲 is a possibility only, so a month clash is never fully relieved."""
    month, other = item["positions"]
    reliefs = []
    for r in item["reliefs"]:
        rest = [n.pillars[x]["branch"] for x in ROLES if x not in (r["role"], "month", other["role"])]
        struck = any("相冲" in x for b in rest for x in branch_relations([r["char"], b]))
        reliefs.append(_graded(r, r["kind"], ["partner_clashed"] if struck else ["combination_only"]))
    return {"code": "month_clash", "positions": [month, other], "reliefs": reliefs,
            "notes": ["remote"] if other["role"] == "hour" else []}


def _share_duty(god: str, breaks: list[dict]) -> None:
    """One star cannot fully answer two separate breaks (一神不兼两救).

    Only a break's sole usable visible relief counts as being on duty.
    """
    sole: dict[str, list] = {}
    for ordinal, b in enumerate(breaks):
        good = [r for r in b["reliefs"] if r["grade"] != "open" and r["layer"] == "stem"]
        if len(good) == 1:
            # Wealth feeding 七杀 and 七杀 lacking control are answered by one act.
            fed = b["code"] == "damage" and b["positions"][0]["ten_god"] in _WEALTH
            duty = "control" if god == "七杀" and (fed or b["code"] == "control") else ordinal
            sole.setdefault(good[0]["role"], []).append((duty, good[0]))
    for uses in sole.values():
        if len({duty for duty, _ in uses}) > 1:
            for _, relief in uses:
                relief["limits"].append("shared_duty")
                relief["grade"] = "limited"


def _helper_audit(n: _Natal, candidate: dict, stars: list, breaks: list, verdict: str) -> list[dict]:
    """Trace every star this pattern may use as support or relief.

    A star answering a major break is judged by that work alone, at its worst
    grade. Only the others are judged as plain support. Stars that merely pair
    with a conflict lie outside the pattern's method and stay in `breaks`.
    """
    god, rows = candidate["god"], {}

    def add(graded, code=None, target=None):
        key = graded["role"], graded["layer"], graded["char"]
        row = rows.setdefault(key, {"god": ten_god(n.day, graded["char"]), "role": graded["role"],
                                    "layer": graded["layer"], "char": graded["char"], "uses": []})
        row["uses"].append({"kind": graded["kind"], "break": code, "target": target,
                            "grade": graded["grade"], "limits": list(graded["limits"])})

    for b in breaks:
        # An unexposed 七杀 has no stem position to name.
        target = {k: b["positions"][0][k] for k in ("role", "layer", "char")}
        for r in b["reliefs"]:
            if r["kind"] in ("remedy", "latent_remedy"):
                add(r, b["code"], target)
    # Pairing with an unrooted conflict is the helper's own work, not a loss.
    answered: dict[str, list] = {}
    for item in candidate["counterevidence"]:
        if item["code"] == "damage":
            for r in item["reliefs"]:
                if r["kind"] == "remedy" and r["combines_target"]:
                    answered.setdefault(r["role"], []).append(item["positions"][0]["role"])
    for s in n.stars:
        if s["ten_god"] not in candidate["support_gods"] or (s["role"], "stem", s["char"]) in rows:
            continue
        limits = _star_limits(n, n.assess(s, tuple(answered.get(s["role"], ())), god))
        if stars and all(_remote(s["role"], k["role"]) for k in stars):
            limits.append("remote")
        add(_graded(s, "support", limits))
    for p in n.latent(candidate["support_gods"]):
        if p["layer"] == "main_qi" and (p["role"], p["layer"], p["char"]) not in rows:
            add(_graded(p, "latent_support", _latent_limits(n, p)))

    for row in rows.values():
        row["grade"] = min((u["grade"] for u in row["uses"]), key=_GRADES.index)
        row["limits"] = list(dict.fromkeys(x for u in row["uses"] for x in u["limits"]))
        if god in _OUTPUT and "七杀" in n.gods and row["god"] in _WEALTH:
            row["grade"] = "open"  # wealth would feed 七杀, as in `support_gods`
            row["limits"].append("feeds_killings")
        elif verdict == "open" and row["grade"] == "effective":
            row["grade"] = "limited"
            row["limits"].append("pattern_open")
    return sorted(rows.values(), key=lambda x: (-_GRADES.index(x["grade"]), ROLES.index(x["role"])))


def _helper_gods(audit: list[dict]) -> dict:
    """Name gods exactly, never by element. A god's best position decides."""
    effective, limited = (list(dict.fromkeys(x["god"] for x in audit if x["grade"] == g))
                          for g in ("effective", "limited"))
    return {"effective_helpers": effective,
            "limited_helpers": [g for g in limited if g not in effective],
            "helper_audit": audit}


def _rule_on(n: _Natal, candidate: dict) -> dict:
    """Grade every major break of one ordinary candidate."""
    god, qi = candidate["god"], candidate["evidence"][0]["positions"][0]
    stars = [n.assess(s) for s in n.stars if s["ten_god"] == god]
    breaks = []
    for item in candidate["counterevidence"]:
        if item["severity"] != "major":
            continue
        if item["code"] == "damage":
            damage = _damage_break(n, item)
            target = damage["positions"][0]["ten_god"]
            damage["relief_gods"] = list(_rule(god, n.gods)[1][target])
            breaks.append(damage)
        elif item["code"] == "month_clash":
            breaks.append(_clash_break(n, item))
        elif item["code"] == "god_combined":
            breaks.append(_binding_break(n, stars))
        elif item["code"] == "month_frame":
            breaks.append({"code": "month_frame", "positions": item["positions"],
                           "reliefs": [], "notes": []})
    if god == "七杀":
        breaks.append(_control_break(n, stars, _RULES[god][0], qi))
    if god == "伤官" and "正官" in n.gods and GAN.index(n.day) in (6, 7):
        breaks.append({"code": "school_split", "reliefs": [], "notes": ["school"],
                       "positions": [s for s in n.stars if s["ten_god"] == "正官"]})
    _share_duty(god, breaks)
    for b in breaks:
        grades = [r["grade"] for r in b["reliefs"]] + ["limited"] * bool(b["notes"])
        b["grade"] = max(grades, key=_GRADES.index, default="open")
        b["reliefs"].sort(key=lambda r: -_GRADES.index(r["grade"]))
    breaks.sort(key=lambda b: _BREAKS.index(b["code"]))
    worst = min((b["grade"] for b in breaks), key=_GRADES.index, default=None)

    gaps = []
    if not stars:
        gaps.append("unexposed")
    elif all(_root_level(n, s) in ("none", "fragile") for s in stars):
        gaps.append("weak_god")
    helpers = [e["positions"][0] for e in candidate["evidence"] if e["code"] == "support"]
    if not any(s["substantive"] and _root_level(n, s) in ("limited", "firm") for s in helpers):
        gaps.append("no_support")
    verdict = {None: "clear", "effective": "relieved"}.get(worst, worst)
    return {"verdict": verdict,
            "decisive": next((b["code"] for b in breaks if b["grade"] == worst), None),
            "breaks": breaks, "gaps": gaps,
            **_helper_gods(_helper_audit(n, candidate, stars, breaks, verdict)),
            "in_command": qi["char"] == n.command if n.command else None}


def _decide(n: _Natal, candidates: list[dict], special: bool) -> dict:
    """Put one candidate forward only when no rival leads it on any axis.

    It must also pass its own checks and lead on standing or on the commanding
    stem. Better exposure alone is a thin margin and leaves the choice open.
    """
    decision = {"status": "withheld", "god": None, "command": n.command,
                "reasons": ["special_month"], "comparisons": []}
    if special:
        return decision
    if n.command and not any(c["ruling"]["in_command"] for c in candidates):
        notes = ["command_elsewhere"]
    else:
        notes = [] if n.command else ["command_unknown"]
    verdicts = [c["ruling"]["verdict"] for c in candidates]
    if all(v == "open" for v in verdicts):
        return {**decision, "status": "blocked", "reasons": ["all_open", *notes]}
    if len(candidates) == 1:
        if verdicts[0] == "limited":
            return {**decision, "status": "unresolved", "reasons": ["relief_limited", *notes]}
        return {**decision, "status": "single", "god": candidates[0]["god"],
                "reasons": ["single_sound", *candidates[0]["ruling"]["gaps"], *notes]}

    def axes(c):
        r = c["ruling"]
        return {"standing": {"open": 0, "limited": 1}.get(r["verdict"], 2),
                "command": int(bool(r["in_command"])),
                "exposure": int(c["basis"] == "main_exposed")}

    ready = [c for c in candidates
             if c["ruling"]["verdict"] in ("clear", "relieved") and not c["ruling"]["gaps"]]
    winner, blocks = None, []
    for c in ready:
        mine, compared = axes(c), []
        for rival in candidates:
            if rival is c:
                continue
            theirs = axes(rival)
            compared.append({"god": c["god"], "rival": rival["god"],
                             "ahead": [a for a in _AXES if mine[a] > theirs[a]],
                             "behind": [a for a in _AXES if mine[a] < theirs[a]]})
        decision["comparisons"] += compared
        if any(x["behind"] for x in compared):
            blocks.append("split_axes")
        elif not all({"standing", "command"} & set(x["ahead"]) for x in compared):
            blocks.append("thin_margin")
        else:
            winner = c
    if winner:
        leads = [a + "_lead" for a in ("standing", "command")
                 if any(a in x["ahead"] for x in decision["comparisons"]
                        if x["god"] == winner["god"])]
        return {**decision, "status": "preferred", "god": winner["god"],
                "reasons": leads + notes}
    return {**decision, "status": "unresolved",
            "reasons": list(dict.fromkeys(blocks or ["none_ready"])) + notes}


def _special_god(n: _Natal, main_god: str) -> str | None:
    """建禄, 阳刃 (yang day stems only) and other peer months."""
    stage = twelve_stage(n.day, n.month)
    if stage == "临官":
        return "建禄"
    if stage == "帝旺" and GAN.index(n.day) % 2 == 0:
        return "阳刃"
    return {"劫财": "月劫", "比肩": "月比"}.get(main_god)


def _special(n: _Natal, god: str, main: dict, month_items: list) -> dict:
    supports = _SPECIAL_SUPPORT.get(god, _OUTLETS)
    evidence = [{"code": "special_month", "substantive": True,
                 "positions": [n.qi(main)]}]
    evidence += _support_items(n, supports, "")
    counter = []
    if not n.visible(supports):
        counter.append({"code": "no_control" if god == "阳刃" else "no_outlet",
                        "severity": "major", "positions": [n.branch("month")], "reliefs": []})
    return {"god": god, "status": "review", "basis": "special_month", "support_gods": [],
            "evidence": evidence, "counterevidence": counter + month_items}


def analyze_pattern(chart: dict, structure: dict | None = None) -> dict:
    """Weigh every month-command candidate of one natal chart.

    `structure` is an optional `natal_structure(chart)` result to reuse. Its
    `command` and `forces` entries refine the ruling when present. The
    return value is JSON-safe and shares no state with either argument.
    """
    s = structure or natal_structure(chart)
    ambiguous = s["multiple_charts"] or bool(chart["meta"].get("ambiguous_pillars"))
    unknown = s["unknown_hour"] or chart["pillars"]["hour"] is None
    result = {"status": "withheld", "month_branch": None if ambiguous else s["month_branch"],
              "candidates": [], "review_reasons": [],
              "decision": {"status": "withheld", "god": None, "command": None,
                           "reasons": ["birth_time"], "comparisons": []}}
    if ambiguous or unknown:
        result["review_reasons"] = (["multiple_charts"] if ambiguous else []) + \
                                   (["hour_unknown"] if unknown else [])
        return result

    if chart["meta"].get("solar", {}).get("near_boundary"):
        result["review_reasons"] = ["clock_edge"]
        return result

    n = _Natal(chart, s)
    month_items = _month_items(n)
    main = s["month_qi"][0]
    special = _special_god(n, main["ten_god"])
    picks = s["candidates"]
    exposed = any(q["exposed_at"] for q in picks)
    candidates = [_special(n, special, main, month_items)] if special else []
    candidates += [_ordinary(n, q, not q["exposed_at"] and bool(exposed), month_items)
                   for q in picks]
    if len(candidates) > 1:
        for c in candidates:
            c["counterevidence"] = c["counterevidence"] + [
                {"code": "competing", "severity": "minor", "positions": [], "reliefs": [],
                 "gods": [x["god"] for x in candidates if x is not c]}]
            if c["status"] == "supported":
                c["status"] = "candidate"

    for c in candidates:
        c["ruling"] = _rule_on(n, c) if c["god"] in PATTERNS else {
            "verdict": "review", "decisive": None, "breaks": [], "gaps": [], "in_command": None,
            **_helper_gods([])}
    result["decision"] = _decide(n, candidates, bool(special))

    counters = [i for c in candidates for i in c["counterevidence"]]
    codes = {i["code"] for i in counters}
    checks = [
        ("special_month", special),
        ("fire_earth_palace", special and main["ten_god"] in PATTERNS),
        ("multiple_candidates", len(candidates) > 1),
        ("main_qi_unexposed", "main_unexposed" in codes),
        ("storage_month", n.month in "辰戌丑未"),
        ("month_interaction", month_items),
        ("stem_combination", "god_combined" in codes or any(
            r.get("combines_target") for i in counters for r in i["reliefs"])),
        ("unrelieved_damage", any(_open(i) for i in counters
                                  if i["code"] in ("damage", "no_control", "no_outlet"))),
        ("relief_needs_review", any(i["reliefs"] for i in counters)),
        ("metal_water_output", chart["pillars"]["day"]["stem_element"] == "metal" and any(
            c["god"] == "伤官" and "正官" in n.gods for c in candidates)),
        ("strength_not_assessed", True),
    ]
    result["status"] = ("review" if special else "contested" if len(candidates) > 1
                        else candidates[0]["status"])
    result["candidates"] = candidates
    result["review_reasons"] = [code for code, hit in checks if hit]
    return result


_STATUS = {
    "supported": ("证据较足", "well evidenced"), "candidate": ("候选", "candidate"),
    "contested": ("有争议", "contested"), "review": ("待专项复核", "needs review"),
    "withheld": ("暂不定格", "withheld"),
}
_SPECIAL_EN = {"建禄": "Month Prosperity (建禄)", "阳刃": "Yang Blade (阳刃)",
               "月劫": "Rob Wealth month (月劫)", "月比": "Friend month (月比)"}
_REASONS = {
    "clock_edge": ("真太阳时接近时辰或换日边界，须核对时间",
                   "solar time is near a boundary, so verify the birth time"),
    "multiple_charts": ("候选命盘不同，须先确认出生时刻",
                        "several charts are possible, so confirm the birth time first"),
    "hour_unknown": ("时辰未知，时柱可能改变透干与制化",
                     "the hour is unknown and may change exposure and control"),
    "special_month": ("禄刃劫比月令不入八格，须另取透干之神",
                      "peer months fall outside the eight patterns"),
    "fire_earth_palace": ("戊己日火月兼有印与禄刃两说，须定所依流派",
                          "earth days in fire months read as Resource or as a peer month by school"),
    "multiple_candidates": ("多个候选并存，取舍须经复核", "several candidates coexist, so any choice needs review"),
    "main_qi_unexposed": ("月令本气未透", "the principal month qi is unexposed"),
    "storage_month": ("四库月藏气较杂，核透干与会支", "storage month with mixed qi"),
    "month_interaction": ("月支涉刑冲会合，不自动论化或论破",
                          "the month branch interacts with others, without assuming change"),
    "stem_combination": ("天干五合只记配对，须核远近与争合",
                         "stem combinations are pairings only, so check distance and rivalry"),
    "unrelieved_damage": ("所忌或缺制之处未见有力救应", "a conflict or gap lacks substantive relief"),
    "relief_needs_review": ("救应力量与位置须复核", "the strength and position of relief need review"),
    "metal_water_output": ("金水伤官见官，各家取法不同",
                           "schools differ on metal-water Hurting Officer meeting Officer"),
    "strength_not_assessed": ("取格步骤只看原局结构，另核日主强弱与岁运",
                              "weigh strength and luck cycles separately from this pattern check"),
}


_DECISION = {
    "preferred": ("首选{}，供覆核", "{} put forward for review"),
    "single": ("单一可取{}，供覆核", "{} is the single usable candidate, for review"),
    "unresolved": ("未决，暂不取一", "unresolved, none chosen"),
    "blocked": ("破格未解，不进入取用", "blocked by an unresolved break"),
    "withheld": ("留待覆核", "held for review"),
}
_DECISION_REASONS = {
    "birth_time": ("出生时刻未能确定", "the birth time is not settled"),
    "special_month": ("月令属禄刃劫比，另行专核", "peer months are reviewed separately"),
    "all_open": ("所列各格均有未解之破", "every candidate has an unrelieved break"),
    "relief_limited": ("救应受限", "relief is limited"),
    "single_sound": ("未见未解之破", "no unrelieved break was found"),
    "unexposed": ("格神未透", "the pattern god is unexposed"),
    "weak_god": ("格神根气不足", "the pattern god is weakly rooted"),
    "no_support": ("未见有力相辅", "no effective support is visible"),
    "split_axes": ("成破、司令与透干互有胜负", "standing, command and exposure point different ways"),
    "thin_margin": ("各格差距不足以取舍", "the margin between candidates is too thin"),
    "none_ready": ("无一格同时具备透干、根气、相辅与有力救应",
                   "no candidate combines exposure, root, support and effective relief"),
    "standing_lead": ("成破较优", "it stands better against breaks"),
    "command_lead": ("得司令之干", "it holds the commanding stem"),
    "command_unknown": ("司令未详，未计入", "the commanding stem is unknown and not counted"),
    "command_elsewhere": ("司令之干不在候选之列", "the commanding stem is not among the candidates"),
}
_VERDICT = {
    "clear": ("未见须救之破", "no break needing relief"),
    "relieved": ("有破而救应有力", "broken with effective relief"),
    "limited": ("救应受限", "relief is limited"), "open": ("破而未解", "unrelieved break"),
    "review": ("特殊月令，待专项复核", "special month, needs its own review"),
}
_GRADE = {"effective": ("有力", "effective"), "limited": ("受限", "limited"),
          "open": ("未解", "unrelieved")}
_BREAK = {
    "month_frame": ("月令会局", "month frame"), "month_clash": ("月令逢冲", "month clash"),
    "god_combined": ("格神被合", "bound pattern god"), "control": ("七杀制化", "control of Seven Killings"),
    "damage": ("所忌", "conflict"), "school_split": ("金水伤官见官", "metal-water school question"),
}
_LIMITS = {
    "root_weak": ("根弱或无根", "weak or no root"), "root_limited": ("根气有限", "limited root"),
    "bound": ("自身被合", "itself combined"), "checked": ("自身受制", "itself controlled"),
    "strained": ("遥受或虚受合制", "distantly or weakly impaired"),
    "attacked": ("反受所忌克制", "controlled by the conflict itself"),
    "precedes": ("救先破后", "stands before the conflict"), "remote": ("年时遥隔", "year and hour are far apart"),
    "combination_only": ("仅凭相合", "combination only"), "latent": ("藏而未透", "unexposed"),
    "shared_duty": ("一神兼救两处", "shared between two breaks"),
    "binding_unproven": ("合未必解", "release from the combination is unproven"),
    "partner_clashed": ("合支自身逢冲", "the combining branch is clashed"),
    "seat_clashed": ("所藏之支逢冲", "its branch is clashed"),
    "feeds_killings": ("财会生杀", "wealth would feed Seven Killings"),
    "pattern_open": ("本格之破未解", "the pattern's own break is unrelieved"),
    "free_exposure": ("另有格神未合", "another exposure is free"),
    "weak_binder": ("合神根弱", "the binder is weakly rooted"),
    "school": ("各家取法不同", "schools differ"),
}


def pattern_lines(result: dict, lang: str) -> list[str]:
    """Concise internal-report lines with pillar positions.

    Unexposed secondary qi is shown only when it is the sole latent conflict.
    The result keeps every position.
    """
    zh = lang == "中文"
    pick = 0 if zh else 1
    join = ("、" if zh else ", ").join
    semi = ("；" if zh else "; ").join
    end = "。" if zh else "."

    def god(name):
        return name if zh else _SPECIAL_EN.get(name) or TEN_GOD_EN[name]

    def place(role, kind):
        return ROLE_ZH[role] + {"stem": "干", "branch": "支"}[kind] if zh else f"{role} {kind}"

    def spot(p):
        """One position with its layer and, for assessed stems, its limits."""
        if p["layer"] == "branch":
            return place(p["role"], "branch") + ("" if zh else " ") + p["char"]
        if p["layer"] != "stem":
            layer = {"main_qi": ("本气", "main qi"), "hidden_qi": ("藏气", "hidden qi")}[p["layer"]][pick]
            at = place(p["role"], "branch")
            return (f"{at}{p['branch']}{layer}{p['char']}（{god(p['ten_god'])}）" if zh else
                    f"{at} {p['branch']} {layer} {p['char']} ({god(p['ten_god'])})")
        roots = join(dict.fromkeys(f"{ROLE_ZH[r['role']]}{r['branch']}" if zh else
                                   f"{r['role']} {r['branch']}" for r in p["roots"]))
        notes = [("根" if zh else "rooted in ") + roots if roots else ("无根" if zh else "unrooted")]
        for key, text in (("bound_by", ("与{}相合", "combined with {}")),
                          ("checked_by", ("受{}所制", "controlled by {}"))):
            if p.get(key):
                notes.append(text[pick].format(join(place(r, "stem") for r in p[key])))
        text = ("，" if zh else "; ").join([god(p["ten_god"]), *notes])
        return (f"{place(p['role'], 'stem')}{p['char']}（{text}）" if zh else
                f"{place(p['role'], 'stem')} {p['char']} ({text})")

    def item_text(i, ruling=None):
        code = i["code"]
        shown = i["positions"]
        if code.startswith("latent"):
            main = [p for p in shown if p["layer"] == "main_qi"]
            if not main and code == "latent_support":
                return ""
            shown = main or shown
        at = join(map(spot, shown))
        if code.endswith("_exposed"):
            stems = join(place(p["role"], "stem") for p in shown[1:])
            at = spot(shown[0]) + (f"透于{stems}" if zh else f" exposed on {stems}")
        text = {
            "main_exposed": ("{}", "{}"), "secondary_exposed": ("{}", "{}"),
            "main_unexposed": ("{}，未透干", "{}, unexposed"),
            "secondary_qi": ("所取非月令本气", "not the principal month qi"),
            "special_month": ("{}当令", "{} in command"),
            "month_reinforced": ("会合同气：{}", "trine of the same element: {}"),
            "support": ("相辅{}", "support from {}"),
            "latent_support": ("藏而未透的相辅{}", "unexposed support in {}"),
            "damage": ("所忌{}", "conflict from {}"),
            "latent_damage": ("所忌藏而未透{}", "unexposed conflict in {}"),
            "god_combined": ("格神涉五合{}", "pattern god in a combination: {}"),
            "no_control": ("天干未见制化", "no control or conversion on the stems"),
            "no_outlet": ("天干未见财官食伤", "no wealth, authority or output on the stems"),
            "month_clash": ("月令逢冲：{}", "month clash: {}"),
            "month_punishment": ("月令涉刑：{}", "month punishment: {}"),
            "month_combination": ("月令涉合：{}", "month combination: {}"),
            "month_frame": ("月令入会合局（未论化）：{}", "month in a full frame, not transformed: {}"),
            "competing": ("另有{}并见", "also present: {}"),
        }[code][pick].format(join(map(god, i["gods"])) if code == "competing" else at)
        if i.get("reliefs"):
            # The initial position check predates force, order and shared
            # duties. Only the final grade can endorse relief for this break.
            graded = next((b for b in (ruling or {}).get("breaks", ())
                           if b["code"] == code and b["positions"] == i["positions"]), None)
            if graded:
                usable = {(r["role"], r["char"]) for r in graded["reliefs"] if r["grade"] == "effective"}
                strong = [r for r in i["reliefs"] if (r["role"], r["char"]) in usable]
                if not strong:
                    return text  # the ruling lists why each attempted remedy fell short
            else:
                strong = [r for r in i["reliefs"] if r["substantive"]]
            label = (("，救应有据" if zh else ", with substantive relief from ") if strong else
                     ("，或可救应（待核）" if zh else ", with possible relief to verify from "))
            text += label + join(map(spot, strong or i["reliefs"]))
        elif code in ("damage", "month_clash") and i["severity"] == "major":
            text += "，未见救应" if zh else ", with no relief found"
        return text

    def relief_text(r):
        kind = "branch" if r["layer"] == "branch" else "stem"
        at = place(r["role"], "branch" if r["layer"] == "main_qi" else kind)
        why = [_GRADE[r["grade"]][pick], *(_LIMITS[x][pick] for x in r["limits"])]
        return f"{at}{r['char']}（{'，'.join(why)}）" if zh else f"{at} {r['char']} ({', '.join(why)})"

    def helper_text(x):
        at = place(x["role"], "stem" if x["layer"] == "stem" else "branch") + ("" if zh else " ") + x["char"]
        why = [at, *(_LIMITS[k][pick] for k in x["limits"])]
        return f"{god(x['god'])}（{'，'.join(why)}）" if zh else f"{god(x['god'])} ({', '.join(why)})"

    def ruling_text(r):
        parts = []
        for b in r["breaks"]:
            label = _BREAK[b["code"]][pick]
            if b["code"] == "damage":
                p = b["positions"][0]
                label += place(p["role"], "stem") + p["char"] if zh else \
                    f" from {place(p['role'], 'stem')} {p['char']}"
            why = [_GRADE[b["grade"]][pick], *(_LIMITS[x][pick] for x in b["notes"])]
            text = label + (" " if not zh else "") + ("，" if zh else ", ").join(why)
            if b["reliefs"]:
                text += ("，救应查" if zh else ", relief checked: ") + join(map(relief_text, b["reliefs"]))
            parts.append(text)
        for grade, label in (("effective", ("有力相辅或救应", "effective helpers: ")),
                             ("limited", ("受限相辅或救应", "limited helpers: ")),
                             ("open", ("不取为助", "not counted as helpers: "))):
            found = [helper_text(x) for x in r.get("helper_audit", ()) if x["grade"] == grade]
            if found:
                parts.append(label[pick] + join(found))
        if r["in_command"]:
            parts.append("得司令之干" if zh else "holds the commanding stem")
        return semi([_VERDICT[r["verdict"]][pick], *parts])

    lines = [("格局判断 · " if zh else "Pattern review · ") + _STATUS[result["status"]][pick] + end]
    decision = result.get("decision")
    if decision:
        named = decision["god"] and (decision["god"] + "格" if zh else god(decision["god"]))
        lines[0] += ("取舍：" if zh else " Decision: ") + \
            _DECISION[decision["status"]][pick].format(named) + ("（" if zh else " (") + \
            semi(_DECISION_REASONS[r][pick] for r in decision["reasons"]) + ("）" if zh else ")") + end
    for c in result["candidates"]:
        name = c["god"] + ("格" if c["god"] in PATTERNS else "") if zh else god(c["god"])
        # The basis line already says the principal qi is unexposed.
        against = [item_text(i, c.get("ruling")) for i in c["counterevidence"]
                   if i["code"] != "main_unexposed"]
        lines.append(f"{name}（{_STATUS[c['status']][0]}） · 证据：" if zh else
                     f"{name} ({_STATUS[c['status']][1]}) · Evidence: ")
        lines[-1] += semi(filter(None, map(item_text, c["evidence"]))) + end
        lines[-1] += ("反证：" if zh else " Against: ") + \
            (semi(filter(None, against)) or ("未见" if zh else "none found")) + end
        if c.get("ruling"):
            lines[-1] += ("裁决：" if zh else " Ruling: ") + ruling_text(c["ruling"]) + end
    lines.append(("待核 · " if zh else "To verify · ")
                 + semi(_REASONS[r][pick] for r in result["review_reasons"]) + end)
    return lines
