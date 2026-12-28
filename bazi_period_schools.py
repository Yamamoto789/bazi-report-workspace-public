"""Let the four schools read one luck period again, then rule between them.

The natal month, command and pillars stay fixed. A decade and an annual column
join as real positions with their own roots, clashes, bindings and combinations,
and every premise they touch is judged again. With no column added, each reader
returns its natal answer, so any difference comes from the period alone.
`analyze_period` keeps its own decision, which is neither read nor rewritten.
See docs/period-schools.md for the conventions.
"""
from collections import Counter
from datetime import date

from bazi_arbitration import _SPECIFIC, _clashes, _clock_premises, _settle, _unique, arbitrate
from bazi_engine import (_BRANCH_CLASH, CONTROLS, GENERATES, STEM_ELEMENT, TEN_GOD_CATEGORY, derive_column,
                         stem_relations)
from bazi_forces import LEVELS
from bazi_pattern import _OUTPUT, _WEALTH, _rule
from bazi_peer import SPECIAL, _relations, _Screen, _strong_route
from bazi_schools import (_BALANCE, _CONDITIONS, _PATTERN_AVOID, _PATTERN_HOLD, _PEER_PROBLEMS, _PEER_ROUTES,
                          _SIDES, _THERMAL, _stages, CATEGORY, ELEMENTS, METHODS, ZH, _method, _names, _ordered, _t)
from bazi_structure import ROLES
from bazi_transform import DYNAMIC, analyze_transform

_USABLE = ("limited", "firm")
_ROLE = dict(zip((*ROLES, *DYNAMIC), ("年", "月", "日", "時", "大運", "流年")))
_GRADES = ("open", "limited", "effective")
_STATES = ("weak", "balanced", "strong")
_STATE_ZH = {"weak": "身弱", "balanced": "中和", "strong": "身強"}
# A regained footing cannot answer these natal limits.
_FIXED = {"attacked", "partner_clashed", "seat_clashed", "feeds_killings"}
_BREAK_ZH = {"month_frame": "月令入會局", "month_clash": "月令逢沖", "god_combined": "格神被合",
             "control": "七殺須有制化", "damage": "格神見忌", "school_split": "金水傷官見官，各家取法不同"}


def _at(role, part):
    return _ROLE[role] + ("干" if part == "stem" else "支")


def _sentence(text):
    return text if text.endswith("。") else text + "。"


# --- Evidence -----------------------------------------------------------------

class _Board:
    """Natal and period positions together. Only what the period touches is regraded."""

    def __init__(self, chart, s, extra, transform, natal_transform):
        self.pillars = {**chart["pillars"], **extra}
        self.roles = [*ROLES, *(r for r in DYNAMIC if r in extra)]
        self.extra = [r for r in self.roles if r in DYNAMIC]
        self.s, self.natal = s, s["structure"]["forces"]
        self.events = transform["events"]
        # A natal combination already released at birth is not the period's work.
        settled = [e["positions"] for e in natal_transform["events"] if e["state"] == "released"]
        self.freed = [e for e in self.events if e["scope"] == "natal" and e["state"] == "released"
                      and e["positions"] not in settled]
        branch = {r: p["branch"] for r, p in self.pillars.items()}
        self.struck = {r: [o for o in self.roles if _clash(branch[r], branch[o])] for r in self.roles}
        self.fresh = {r: [o for o in hits if {r, o} & set(DYNAMIC)] for r, hits in self.struck.items()}
        self.tied, self.turned = set(), set()
        for e in self.events:
            if e["scope"] != "dynamic":
                continue
            full = e["kind"] in ("trine", "directional_frame") and e["state"] in ("combined", "pending")
            if full or e["state"] in ("bound", "transformed", "contested"):
                self.tied.update(e["positions"])
            if e["state"] == "transformed":
                self.turned.update(p for p in e["positions"] if self._element(p) != e["element"])
        self.roots = {r: self._roots(r) for r in self.roles}
        self.root_level = {r: LEVELS[max((v for _, v in rows), default=0)] for r, rows in self.roots.items()}
        self.bound = {r: self._bound(r) for r in self.roles}
        self.checked = {r: self._checked(r) for r in self.roles}
        self.effective = {}
        for r in self.roles:
            level = LEVELS.index(self.root_level[r])
            held = self.checked[r] or any(_near(r, o) for o in self.bound[r])
            self.effective[r] = LEVELS[max(1, level - 1) if level and held else level]
        self.items = [dict(i) for i in s["strength"]["support"] + s["strength"]["pressure"]]
        self.items.sort(key=lambda i: (ROLES.index(i["role"]), i["part"] == "branch"))
        for role in self.extra:
            p = self.pillars[role]
            for part, god in (("stem", p["ten_god"]), ("branch", p["hidden"][0]["ten_god"])):
                self.items.append(dict(role=role, part=part, glyph=p[part], god=god,
                                       element=p[part + "_element"], path=TEN_GOD_CATEGORY[god]))

    def _element(self, position):
        role, part = position.split(".")
        return self.pillars[role][part + "_element"]

    def released(self, role, layer):
        """Chars of natal combinations that the period has released."""
        return [e for e in self.freed if f"{role}.{layer}" in e["positions"]]

    def _roots(self, role):
        element, found = self.pillars[role]["stem_element"], {}

        def add(at, level):
            if self.fresh[at] or f"{at}.branch" in self.turned:
                level = min(level, 1)
            elif f"{at}.branch" in self.tied:
                level = min(level, 2)
            found[at] = max(level, found.get(at, 0))

        for h in self.natal[role]["roots"] if role in ROLES else ():
            level = LEVELS.index(h["quality"])
            freed = self.released(h["role"], "branch")
            if (h["combinations"] and not h["clashes"] and (h["rank"] == 0 or h["commanding"])
                    and all(any(set(e["chars"]) <= set(c) for e in freed) for c in h["combinations"])):
                level = 3
            add(h["role"], level)
        for at in self.roles:
            if role in ROLES and at in ROLES:
                continue
            for rank, h in enumerate(self.pillars[at]["hidden"]):
                if h["element"] == element:
                    add(at, 1 if self.struck[at] else 2 if rank else 3)
        return list(found.items())

    def _pairs(self, a, b):
        return any("合" in x for x in stem_relations([self.pillars[a]["stem"], self.pillars[b]["stem"]]))

    def _bound(self, role):
        natal = self.natal[role]["bound_by"] if role in ROLES else []
        freed = {p.split(".")[0] for e in self.released(role, "stem") for p in e["positions"]}
        found = [o for o in natal if o not in freed]
        # Pairing with the day master is `combined`, which binds neither side.
        for e in self.events:
            if (e["scope"] == "dynamic" and e["kind"] == "stem_combination"
                    and e["state"] in ("bound", "transformed", "contested") and f"{role}.stem" in e["positions"]):
                found += [o for p in e["positions"] if (o := p.split(".")[0]) not in (role, "day")]
        return list(dict.fromkeys(found))

    def _checked(self, role):
        target = self.pillars[role]["stem_element"]
        return [o for o in self.roles if o != role and _near(role, o) and self.root_level[o] in _USABLE
                and CONTROLS[self.pillars[o]["stem_element"]] == target and not self._pairs(role, o)
                # The day master using its own wealth is not damage to a passing star.
                and not (o == "day" and role in DYNAMIC)]

    def god(self, role):
        return self.pillars[role]["ten_god"]

    def stems(self, gods, roles=None):
        return [r for r in roles or self.roles if r != "day" and self.god(r) in gods]

    def free(self, role, pattern=None):
        """Rooted, and neither bound nor controlled by a star other than the day master."""
        return (self.root_level[role] in _USABLE and f"{role}.stem" not in self.turned
                and not any(o != "day" and _near(role, o) for o in self.bound[role])
                and not any(o != "day" and self.god(o) != pattern for o in self.checked[role]))

    def hit(self, role, pattern=None):
        """How the period impairs a natal stem, or an empty string."""
        for o in self.extra:
            if o in self.bound[role]:
                return f"{self.name(role)}被{self.name(o)}合住"
            if o in self.checked[role] and self.god(o) != pattern:
                return f"{self.name(role)}受{self.name(o)}剋制"
        if self.natal[role]["root_level"] in _USABLE and self.root_level[role] not in _USABLE:
            return f"{self.name(role)}之根被歲運沖動"
        return ""

    def healed(self, role):
        f = self.natal[role]
        held = (f["root_level"] not in _USABLE or any(o != "day" for o in f["checked_by"])
                or any(o != "day" and _near(role, o) for o in f["bound_by"]))
        return bool(self.extra) and held and self.free(role)

    def usable(self, item):
        role, part = item["role"], item["part"]
        if f"{role}.{part}" in self.turned:
            return False
        return self.effective[role] in _USABLE if part == "stem" else not self.struck[role]

    def was_usable(self, item):
        role = item["role"]
        if item["part"] == "stem":
            return self.natal[role]["effective"] in _USABLE
        return not set(self.struck[role]) - set(DYNAMIC)

    def name(self, role, part="stem"):
        p = self.pillars[role]
        return _at(role, part) + p[part] + ZH[p[part + "_element"]]

    def spot(self, item):
        return self.name(item["role"], item["part"])

    def spots(self, items):
        return "、".join(self.spot(i) for i in items)

    def function(self, element):
        """0 absent, 1 seen but impeded, 2 usable, 3 firm, as in the natal ruling."""
        level, places = 0, []
        for i in self.items:
            if i["element"] != element:
                continue
            role = i["role"]
            if not self.usable(i):
                grade, word = 1, "無力" if i["part"] == "stem" else "受沖或合化"
            elif i["part"] == "stem":
                grade = LEVELS.index(self.effective[role])
                word = "有力" if grade == 3 else "有根但受限"
            else:
                grade, word = 2, "本氣可用"
            level = max(level, grade)
            places.append(self.spot(i) + word)
        if not places and any(h["element"] == element for p in self.pillars.values() for h in p["hidden"]):
            return 1, ["地支餘氣"]
        return level, places

    def facts(self):
        """What the period columns do to this chart, in plain sentences."""
        lines = []
        for r in self.extra:
            p = self.pillars[r]
            root = {"firm": "有根得力", "limited": "根氣有限"}.get(self.root_level[r], "無可用之根")
            lines.append(f"{_ROLE[r]}{p['ganzhi']}，{p['stem']}為{_t(p['ten_god'])}{root}，"
                         f"{p['branch']}本氣為{_t(p['hidden'][0]['ten_god'])}")
            lines += [f"{self.name(r, 'branch')}沖{self.name(o, 'branch')}" for o in self.fresh[r]
                      if o in ROLES or o == "decade"]
        for e in self.events:
            who = "、".join(_at(*p.split(".")) + c for p, c in zip(e["positions"], e["chars"]))
            if e["scope"] == "dynamic" and e["state"] in ("bound", "transformed", "contested"):
                lines.append(who + {"bound": "相合而絆", "contested": "爭合未定",
                                    "transformed": f"合化{ZH[e['element']]}，條件齊備"}[e["state"]])
            elif e in self.freed:
                lines.append(who + "之合被解開")
        return lines


def _clash(a, b):
    return frozenset((a, b)) in _BRANCH_CLASH


def _near(a, b):
    """A period column meets every pillar. Natal pillars need contact."""
    if a in DYNAMIC or b in DYNAMIC:
        return a != b
    return abs(ROLES.index(a) - ROLES.index(b)) == 1


def _reaches(a, b):
    return {a, b} != {"year", "hour"}


# --- 扶抑 ---------------------------------------------------------------------

def _strength(b):
    """Shift the natal verdict only when usable period changes cross its own thresholds.

    Half-steps. A period pillar supporting with both stem and branch counts as
    one natal position, a mixed pillar cancels out.
    """
    natal = b.s["strength"]
    base = 2 * natal["outside_support"]
    now, moved = base, []
    for i in b.items:
        if (i["role"], i["part"]) == ("month", "branch"):
            continue
        aid = 1 if i["path"] in ("peers", "resource") else -1
        usable = b.usable(i)
        if i["role"] in DYNAMIC:
            if usable:
                now += aid
                moved.append(f"{b.spot(i)}{'生扶' if aid > 0 else '剋洩耗'}日主")
        elif usable != b.was_usable(i):
            now += aid if usable else -aid
            moved.append(f"{b.spot(i)}因歲運{'得力' if usable else '失力'}")

    def screen(v):
        if v <= 0 or (not natal["in_season"] and v <= 4):
            return 0
        return 2 if v >= 10 or (natal["in_season"] and v >= 6) else 1

    out = dict(status=natal["status"], score=now, moved=moved, shift=0, open=None)
    viable = [r for r, v in b.roots["day"] if v >= 2]
    if natal["status"] == "review":
        return out
    if b.natal["day"]["root_level"] in _USABLE and not viable:
        out["open"] = "日主根氣被歲運沖動，旺衰須重核"
    shift = screen(now) - screen(base)
    if not shift:
        return out
    at = min(2, max(0, _STATES.index(natal["status"]) + shift))
    out["shift"] = at - _STATES.index(natal["status"])
    out["status"] = _STATES[at]
    if abs(out["shift"]) == 2:
        out["open"] = "歲運使強弱直接翻轉，單憑一段歲運不足以定論"
    elif out["shift"] and at == 2 and not viable:
        out["open"] = "歲運生扶雖增，日主仍無可用之根"
    elif out["shift"] and at == 0 and len(viable) > 1:
        out["open"] = "歲運剋洩雖重，日主仍有多處可用之根"
    return out


def _balance(b, rel, power):
    natal = b.s["strength"]
    state = power["status"]
    evidence = [f"原局{'得令' if natal['in_season'] else '失令'}，月支以外生扶 {natal['outside_support']} 處，"
                f"歲運增減後淨計 {power['score'] / 2:g} 處"]
    roots = "、".join(b.name(r, "branch") for r, v in b.roots["day"] if v >= 2)
    evidence.append(f"日主可用之根在{roots}" if roots else "日主未見可用之根")
    evidence += power["moved"]

    def hold(reason, why, condition):
        return _done(_method("balance", "withheld", reason, f"扶抑暫緩，{why}。", evidence=evidence,
                             counter=[why], conditions=[condition]), power["moved"])

    if b.s["exceptional"]["status"] in ("review", "candidate") or "one_sided" in natal["review_reasons"]:
        return hold("exceptional", "原局外格線索未排除，歲運不能代為定案", "先確認或排除專旺、從勢與化氣")
    if state == "review":
        return hold("strength_open", "原局旺衰未定，歲運不能代為定案", "先核對原局根氣、沖合與分日司令")
    if len(natal["roots"]) == 1 and natal["root_clashes"]:
        return hold("root_clash", "原局日主唯一根支逢沖，根力未定", "先核實該根沖後是否仍可用")
    if power["open"]:
        return hold("strength_moved", power["open"], "須另有根氣或透干佐證，才可改判旺衰")
    if state == "balanced":
        turned = "由" + _STATE_ZH[natal["status"]] + "轉為中和" if power["shift"] else "日主仍屬中和"
        return _done(_method("balance", "neutral", "balanced", f"本期{turned}，扶抑不單獨指定方向。",
                             evidence=evidence, conditions=["若旺衰改判，須重新取向"]), power["moved"])

    side = [i for i in b.items if i["path"] in _SIDES[state]
            and (b.usable(i) if i["role"] in DYNAMIC else b.usable(i) or not b.was_usable(i))]
    counts = Counter(i["path"] for i in side)
    leaders = [k for k in _SIDES[state] if counts[k] and counts[k] == max(counts.values())]
    lead = leaders[0] if len(leaders) == 1 else None
    picks = _BALANCE[state, lead] if lead else _SIDES["weak" if state == "strong" else "strong"]
    basis = _STATE_ZH[state] + "、".join(CATEGORY[k] for k in leaders) + ("為重" if lead else "並重")
    heavy = [i for i in side if i["path"] in leaders]
    if heavy:
        evidence.append(f"{basis}，見於{b.spots(heavy)}")
    rivals = [i for i in b.items if i["part"] == "stem" and i["path"] not in _SIDES[state] and b.usable(i)]
    lack, passing, counter = [], [], []
    if natal.get("second_pass"):
        lack.append(("旺衰須經複判", "旺衰複判須另有佐證，改判即撤回"))
    if power["shift"]:
        passing.append((f"由{_STATE_ZH[natal['status']]}轉{_STATE_ZH[state]}只因歲運", "過此段即回到原局旺衰"))
    if len(leaders) != 1:
        lack.append(("偏重之處不止一類", "須先分清何者為主要偏重"))
    if rivals:
        counter.append(f"相反一方亦有透干得力，見{b.spots(rivals)}")
        lack.append(("相反一方亦有透干得力", "若相反一方的力量足以改變旺衰，本取向撤回"))
    elements = _ordered({rel[k] for k in picks})
    if all(b.function(e)[0] < 2 for e in elements):
        lack.append(("所取五行未見可用位置", "所取五行須有根氣或可用本氣"))
    return _done(_method("balance", "candidate", state, f"本期{basis}，扶抑取{_names(elements)}。", basis=basis,
                         candidates=elements, avoid={rel[k] for k in _SIDES[state]}, evidence=evidence,
                         counter=counter, conditions=["旺衰判斷須成立，否則撤回"]), power["moved"], lack,
                 passing=passing, cause=f"本期{basis}")


# --- 格局 ---------------------------------------------------------------------

def _relief(b, gods, target=None, pattern=None):
    """Best rooted star able to answer a break in this period."""
    ready = [r for r in b.stems(gods) if r != target and b.free(r, pattern)
             and (target is None or _reaches(r, target))]
    best = max(ready, key=lambda r: LEVELS.index(b.root_level[r]), default=None)
    return best, best and ("effective" if b.root_level[best] == "firm" else "limited")


def _regrade(b, row, pattern):
    """A natal star keeps its natal grade unless the period impairs or frees it."""
    if row["layer"] != "stem":
        return "open" if b.fresh[row["role"]] else row["grade"]
    if b.hit(row["role"], pattern):
        return "open"
    if row["grade"] == "open" and not _FIXED & set(row["limits"]) and b.healed(row["role"]):
        return "limited"
    return row["grade"]


def _case(b, c):
    """Judge one month candidate again. The month and its hidden stems never change."""
    god, ruling = c["god"], c["ruling"]
    seen = {b.god(r) for r in b.roles if r != "day"}
    element = c["evidence"][0]["positions"][0]["char"]
    natal_stars, stars = b.stems((god,), ROLES), b.stems((god,))
    supports = [g for g in c["support_gods"]
                if not (god in _OUTPUT and "七杀" in seen and g in _WEALTH)]
    rows, moved = [], []
    better = False

    def note(code, grade, before, text):
        nonlocal better
        rows.append((code, grade, text))
        if before is not None and _GRADES.index(grade) > _GRADES.index(before):
            better = True
            moved.append(text)
        elif before is None or grade != before:
            moved.append(text)

    targets = set()
    for x in ruling["breaks"]:
        code, before = x["code"], x["grade"]
        kept = [_regrade(b, r, god) for r in x["reliefs"]] + ["limited"] * bool(x["notes"])
        grade = max(kept, key=_GRADES.index, default="open")
        text = f"原局{_BREAK_ZH[code]}" + ("，救應受歲運所損" if _GRADES.index(grade) < _GRADES.index(before) else "")
        if code == "damage":
            at = x["positions"][0]["role"]
            targets.add(at)
            text = f"{b.name(at)}（{_t(b.god(at))}）為格局所忌" + ("，原有救應受歲運所損" if grade != before else "")
            if why := b.hit(at):
                grade, text = "effective", f"格局所忌的{why}"
        if grade != "effective" and x.get("relief_gods"):
            by, power = _relief(b, x["relief_gods"], at if code == "damage" else None, god)
            if by in DYNAMIC and _GRADES.index(power) > _GRADES.index(grade):
                grade, text = power, f"{b.name(by)}（{_t(b.god(by))}）為{_BREAK_ZH[code]}之救應"
        if code == "god_combined" and any(b.released(r, "stem") and b.free(r) for r in natal_stars):
            grade, text = "effective", "格神之合被歲運解開"
        if code == "month_frame" and any(e["kind"] in ("trine", "directional_frame")
                                         for e in b.released("month", "branch")):
            grade, text = "effective", "月令會局被歲運沖開"
        note(code, grade, before, text)
    # Stars that become a break only in this period.
    damages = _rule(god, seen)[1]
    for r in b.stems(damages):
        if r in targets or b.root_level[r] not in _USABLE or (r in ROLES and b.natal[r]["roots"]):
            continue
        star = f"{b.name(r)}（{_t(b.god(r))}）"
        by, power = _relief(b, damages[b.god(r)], r, god)
        if any(o != "day" and _near(r, o) for o in b.bound[r]):
            note("damage", "limited", None, f"{star}為格局所忌，但自身被合")
        elif by:
            note("damage", power, None, f"{star}為格局所忌，有{b.name(by)}（{_t(b.god(by))}）救應")
        else:
            note("damage", "open", None, f"{star}破格而未見救應")
    if b.fresh["month"]:
        note("month_clash", "limited", None, f"{b.name(b.fresh['month'][0], 'branch')}沖月令，月令不換而其氣受動")
    for e in b.events:
        if (e["scope"] == "dynamic" and e["kind"] in ("trine", "directional_frame") and "month.branch" in e["positions"]
                and e["state"] not in ("released", "blocked") and e["element"] != STEM_ELEMENT[element]):
            note("month_frame", "open" if e["state"] == "transformed" else "limited", None,
                 f"月令隨歲運會{ZH[e['element']]}局，格神之氣被牽動")
    if natal_stars and all(any(o in DYNAMIC for o in b.bound[r]) for r in natal_stars):
        note("god_combined", "limited", None, "格神被歲運合住")
    if god == "伤官" and b.pillars["day"]["stem_element"] == "metal" and b.stems(("正官",), b.extra):
        note("school_split", "limited", None, "歲運見官，金水傷官是否忌官各家不同")

    ready = [r for r in stars if b.root_level[r] in _USABLE]
    gaps = []
    if not stars:
        gaps.append("格神未透干")
    elif not ready:
        gaps.append("格神根氣不足")
    if {"unexposed", "weak_god"} & set(ruling["gaps"]) and not gaps:
        better = True
        moved.append(f"格神{ZH[STEM_ELEMENT[element]]}得{b.name(ready[0])}而透出有根")

    helpers = []
    for r in ruling["helper_audit"]:
        if r["god"] not in supports:
            continue
        grade = _regrade(b, r, god)
        where = _at(r["role"], "stem" if r["layer"] == "stem" else "branch")
        helpers.append((grade, f"{where}{r['char']}（{_t(r['god'])}）", STEM_ELEMENT[r["char"]]))
        if grade != r["grade"]:
            moved.append(f"相輔{helpers[-1][1]}因歲運{'失力' if grade == 'open' else '得力'}")
    had = any(r["grade"] != "open" and r["god"] in supports for r in ruling["helper_audit"])
    for r in b.extra:
        p = b.pillars[r]
        if p["ten_god"] in supports:
            grade = ("open" if not b.free(r, god) else
                     "effective" if b.root_level[r] == "firm" else "limited")
            helpers.append((grade, f"{_at(r, 'stem')}{p['stem']}（{_t(p['ten_god'])}）", p["stem_element"]))
            moved.append(f"相輔{helpers[-1][1]}{'透出而無力' if grade == 'open' else '透出可用'}")
        main = p["hidden"][0]
        if main["ten_god"] in supports and main["ten_god"] not in seen and not b.struck[r]:
            helpers.append(("limited", f"{_at(r, 'branch')}{p['branch']}（{_t(main['ten_god'])}）", main["element"]))
            moved.append(f"相輔{helpers[-1][1]}見於本氣")
    able = [h for h in helpers if h[0] != "open"]
    worst = min((g for _, g, _ in rows), key=_GRADES.index, default="effective")
    return dict(god=god, rows=rows, moved=moved, supports=supports, helpers=helpers, able=able, gaps=gaps,
                worst=worst, better=better or (bool(able) and not had),
                sound=worst == "effective" and not gaps and bool(able))


def _peer(b, rel, special, evidence):
    god = _t(special["god"])
    evidence = [f"月令屬{god}，不入八格，另取透干之神", *evidence]
    moved = [f"{b.name(r)}（{_t(b.god(r))}）透出，{'可用' if b.free(r) else '未能獨立作用'}" for r in b.extra]
    moved += [why for r in ROLES if r != "day" and (why := b.hit(r))]
    considered = ()

    def hold(reason, whys, condition):
        return _done(_method("pattern", "withheld", reason, f"{god}月取法暫緩，{whys[0]}。", evidence=evidence + moved,
                             counter=whys, conditions=[condition], considered=considered), moved)

    if not b.s["structure"]["peer_month"]:
        return hold("school_split", ["戊己日火月兼有印格與祿刃兩說"], "先定所依流派")
    codes = {i["code"]: i for i in special["counterevidence"]}
    if "month_clash" in codes:
        return hold("month_clash", ["原局月令逢沖"], "先核實月令沖後是否仍可用")
    if "month_frame" in codes and codes["month_frame"]["element"] != rel["peers"]:
        return hold("month_frame", ["原局月令入他行會局"], "先核實會局是否改變月令用事")
    if "month.branch" in b.turned:
        return hold("month_frame", ["月令隨歲運合化他行"], "過此段後以原月令重核")
    stars = []
    for r in b.roles:
        if r == "day":
            continue
        bound, checked = ([o for o in rows[r] if o != "day"] for rows in (b.bound, b.checked))
        stars.append(dict(role=r, stem=b.pillars[r]["stem"], god=b.god(r), path=TEN_GOD_CATEGORY[b.god(r)],
                          root_level=b.root_level[r], bound_by=bound, checked_by=checked,
                          usable=b.root_level[r] in _USABLE and not bound and not checked))
    route, listed, involved, problems = _strong_route(_Screen(stars), special["god"])
    considered = {rel[k] for k in listed}
    if problems:
        return hold("peer_route", [_PEER_PROBLEMS[p] for p in problems], "上述阻礙解除後才可取用")
    rivals = [c["god"] for c in b.s["pattern"]["candidates"] if c["god"] not in SPECIAL
              and c["basis"] != "main_unexposed" and TEN_GOD_CATEGORY[c["god"]] not in involved]
    if rivals:
        return hold("competing", [f"月令另透{_t('、'.join(rivals))}，取法不同"], "先定月令取用之神")
    basis = f"{god}月{_PEER_ROUTES[route]}"
    lack = []
    if b.fresh["month"]:
        lack.append(("月令被歲運沖動", "須核實月令沖後是否仍可用"))
    return _done(_method("pattern", "candidate", "peer_route", f"本期{basis}，格局取{_names(_ordered(considered))}。",
                         basis=basis, candidates=considered, avoid=[rel["peers"]],
                         evidence=[*evidence, "所需透干有根，未見此路列明的阻礙", *moved],
                         conditions=["所取透干須保持有根，且不被合制"]), moved, lack)


def _pattern(b, rel):
    pattern, outside = b.s["pattern"], b.s["exceptional"]["status"]
    choices, decision = pattern["candidates"], pattern["decision"]
    ordinary = [c for c in choices if c["god"] not in SPECIAL]
    evidence = []
    for c in ordinary:
        qi = c["evidence"][0]["positions"][0]
        where = "、".join(_at(r, "stem") for r in b.roles if r != "day" and b.pillars[r]["stem"] == qi["char"])
        evidence.append(f"月支{qi['branch']}藏{qi['char']}為{_t(c['god'])}，{'透於' + where if where else '未透干'}")
    if outside == "candidate":
        return _done(_method("pattern", "withheld", "exceptional", "格局暫緩，外格候選成立待核。", evidence=evidence,
                             counter=["外格候選成立待核，不套用普通格"], conditions=["先確認或排除外格"]))
    if special := next((c for c in choices if c["god"] in SPECIAL), None):
        return _peer(b, rel, special, evidence)

    cases = [_case(b, c) for c in ordinary]
    settled = decision["status"] in ("single", "preferred")
    if settled:
        case = next(c for c in cases if c["god"] == decision["god"])
    else:
        # The period may complete one natal candidate. It never introduces a new month god.
        sound = [c for c in cases if c["sound"]]
        case = sound[0] if len(sound) == 1 and sound[0]["better"] else None
    if case is None:
        why = next((_PATTERN_HOLD[r] for r in decision["reasons"] if r in _PATTERN_HOLD), "月令之格未定")
        moved = _unique(x for c in cases for x in c["moved"])
        return _done(_method(
            "pattern", "withheld", "pattern_open", f"格局暫緩，原局{why}，歲運亦未使其中一格獨成。",
            evidence=evidence + moved, counter=_unique([why, *(f"{_t(c['god'])}格，{t}" for c in cases
                                                              for _, g, t in c["rows"] if g != "effective")]),
            considered={rel[TEN_GOD_CATEGORY[g]] for c in cases for g in c["supports"]},
            conditions=["先定一格並解決其破"]), moved)

    name = _t(case["god"]) + "格"
    directions = {rel[TEN_GOD_CATEGORY[g]] for g in case["supports"]}
    moved = case["moved"]
    faults = [t for _, g, t in case["rows"] if g != "effective"]
    evidence += moved

    def hold(reason, why, condition):
        return _done(_method("pattern", "withheld", reason, f"格局暫緩，{why}。", evidence=evidence,
                             counter=_unique([why, *faults, *case["gaps"]]), conditions=[condition],
                             considered=directions), moved)

    if case["worst"] == "open":
        why = next(t for _, g, t in case["rows"] if g == "open")
        return hold("period_break", f"{name}本期受破，{why}", "所見之破須得有力救應，或待此段過後重核")
    if not case["supports"]:
        return hold("control_route", f"{name}見七殺，食傷制殺須另核，不沿用生財取法", "先核實食傷能否制殺")
    if not case["able"]:
        return hold("helper_absent", f"{name}相輔之神本期未見可用位置", "須有根且不受制的相輔之神")
    evidence.append(f"取{name}，相輔見於{'、'.join(h[1] for h in case['able'])}")
    lack, passing = [], []
    if not settled:
        passing.append(("因歲運才得成立", "過此段即回到原局未定之格"))
    if case["worst"] == "limited":
        lack.append(("之破未全解", "格局所見之破須得有力救應"))
    if case["gaps"]:
        lack.append(("格神未透或根弱", "格神須另證有力，否則格局只作參考"))
    if not any(h[0] == "effective" for h in case["able"]):
        lack.append(("相輔力量或位置受限", "相輔之神須證實有根、不受制且位置可及"))
    # Another month stem reaching the surface is the classical ground for a changed pattern.
    for q in b.s["structure"]["month_qi"]:
        shown = [r for r in b.extra if b.pillars[r]["stem"] == q["stem"]]
        if shown and q["ten_god"] != case["god"] and not q["exposed_at"]:
            faults.append(f"月令所藏{q['stem']}（{_t(q['ten_god'])}）透於{_ROLE[shown[0]]}，有變格之說")
            lack.append(("另有月令藏干於歲運透出", "若依變格論，須另定取用"))
    avoid = [rel[_PATTERN_AVOID[case["god"]]]]
    if case["god"] == "伤官" and rel["peers"] == "metal":
        avoid = []
        faults.append("金水傷官是否忌官，各家取法不同，未列禁忌")
    faults += [f"相輔{h[1]}受損而不取" for h in case["helpers"] if h[0] == "open"]
    elements = _ordered({h[2] for h in case["able"]})
    return _done(_method("pattern", "candidate", "ordinary", f"本期{name}以相輔成格，取{_names(elements)}。",
                         basis=name + "求相輔", candidates=elements, avoid=avoid, evidence=evidence,
                         counter=_unique([*faults, *case["gaps"]]),
                         conditions=[f"{name}須成立，改取他格即撤回"]), moved, lack, passing=passing,
                 cause=next((x for x in moved if x.startswith("相輔") and not x.endswith("無力")), "") if settled else "")


# --- 調候 ---------------------------------------------------------------------

def _weather(b, month):
    """Natal month and all branches present. Same thresholds as the natal check."""
    counts = Counter(p[k] for p in b.pillars.values() for k in ("stem_element", "branch_element"))
    branches = [p["branch"] for p in b.pillars.values()]
    dry, damp = sum(x in "巳午未戌" for x in branches), sum(x in "亥子丑辰" for x in branches)
    found = []
    if month in "亥子丑" or (month == "寅" and counts["water"] >= 3):
        found.append("cold")
    elif month in "巳午未" or (month == "申" and counts["fire"] >= 3):
        found.append("heat")
    if dry >= 2 and dry > damp and counts["fire"] >= 2:
        found.append("dry")
    if damp >= 2 and damp > dry and counts["water"] >= 2:
        found.append("damp")
    return counts, found


def _thermal(b, need):
    """Can the needed element work once the period is present?"""
    def grounded(e):
        return [r for r in b.roles if b.pillars[r]["branch_element"] == e and not b.struck[r]
                and f"{r}.branch" not in b.turned]

    def held(r):
        return bool(b.checked[r]) or any(_near(r, o) for o in b.bound[r])

    def rooted(r):
        return b.effective[r] in _USABLE and not held(r) and f"{r}.stem" not in b.turned

    stems = [r for r in b.roles if r != "day" and b.pillars[r]["stem_element"] == need]
    if grounded(need) or any(map(rooted, stems)):
        return "met"
    if any(r != "day" and CONTROLS[b.pillars[r]["stem_element"]] == need and rooted(r) for r in b.roles) or (
            stems and all(map(held, stems))):
        return "blocked"
    source = next(e for e in GENERATES if GENERATES[e] == need)
    if not stems:
        return "unmet"
    return "supplied" if grounded(source) or any(
        b.pillars[r]["stem_element"] == source and rooted(r) for r in b.roles) else "unsupported"


def _climate(b):
    climate = b.s["climate"]
    shortlist = [c["element"] for c in climate["checks"]]
    head = f"{climate['day']}日生於{climate['month']}月，歲運不替換月令"
    if climate["status"] != "assessed":
        return _done(_method("climate", "withheld", "phase", "調候暫緩，節氣前後取法不同而分段未明。", evidence=[head],
                             counter=["節氣前後的調候次序不同"], considered=shortlist,
                             conditions=["先核實出生在該節氣之前或之後"]))
    counts, weather = _weather(b, climate["month"])
    before = [k for k in climate["conditions"] if k in _CONDITIONS]
    needs = list(dict.fromkeys("fire" if k in ("cold", "damp") else "water" for k in weather))
    moved = [f"{b.name(r, part)}{'增水' if e == 'water' else '增火'}" for r in b.extra for part in ("stem", "branch")
             if (e := b.pillars[r][part + "_element"]) in ("water", "fire")]
    causes = []
    added, gone = [k for k in weather if k not in before], [k for k in before if k not in weather]
    if added:
        causes.append("歲運使全局轉偏" + "、".join(_CONDITIONS[k] for k in added))
    if gone:
        causes.append("歲運使原局之" + "、".join(_CONDITIONS[k] for k in gone) + "不再成偏")
    moved = causes + moved
    evidence = [head]
    if not needs:
        return _done(_method("climate", "neutral", "mild", "本期寒熱燥濕未偏，調候不單獨指定方向。", considered=shortlist,
                             evidence=evidence + moved, conditions=["調候表只供查核，不能單憑缺干取用"]), moved)
    words = "、".join(_CONDITIONS[k] for k in weather)
    evidence += [f"月令與各支合看偏{words}", *moved]

    def hold(reason, why, condition):
        return _done(_method("climate", "withheld", reason, f"調候暫緩，{why}。", evidence=evidence,
                             counter=[why], conditions=[condition], considered=needs), moved)

    if len(needs) > 1:
        return hold("mixed", "寒暖與燥濕所需五行相反", "先分清寒熱與燥濕孰急")
    need, = needs
    excess = "water" if need == "fire" else "fire"
    if counts[need] >= 3 and counts[need] > counts[excess]:
        return _done(_method("climate", "neutral", "already_met", f"本期{ZH[need]}已多於{ZH[excess]}，調候不再增取。",
                             evidence=[*evidence, f"明見{ZH[need]} {counts[need]} 處、{ZH[excess]} {counts[excess]} 處"],
                             considered=needs, conditions=["若其中多數位置無力，須重核寒熱"]), moved)
    if need not in shortlist and shortlist[0] == excess:
        return hold("table_conflict", f"寒熱需{ZH[need]}，調候表卻先查{ZH[excess]}", "先定以寒熱或日干月令表為準")
    pair = {"cold", "damp"} if need == "fire" else {"heat", "dry"}
    acute = pair <= set(weather) and counts[excess] >= 3
    natal = climate.get("thermal")
    state = _thermal(b, need)
    if acute:
        if natal and natal["state"] != state:
            causes.append(f"歲運使{ZH[need]}{'得可用位置' if state == 'met' else '之作用改變'}")
            evidence.append(causes[-1])
        if state in ("blocked", "unsupported"):
            return hold("thermal_" + state, _THERMAL[state], f"先解除牽制或補足生源，{ZH[need]}才可調候")
    level, places = b.function(need)
    evidence.append(f"{ZH[need]}見於{'、'.join(places)}" if places else f"原局與歲運均未見{ZH[need]}")
    counter, lack, passing = [], [], []
    if level < 2:
        counter.append(f"{ZH[need]}本期未見可用位置，需求不等於已有作用")
    if need not in shortlist:
        counter.append(f"調候表未列{ZH[need]}，只由寒熱條件支持")
    avoid = [excess]
    if excess in shortlist:
        avoid = []
        counter.append(f"調候表亦查{ZH[excess]}，因此不列為禁忌")
    if not acute:
        lack.append(("寒熱未至急迫", "寒熱燥濕須證實足以主導全局，否則調候只作參考"))
    elif state != "met":
        lack.append(("所需五行尚未得力", "調候所需須有根氣或持續生源"))
    if acute and not natal:
        passing.append(("急迫之勢只因歲運", "過此段即回到原局寒熱"))
    basis = f"{climate['month']}月合歲運偏{words}"
    out = _done(_method("climate", "candidate", "season", f"{basis}，調候取{ZH[need]}。", basis=basis,
                        candidates=[need], avoid=avoid, evidence=evidence, counter=counter,
                        conditions=[f"{ZH[need]}須有根氣或生源，並能到達失衡處"]), moved, lack,
                passing=passing, cause="，".join(causes) or basis)
    out["_urgent"] = acute and state != "met"
    return out


# --- 病藥 ---------------------------------------------------------------------

def _acts(b, actor, targets):
    """Grade one medicine position by its own footing and its reach to the disease."""
    role, limits = actor["role"], []
    if f"{role}.{actor['part']}" in b.turned:
        limits.append("合化他行")
    if actor["part"] == "branch":
        if b.struck[role]:
            limits.append("逢沖")
    else:
        if b.root_level[role] not in _USABLE:
            limits.append("根弱或無根")
        if b.checked[role]:
            limits.append("受剋制")
        if any(o != "day" and _near(role, o) for o in b.bound[role]):
            limits.append("被合")
    near = [t for t in targets if _reaches(role, t["role"])]
    if not near:
        limits.append("與病處遙隔")
    if limits:
        return "open", limits
    partial = (["僅據支中本氣"] if actor["part"] == "branch" else
               ["根氣有限"] if b.root_level[role] == "limited" else [])
    if len(near) < len(targets):
        partial.append("只能制到部分位置")
    return ("limited" if partial else "effective"), partial


def _remedy(b, rel):
    natal_items = [i for i in b.items if i["role"] in ROLES]
    # A natal position newly disabled no longer adds to a concentration.
    live = [i for i in b.items if (b.usable(i) if i["role"] in DYNAMIC else b.usable(i) or not b.was_usable(i))]
    was, now = (Counter(i["element"] for i in x) for x in (natal_items, live))
    month = b.pillars["month"]["branch_element"]
    top = max(was.values())
    natal_sick = [e for e in ELEMENTS if was[e] == top and (top >= 4 or (top == 3 and e == month))]
    if top == 3 and list(was.values()).count(3) > 1 and natal_sick:
        natal_sick = [e for e in ELEMENTS if was[e] == 3]
    # Each added pillar raises the bar by one position.
    bar = 4 + len(b.extra)
    fresh = [e for e in ELEMENTS if b.extra and e not in natal_sick and (
        now[e] >= bar or (now[e] == bar - 1 and e == month))]
    sick = [e for e in natal_sick if now[e] >= 3] + fresh
    moved = [f"{b.spot(i)}{'加入' if b.usable(i) else '見而無力，不計入'}{ZH[i['element']]}勢"
             for i in b.items if i["role"] in DYNAMIC]
    moved += [f"{b.spot(i)}被歲運牽動，{ZH[i['element']]}勢減一處" for i in natal_items if i not in live]
    evidence = ["日干以外明見可計之處，" + "、".join(f"{ZH[e]} {now[e]}" for e in ELEMENTS if now[e]), *moved]
    if not sick:
        why = f"{_names(natal_sick)}勢因沖合而散" if natal_sick else "未見一行集中成病"
        return _done(_method("remedy", "neutral", "no_concentration", f"本期{why}，病藥不指定方向。", evidence=evidence,
                             conditions=["格局成破所需救應另見格局一法"]), moved)
    leaders = [e for e in sick if now[e] == max(now[x] for x in sick)]
    if len(leaders) > 1:
        names = _names(_ordered(leaders))
        return _done(_method("remedy", "withheld", "tied", f"病藥暫緩，{names}並重，未能定何者為病。", evidence=evidence,
                             counter=[f"{names}處數相同"], conditions=["先分清何者為患"]), moved)
    disease, = leaders
    medicine = next(e for e in ELEMENTS if CONTROLS[e] == disease)
    feeder = next(e for e in ELEMENTS if GENERATES[e] == disease)
    targets = [i for i in live if i["element"] == disease]
    basis = f"{ZH[disease]}（{CATEGORY[next(k for k in rel if rel[k] == disease)]}）集中為病"
    evidence.append(f"{basis}，見於{b.spots(targets)}")
    counter = [f"{b.spot(i)}又生病處" for i in live if i["role"] in DYNAMIC and i["element"] == feeder]
    counter += [f"{b.spot(i)}更增病勢" for i in targets if i["role"] in DYNAMIC]

    def hold(reason, why, condition):
        return _done(_method("remedy", "withheld", reason, f"病藥暫緩，{why}。", evidence=evidence,
                             counter=[why, *counter], conditions=[condition], considered=[medicine]), moved)

    if b.s["exceptional"]["status"] == "candidate":
        return hold("exceptional", "外格候選可能以順勢為用，不宜先去其旺神", "先確認或排除外格")
    actors = [(i, *_acts(b, i, targets)) for i in b.items if i["element"] == medicine]
    if not actors:
        return hold("medicine_absent", f"{basis}，原局與歲運明處均未見{ZH[medicine]}為藥",
                    f"須有根的{ZH[medicine]}能制到病處")
    counter += [f"{b.spot(i)}{'、'.join(limits)}" for i, _, limits in actors if limits]
    able = [(i, g) for i, g, _ in actors if g != "open"]
    if not able:
        return hold("medicine_blocked", f"{basis}，{ZH[medicine]}雖見而無力制病", "先解除藥神所受牽制")
    evidence.append(f"{ZH[medicine]}剋{ZH[disease]}，可用位置為{b.spots(i for i, _ in able)}")
    lack, passing = [], []
    if all(g != "effective" for _, g in able):
        lack.append(("藥力或位置受限", "藥神須證實有力並能到病處"))
    if now[disease] < 4:
        lack.append(("病勢僅三處，未至極重", "若病勢不足以主導全局，病藥退為參考"))
    if disease in fresh:
        passing.append(("病勢只因歲運而起", "過此段即回到原局病藥"))
    return _done(_method("remedy", "candidate", "concentration", f"本期{basis}，病藥取{ZH[medicine]}。", basis=basis,
                         candidates=[medicine], avoid=[disease, feeder], evidence=evidence, counter=counter,
                         conditions=[f"{ZH[disease]}確屬為患，並非格局所需"]), moved, lack, passing=passing,
                 cause=f"歲運使{basis}" if disease in fresh else f"歲運帶來{ZH[medicine]}為藥"
                 if any(i["role"] in DYNAMIC for i, _ in able) else basis)


def _done(method, moved=(), lack=(), *, passing=(), cause=""):
    """Attach working notes for the ruling. `_public` turns them into public fields.

    `passing` lists premises that hold only while this period lasts. They limit
    a method like any other shortfall, but do not make its case thin.
    """
    return dict(method, _moved=_unique(moved), _lack=[*passing, *lack], _thin=bool(lack),
                _urgent=False, _cause=cause)


# --- Ruling -------------------------------------------------------------------

def _read(b, rel):
    power = _strength(b)
    return [_balance(b, rel, power), _pattern(b, rel), _climate(b), _remedy(b, rel)], power


def _pick(lead, kept, active, b):
    """Narrow the leading method's own directions by the others and by actual footing."""
    pool = list(lead["candidates"])
    levels = {e: b.function(e)[0] for e in pool}
    rules = [set(m["candidates"]) - set(m["avoid"]) for m in active if m is not lead and m["id"] in kept]
    rules += [set(ELEMENTS) - set(m["avoid"]) for m in active if m is not lead]
    for keep in rules:
        pool = [e for e in pool if e in keep] or pool
    best = max(levels[e] for e in pool)
    return [e for e in pool if levels[e] == best] if best >= 2 else pool


def _rule_period(methods, power, b, rel, cautions, natal):
    """Return (status, reason, lead, elements, summary, counter, conditions, verdicts, conflicts)."""
    active = [m for m in methods if m["status"] == "candidate"]
    quiet = {m["id"]: m["status"] for m in methods if m not in active}
    outside = b.s["exceptional"]
    if outside["status"] == "candidate":
        return ("deferred", "exceptional", None, [], "本期暫緩裁決，原局外格候選成立待核，四種普通取法的前提未定。",
                ["原局外格候選成立待核"], ["先確認或排除外格，歲運不能代為定案"],
                {m["id"]: "withheld" for m in methods}, [])
    if not active:
        return ("deferred", "no_direction", None, [], "本期暫緩裁決，四法均未提出成立的方向。",
                [c for m in methods for c in m["counter"]], [c for m in methods for c in m["conditions"]], quiet, [])
    drains = {rel[k] for k in ("output", "wealth", "authority")}
    natal_strength = b.s["strength"]
    unsettled = (power["status"] == "review" or power["open"]
                 or (len(natal_strength["roots"]) == 1 and natal_strength["root_clashes"]))
    bears = None if unsettled else power["status"] != "weak" or b.effective["day"] in _USABLE
    x = dict(grades={m["id"]: "limited" if m["_lack"] else "full" for m in active}, bears=bears, drains=drains,
             surfeit=power["status"] == "strong" and power["score"] >= 10, urgent=any(m["_urgent"] for m in active))
    rows = _clashes(active, x)
    kept, dropped = _settle([m["id"] for m in active], rows)
    verdicts = {**quiet, **{m["id"]: "compatible" if m["id"] in kept else "yielded" if m["id"] in dropped
                            else "disputed" for m in active}}
    if not kept:
        names = "、".join(m["name"] for m in active)
        return ("deferred", "open_conflict", None, [], f"本期暫緩裁決，{names}取向相衝，現有歲運證據分不出先後。",
                [f"{METHODS[r['left']]}對{METHODS[r['right']]}，{r['reason']}" for r in rows],
                [*(f"{m['name']}要先行，{c}" for m in active for _, c in m["_lack"]),
                 "須補充獨立證據分出先後，不能以多數代替"], verdicts, rows)
    lead = min((m for m in active if m["id"] in kept), key=lambda m: (
        not m["_urgent"], x["grades"][m["id"]] != "full", _SPECIFIC.index(m["id"])))
    pool = _pick(lead, kept, active, b)
    levels = {e: b.function(e)[0] for e in pool}
    if lead["id"] == "climate" and not lead["_urgent"] and max(levels.values()) < 2:
        why = f"只有調候提出{_names(pool)}，但本期無可用位置，亦未至急迫"
        return ("deferred", "thin_basis", None, [], f"本期暫緩裁決，{why}。", [why, *lead["counter"]],
                lead["conditions"], {**verdicts, "climate": "disputed"}, rows)

    if natal["elements"] and not set(pool) & set(natal["elements"]) and (
            (lead["_thin"] and not lead["_urgent"]) or max(levels.values()) < 2):
        # Unsettling the natal answer is easier than replacing it.
        why = (lead["name"] + lead["_lack"][-1][0]) if lead["_thin"] else f"{_names(pool)}本期未見可用位置"
        return ("deferred", "thin_turn", None, [], f"本期暫緩裁決，{lead['name']}改取{_names(pool)}而{why}，不足以翻案。",
                [why, *lead["counter"]], [*(c for _, c in lead["_lack"]), *lead["conditions"]],
                {**verdicts, lead["id"]: "disputed"}, rows)

    caps = [(why, condition) for _, why, condition in cautions]
    caps += [(lead["name"] + why, condition) for why, condition in lead["_lack"]]
    if len(pool) > 1:
        caps.append((f"{_names(pool)}仍分不出先後", f"須再有根氣或作用證據，才可在{_names(pool)}中定一"))
    caps += [(f"{ZH[e]}在本期仍無可用位置，需求不等於作用", f"{ZH[e]}須有根氣或生源才可論作用")
             for e in pool if levels[e] < 2]
    if outside["status"] == "review":
        caps.append(("原局另有外格線索尚未排除", "若外格成立，本裁決撤回"))
    if bears is None:
        caps.append(("日主旺衰未定，能否承受所取之神未明", "旺衰確定後須重核"))
    elif not bears and set(pool) & drains:
        caps.append((f"日主弱而無可用之根，取{_names([e for e in pool if e in drains])}恐不能任", "須先核實日主能否承受"))
    if b.fresh["month"]:
        caps.append(("歲運沖動月令", "月令仍以原局為準，但其力須另行核實"))
    now = Counter(i["element"] for i in b.items if b.usable(i))
    heavy = [e for e in ELEMENTS if now[e] >= 4 + len(b.extra) and any(GENERATES[p] == e for p in pool)]
    if heavy:
        caps.append((f"所取五行會生助本期已集中的{_names(heavy)}", f"須先核實{_names(heavy)}是否為患"))
    for m in methods:
        if m["status"] == "withheld" and m["considered"] and not set(m["considered"]) & set(pool):
            caps.append((f"{m['name']}未決，曾查{_names(m['considered'])}，與所取不同",
                         f"若{m['name']}其後成立，須重新裁決"))
        elif m["id"] == "climate" and m["status"] == "withheld":
            caps.append((m["counter"][0], m["conditions"][0]))
    for m in active:
        if m is lead:
            continue
        if m["id"] in dropped and x["grades"][m["id"]] == "full":
            caps.append((f"{m['name']}前提亦齊備，仍主{_names(m['candidates'])}",
                         f"若{lead['name']}前提動搖，須回看{m['name']}"))
        if refused := [e for e in pool if e in m["avoid"]]:
            caps.append((f"{m['name']}因{m['basis']}忌{_names(refused)}", f"須核實{m['name']}所忌在本期是否成立"))
    if not natal["elements"]:
        caps.append(("原局本屬暫緩，只因本期歲運才有方向", "過此段即回到原局的暫緩狀態"))
    elif not set(pool) & set(natal["elements"]):
        caps.append((f"與原局裁決取{_names(natal['elements'])}不同", "只限本期，過此段即回到原局裁決"))
    verdicts[lead["id"]] = "adopted"
    status = "conditional" if caps else "preferred"
    text = f"取{_names(pool)}，因{lead['basis']}"
    summary = (f"本期優先採{lead['name']}，{text}且前提齊備。" if status == "preferred" else
               f"本期有條件採{lead['name']}，{text}，但{caps[0][0]}。")
    beaten = [f"{m['name']}取{_names(m['candidates'])}，本期未採用但保留" for m in active if m["id"] in dropped]
    return (status, "premises_open" if caps else "premises_met", lead["id"], pool, summary,
            [*(c[0] for c in caps), *lead["counter"], *beaten], [*(c[1] for c in caps), *lead["conditions"]],
            verdicts, rows)


# --- Comparison with the natal reading ----------------------------------------

def _direction(status, elements):
    return f"取{_names(elements)}" if elements else {"neutral": "不指定方向"}.get(status, "暫緩")


def _compare(m, natal):
    """State what this method said natally, what it says now and what moved it."""
    old = "neutral" if natal["verdict"] == "neutral" else "withheld" if natal["verdict"] == "withheld" else "candidate"
    before = natal["elements"] if old == "candidate" else []
    after = m["candidates"]
    same = (old, before) == (m["status"], after)
    change = ("same" if same else "opened" if after and not before else "closed" if before and not after else
              "shifted" if before != after else "restated")
    first = m["_moved"][0] if m["_moved"] else ""
    if change in ("closed", "restated"):
        lead, _, rest = m["summary"].rstrip("。").partition("，")
        cause = rest if m["status"] == "withheld" else lead.removeprefix("本期")
    else:
        cause = first if same else m["_cause"] or first
    if same:
        note = f"{m['name']}本期仍{_direction(old, before)}" + (f"，歲運所動為{cause}" if cause else "，歲運未動其前提")
    else:
        note = (f"{m['name']}原局{_direction(old, before)}，本期{_direction(m['status'], after)}"
                + (f"，因{cause.removeprefix('因')}" if cause else ""))
    return dict(status=old, candidates=list(before)), change, _sentence(note)


def _turn(natal, method, elements):
    if not elements:
        return "suspended" if natal["elements"] else "both_open"
    if not natal["elements"]:
        return "opened"
    if not set(elements) & set(natal["elements"]):
        return "overturned"
    if method != natal["method"]:
        return "method_changed"
    return "kept" if elements == natal["elements"] else "adjusted"


def _turn_line(turn, natal, method, elements):
    before = f"{METHODS[natal['method']]}取{_names(natal['elements'])}" if natal["elements"] else "暫緩"
    after = f"{METHODS[method]}取{_names(elements)}" if elements else "暫緩"
    return {"suspended": f"原局裁決為{before}，本期暫緩，但原局裁決不因此撤銷",
            "both_open": "原局與本期均暫緩，歲運未能解開分歧",
            "opened": f"原局裁決暫緩，本期方向為{after}",
            "overturned": f"本期翻案，由原局{before}改為{after}",
            "method_changed": f"先行方法改變，由原局{before}改為{after}",
            "adjusted": f"沿用原局方法，由{before}調整為{after}",
            "kept": f"沿用原局裁決，仍為{after}"}[turn] + "。"


def _public(m, natal, verdict):
    previous, change, note = _compare(m, natal)
    keep = {k: v for k, v in m.items() if not k.startswith("_")}
    for key in ("evidence", "counter", "conditions"):
        keep[key] = [_sentence(x) for x in _unique(m[key])]
    keep["conditions"] += [_sentence(c) for _, c in m["_lack"] if _sentence(c) not in keep["conditions"]]
    keep["counter"] += [_sentence(m["name"] + w) for w, _ in m["_lack"]]
    grade = None if m["status"] != "candidate" else "limited" if m["_lack"] else "full"
    return dict(keep, grade=grade, verdict=verdict, natal=previous, change=change, difference=note)


def _select(chart, decade_index, annual_index):
    cycles = chart["luck"]["da_yun"]
    if type(decade_index) is not int or not 0 <= decade_index < len(cycles):
        raise ValueError("Invalid decade")
    cycle = cycles[decade_index]
    selected = {"decade": cycle}
    if annual_index is not None:
        if type(annual_index) is not int or not 0 <= annual_index < len(cycle["liu_nian"]):
            raise ValueError("Invalid annual period")
        selected["annual"] = cycle["liu_nian"][annual_index]
    return selected


def _reuse(period, chart, extra, columns, span):
    """Take the combination review from `analyze_period`, never its decision."""
    if (period.get("columns"), period.get("start"), period.get("end")) != (
            columns, span["start_date"], span["end_date"]):
        raise ValueError("period does not match this chart and segment")
    transform = period.get("transform")
    if not transform or transform["status"] != "assessed":
        return None
    pillars = {**chart["pillars"], **extra}
    for e in transform["events"]:
        for position, char in zip(e["positions"], e["chars"], strict=True):
            role, layer = position.split(".")
            if role not in pillars or pillars[role][layer] != char:
                raise ValueError("period does not match this chart and segment")
    return transform


def analyze_period_schools(chart, core, decade_index, annual_index=None, *, period=None):
    """Read one decade or clipped annual segment with four schools. JSON-safe, inputs untouched.

    `period` is an optional `analyze_period` result for the same segment, reused
    for its combination review only. ValueError means an invalid segment, or a
    `core` or `period` belonging to another chart or segment.
    """
    selected = _select(chart, decade_index, annual_index)
    span = selected.get("annual", selected["decade"])
    columns = {k: v["ganzhi"] for k, v in selected.items()}
    extra = {k: derive_column(g, chart["day_master"]["stem"], k) for k, g in columns.items()}
    transform = _reuse(period, chart, extra, columns, span) if period is not None else None
    s = _stages(chart, core)
    ruled = arbitrate(chart, core)
    natal = {k: ruled[k] for k in ("status", "method", "elements", "summary")}
    natal["engine_primary"] = ruled["engine"]["primary"]
    result = dict(start=span["start_date"], end=span["end_date"], columns=columns, natal=natal)
    before = {a["id"]: a for a in ruled["assessments"]}

    holds, cautions = _clock_premises(chart, s["structure"])
    if holds:
        whys, fixes = [h[1] for h in holds], [h[2] for h in holds]
        methods = [_done(_method(k, "withheld", holds[0][0], f"{name}暫緩，{whys[0]}。", counter=whys, conditions=fixes))
                   for k, name in METHODS.items()]
        return dict(status="deferred", method=None, elements=[], summary=f"本期暫緩裁決，{whys[0]}。",
                    methods=[_public(m, before[m["id"]], "withheld") for m in methods],
                    changes=["出生時刻前提未定，不能比較原局與歲運。"], counter=[_sentence(x) for x in whys],
                    conditions=[_sentence(x) for x in (*fixes, "前提確認後須重新排盤與起運")],
                    reason=holds[0][0], turn="both_open", evidence=[], conflicts=[], **result)

    natal_transform = (core or {}).get("transform") or analyze_transform(chart, s["structure"])
    b = _Board(chart, s, extra, transform or analyze_transform(chart, s["structure"], extra=extra), natal_transform)
    rel = _relations(chart["day_master"]["element"])
    methods, power = _read(b, rel)
    status, reason, lead, elements, summary, counter, conditions, verdicts, conflicts = _rule_period(
        methods, power, b, rel, cautions, natal)
    if status == "deferred":
        counter = [*counter, *(c[1] for c in cautions)]
        conditions = [*conditions, *(c[2] for c in cautions)]
    days = (date.fromisoformat(span["end_date"]) - date.fromisoformat(span["start_date"])).days
    conditions = [*conditions, f"只適用於 {span['start_date']} 起至 {span['end_date']} 前，交接當日不逐時判斷"]
    if annual_index is None:
        conditions.append("此為整步大運，逐年須再加流年重核")
    elif span.get("partial"):
        conditions.append(f"此流年被交運切開，本段只有 {days} 日，另一段須用所屬大運重算")
    public = [_public(m, before[m["id"]], verdicts[m["id"]]) for m in methods]
    turn = _turn(natal, lead, elements)
    changes = [_turn_line(turn, natal, lead, elements), *(m["difference"] for m in public)]
    return dict(status=status, method=lead, elements=_ordered(elements), summary=summary, methods=public,
                changes=changes, counter=[_sentence(x) for x in _unique(counter)],
                conditions=[_sentence(x) for x in _unique(conditions)], reason=reason, turn=turn,
                evidence=[_sentence(x) for x in b.facts()], conflicts=conflicts, **result)
