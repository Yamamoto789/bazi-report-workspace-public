"""Peer-month selection (建禄, 月劫, 阳刃, 月比), kept apart from ordinary patterns.

`analyze_pattern` withholds a pattern god for these months. This screen asks a
narrower question: which visible star can answer a month that already belongs
to the day master. Every route is tested against day-master strength, roots and
direct conflicts. Elements are listed only when a route stands without one, and
always on the side strength allows. Anything else keeps its evidence for review.

Conventions follow 子平真诠 论建禄月劫 and 论阳刃. Codes are language-neutral.
`peer_lines` renders them.
"""
from __future__ import annotations

from bazi_engine import CONTROLS, GENERATES, TEN_GOD_CATEGORY, TEN_GOD_EN
from bazi_pattern import _SPECIAL_EN
from bazi_structure import PATTERNS, ROLES, ROLE_ZH

SPECIAL = ("建禄", "阳刃", "月劫", "月比")
_ZH = dict(zip(("wood", "fire", "earth", "metal", "water"), "木火土金水"))
_GODS = {"peers": ("比肩", "劫财"), "output": ("食神", "伤官"), "wealth": ("正财", "偏财"),
         "authority": ("正官", "七杀"), "resource": ("正印", "偏印")}
_ALLOWED = {"strong": ("output", "wealth", "authority"), "weak": ("resource", "peers")}
_ROOTED = ("limited", "firm")


def _relations(day):
    """Element of each ten-god category for one day element."""
    return {"peers": day, "output": GENERATES[day], "wealth": CONTROLS[day],
            "authority": next(e for e in CONTROLS if CONTROLS[e] == day),
            "resource": next(e for e in GENERATES if GENERATES[e] == day)}


def _stars(chart, structure):
    """Visible stems with their root level and outside constraints.

    The day master pairing with or controlling its own star is not damage, so
    day-stem links are left out and `effective` is not used here.
    """
    stars = []
    for role in ROLES:
        if role == "day":
            continue
        pillar, force = chart["pillars"][role], structure["forces"][role]
        bound, checked = ([r for r in force[k] if r != "day"] for k in ("bound_by", "checked_by"))
        level = force["root_level"]
        stars.append(dict(role=role, stem=pillar["stem"], god=pillar["ten_god"],
                          path=TEN_GOD_CATEGORY[pillar["ten_god"]], root_level=level,
                          bound_by=bound, checked_by=checked,
                          usable=level in _ROOTED and not bound and not checked))
    return stars


class _Screen:
    def __init__(self, stars):
        self.stars = stars
        self.by_role = {s["role"]: s for s in stars}

    def of(self, *names):
        """Stars matching a category or a single ten god."""
        return [s for s in self.stars if s["path"] in names or s["god"] in names]

    def usable(self, *names):
        return [s for s in self.of(*names) if s["usable"]]

    def rooted(self, *names):
        """Constrained or not, a rooted star can still do damage."""
        return [s for s in self.of(*names) if s["root_level"] in _ROOTED]

    def bridged_wealth(self):
        """Wealth whose only controllers are peers, which output can convert."""
        return [s for s in self.of("wealth") if s["root_level"] in _ROOTED and not s["bound_by"]
                and all(self.by_role[r]["path"] == "peers" for r in s["checked_by"])]


def _officer_route(n, blade):
    """A single 正官, or 七杀 in a blade month, assisted by wealth or resource."""
    problems = []
    if not n.usable("authority"):
        problems.append("control_impaired")
    if n.rooted("output") if blade else n.rooted("伤官"):
        problems.append("output_attacks")
    wealth, seal = n.usable("wealth"), n.usable("resource")
    if not wealth and not seal:
        problems.append("control_unassisted")
    if n.rooted("wealth") and n.rooted("resource"):
        problems.append("wealth_seal")
    return ["authority"] + ["wealth"] * bool(wealth), ["authority", "wealth", "resource"], problems


def _strong_route(n, god):
    """Return (route, listed categories, categories involved, problems)."""
    officer, killing = n.of("正官"), n.of("七杀")
    blade = god == "阳刃"
    if officer and killing:
        return "mixed_control", [], ["authority"], ["mixed_control"]
    if blade and not (officer or killing):
        return "blade_control", [], ["authority"], ["blade_uncontrolled"]
    if blade or officer:
        return ("blade_control" if blade else "officer", *_officer_route(n, blade))
    if killing:
        problems = []
        food = n.usable("食神")
        if not n.usable("七杀"):
            # Control by the food god is the purpose here, not an impairment.
            star = n.rooted("七杀")
            if not star or any(s["bound_by"] for s in star):
                problems.append("killing_unsettled")
        if n.of("wealth"):
            problems.append("wealth_feeds_killing")
        if not food:
            problems.append("killing_uncontrolled")
        elif all({a["role"], b["role"]} == {"year", "hour"} for a in food for b in killing):
            problems.append("control_remote")
        if n.rooted("resource"):
            problems.append("seal_blocks_output")
        # Restraining 七杀 is no invitation to strengthen it.
        return "food_controls_killing", ["output"], ["output", "authority"], problems
    if n.of("wealth"):
        problems = [] if n.bridged_wealth() else ["wealth_impaired"]
        if not n.usable("output"):
            problems.append("wealth_unbridged")
        if n.rooted("resource"):
            problems.append("seal_blocks_output")
        return "output_to_wealth", ["output", "wealth"], ["output", "wealth"], problems
    if n.of("output"):
        problems = [] if n.usable("output") else ["output_impaired"]
        if n.rooted("resource"):
            problems.append("seal_blocks_output")
        return "output", ["output"], ["output"], problems
    return "none", [], [], ["no_outlet"]


def _weak_route(n, strength, structure, month_clashed):
    """Answer the dominant pressure. Hidden secondary resource is not enough."""
    counts = {k: sum(i["path"] == k for i in strength["pressure"]) for k in _ALLOWED["strong"]}
    top = max(counts.values())
    leaders = [k for k, v in counts.items() if v == top]
    if not top or len(leaders) > 1:
        return "weak_support", [], [], ["pressure_mixed"]
    pressure = leaders[0]
    if pressure == "wealth":
        # Peers hold the month's principal qi, so they need no second exposure.
        anchored = structure["peer_month"] and not month_clashed
        problems = [] if n.usable("peers") or anchored else ["support_unseen"]
        if structure["command"].get("supports") is False:
            problems.append("command_against")
        if n.rooted("authority"):
            problems.append("wealth_feeds_authority")
        return "peers_share_wealth", ["peers"], ["peers", "wealth"], problems
    problems = [] if n.usable("resource") else ["support_unseen"]
    if n.rooted("wealth"):
        problems.append("wealth_breaks_seal")
    return "resource_supports", ["resource"], ["resource", pressure], problems


def analyze_peer(chart: dict, structure: dict, strength: dict, pattern: dict) -> dict:
    """Screen one natal chart. JSON-safe, sharing no state with its arguments."""
    meta = chart["meta"]
    result = dict(status="inactive", god=None, elements=[], support_gods=[], route=None,
                  basis=strength["status"], direction=[], evidence=[], review_reasons=[], notes=[])
    reasons = result["review_reasons"]
    for code, hit in (
            ("multiple_charts", structure["multiple_charts"] or meta.get("ambiguous_pillars")),
            ("hour_unknown", structure["unknown_hour"] or not chart["pillars"]["hour"]),
            ("time_approximate", meta.get("approximate_time")),
            ("clock_edge", meta.get("solar", {}).get("near_boundary"))):
        if hit:
            reasons.append(code)
    if not reasons and pattern["status"] == "withheld":
        reasons.append("pattern_withheld")
    if reasons:
        result["status"] = "withheld"
        return result
    special = next((c for c in pattern["candidates"] if c["god"] in SPECIAL), None)
    if not special:
        return result

    god = result["god"] = special["god"]
    rel = _relations(chart["day_master"]["element"])
    n = _Screen(_stars(chart, structure))
    result["evidence"] = n.stars
    # 戊己 in 巳午 read as Resource or as a peer month. The school comes first.
    if not structure["peer_month"]:
        reasons.append("fire_earth_school")
    counters = {i["code"]: i for i in special["counterevidence"]}
    clashed = "month_clash" in counters
    if clashed:
        reasons.append("month_clash")
    frame = counters.get("month_frame")
    if frame and frame["element"] != rel["peers"]:
        reasons.append("month_frame")
    result["notes"] = [c for c in ("month_combination", "month_punishment") if c in counters]
    if structure["command"].get("supports") is False:
        result["notes"].append("command_elsewhere")
    if god == "月比":
        result["notes"].append("friend_month")

    state = strength["status"]
    if state not in _ALLOWED:
        reasons.append("strength_open")
        result["status"] = "review"
        return result
    if strength["review_reasons"]:
        reasons.append("strength_review")
    if len(strength["roots"]) == 1 and strength["root_clashes"]:
        reasons.append("root_clash")
    result["direction"] = [rel[k] for k in _ALLOWED[state]]
    route, listed, involved, problems = (
        _strong_route(n, god) if state == "strong" else
        _weak_route(n, strength, structure, clashed))
    result["route"] = route
    reasons.extend(problems)
    # Another month stem on display keeps its own claim unless the route uses it.
    if any(c["god"] in PATTERNS and c["basis"] != "main_unexposed"
           and TEN_GOD_CATEGORY[c["god"]] not in involved for c in pattern["candidates"]):
        reasons.append("ordinary_competes")
    if reasons:
        result["status"] = "review"
        return result
    result["status"] = "candidate"
    result["elements"] = [rel[k] for k in listed]
    # Name the stars that carry the route. Unseen support falls back to its pair.
    for path in listed:
        seen = [s["god"] for s in n.of(path) if s["root_level"] in _ROOTED]
        if route == "food_controls_killing":
            seen = ["食神"]
        result["support_gods"] += dict.fromkeys(seen or _GODS[path])
    return result


_STATUS = {"candidate": ("候选，供复核", "candidate for review"),
           "review": ("待复核，暂不列五行", "open, no element listed"),
           "withheld": ("暂不判断", "withheld")}
_ROUTES = {
    "mixed_control": ("官杀并见", "Officer and Seven Killings together"),
    "blade_control": ("阳刃取官杀，查财印相随", "authority controls the blade, with wealth or resource"),
    "officer": ("取正官，查财印相随", "Direct Officer with wealth or resource"),
    "food_controls_killing": ("取食神制杀", "Eating God restrains Seven Killings"),
    "output_to_wealth": ("取食伤化劫生财", "output converts peers into wealth"),
    "output": ("取食伤泄秀", "output releases the surplus"),
    "none": ("未见可取之神", "no usable star"),
    "weak_support": ("身弱，查印比", "light day master, support under review"),
    "peers_share_wealth": ("财重身弱，取比劫任财", "peers help carry heavy wealth"),
    "resource_supports": ("身弱，取印生扶", "resource supports the day master"),
}
_REASONS = {
    "multiple_charts": ("候选命盘不同，须先确认出生时刻", "several charts are possible"),
    "hour_unknown": ("时辰未知", "the hour is unknown"),
    "time_approximate": ("出生时刻仅为约数", "the birth time is approximate"),
    "clock_edge": ("真太阳时接近时辰或换日边界", "solar time is near a boundary"),
    "pattern_withheld": ("取格步骤暂缓", "the pattern check is withheld"),
    "fire_earth_school": ("戊己日火月兼有印与禄刃两说，须先定流派",
                          "earth days in fire months read as Resource or as a peer month by school"),
    "month_clash": ("月令逢冲", "the month branch is clashed"),
    "month_frame": ("月令入他行会局", "the month branch joins a frame of another element"),
    "strength_open": ("旺衰未定偏强或偏弱", "strength gives no direction"),
    "strength_review": ("旺衰仍有待核之处", "the strength reading has open checks"),
    "root_clash": ("唯一根支逢冲", "the sole root is clashed"),
    "mixed_control": ("去留未定", "which one stays is unresolved"),
    "blade_uncontrolled": ("天干未见官杀制刃", "no authority on the stems controls the blade"),
    "control_impaired": ("官杀根弱、被合或受制", "the authority star is weak, combined or controlled"),
    "output_attacks": ("食伤克制官杀", "output attacks the authority star"),
    "control_unassisted": ("官杀未见有力财印相随", "no effective wealth or resource assists it"),
    "wealth_seal": ("财印并见，须核是否相碍", "wealth and resource may obstruct each other"),
    "killing_unsettled": ("七杀无力或被合", "Seven Killings is weak or combined"),
    "wealth_feeds_killing": ("财透生杀", "visible wealth feeds Seven Killings"),
    "killing_uncontrolled": ("未见有力食神制杀", "no effective Eating God restrains it"),
    "control_remote": ("食神与七杀年时遥隔", "the two stand apart on year and hour"),
    "seal_blocks_output": ("印星有根，制约食伤", "rooted resource restrains output"),
    "wealth_impaired": ("财星根弱、被合或受制", "wealth is weak, combined or controlled"),
    "wealth_unbridged": ("未见有力食伤化劫，财易受夺", "no effective output bridges peers and wealth"),
    "output_impaired": ("食伤根弱、被合或受制", "output is weak, combined or controlled"),
    "no_outlet": ("天干未见财官食伤", "no wealth, authority or output on the stems"),
    "pressure_mixed": ("克泄耗来源不一，难定印比", "no single pressure dominates"),
    "support_unseen": ("所需印比未见有力透出", "the needed support is not effectively visible"),
    "command_against": ("分日司令不助身", "the commanding stem does not support the day master"),
    "wealth_feeds_authority": ("官杀有根并透，财生官杀，单取比劫不足",
                               "wealth feeds a rooted authority star, so peers alone may not suffice"),
    "wealth_breaks_seal": ("财星有根，恐破印", "rooted wealth may break the resource star"),
    "ordinary_competes": ("月令另有透干之神，取法不同", "another exposed month stem points elsewhere"),
}
_NOTES = {
    "month_combination": ("月令涉合，不论化", "the month branch is in a combination, not transformed"),
    "month_punishment": ("月令涉刑", "the month branch is in a punishment"),
    "command_elsewhere": ("分日司令不属印比", "the commanding stem is not peer or resource"),
    "friend_month": ("月比参照建禄月劫之法", "Friend months borrow the Month Prosperity method"),
}
_LEVEL_ZH = {"firm": "根稳", "limited": "根有限", "fragile": "根微弱", "none": "无根"}
_LEVEL_EN = {"firm": "firm root", "limited": "limited root", "fragile": "fragile root", "none": "no root"}


def peer_lines(result: dict, lang: str) -> list[str]:
    if result["status"] == "inactive":
        return []
    zh = lang == "中文"
    pick = 0 if zh else 1
    join, semi = ("、" if zh else ", ").join, ("；" if zh else "; ").join
    end = "。" if zh else "."

    def star(s):
        name = s["god"] if zh else TEN_GOD_EN[s["god"]]
        facts = [name, (_LEVEL_ZH if zh else _LEVEL_EN)[s["root_level"]]]
        for key, text in (("bound_by", ("与{}相合", "combined with {}")),
                          ("checked_by", ("受{}所制", "controlled by {}"))):
            if s[key]:
                facts.append(text[pick].format(join(ROLE_ZH[r] + "干" if zh else r + " stem"
                                                   for r in s[key])))
        at = ROLE_ZH[s["role"]] + "干" + s["stem"] if zh else f"{s['role']} stem {s['stem']}"
        return f"{at}（{'，'.join(facts)}）" if zh else f"{at} ({', '.join(facts)})"

    head = "禄刃劫比另取" if zh else "Peer-month review"
    if result["god"]:
        head += " · " + (result["god"] if zh else _SPECIAL_EN[result["god"]])
    lines = [head + (" · " if zh else ": ") + _STATUS[result["status"]][pick] + end]
    if result["evidence"]:
        lines.append(("透干 · " if zh else "Visible stems · ") + semi(map(star, result["evidence"])) + end)
    if result["route"]:
        lines.append(("所查取法 · " if zh else "Route tested · ") + _ROUTES[result["route"]][pick] + end)
    if result["elements"]:
        gods = join(result["support_gods"] if zh else [TEN_GOD_EN[g] for g in result["support_gods"]])
        elements = join([_ZH[e] for e in result["elements"]] if zh else result["elements"])
        lines.append(f"可供比较的方向 · {elements}（{gods}），仍须与调候等取法合参，未定用神。" if zh else
                     f"Direction to compare · {elements} ({gods}). Weigh it with season and other "
                     "methods. This is not a final selection.")
    for key, table, label in (("review_reasons", _REASONS, ("待核 · ", "To verify · ")),
                              ("notes", _NOTES, ("附记 · ", "Notes · "))):
        if result[key]:
            lines.append(label[pick] + semi(table[c][pick] for c in result[key]) + end)
    return lines
