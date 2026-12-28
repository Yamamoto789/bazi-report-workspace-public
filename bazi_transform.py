"""Arbitrate stem and branch combinations from actual positions.

Works on the natal chart alone, or with decade and annual pillars laid over it.
Transformation is a strict project rule, never implied by a pairing. Every
event keeps the evidence that settled it. Inputs are never modified.
"""
from itertools import combinations, product

from bazi_command import PHASES
from bazi_engine import (_BRANCH_CLASH, _BRANCH_SIX_COMBINE, _MEETINGS, _STEM_COMBINE,
                         _TRINES, BRANCH_ELEMENT, CONTROLS, GAN, GENERATES,
                         HIDDEN_STEMS, STEM_ELEMENT)
from bazi_forces import ROLES

METHOD = "transform-v1"
DYNAMIC = ("decade", "annual")
COLUMNS = ROLES + DYNAMIC
STATES = ("transformed", "bound", "combined", "contested", "released", "blocked", "pending")
_ZH = dict(zip(GENERATES, "木火土金水"))
_ELEMENT = {zh: e for e, zh in _ZH.items()}
_COLUMN_ZH = dict(zip(COLUMNS, ("年", "月", "日", "时", "大运", "流年")))
_KINDS = {
    "stem_combination": ("天干五合", "stem combination"),
    "directional_frame": ("三会", "directional frame"),
    "trine": ("三合", "trine"),
    "six_combination": ("地支六合", "six combination"),
    "half_trine": ("半合", "half trine"),
}
_STATE_LABELS = {
    "transformed": ("合化条件齐备（本项目规则）", "transformation qualified under the project rule"),
    "bound": ("合绊，不论化", "bound, not transformed"),
    "combined": ("相合，不论化", "combined, not transformed"),
    "contested": ("争合或牵制，未定", "contested, unresolved"),
    "released": ("合被冲克解开", "combination released"),
    "blocked": ("合不成立", "combination not effective"),
    "pending": ("司令未定，待核", "pending the commanding stem"),
}
_REASONS = {
    "adjacent": ("位置相接", "adjacent positions"),
    "separated": ("隔位不接", "positions not adjacent"),
    "day_master": ("日主参与，不作合绊", "involves the day master, so not a binding"),
    "half_frame": ("只见半局", "only half of the frame"),
    "superseded": ("让位于更高次序的会合", "yields to a higher-ranking combination"),
    "higher_contested": ("更高次序的会合本身未定", "a higher-ranking combination is itself contested"),
    "rival": ("另有邻位争合", "an adjacent rival competes for the pair"),
    "distant_rival": ("隔位另有同类干支", "a distant duplicate of a paired member"),
    "struck": ("邻位冲克合中之字", "an adjacent clash or control strikes a member"),
    "striker_engaged": ("冲克者自身亦被合住", "the striking member is itself in a combination"),
    "side_clash": ("冲及合局，未尽解", "clashed without full release"),
    "distant_clash": ("隔位相冲", "distant clash"),
    "interference": ("合干受有根邻干克制", "rooted adjacent control on a paired stem"),
    "season_met": ("月令本气即化神", "the month carries the target element"),
    "season_unmet": ("月令本气非化神", "the month does not carry the target element"),
    "command_opposes": ("司令之干克化神", "the commanding stem controls the target"),
    "command_unknown": ("司令未明，可能克化神", "the commanding stem is unknown and may control the target"),
    "month_clashed": ("月令逢邻冲", "the month branch is clashed"),
    "month_drawn": ("月令被会局牵向他行", "a full frame draws the month toward another element"),
    "retained_root": ("合干自有根气", "a paired stem keeps its own root"),
    "opposition": ("局中另有克化神者", "another member controls the target"),
    "echo": ("合外有化神呼应", "independent support for the target"),
    "no_echo": ("合外未见化神呼应", "no independent support for the target"),
    "exposed": ("化神透干", "target element visible on a stem"),
    "unexposed": ("化神未透干", "target element not visible on a stem"),
}


def _near(a, b):
    """A decade or annual pillar meets every column. Natal pillars need contact."""
    if a in DYNAMIC or b in DYNAMIC:
        return a != b
    return abs(ROLES.index(a) - ROLES.index(b)) == 1


def _connected(roles):
    seen, queue = {roles[0]}, [roles[0]]
    while queue:
        at = queue.pop()
        fresh = [r for r in roles if r not in seen and _near(at, r)]
        seen.update(fresh)
        queue.extend(fresh)
    return len(seen) == len(roles)


class _Board:
    """Read-only facts about the columns present, shared by every event."""

    def __init__(self, chart, structure, extra):
        pillars = {**chart["pillars"], **extra}
        self.columns = [r for r in COLUMNS if r in pillars]
        self.stem = {r: pillars[r]["stem"] for r in self.columns}
        self.branch = {r: pillars[r]["branch"] for r in self.columns}
        self.command = structure["command"]
        self.roots = {r: self._firm_roots(r, structure) for r in self.columns}

    def _firm_roots(self, role, structure):
        """Branches giving a usable root. Natal grades come from bazi_forces."""
        element = STEM_ELEMENT[self.stem[role]]
        roots = []
        if role in ROLES:
            roots = [h["role"] for h in structure["forces"][role]["roots"]
                     if h["quality"] in ("firm", "limited")]
        for r in self.columns:
            if role in ROLES and r in ROLES:
                continue
            if any(STEM_ELEMENT[h] == element for h in HIDDEN_STEMS[self.branch[r]]) and not any(
                    _near(r, o) for o in self.clashers(r)):
                roots.append(r)
        return list(dict.fromkeys(roots))

    def clashers(self, role):
        return [o for o in self.columns
                if frozenset((self.branch[role], self.branch[o])) in _BRANCH_CLASH]

    def controllers(self, role):
        """Rooted adjacent stems that control this one."""
        target = STEM_ELEMENT[self.stem[role]]
        return [o for o in self.columns if o != role and _near(role, o) and self.roots[o]
                and CONTROLS[STEM_ELEMENT[self.stem[o]]] == target]


def _event(kind, roles, element, board):
    layer = "stem" if kind == "stem_combination" else "branch"
    chars = getattr(board, layer)
    return dict(kind=kind, positions=[f"{r}.{layer}" for r in roles],
                chars=[chars[r] for r in roles], element=element, state=None, reasons=[],
                evidence=[], scope="dynamic" if set(roles) & set(DYNAMIC) else "natal")


def _roles(event):
    return [p.split(".")[0] for p in event["positions"]]


def _note(event, code, roles=(), layer="branch", *, chars=None):
    if code not in event["reasons"]:
        event["reasons"].append(code)
    event["evidence"].append(dict(code=code, positions=[f"{r}.{layer}" for r in roles],
                                  chars=chars or []))


def _pairs(board, layer, table, kind):
    chars = getattr(board, layer)
    return [_event(kind, (a, b), _ELEMENT[table[pair]], board)
            for a, b in combinations(board.columns, 2)
            if (pair := frozenset((chars[a], chars[b]))) in table]


def _frames(board, groups, kind):
    events = []
    for group, zh in groups:
        roles = [r for r in board.columns if board.branch[r] in group]
        if {board.branch[r] for r in roles} == set(group):
            events.append(_event(kind, roles, _ELEMENT[zh], board))
    return events


def _halves(board):
    events = []
    for group, zh in _TRINES:
        if set(group) <= set(board.branch.values()):
            continue
        for a, b in combinations(board.columns, 2):
            pair = {board.branch[a], board.branch[b]}
            if len(pair) == 2 and group[1] in pair and pair <= set(group):
                events.append(_event("half_trine", (a, b), _ELEMENT[zh], board))
    return events


def _is_joined(event, board):
    roles = _roles(event)
    if event["kind"] not in ("trine", "directional_frame"):
        return _near(*roles)
    by_branch = {}
    for r in roles:
        by_branch.setdefault(board.branch[r], []).append(r)
    return any(_connected(choice) for choice in product(*by_branch.values()))


def _engaged(role, event, joined):
    """Whether a striking member is held by another joined combination."""
    return any(role in _roles(e) and not set(_roles(e)) & set(_roles(event)) for e in joined)


def _season(event, board, frames, bars):
    """The natal month is fixed. Decade and annual pillars never replace it."""
    month, target = board.branch["month"], event["element"]
    pending = False
    if BRANCH_ELEMENT[month] != target:
        _note(event, "season_unmet", ["month"], chars=[month])
        bars.append("season_unmet")
    else:
        _note(event, "season_met", ["month"], chars=[month])
        command = board.command
        stems = ([command["stem"]] if command["status"] == "known" else
                 command.get("possible") or [stem for stem, _ in PHASES[month]])
        against = [s for s in stems if CONTROLS[STEM_ELEMENT[s]] == target]
        if against and len(against) == len(stems):
            _note(event, "command_opposes", ["month"], chars=against)
            bars.append("command_opposes")
        elif against:
            _note(event, "command_unknown", ["month"], chars=against)
            pending = True
    hits = [r for r in board.clashers("month") if _near("month", r)]
    if hits:
        _note(event, "month_clashed", hits, chars=[board.branch[r] for r in hits])
        bars.append("month_clashed")
    for frame in frames:
        if ("month" in _roles(frame) and frame["element"] != target
                and frame["state"] not in ("released", "blocked")):
            _note(event, "month_drawn", _roles(frame), chars=frame["chars"])
            bars.append("month_drawn")
    return pending


def _opposition(event, board, bars):
    """Members outside the combination that control its target element."""
    inside, target = set(event["positions"]), event["element"]
    for layer, table in (("stem", STEM_ELEMENT), ("branch", BRANCH_ELEMENT)):
        chars = getattr(board, layer)
        hits = [r for r in board.columns if f"{r}.{layer}" not in inside
                and CONTROLS[table[chars[r]]] == target]
        if hits:
            _note(event, "opposition", hits, layer, chars=[chars[r] for r in hits])
            bars.append("opposition")


def _finish(event, bars, pending, fallback):
    event["state"] = fallback if bars else "pending" if pending else "transformed"


def _settle_strikes(event, free, engaged, layer, board):
    """A free strike releases. One that is itself combined leaves it open."""
    if not free and not engaged:
        return False
    chars = getattr(board, layer)
    hits = free or engaged
    _note(event, "struck", hits, layer, chars=[chars[r] for r in hits])
    if not free:
        _note(event, "striker_engaged", engaged, layer, chars=[chars[r] for r in engaged])
    event["state"] = "released" if free else "contested"
    return True


def _rivals(event, peers, joined):
    return [r for e in peers if e is not event and e in joined
            and set(_roles(e)) & set(_roles(event))
            for r in _roles(e) if r not in _roles(event)]


def _judge_stems(event, peers, joined, frames, board):
    roles = _roles(event)
    if event not in joined:
        _note(event, "separated")
        event["state"] = "blocked"
        return
    _note(event, "adjacent")
    rivals = _rivals(event, peers, joined)
    if rivals:
        _note(event, "rival", rivals, "stem", chars=[board.stem[r] for r in rivals])
        event["state"] = "contested"
        return
    # Stems of the target element feed the transformation instead of undoing it.
    hits = [(o, r) for r in roles for o in board.controllers(r)
            if o not in roles and STEM_ELEMENT[board.stem[o]] != event["element"]]
    strikes = list(dict.fromkeys(o for o, r in hits if _same_polarity(board, o, r)))
    engaged = [o for o in strikes if _engaged(o, event, joined)]
    if _settle_strikes(event, [o for o in strikes if o not in engaged], engaged, "stem", board):
        return
    bars = []
    checks = list(dict.fromkeys(o for o, _ in hits))
    if checks:
        _note(event, "interference", checks, "stem", chars=[board.stem[o] for o in checks])
        bars.append("interference")
    distant = [r for r in board.columns if r not in roles and board.stem[r] in event["chars"]]
    if distant:
        _note(event, "distant_rival", distant, "stem", chars=[board.stem[r] for r in distant])
        bars.append("distant_rival")
    pending = _season(event, board, frames, bars)
    for r in roles:
        if STEM_ELEMENT[board.stem[r]] != event["element"] and board.roots[r]:
            _note(event, "retained_root", board.roots[r],
                  chars=[board.branch[b] for b in board.roots[r]])
            bars.append("retained_root")
    _opposition(event, board, bars)
    echo_stems = [r for r in board.columns if r not in roles
                  and STEM_ELEMENT[board.stem[r]] == event["element"]]
    echo_branches = [r for r in board.columns if r != "month"
                     and BRANCH_ELEMENT[board.branch[r]] == event["element"]]
    for layer, found in (("stem", echo_stems), ("branch", echo_branches)):
        if found:
            _note(event, "echo", found, layer, chars=[getattr(board, layer)[r] for r in found])
    if not echo_stems and not echo_branches:
        _note(event, "no_echo")
        bars.append("no_echo")
    if "day" in roles:
        _note(event, "day_master", ["day"], "stem", chars=[board.stem["day"]])
    _finish(event, bars, pending, "combined" if "day" in roles else "bound")


def _same_polarity(board, a, b):
    """Same-polarity control, which includes the four stem clashes."""
    return (GAN.index(board.stem[a]) - GAN.index(board.stem[b])) % 2 == 0


def _judge_branches(event, higher, peers, joined, frames, freed, board):
    roles, kind = _roles(event), event["kind"]
    full = kind in ("trine", "directional_frame")
    if event not in joined:
        _note(event, "separated")
        event["state"] = "blocked"
        return
    _note(event, "adjacent")
    for other in higher:
        if other["state"] in ("released", "blocked") or not set(roles) & set(_roles(other)):
            continue
        contested = other["state"] == "contested"
        _note(event, "higher_contested" if contested else "superseded", _roles(other),
              chars=other["chars"])
        # A settled higher combination outranks a contested one.
        if not contested:
            event["state"] = "blocked"
        elif event["state"] is None:
            event["state"] = "contested"
    if event["state"]:
        return
    rivals = _rivals(event, peers, joined) if kind == "six_combination" else []
    if rivals:
        _note(event, "rival", rivals, chars=[board.branch[r] for r in rivals])
        event["state"] = "contested"
        return
    outside = {r: [o for o in board.clashers(r) if o not in roles] for r in roles}
    near = {r: [o for o in hits if _near(r, o)] for r, hits in outside.items()}
    if full:
        # Only the middle branch holds a frame together. A spare one still holds.
        middle = next(g for g, _ in _TRINES + _MEETINGS if set(event["chars"]) == set(g))[1]
        core = [r for r in roles if board.branch[r] == middle]
        hits = [o for r in core for o in near[r]] if all(near[r] for r in core) else []
    else:
        hits = [o for r in roles for o in near[r]]
    hits = list(dict.fromkeys(hits))
    engaged = [o for o in hits if _engaged(o, event, joined)]
    if _settle_strikes(event, [o for o in hits if o not in engaged], engaged, "branch", board):
        return
    bars = []
    for code, found in (("side_clash", near), ("distant_clash", {
            r: [o for o in hits if o not in near[r]] for r, hits in outside.items()})):
        at = list(dict.fromkeys(o for found_at in found.values() for o in found_at))
        if at:
            _note(event, code, at, chars=[board.branch[o] for o in at])
            bars.append(code)
    if kind == "half_trine":
        _note(event, "half_frame")
        event["state"] = "combined"
        return
    pending = _season(event, board, frames, bars)
    _opposition(event, board, bars)
    exposed = [r for r in board.columns if STEM_ELEMENT[board.stem[r]] == event["element"]
               and r in freed]
    if exposed:
        _note(event, "exposed", exposed, "stem", chars=[board.stem[r] for r in exposed])
    else:
        _note(event, "unexposed")
        bars.append("unexposed")
    _finish(event, bars, pending, "combined" if full else "bound")


def _checked_extra(extra):
    out = {}
    for key, pillar in (extra or {}).items():
        if key not in DYNAMIC:
            raise ValueError(f"extra pillars must be decade or annual: {key!r}")
        if pillar is None:
            continue
        if (not isinstance(pillar, dict) or pillar.get("stem") not in STEM_ELEMENT
                or pillar.get("branch") not in BRANCH_ELEMENT):
            raise ValueError(f"invalid {key} pillar")
        out[key] = pillar
    return out


def analyze_transform(chart, structure, *, extra=None):
    """Judge every combination among the natal pillars and optional cycles.

    ``extra`` maps "decade" and "annual" to pillar dicts from ``derive_column``.
    Adding one rejudges the natal events too, since it can contest or release them.
    """
    extra = _checked_extra(extra)
    result = dict(status="assessed", method=METHOD, reasons=[],
                  columns=[r for r in COLUMNS if r in ROLES or r in extra], events=[])
    result["reasons"] = [code for code, hit in (
        ("unknown_hour", structure["unknown_hour"]),
        ("multiple_charts", structure["multiple_charts"]),
        ("clock_edge", chart["meta"].get("solar", {}).get("near_boundary"))) if hit]
    if result["reasons"]:
        result["status"] = "withheld"
        return result
    board = _Board(chart, structure, extra)
    stems = _pairs(board, "stem", _STEM_COMBINE, "stem_combination")
    # Listed by precedence. Each level only yields to those before it.
    levels = [_frames(board, _MEETINGS, "directional_frame"), _frames(board, _TRINES, "trine"),
              _pairs(board, "branch", _BRANCH_SIX_COMBINE, "six_combination"), _halves(board)]
    stem_joined = [e for e in stems if _is_joined(e, board)]
    joined = [e for level in levels for e in level if _is_joined(e, board)]
    # A stem drawn into a pair elsewhere cannot lead a branch transformation.
    drawn = {r: e["element"] for e in stem_joined for r in _roles(e)}
    freed = {r for r in board.columns if drawn.get(r, STEM_ELEMENT[board.stem[r]])
             == STEM_ELEMENT[board.stem[r]]}
    higher = []
    for level in levels:
        frames = [e for e in higher if e["kind"] in ("directional_frame", "trine")]
        for event in level:
            _judge_branches(event, higher, level, joined, frames, freed, board)
        higher.extend(level)
    frames = levels[0] + levels[1]
    for event in stems:
        _judge_stems(event, stems, stem_joined, frames, board)
    result["events"] = stems + higher
    return result


def _where(position, char, zh):
    role, layer = position.split(".")
    if zh:
        return _COLUMN_ZH[role] + ("干" if layer == "stem" else "支") + char
    return f"{role} {layer} {char}"


def transform_lines(result, lang):
    """One line per combination, naming the members behind each reason."""
    zh = lang == "中文"
    pick, join = (0 if zh else 1), ("、" if zh else ", ").join
    if result["status"] == "withheld":
        return ["时柱或盘面未定，暂不判断合化。" if zh else
                "Hour or chart unsettled. Combinations withheld."]
    if not result["events"]:
        return ["未见干支相合。" if zh else "No stem or branch combinations found."]
    lines = []
    for event in result["events"]:
        members = join(_where(p, c, zh) for p, c in zip(event["positions"], event["chars"]))
        why = []
        for code in event["reasons"]:
            at = [_where(p, c, zh) for item in event["evidence"] if item["code"] == code
                  # A commanding stem has a month position but no visible one.
                  for p, c in ([] if code.startswith("command_") else
                               zip(item["positions"], item["chars"]))]
            at += [c for item in event["evidence"] if item["code"] == code
                   and code.startswith("command_") for c in item["chars"]]
            text = _REASONS[code][pick]
            if at:
                text += f"（{join(dict.fromkeys(at))}）" if zh else f" ({join(dict.fromkeys(at))})"
            why.append(text)
        kind, state = _KINDS[event["kind"]][pick], _STATE_LABELS[event["state"]][pick]
        target = _ZH[event["element"]] if zh else event["element"]
        head = f"{kind}{target}" if zh else f"{kind[0].upper()}{kind[1:]} toward {target}"
        lines.append(f"{head} · {members} · {state} · " + " / ".join(why))
    return lines
