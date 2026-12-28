"""Decide which natal method should lead when the four schools disagree.

Each school in `bazi_schools` answers alone. This module then asks whether the
premises of each method hold in this chart, and which premise overrides which.
Agreement is never counted, and `core["yongshen"]` is opened only after the
ruling is complete, to explain a difference. See docs/arbitration.md.
"""
import datetime as dt
from collections import Counter
from itertools import combinations

from bazi_core import analyze_core
from bazi_engine import CONTROLS, GENERATES, branch_relations
from bazi_peer import _relations
from bazi_remedy import _control
from bazi_schools import _THERMAL, _TIME, METHODS, ZH, _at, _names, _ordered, _time_holds, analyze_schools
from bazi_structure import ROLES

# Project conventions, not classical figures.
JIE_HOLD_MINUTES = 15
JIE_CAUTION_MINUTES = 120
CLOCK_CAUTION_MINUTES = 2
GRADE_ZH = {"full": "前提齊備", "limited": "前提受限"}
# Which question is the more specific one, used only between compatible readings.
_SPECIFIC = ("pattern", "remedy", "balance", "climate")
_USABLE = ("firm", "limited")


# --- Premises -----------------------------------------------------------------

def _clock_premises(chart, structure):
    """Return (blocking reasons, cautions). Each item is (code, why, condition)."""
    holds = [(k, *_TIME[k]) for k in _time_holds(chart, structure)]
    cautions = []
    meta = chart["meta"]
    command = meta.get("month_command") or {}
    if command.get("status") == "known" and command.get("elapsed_seconds") is not None:
        start, end = (dt.datetime.fromisoformat(command[k]) for k in ("jie_start", "next_jie"))
        born = start + dt.timedelta(seconds=command["elapsed_seconds"])

        def minutes(*edges):
            return min(abs((born - e).total_seconds()) for e in edges) / 60

        near = minutes(start, end)
        if near <= JIE_HOLD_MINUTES:
            holds.append(("jie_edge", "出生時刻緊貼交節，月柱可能改變", "先核實出生時刻與交節時刻"))
        elif near <= JIE_CAUTION_MINUTES:
            cautions.append(("jie_near", "出生時刻距交節不超過兩小時", "若出生時刻跨過交節，月令改變，本裁決撤回"))
        elif minutes(*(dt.datetime.fromisoformat(command[k]) for k in ("start", "end"))) <= JIE_CAUTION_MINUTES:
            cautions.append(("command_near", "出生時刻接近分日司令交接", "若司令改變，須重核旺衰與格局"))
    if not meta.get("solar") and meta.get("local_time") and not meta.get("approximate_time"):
        clock = dt.datetime.strptime(meta["local_time"], "%Y-%m-%d %H:%M")
        now = clock.hour * 60 + clock.minute
        if min(abs(now - 60 * h) for h in (0, *range(1, 24, 2), 24)) <= CLOCK_CAUTION_MINUTES:
            cautions.append(("clock_near", "鐘面時刻緊貼時辰或換日交界", "若時柱或日柱改變，本裁決撤回"))
    return holds, cautions


def _bears(strength, structure):
    """Can the day master carry output, wealth or authority? None means unsettled."""
    if strength["status"] == "review" or (len(strength["roots"]) == 1 and strength["root_clashes"]):
        return None
    return strength["status"] != "weak" or structure["forces"]["day"]["effective"] in _USABLE


def _function(chart, core, element):
    """What an element can do in this chart. 0 absent, 1 seen but impeded, 2 usable, 3 firm."""
    structure = core["structure"]
    forces, pillars = structure["forces"], chart["pillars"]
    relations = branch_relations([pillars[r]["branch"] for r in ROLES])
    struck = {b for x in relations if "相冲" in x for b in x[:2]}
    level, places = 0, []
    for role in ROLES:
        pillar = pillars[role]
        if role != "day" and pillar["stem_element"] == element:
            grade = {"firm": 3, "limited": 2}.get(forces[role]["effective"], 1)
            level = max(level, grade)
            places.append(_at(role, "stem") + pillar["stem"] + {3: "有力", 2: "有根但受限", 1: "無力"}[grade])
        if pillar["branch_element"] == element:
            grade = 1 if pillar["branch"] in struck else 2
            level = max(level, grade)
            places.append(_at(role, "branch") + pillar["branch"] + ("逢沖" if grade == 1 else "本氣可用"))
    if not places and any(h["element"] == element for h in structure["hidden"]):
        return 1, ["地支餘氣"]
    return level, places


def _concentration(core):
    """Seven positions besides the day stem, counted once by element."""
    items = core["strength"]["support"] + core["strength"]["pressure"]
    counts = Counter(i["element"] for i in items)
    top = max(counts.values())
    leaders = [e for e in counts if counts[e] == top]
    return items, top, leaders[0] if len(leaders) == 1 else None


# Each grader lists what is missing as (shortfall, reversal condition). Empty means complete.

def _grade_balance(method, chart, core):
    strength = core["strength"]
    side = strength["support" if strength["status"] == "strong" else "pressure"]
    counts = Counter(i["path"] for i in side)
    lack = []
    if strength.get("second_pass"):
        lack.append(("旺衰須經複判", "旺衰複判須另有佐證，改判即撤回"))
    if list(counts.values()).count(max(counts.values())) > 1:
        lack.append(("偏重之處不止一類", "須先分清何者為主要偏重"))
    if strength["effective_pressure" if strength["status"] == "strong" else "effective_aid"]:
        lack.append(("相反一方亦有透干得力", "若相反一方的力量足以改變旺衰，本取向撤回"))
    if all(_function(chart, core, e)[0] < 2 for e in method["candidates"]):
        lack.append(("所取五行未見可用位置", "所取五行須有根氣或可用本氣"))
    return lack


def _grade_pattern(method, chart, core):
    if method["reason"] == "peer_route":
        return []  # The peer-month screen has already rejected every listed obstacle.
    pattern = core["pattern"]
    chosen = next(c for c in pattern["candidates"] if c["god"] == pattern["decision"]["god"])
    ruling = chosen["ruling"]
    lack = []
    if ruling["verdict"] not in ("clear", "relieved"):
        lack.append(("之破未全解", "格局所見之破須得有力救應"))
    if {"unexposed", "weak_god"} & set(ruling["gaps"]):
        lack.append(("格神未透或根弱", "格神須另證有力，否則格局只作參考"))
    if not any(r["god"] in chosen["support_gods"] and r["grade"] == "effective" for r in ruling["helper_audit"]):
        lack.append(("相輔力量或位置受限", "相輔之神須證實有根、不受制且位置可及"))
    return lack


def _grade_climate(method, chart, core):
    thermal = core["climate"].get("thermal")
    if not thermal:
        return [("寒熱未至急迫", "寒熱燥濕須證實足以主導全局，否則調候只作參考")]
    if thermal["state"] == "unmet":
        return [("所需五行未見可用位置", "調候所需須有根氣或生源")]
    if thermal["state"] == "supplied":
        return [("所需五行透而根弱，尚賴生源", "須核實生源能否持續")]
    return []


def _grade_remedy(method, chart, core):
    items, top, _ = _concentration(core)
    medicine, = method["candidates"]
    targets = [i for i in items if i["element"] == CONTROLS[medicine]]
    grades = [_control(i, targets, core["structure"], core["flow"])["grade"]
              for i in items if i["element"] == medicine]
    lack = []
    if "effective" not in grades:
        lack.append(("藥力或位置受限", "藥神須證實有力並能到病處"))
    if top < 4:
        lack.append(("病勢僅三處，未至極重", "若病勢不足以主導全局，病藥退為參考"))
    return lack


_GRADERS = dict(balance=_grade_balance, pattern=_grade_pattern, climate=_grade_climate, remedy=_grade_remedy)


# --- Which premise overrides which ---------------------------------------------

def _shared(a, b):
    return [e for e in a["candidates"] if e in b["candidates"] and e not in a["avoid"] + b["avoid"]]


def _override(a, b, x):
    """Why method `a` takes precedence over a conflicting `b`, or None."""
    grades, bears, drains = x["grades"], x["bears"], x["drains"]
    pair = a["id"], b["id"]
    full = grades[a["id"]] == "full"
    if a["id"] == "climate":
        if x["urgent"]:
            return f"寒熱與燥濕並重，{ZH[a['candidates'][0]]}仍未得力，調候之急先於{b['name']}"
        return None
    if a["id"] == "balance":
        if bears is False and b["candidates"] and set(b["candidates"]) <= drains:
            return f"日主弱而無可用之根，不能任{_names(b['candidates'])}，須先扶身"
        if x["surfeit"] and set(b["candidates"]) <= set(a["avoid"]):
            return f"生扶已過重，{b['name']}再取{_names(b['candidates'])}只會增其偏"
    if b["id"] == "climate":
        if not x["urgent"]:
            # A seasonal need already met by a working element is not overruled by a weaker case.
            return f"調候並不急迫，先看{a['name']}" if full or grades["climate"] != "full" else None
        if pair == ("remedy", "climate") and full and set(b["candidates"]) <= set(a["avoid"]):
            return f"病勢極重而藥有力，調候取{_names(b['candidates'])}會助病"
        return None
    if pair == ("pattern", "balance"):
        if full and bears and not x["surfeit"]:
            return "格局清而相輔有力，日主亦能承受，先求成格"
    elif pair == ("pattern", "remedy"):
        disease = CONTROLS[b["candidates"][0]]
        if full and disease in a["candidates"]:
            return f"{ZH[disease]}正是格局所需，不宜視為病而去之"
        if full and b["candidates"][0] in a["avoid"]:
            return f"{_names(b['candidates'])}為藥反破其格"
        if full and grades["remedy"] != "full":
            return "格局前提齊備，病藥尚有受限之處"
    elif pair == ("balance", "pattern"):
        if full and grades["pattern"] != "full":
            return "旺衰方向明確，格局前提尚未齊備"
    elif pair == ("balance", "remedy"):
        if full and grades["remedy"] != "full":
            return "旺衰方向明確，病勢或藥力尚不足以先行"
    elif pair == ("remedy", "balance"):
        if full and bears:
            return "一行集中至極而藥能到病處，日主亦能承受，先去其病"
    elif pair == ("remedy", "pattern"):
        if full and grades["pattern"] != "full":
            return "病重而藥有力，格局前提尚未齊備"
    return None


def _clashes(methods, x):
    """List each pairwise conflict and the direction in which it is settled."""
    rows = []
    for a, b in combinations(methods, 2):
        if _shared(a, b):
            continue
        left, right = _override(a, b, x), _override(b, a, x)
        ruling = "open" if bool(left) == bool(right) else a["id"] if left else b["id"]
        if left and right:
            why = f"兩邊各有先行理由：{left}；{right}"
        else:
            grades = [x["grades"][m["id"]] for m in (a, b)]
            why = left or right or (f"兩法{GRADE_ZH[grades[0]]}，無從分出先後" if len(set(grades)) == 1 else
                                    f"{a['name']}{GRADE_ZH[grades[0]]}，{b['name']}{GRADE_ZH[grades[1]]}，"
                                    "但差距不足以令一方讓位")
        rows.append(dict(left=a["id"], right=b["id"], ruling=ruling, reason=why))
    return rows


def _settle(ids, rows):
    """Keep a method only when everything that challenges it has itself been set aside.

    An open conflict challenges both sides. Counting supporters plays no part.
    """
    attacks = set()
    for r in rows:
        if r["ruling"] != r["right"]:
            attacks.add((r["left"], r["right"]))
        if r["ruling"] != r["left"]:
            attacks.add((r["right"], r["left"]))
    kept, dropped = set(), set()
    while True:
        new = {i for i in ids if i not in kept | dropped
               and all(a in dropped for a, b in attacks if b == i)}
        if not new:
            return kept, dropped
        kept |= new
        dropped |= {b for a, b in attacks if a in new}


def _pick(lead, kept, methods, chart, core):
    """Narrow one method's own directions. Never import an element it did not propose."""
    pool = list(lead["candidates"])
    notes = []
    others = [m for m in methods if m is not lead]

    def narrow(keep, why):
        nonlocal pool
        rest = [e for e in pool if e in keep]
        if rest and len(rest) < len(pool):
            notes.append(why.format(_names(rest)))
            pool = rest

    for m in others:
        if m["id"] in kept:
            narrow(set(m["candidates"]) - set(m["avoid"]), f"與{m['name']}相容者為{{}}")
    for m in others:
        narrow(set(pool) - set(m["avoid"]), f"避開{m['name']}所忌後留{{}}")
    levels = {e: _function(chart, core, e)[0] for e in pool}
    if max(levels.values()) >= 2:
        narrow({e for e in pool if levels[e] == max(levels.values())}, "以原局實際作用比較，{}較可用")
    return pool, notes


# --- Ruling -------------------------------------------------------------------

def _unique(lines):
    return list(dict.fromkeys(x for x in lines if x))


def _sentence(text):
    return text if text.endswith("。") else text + "。"


def _pack(status, reason, summary, assessments, *, method=None, elements=(), avoid=(), evidence=(),
          counter=(), conditions=(), conflicts=()):
    return dict(status=status, method=method, element=elements[0] if len(elements) == 1 else None,
                summary=_sentence(summary), evidence=[_sentence(x) for x in _unique(evidence)],
                counter=[_sentence(x) for x in _unique(counter)],
                conditions=[_sentence(x) for x in _unique(conditions)], assessments=assessments,
                reason=reason, elements=_ordered(elements), avoid=_ordered(avoid), conflicts=list(conflicts))


def _assess(method, verdict, grade, reason):
    return dict(id=method["id"], name=method["name"], verdict=verdict, grade=grade,
                elements=list(method["candidates"]), reason=_sentence(reason))


def _silent(method):
    """A school without a direction is reported, not counted for or against."""
    if method["status"] == "neutral":
        return _assess(method, "neutral", None, method["summary"])
    return _assess(method, "withheld", None, method["summary"])


def _rule(chart, core, methods, holds, cautions):
    """Settle the four readings without opening the engine's final selection."""
    if holds:
        why = holds[0][1]
        rows = [_assess(dict(m, candidates=[]), "withheld", None, f"{m['name']}暫緩，{why}") for m in methods]
        return _pack("deferred", holds[0][0], f"暫緩裁決，{why}", rows, counter=[h[1] for h in holds],
                     conditions=[*(h[2] for h in holds), "前提確認後須重新排盤並重做四法判斷"])

    outside = core["exceptional"]
    if outside["status"] == "candidate":
        case = next(c for c in outside["cases"] if c["status"] == "candidate")
        why = f"外格候選成立待核，主勢在{ZH[case['target']]}，四種普通取法的前提未定"
        rows = [_assess(m, "withheld", None, f"{m['name']}原取{_names(m['candidates'])}，外格未排除前不採用")
                if m["status"] == "candidate" else _silent(m) for m in methods]
        return _pack("deferred", "exceptional", f"暫緩裁決，{why}", rows,
                     evidence=[e for m in methods for e in m["evidence"]],
                     counter=[why, *(c for m in methods for c in m["counter"])],
                     conditions=["先確認或排除外格。若外格不成立，四法須重新裁決"])

    active = [m for m in methods if m["status"] == "candidate"]
    if not active:
        return _pack("deferred", "no_direction", "暫緩裁決，四法均未提出成立的方向", [_silent(m) for m in methods],
                     evidence=[e for m in methods for e in m["evidence"]],
                     counter=[c for m in methods for c in m["counter"]],
                     conditions=[c for m in methods if m["status"] == "withheld" for c in m["conditions"]]
                     or ["補足旺衰、格局或寒熱證據後再裁決"])

    structure, strength = core["structure"], core["strength"]
    rel = _relations(chart["day_master"]["element"])
    lacks = {m["id"]: _GRADERS[m["id"]](m, chart, core) for m in active}
    thermal = core["climate"].get("thermal")
    x = dict(grades={k: "limited" if v else "full" for k, v in lacks.items()},
             bears=_bears(strength, structure), drains={rel[k] for k in ("output", "wealth", "authority")},
             surfeit=strength["status"] == "strong" and strength["outside_support"] >= 5,
             urgent=bool(thermal and thermal["state"] != "met"))
    rows = _clashes(active, x)
    kept, dropped = _settle([m["id"] for m in active], rows)

    def describe(m, lead=None):
        key = m["id"]
        grade = x["grades"][key]
        base = f"{m['name']}因{m['basis']}取{_names(m['candidates'])}，{GRADE_ZH[grade]}"
        if lacks[key]:
            base += "（" + "、".join(why for why, _ in lacks[key]) + "）"
        if lead and key == lead["id"]:
            return _assess(m, "adopted", grade, base + "，本盤以此為主")
        if key in kept:
            return _assess(m, "compatible", grade, base + "，未被推翻，但不作主導")
        if key in dropped:
            losses = [r for r in rows if r["ruling"] in kept and r["ruling"] != key and key in (r["left"], r["right"])]
            row = next((r for r in losses if lead and r["ruling"] == lead["id"]), losses[0])
            return _assess(m, "yielded", grade, f"{base}，讓位於{METHODS[row['ruling']]}：{row['reason']}")
        return _assess(m, "disputed", grade, base + "，與他法衝突未解")

    def assessments(lead=None):
        return [describe(m, lead) if m in active else _silent(m) for m in methods]

    if not kept:
        opened = [r for r in rows if r["ruling"] == "open"] or rows
        names = "與".join(m["name"] for m in active if any(m["id"] in (r["left"], r["right"]) for r in opened))
        return _pack("deferred", "open_conflict", f"暫緩裁決，{names}取向相反或不相交，現有證據分不出先後",
                     assessments(), evidence=[e for m in active for e in m["evidence"]],
                     counter=[f"{METHODS[r['left']]}對{METHODS[r['right']]}，{r['reason']}" for r in rows],
                     conditions=[f"{m['name']}要先行，{condition}"
                                 for m in active for _, condition in lacks[m["id"]]]
                     + ["須補充獨立證據分出先後，不能以多數代替"], conflicts=rows)

    def rank(m):
        urgent = m["id"] == "climate" and x["urgent"]
        return not urgent, x["grades"][m["id"]] != "full", _SPECIFIC.index(m["id"])

    lead = min((m for m in active if m["id"] in kept), key=rank)
    pool, notes = _pick(lead, kept, active, chart, core)
    element = pool[0] if len(pool) == 1 else None
    places = {e: _function(chart, core, e) for e in pool}
    if lead["id"] == "climate" and not thermal and all(places[e][0] < 2 for e in pool):
        why = f"只有調候提出{_names(pool)}，但寒熱未至急迫，{_names(pool)}亦無可用位置"
        return _pack("deferred", "thin_basis", f"暫緩裁決，{why}", assessments(), evidence=lead["evidence"],
                     counter=[why, *lead["counter"], *(c for m in methods if m is not lead for c in m["counter"])],
                     conditions=[*lead["conditions"], *(c for m in methods if m["status"] == "withheld"
                                                       for c in m["conditions"])], conflicts=rows)

    # Anything below prevents an unqualified preference. Each keeps its reversal condition.
    caps = [(c[1], c[2]) for c in cautions]
    caps += [(lead["name"] + why, condition) for why, condition in lacks[lead["id"]]]
    if element is None:
        caps.append((f"{_names(pool)}仍分不出先後", f"須再有根氣或作用證據，才可在{_names(pool)}中定一"))
    for e in pool:
        if places[e][0] < 2:
            caps.append((f"{ZH[e]}在原局尚無可用位置，需求不等於作用", f"{ZH[e]}須有根氣或生源才可論作用"))
    if outside["status"] == "review":
        caps.append(("另有外格線索尚未排除", "若外格成立，本裁決撤回"))
    if x["bears"] is None:
        caps.append(("日主旺衰未定，能否承受所取之神未明", "旺衰確定後須重核"))
    elif x["bears"] is False and set(pool) & x["drains"]:
        caps.append((f"日主弱而無可用之根，取{_names([e for e in pool if e in x['drains']])}恐不能任", "須先核實日主能否承受"))
    need = core["climate"]["constraints"]
    opposite = {"fire": "water", "water": "fire"}.get(need[0]) if len(need) == 1 else None
    if opposite in pool and not any(m["id"] == "climate" and opposite in m["avoid"] for m in active):
        caps.append((f"寒熱燥濕需{ZH[need[0]]}，所取{ZH[opposite]}正與之相反", f"須核實{ZH[opposite]}不會加重寒熱之偏"))
    _, top, heavy = _concentration(core)
    if heavy and top >= 4 and any(GENERATES[e] == heavy for e in pool):
        caps.append((f"所取五行會生助已集中的{ZH[heavy]}", f"須先核實{ZH[heavy]}是否為患"))
    for m in methods:
        if m["status"] != "withheld":
            continue
        if m["id"] == "climate" and thermal and thermal["state"] in ("blocked", "unsupported"):
            caps.append((f"寒熱與燥濕並重，但{_THERMAL[thermal['state']]}", m["conditions"][0]))
        elif m["reason"] == "phase":
            caps.append((m["counter"][0], m["conditions"][0]))
        elif m["considered"] and not set(m["considered"]) & set(pool):
            caps.append((f"{m['name']}未決，曾查{_names(m['considered'])}，與所取不同", f"若{m['name']}其後成立，須重新裁決"))
    beaten = [m for m in active if m["id"] in dropped]
    caps += [(f"{m['name']}前提亦齊備，仍主{_names(m['candidates'])}", f"若{lead['name']}前提動搖，須回看{m['name']}")
             for m in beaten if x["grades"][m["id"]] == "full"]
    caps += [(f"{m['name']}因{m['basis']}忌{_names([e for e in pool if e in m['avoid']])}", f"須核實{m['name']}所忌在本盤是否成立")
             for m in active if m is not lead and set(m["avoid"]) & set(pool)]

    status = "conditional" if caps else "preferred"
    target = _names(pool)
    summary = (f"優先採{lead['name']}，取{target}，因{lead['basis']}且前提齊備" if status == "preferred" else
               f"有條件採{lead['name']}，{'暫取' if element else '方向在'}{target}，因{lead['basis']}，但{caps[0][0]}")
    won = [f"{lead['name']}先於{METHODS[r['left'] if r['ruling'] == r['right'] else r['right']]}，{r['reason']}"
           for r in rows if r["ruling"] == lead["id"]]
    seen = [f"{ZH[e]}見於{'、'.join(places[e][1])}" for e in pool if places[e][1]]
    avoid = {e for m in active if m["id"] in kept for e in m["avoid"]} - set(pool)
    return _pack(status, "premises_met" if status == "preferred" else "premises_open", summary, assessments(lead),
                 method=lead["id"], elements=pool, avoid=avoid, conflicts=rows,
                 evidence=[*lead["evidence"], *won, *notes, *seen],
                 counter=[*(c[0] for c in caps), *lead["counter"],
                          *(f"{m['name']}因{m['basis']}取{_names(m['candidates'])}，未採用但保留" for m in beaten)],
                 conditions=[*(c[1] for c in caps), *lead["conditions"],
                             *(f"若{lead['name']}前提不成立，改由{m['name']}重審" for m in beaten)])


def _compare_engine(ruling, useful):
    """Explain a difference from the stored decision. Neither side is rewritten."""
    decision = useful["decision"]
    tier, primary = decision["tier"], decision["primary"]
    label = {"supported": "交叉支持", "provisional": "條件性首選",
             "contested": "取法未決", "withheld": "暫緩判斷"}[tier]
    picked = ruling["elements"]
    if not primary:
        relation = "arbitration_only" if picked else "both_open"
        note = (f"既有決策為{label}，未定首選。本裁決只排出取法先後，不代表既有限制已解除" if picked else
                f"既有決策亦為{label}，兩者都未定首選")
    elif not picked:
        relation = "engine_only"
        note = f"既有決策為{label}，首選{ZH[primary]}。本裁決暫緩，理由見反證，既有決策照舊保留"
    elif [primary] == picked:
        relation, note = "same", f"既有決策為{label}，首選同為{ZH[primary]}，但不計作額外佐證"
    elif primary in picked:
        relation, note = "overlap", f"既有決策首選{ZH[primary]}，在本裁決方向之內，本裁決未能再分先後"
    else:
        relation = "different"
        note = (f"既有決策為{label}，首選{ZH[primary]}，與本裁決取{_names(picked)}不同。"
                f"本裁決以{METHODS[ruling['method']]}的本盤前提為先，既有決策合看扶抑、格局與調候的相容方向。"
                "既有決策照舊保留，須由覆核者取捨")
    return dict(tier=tier, primary=primary, alternatives=list(decision["alternatives"]),
                relation=relation, note=_sentence(note))


def arbitrate(chart, core=None, schools=None):
    """Rule between the four schools for one natal chart. JSON-safe, inputs untouched.

    `core` and `schools` are optional results of `analyze_core(chart)` and
    `analyze_schools(chart)`. ValueError means either belongs to another chart.
    """
    if core is None or "yongshen" not in core:
        full = analyze_core(chart)
        core = full if core is None else {**core, "yongshen": full["yongshen"]}
    fresh = analyze_schools(chart, core)
    if schools is not None and schools != fresh:
        raise ValueError("schools does not match this chart")
    holds, cautions = _clock_premises(chart, core["structure"])
    result = _rule(chart, core, fresh["methods"], holds, cautions)
    if result["status"] == "deferred":
        # A ruling already lists these. A deferral must not lose them.
        for _, why, condition in cautions:
            result["counter"].append(_sentence(why))
            result["conditions"].append(_sentence(condition))
    result["school_conflicts"] = fresh["conflicts"]
    engine = result["engine"] = _compare_engine(result, core["yongshen"])
    if engine["relation"] in ("different", "engine_only", "arbitration_only", "overlap"):
        result["counter"].append(engine["note"])
    return result
