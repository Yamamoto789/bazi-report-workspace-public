"""Four schools read one natal chart separately. No vote and no final 用神.

扶抑, 格局, 调候 and 病药 share positions, roots and month evidence, then apply
their own question. None of them reads `core["yongshen"]`, `core["roles"]` or
another school's answer. Comparison happens only after all four are complete.
See docs/schools.md for the conventions and thresholds.
"""
from collections import Counter
from itertools import combinations

from bazi_climate import analyze_climate
from bazi_engine import CONTROLS, GENERATES, STEM_ELEMENT, TEN_GOD_CATEGORY
from bazi_exceptional import analyze_exceptional
from bazi_flow import analyze_flow
from bazi_interactions import natal_flow
from bazi_pattern import analyze_pattern
from bazi_peer import SPECIAL, _Screen, _relations, _stars, _strong_route
from bazi_remedy import _control
from bazi_strength import analyze_strength
from bazi_structure import ROLE_ZH, ROLES, natal_structure
from bazi_transform import analyze_transform

ELEMENTS = tuple(GENERATES)
ZH = dict(zip(ELEMENTS, "木火土金水"))
METHODS = {"balance": "扶抑", "pattern": "格局", "climate": "調候", "remedy": "病藥"}
CATEGORY = {"peers": "比劫", "output": "食傷", "wealth": "財星", "authority": "官殺", "resource": "印星"}
_TRADITIONAL = str.maketrans("财伤杀阳禄会冲", "財傷殺陽祿會沖")
_STAGES = ("structure", "strength", "pattern", "climate", "exceptional", "flow")

_TIME = {
    "hour_unknown": ("時辰未知，時柱會改變透干、根氣與制化", "先確認出生時辰"),
    "multiple_charts": ("當天有多個候選命盤", "先確認出生時刻以固定四柱"),
    "time_approximate": ("出生時刻只是約數", "先核實出生時刻"),
    "clock_edge": ("真太陽時接近時辰或換日邊界", "先核對經度與出生時刻"),
}
# A leading force points to its own answer. An even split keeps both sides open.
_BALANCE = {
    ("strong", "peers"): ("output", "authority"), ("strong", "resource"): ("wealth",),
    ("weak", "authority"): ("resource",), ("weak", "output"): ("resource",),
    ("weak", "wealth"): ("peers",),
}
_SIDES = {"strong": ("resource", "peers"), "weak": ("output", "wealth", "authority")}
# Damage that can be named by element. Same-element pairs such as 官杀混杂 cannot.
_PATTERN_AVOID = {"正官": "output", "七杀": "wealth", "正财": "peers", "偏财": "peers",
                  "正印": "wealth", "偏印": "wealth", "食神": "resource", "伤官": "authority"}
_PATTERN_HOLD = {
    "all_open": "各候選格均有未解之破", "relief_limited": "救應力量或位置受限",
    "split_axes": "成破、司令與透干互有勝負", "thin_margin": "各候選格差距不足以取捨",
    "none_ready": "沒有一格同時具備透干、根氣、相輔與有力救應",
}
_PATTERN_NOTE = {
    "unexposed": "格神未透干", "weak_god": "格神根氣不足", "no_support": "未見完全不受牽制的相輔透干",
    "command_elsewhere": "司令之干不在候選格之列", "command_unknown": "分日司令未詳，未計入取格",
}
_BREAKS = {"month_frame": "月令入會局", "month_clash": "月令逢沖", "god_combined": "格神被合",
           "control": "七殺須有制化", "damage": "見所忌", "school_split": "金水傷官見官，各家取法不同"}
_GRADES = {"effective": "救應有力", "limited": "救應受限", "open": "未解"}
_PEER_ROUTES = {
    "blade_control": "官殺制刃", "officer": "取正官", "food_controls_killing": "食神制殺",
    "output_to_wealth": "食傷化劫生財", "output": "食傷洩秀",
}
_PEER_PROBLEMS = {
    "mixed_control": "官殺並見，去留未定", "blade_uncontrolled": "天干未見官殺制刃",
    "control_impaired": "官殺根弱、被合或受制", "output_attacks": "食傷有根而剋制官殺",
    "control_unassisted": "官殺未見有力財印相隨", "wealth_seal": "財印並見，恐互相妨礙",
    "killing_unsettled": "七殺無力或被合", "wealth_feeds_killing": "財透生殺",
    "killing_uncontrolled": "未見有力食神制殺", "control_remote": "食神與七殺年時遙隔",
    "seal_blocks_output": "印星有根，制約食傷", "wealth_impaired": "財星根弱、被合或受制",
    "wealth_unbridged": "未見有力食傷化劫生財", "output_impaired": "食傷根弱、被合或受制",
    "no_outlet": "天干未見財官食傷",
}
_CONDITIONS = {"cold": "寒", "heat": "熱", "dry": "燥", "damp": "濕"}
_THERMAL = {
    "met": "已有可用透干或本氣，仍須保住其根氣", "supplied": "透而根弱，須核實生源能否持續",
    "unmet": "原局未見可發揮作用的透干或本氣，只能視為需求",
    "blocked": "所需五行受制或被合", "unsupported": "所需五行透而根弱，又無獨立生源",
}
_REACH = {
    "redirected": "涉合化或爭合", "remote": "年時遙隔", "branch": "僅據支中本氣", "weak": "根弱或無根",
    "partial": "根氣有限", "bound": "近合牽制", "checked": "受鄰干剋制", "clash": "所在地支逢沖",
    "shared": "只能制到部分位置",
}


def _names(elements):
    return "、".join(ZH[e] for e in elements)


def _ordered(elements):
    wanted = set(elements)
    return [e for e in ELEMENTS if e in wanted]


def _t(text):
    return text.translate(_TRADITIONAL)


def _at(role, part):
    return ROLE_ZH[role].replace("时", "時") + ("干" if part == "stem" else "支")


def _spots(items):
    return "、".join(f"{_at(i['role'], i['part'])}{i['glyph']}（{_t(i['god'])}）" for i in items)


def _method(key, status, reason, summary, *, basis="", candidates=(), avoid=(), considered=(),
            evidence=(), counter=(), conditions=()):
    """`considered` keeps a direction that was examined and not put forward."""
    return dict(id=key, name=METHODS[key], status=status, candidates=_ordered(candidates),
                avoid=_ordered(avoid), summary=summary, evidence=list(evidence),
                counter=list(counter), conditions=list(conditions),
                reason=reason, basis=basis, considered=_ordered(considered))


def _time_holds(chart, structure):
    meta = chart["meta"]
    return [code for code, hit in (
        ("multiple_charts", structure["multiple_charts"] or meta.get("ambiguous_pillars")),
        ("hour_unknown", structure["unknown_hour"] or not chart["pillars"]["hour"]),
        ("time_approximate", meta.get("approximate_time")),
        ("clock_edge", (meta.get("solar") or {}).get("near_boundary"))) if hit]


def _stages(chart, core):
    if core is not None:
        missing = [k for k in _STAGES if k not in core]
        if missing:
            raise ValueError("core lacks stages: " + ", ".join(missing))
        s = core["structure"]
        # Evidence from another chart would be plausible and wrong.
        stems = {r: f["stem"] for r, f in s["forces"].items()}
        branches = {h["role"]: h["branch"] for h in s["hidden"]}
        pillars = {r: p for r in ROLES if (p := chart["pillars"][r])}
        if (stems != {r: p["stem"] for r, p in pillars.items()}
                or branches != {r: p["branch"] for r, p in pillars.items()}):
            raise ValueError("core does not belong to this chart")
        return {k: core[k] for k in _STAGES}
    structure = natal_structure(chart)
    strength = analyze_strength(chart, structure)
    return dict(structure=structure, strength=strength, pattern=analyze_pattern(chart, structure),
                climate=analyze_climate(chart, structure),
                exceptional=analyze_exceptional(chart, structure, strength),
                flow=natal_flow(analyze_flow(chart, structure), analyze_transform(chart, structure)))


def _outside_note(exceptional):
    """An unsettled exceptional reading qualifies a school without silencing it."""
    if exceptional["status"] in ("review", "candidate"):
        return ["另有外格線索尚未排除"], ["先排除外格，此取向才可沿用"]
    return [], []


def _balance(chart, s, rel):
    strength, structure = s["strength"], s["structure"]
    state = strength["status"]
    evidence = [f"日主{chart['day_master']['stem']}{ZH[rel['peers']]}生於{strength['month_branch']}月，"
                + ("得令" if strength["in_season"] else "失令"),
                f"月支以外六處，生扶佔 {strength['outside_support']} 處"]
    roots = list(dict.fromkeys(_at(r["role"], "branch") + r["branch"] for r in strength["roots"]))
    evidence.append("日主通根於" + "、".join(roots) if roots else "日主未見通根")

    def hold(reason, why, condition):
        return _method("balance", "withheld", reason, f"扶抑暫緩，{why}。", evidence=evidence,
                       counter=[why], conditions=[condition])

    if s["exceptional"]["status"] in ("review", "candidate") or "one_sided" in strength["review_reasons"]:
        return hold("exceptional", "外格線索未排除，不能直接按強弱扶抑", "先確認或排除專旺、從勢與化氣")
    if state == "review":
        return hold("strength_open", "旺衰證據互有衝突，未能定強弱", "先核對根氣、沖合與分日司令")
    if len(strength["roots"]) == 1 and strength["root_clashes"]:
        return hold("root_clash", "日主唯一根支逢沖，根力未定", "先核實該根沖後是否仍可用")
    if state == "balanced":
        return _method("balance", "neutral", "balanced", "日主中和，扶抑不單獨指定方向。",
                       evidence=evidence, conditions=["若旺衰改判，須重新取向"])

    side = strength["support" if state == "strong" else "pressure"]
    counts = Counter(i["path"] for i in side)
    leaders = [k for k in _SIDES[state] if counts[k] == max(counts.values())]
    lead = leaders[0] if len(leaders) == 1 else None
    opposite = "weak" if state == "strong" else "strong"
    picks = _BALANCE[state, lead] if lead else _SIDES[opposite]
    label = "身強" if state == "strong" else "身弱"
    basis = label + ("、".join(CATEGORY[k] for k in leaders)) + ("為重" if lead else "並重")
    evidence.append(f"{basis}，見於{_spots([i for i in side if i['path'] in leaders])}")
    counter, conditions = [], ["旺衰判斷須成立，否則撤回"]
    rivals = [i for i in strength["pressure" if state == "strong" else "support"]
              if i.get("effective") in ("firm", "limited")]
    if rivals:
        counter.append(("克洩耗" if state == "strong" else "生扶") + f"一方也有透干通根，見{_spots(rivals)}")
    if strength.get("second_pass"):
        counter.append("旺衰經複判才有方向，初判證據互有衝突")
    seen = {i["element"] for i in strength["support"] + strength["pressure"]}
    absent = [rel[k] for k in picks if rel[k] not in seen]
    if absent:
        counter.append(f"{_names(_ordered(absent))}未見於透干或地支本氣")
        conditions.append("所取五行須有根氣才可論作用")
    if structure["command"]["status"] != "known":
        conditions.append("分日司令資料未備，補齊後須重核旺衰")
    elements = _ordered({rel[k] for k in picks})
    return _method("balance", "candidate", state, f"{basis}，扶抑取{_names(elements)}。", basis=basis,
                   candidates=elements, avoid={rel[k] for k in _SIDES[state]},
                   evidence=evidence, counter=counter, conditions=conditions)


def _peer_pattern(chart, s, rel, special, evidence, counter, conditions):
    """禄刃 months take an outside star. Day-master strength is not consulted."""
    god = _t(special["god"])
    evidence = [f"月令屬{god}，不入八格，另取透干之神", *evidence]

    def hold(reason, whys, condition, considered=()):
        return _method("pattern", "withheld", reason, f"{god}月取法暫緩，{whys[0]}。", evidence=evidence,
                       counter=[*whys, *counter], conditions=[condition, *conditions], considered=considered)

    if not s["structure"]["peer_month"]:
        return hold("school_split", ["戊己日火月兼有印格與祿刃兩說"], "先定所依流派")
    items = {i["code"]: i for i in special["counterevidence"]}
    if "month_clash" in items:
        return hold("month_clash", ["月令逢沖"], "先核實月令沖後是否仍可用")
    if "month_frame" in items and items["month_frame"]["element"] != rel["peers"]:
        return hold("month_frame", ["月令入他行會局"], "先核實會局是否改變月令用事")
    route, listed, involved, problems = _strong_route(_Screen(_stars(chart, s["structure"])), special["god"])
    considered = {rel[k] for k in listed}
    if problems:
        return hold("peer_route", [_PEER_PROBLEMS[p] for p in problems], "上述阻礙解除後才可取用", considered)
    rivals = [c["god"] for c in s["pattern"]["candidates"] if c["god"] not in SPECIAL
              and c["basis"] != "main_unexposed" and TEN_GOD_CATEGORY[c["god"]] not in involved]
    if rivals:
        return hold("competing", [f"月令另透{_t('、'.join(rivals))}，取法不同"], "先定月令取用之神", considered)
    basis = f"{god}月{_PEER_ROUTES[route]}"
    evidence.append("所需透干有根，未見此路列明的阻礙")
    return _method("pattern", "candidate", "peer_route", f"{basis}，格局取{_names(_ordered(considered))}。",
                   basis=basis, candidates=considered, avoid=[rel["peers"]], evidence=evidence, counter=counter,
                   conditions=["所取透干須保持有根，且不被合制", *conditions])


def _pattern(chart, s, rel):
    pattern = s["pattern"]
    decision, choices = pattern["decision"], pattern["candidates"]
    counter, conditions = _outside_note(s["exceptional"])
    evidence = []
    for c in choices:
        if c["god"] in SPECIAL:
            continue
        qi = c["evidence"][0]["positions"][0]
        exposed = [_at(p["role"], "stem") for p in c["evidence"][0]["positions"][1:]]
        evidence.append(f"月支{qi['branch']}藏{qi['char']}為{_t(c['god'])}，"
                        + ("透於" + "、".join(exposed) if exposed else "未透干"))

    def hold(reason, why, condition, considered=(), more=()):
        return _method("pattern", "withheld", reason, f"格局暫緩，{why}。", evidence=evidence,
                       counter=[why, *more, *counter], conditions=[condition, *conditions], considered=considered)

    if s["exceptional"]["status"] == "candidate":
        return hold("exceptional", "外格候選成立待核，不套用普通格", "先確認或排除外格")
    special = next((c for c in choices if c["god"] in SPECIAL), None)
    if special:
        return _peer_pattern(chart, s, rel, special, evidence, counter, conditions)

    def breaks(c):
        lines = []
        for b in c["ruling"]["breaks"]:
            # A frame, clash or binding is one relation, not several culprits.
            where = "、".join(_at(p["role"], "stem" if p["layer"] == "stem" else "branch") + p["char"]
                              for p in b["positions"])
            lines.append(f"{_t(c['god'])}格{_BREAKS[b['code']]}，涉{where}，{_GRADES[b['grade']]}")
        return lines

    if decision["status"] not in ("single", "preferred"):
        why = next(_PATTERN_HOLD[r] for r in decision["reasons"] if r in _PATTERN_HOLD)
        directions = {rel[TEN_GOD_CATEGORY[g]] for c in choices for g in c["support_gods"]}
        return hold("pattern_open", why, "先定一格並解決其破", directions, [x for c in choices for x in breaks(c)])

    chosen = next(c for c in choices if c["god"] == decision["god"])
    god, ruling = chosen["god"], chosen["ruling"]
    name = _t(god) + "格"
    supports = chosen["support_gods"]
    directions = {rel[TEN_GOD_CATEGORY[g]] for g in supports}
    counter[:0] = breaks(chosen) + [_PATTERN_NOTE[k] for k in dict.fromkeys(
        (*ruling["gaps"], *decision["reasons"])) if k in _PATTERN_NOTE]
    if len(choices) > 1:
        counter.append("另有" + "、".join(_t(c["god"]) + "格" for c in choices if c is not chosen) + "候選並見")
    if not supports:
        return hold("control_route", f"{name}見七殺，食傷制殺須另核，不沿用生財取法", "先核實食傷能否制殺")
    rows = [r for r in ruling["helper_audit"] if r["god"] in supports]
    usable = [r for r in rows if r["grade"] in ("effective", "limited")]
    impaired = [r for r in rows if r["grade"] == "open"]

    def stars(group):
        return "、".join(f"{_at(r['role'], 'stem' if r['layer'] == 'stem' else 'branch')}{r['char']}（{_t(r['god'])}）"
                         for r in group)

    if impaired:
        counter.append(f"相輔受損而不取：{stars(impaired)}")
    if not usable:
        return hold("helper_absent", f"{name}雖可論，相輔之神未見可用位置",
                    f"須有根且不受制的{_names(_ordered(directions))}方可相輔", directions)
    evidence.append(f"取{name}，相輔見於{stars(usable)}")
    if any(r["grade"] == "limited" for r in usable):
        limited = [r for r in usable if r["grade"] == "limited"]
        counter.append(f"相輔力量或位置受限：{stars(limited)}")
        conditions.insert(0, "受限的相輔須核實根氣與位置")
    avoid = [rel[_PATTERN_AVOID[god]]]
    if god == "伤官" and rel["peers"] == "metal":
        # 金水伤官喜见官 is a recognised exception. Do not list it as damage.
        avoid = []
        counter.append("金水傷官是否忌官，各家取法不同，未列禁忌")
    elements = _ordered({STEM_ELEMENT[r["char"]] for r in usable})
    return _method("pattern", "candidate", "ordinary", f"{name}以相輔成格，取{_names(elements)}。",
                   basis=name + "求相輔", candidates=elements, avoid=avoid, evidence=evidence, counter=counter,
                   conditions=[f"{name}須成立，改取他格即撤回", *conditions])


def _climate(chart, s):
    climate = s["climate"]
    head = f"{climate['day']}日生於{climate['month']}月" if climate["status"] != "withheld" else ""
    evidence = [head]
    checks = climate["checks"]
    shortlist = [c["element"] for c in checks]
    if checks:
        evidence.append("月令調候表查" + "、".join(c["stem"] for c in checks))
    if climate["status"] != "assessed":
        split = _t(climate.get("split") or "節氣").replace("谷雨", "穀雨")
        return _method("climate", "withheld", "phase", f"調候暫緩，{split}前後取法不同而節氣分段未明。",
                       evidence=evidence, counter=[f"{split}前後的調候次序不同"], considered=shortlist,
                       conditions=[f"先核實出生在{split}之前或之後"])
    needs = climate["constraints"]
    if not needs:
        return _method("climate", "neutral", "mild", "寒熱燥濕未偏，調候不單獨指定方向。", considered=shortlist,
                       evidence=evidence, conditions=["調候表只供查核，不能單憑缺干取用"])
    words = "、".join(_CONDITIONS[k] for k in climate["conditions"])
    evidence.append(f"原局月令與地支偏{words}")

    def hold(reason, why, condition):
        return _method("climate", "withheld", reason, f"調候暫緩，{why}。", evidence=evidence,
                       counter=[why], conditions=[condition], considered=needs)

    if len(needs) > 1:
        return hold("mixed", "寒暖與燥濕所需五行相反", "先分清寒熱與燥濕孰急")
    need, = needs
    excess = "water" if need == "fire" else "fire"
    counts = Counter(p[k] for p in chart["pillars"].values() for k in ("stem_element", "branch_element"))
    if counts[need] >= 3 and counts[need] > counts[excess]:
        return _method("climate", "neutral", "already_met", f"{ZH[need]}已多於{ZH[excess]}，調候不再增取。",
                       evidence=[*evidence, f"八字明見{ZH[need]} {counts[need]} 處、{ZH[excess]} {counts[excess]} 處"],
                       considered=needs, conditions=["若其中多數位置無力，須重核寒熱"])
    if need not in shortlist and shortlist[0] == excess:
        return hold("table_conflict", f"寒熱需{ZH[need]}，調候表卻先查{ZH[excess]}", "先定以寒熱或日干月令表為準")
    thermal = climate.get("thermal")
    if thermal and thermal["state"] in ("blocked", "unsupported"):
        return hold("thermal_" + thermal["state"], _THERMAL[thermal["state"]],
                    f"先解除牽制或補足生源，{ZH[need]}才可調候")
    counter, conditions = _outside_note(s["exceptional"])
    evidence.append(f"八字明見{ZH[need]} {counts[need]} 處")
    if thermal:
        evidence.append(f"寒熱與燥濕並重，{ZH[need]}的狀態為{_THERMAL[thermal['state']]}")
    if not counts[need]:
        counter.append(f"原局明處未見{ZH[need]}，需求不等於已有作用")
    if need not in shortlist:
        counter.append(f"調候表未列{ZH[need]}，只由寒熱條件支持")
    avoid = [excess]
    if excess in shortlist:
        avoid = []
        counter.append(f"調候表亦查{ZH[excess]}，因此不列為禁忌")
    conditions.insert(0, f"{ZH[need]}須有根氣或生源，並能到達失衡處")
    basis = f"{climate['month']}月偏{words}"
    return _method("climate", "candidate", "season", f"{basis}，調候取{ZH[need]}。", basis=basis,
                   candidates=[need], avoid=avoid, evidence=evidence, counter=counter, conditions=conditions)


def _remedy(s, rel):
    """病 is a concentrated element, whichever side it takes. 药 restrains it."""
    items = sorted(s["strength"]["support"] + s["strength"]["pressure"],
                   key=lambda i: (ROLES.index(i["role"]), i["part"] == "branch"))
    counts = Counter(i["element"] for i in items)
    month = next(i["element"] for i in items if (i["role"], i["part"]) == ("month", "branch"))
    top = max(counts.values())
    evidence = ["日干以外七處明見 " + "、".join(f"{ZH[e]} {counts[e]}" for e in ELEMENTS if counts[e])]
    sick = [e for e in ELEMENTS if counts[e] == top and (top >= 4 or (top == 3 and e == month))]
    if not sick:
        return _method("remedy", "neutral", "no_concentration", "未見一行集中成病，病藥不指定方向。",
                       evidence=evidence, conditions=["格局成破所需救應另見格局一法"])
    disease = sick[0]
    if top == 3 and list(counts.values()).count(3) > 1:
        tied = _ordered(e for e in counts if counts[e] == 3)
        return _method("remedy", "withheld", "tied", f"病藥暫緩，{_names(tied)}並重，未能定何者為病。",
                       evidence=evidence, counter=[f"{_names(tied)}同為三處"], conditions=["先分清何者為患"])
    medicine = next(e for e in ELEMENTS if CONTROLS[e] == disease)
    feeder = next(e for e in ELEMENTS if GENERATES[e] == disease)
    path = next(k for k in rel if rel[k] == disease)
    targets = [i for i in items if i["element"] == disease]
    basis = f"{ZH[disease]}（{CATEGORY[path]}）集中為病"
    evidence.append(f"{basis}，見於{_spots(targets)}")
    counter, conditions = _outside_note(s["exceptional"])

    def hold(reason, why, condition):
        return _method("remedy", "withheld", reason, f"病藥暫緩，{why}。", evidence=evidence,
                       counter=[why, *counter], conditions=[condition, *conditions], considered=[medicine])

    if s["exceptional"]["status"] == "candidate":
        return hold("exceptional", "外格候選可能以順勢為用，不宜先去其旺神", "先確認或排除外格")
    actors = [_control(i, targets, s["structure"], s["flow"]) for i in items if i["element"] == medicine]
    if not actors:
        return hold("medicine_absent", f"{basis}，原局明處未見{ZH[medicine]}為藥",
                    f"須有根的{ZH[medicine]}能制到病處")

    def describe(a):
        role, part = a["position"].split(".")
        return _spots([dict(role=role, part=part, glyph=a["glyph"], god=a["god"])])

    for a in actors:
        if a["limits"]:
            counter.append(f"{describe(a)}：{'、'.join(_REACH[k] for k in a['limits'])}")
    able = [a for a in actors if a["grade"] != "blocked"]
    if not able:
        return hold("medicine_blocked", f"{basis}，{ZH[medicine]}雖見而無力制病", "先解除藥神所受牽制")
    evidence.append(f"{ZH[medicine]}剋{ZH[disease]}，可用位置為{'、'.join(map(describe, able))}")
    if top >= 4 and len(able) == 1:
        counter.append("病處多而藥只有一處，須防力量不足")
    if all(a["grade"] == "limited" for a in able):
        conditions.insert(0, "藥力受限，須核實根氣、位置與牽制")
    conditions.insert(0, f"{ZH[disease]}確屬為患，並非格局所需")
    return _method("remedy", "candidate", "concentration", f"{basis}，病藥取{ZH[medicine]}。", basis=basis,
                   candidates=[medicine], avoid=[disease, feeder], evidence=evidence, counter=counter,
                   conditions=conditions)


def _pair(left, right):
    """Return the first concrete clash between two completed readings, if any."""
    def contradicted(a, b):
        hit = [e for e in a["candidates"] if e in b["avoid"]]
        return hit and f"{a['name']}因{a['basis']}取{_names(hit)}，{b['name']}因{b['basis']}忌{_names(hit)}"

    reasons = [x for x in (contradicted(left, right), contradicted(right, left)) if x]
    row = dict(left=left["id"], right=right["id"])
    if reasons:
        return dict(row, kind="opposed", reason="；".join(reasons) + "。")
    if set(left["candidates"]).isdisjoint(right["candidates"]):
        text = (f"{left['name']}因{left['basis']}取{_names(left['candidates'])}，"
                f"{right['name']}因{right['basis']}取{_names(right['candidates'])}，兩者沒有共同方向")
        checks = [f"{ZH[a]}又剋{ZH[b]}" for x, y in ((left, right), (right, left))
                  for a in x["candidates"] for b in y["candidates"] if CONTROLS[a] == b]
        return dict(row, kind="disjoint", reason="，".join([text, *checks]) + "。")
    return None


def _compare(methods):
    active = [m for m in methods if m["status"] == "candidate"]
    result = dict(status="insufficient", common=[], summary="", conflicts=[], overlaps=[],
                  compared=[m["id"] for m in active])
    names = "、".join(m["name"] for m in active)
    if len(active) < 2:
        result["summary"] = (f"只有{names}提出方向，不足以比較流派。" if active else
                             "四法均未提出可比較的方向。")
        return result
    for left, right in combinations(active, 2):
        if clash := _pair(left, right):
            result["conflicts"].append(clash)
        shared = [e for e in left["candidates"] if e in right["candidates"]]
        if shared:
            result["overlaps"].append(dict(left=left["id"], right=right["id"], elements=shared))
    # An element that any compared school rejects is not common ground.
    rejected = {e for m in active for e in m["avoid"]}
    result["common"] = _ordered(set.intersection(*(set(m["candidates"]) for m in active)) - rejected)
    if result["common"] and not result["conflicts"]:
        result.update(status="agreement", summary=f"{names}同取{_names(result['common'])}，仍以各法條件成立為前提。")
    elif result["overlaps"]:
        shared = _ordered({e for x in result["overlaps"] for e in x["elements"]})
        involved = {x[side] for x in result["overlaps"] for side in ("left", "right")}
        joined = "、".join(m["name"] for m in active if m["id"] in involved)
        result.update(status="partial", summary=f"{joined}在{_names(shared)}有交集，其餘分歧保留。")
    else:
        result.update(status="divergent", summary=f"{names}取向分歧，沒有共同方向。")
    return result


def analyze_schools(chart, core=None):
    """Compare four independent readings. JSON-safe, with both arguments untouched.

    `core` is an optional `analyze_core(chart)` result. Only its evidence stages
    are read. ValueError means it is incomplete or belongs to other pillars.
    """
    s = _stages(chart, core)
    holds = _time_holds(chart, s["structure"])
    if holds:
        why = [_TIME[k][0] for k in holds]
        methods = [_method(k, "withheld", holds[0], f"{name}暫緩，{why[0]}。", counter=why,
                           conditions=[_TIME[x][1] for x in holds]) for k, name in METHODS.items()]
    else:
        rel = _relations(chart["day_master"]["element"])
        methods = [_balance(chart, s, rel), _pattern(chart, s, rel), _climate(chart, s), _remedy(s, rel)]
    return dict(methods=methods, **_compare(methods))
