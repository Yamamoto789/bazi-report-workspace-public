"""Multi-turn question answering over the deterministic Bazi modules.

No model, network or storage. Each turn plans which findings the question needs,
follows their unresolved premises into other modules, and states a conclusion
only when the engine did. Retrieved sources never influence a conclusion.
"""
import datetime as dt
import re
from itertools import zip_longest

from bazi_climate import climate_lines
from bazi_core import analyze_core
from bazi_arbitration import arbitrate
from bazi_conclusion import conclude, comparison, period_assessment, TIERS
from bazi_decision import WHY, decision_lines
from bazi_engine import CONTROLS, GENERATES, TEN_GOD_CATEGORY, branch_relations, time_variants
from bazi_exceptional import exceptional_lines
from bazi_flow import flow_lines
from bazi_pattern import pattern_lines
from bazi_period import period_lines
from bazi_remedy import remedy_lines
from bazi_roles import role_lines
from bazi_schools import analyze_schools
from bazi_strength import LABELS as STRENGTH, strength_lines
from bazi_transform import transform_lines
from bazi_yongshen import yongshen_lines

ZH = dict(zip(GENERATES, "木火土金水"))
ELEMENT = {zh: e for e, zh in ZH.items()}
ROLE = dict(year="年", month="月", day="日", hour="時", decade="大運", annual="流年")
PATHS = dict(peers="比劫", output="食傷", wealth="財星", authority="官殺", resource="印星")

# Engine text is simplified. 丑 and 干 keep their form as branch and stem terms.
_HANT = str.maketrans(
    "与专业两严个临为争于仅从优会伤儿关养内冲决凭则剑动势区华协单占参发变后处备复头夺实审对将尽属岁带并库应"
    "开强当径惊执拨择挥损换据数断无时显暂杀杂权条来杨构标气没泄润涧湿灯炉热牵独现盖盘确碍禄种稳穑类约级纳绊经结绝续"
    "缓胜舍节药虚虽蛰蜡补见规计认让议记论设证试诠详说请调负财贪贵资赋赖转较辅边达过运还这进远连选遥邻钏钗钟链锋键长"
    "问闲间阳际随难雳项顺须题马驿骤齐综职钱恋爱赚离学么样几龄帮报历讲谁览检错验质疗宫总买卖亲妇创释测吗图寿险讼诉诊怀点"
    "财给写听觉帐层坏乐东兴简体衝",
    "與專業兩嚴個臨為爭於僅從優會傷兒關養內沖決憑則劍動勢區華協單佔參發變後處備複頭奪實審對將盡屬歲帶並庫應"
    "開強當徑驚執撥擇揮損換據數斷無時顯暫殺雜權條來楊構標氣沒洩潤澗濕燈爐熱牽獨現蓋盤確礙祿種穩穡類約級納絆經結絕續"
    "緩勝捨節藥虛雖蟄蠟補見規計認讓議記論設證試詮詳說請調負財貪貴資賦賴轉較輔邊達過運還這進遠連選遙鄰釧釵鐘鏈鋒鍵長"
    "問閒間陽際隨難靂項順須題馬驛驟齊綜職錢戀愛賺離學麼樣幾齡幫報歷講誰覽檢錯驗質療宮總買賣親婦創釋測嗎圖壽險訟訴診懷點"
    "財給寫聽覺帳層壞樂東興簡體沖")

TOPICS = {
    "四法": r"裁決|優先取法|哪一?法優先|先用哪一?法|先採哪一?法|流派取捨|哪一?派優先|取法先後|四法|四種取法|各派|流派|各法|分歧|四[派家]|異同|扶抑|(?:格局|病藥|調候)法",
    "旺衰": r"旺衰|身[強弱旺]|強弱|日主|得令|通根|根氣|偏[強弱]|司令",
    "格局": r"格局|[成破取定]格|什麼格|(?:正官|七殺|[正偏]?財|[正偏]?印|食神|傷官|建祿|祿刃|羊刃|月劫)格|相神",
    "外格": r"外格|專旺|化氣格|從[強弱財殺兒勢格旺]",
    "用神": r"用神|取用|喜用|喜忌|[忌喜仇閒]神|扶抑|[補缺](?:[木火土金水]|什麼|哪)|五行(?!流通)",
    "調候": r"調候|寒[暖熱冷濕]|燥濕|[太偏過][寒熱冷燥濕]",
    "合化": r"合化|合絆|[六三半五相爭]合|三會|會局|合局|[相逢]?沖|相刑|相害|化(?=[木火土金水])",
    "病藥": r"病藥|制化|救應|有病|病在|何藥",
    "流通": r"流通|通關|阻隔|相生",
    "歲運": r"歲運|大運|流年|運勢|運程|[交換起走行]運|何時|什麼時候|哪一?[年步]|時機",
    "事業": r"事業|工作|職業|職場|升遷|創業|轉職|行業|官運",
    "財運": r"財運|財富|賺錢|收入|求財|發財|投資|理財",
    "婚姻": r"婚姻|感情|姻緣|結婚|戀愛|配偶|桃花|離婚|夫妻|伴侶",
    "子女": r"子女|孩子|兒女|生育|懷孕",
    "學業": r"學業|考試|讀書|學習|升學",
    "健康": r"健康|疾病|身體|壽命|手術|生病",
    "覆核": r"[覆複復]核|反證|矛盾|推翻|再查|再確認|檢查|驗證|準確|可靠|確定嗎|算錯|說錯|不對|時辰",
    "綜合": r"綜合|報告|整體|全面|總結|完整|全盤|總論",
}
DOMAINS = {
    "事業": ("authority", "resource", "output"),
    "財運": ("wealth", "output", "peers"),
    "學業": ("resource", "output"),
    "健康": (),
    # Spouse and children stars are resolved from the chart's gender.
    "婚姻": None,
    "子女": None,
}
TOOL = {"旺衰": "strength", "格局": "pattern", "外格": "exceptional", "用神": "yongshen",
        "調候": "climate", "合化": "transform", "病藥": "remedy", "流通": "flow"}
TITLE = {tool: topic for topic, tool in TOOL.items()} | {
    "roles": "五行喜忌", "period": "歲運分段", "audit": "覆核"}
NATAL_ORDER = ["strength", "pattern", "exceptional", "climate", "transform", "flow", "remedy", "yongshen", "roles"]
# A year cannot rewrite these natal findings.
NATAL_ONLY = {"旺衰", "格局", "外格", "調候"}
NEGATIVE = ("impaired", "feeds_pressure", "possible_feed", "blocked_bridge", "separate_relief")
FOLLOW = [
    ({"season", "summer_metal", "thermal_priority", "thermal_blocked", "source",
      "winter_wood", "summer_wood", "phase", "profile"}, ["climate"]),
    ({"roots", "time"}, ["strength", "transform"]),
    ({"outside", "outside_open"}, ["exceptional", "strength"]),
    ({"remedy", "limited_remedy", "feeds_pressure", "possible_feed", "remedy_missing",
      "remedy_blocked", "remedy_limited", "weak_wealth", "weak_resource",
      "strong_peers", "strong_resource"}, ["remedy"]),
    ({"bridge", "blocked_bridge"}, ["flow"]),
    ({"effective_helper", "limited_helper", "helpers", "common", "impaired", "converged", "peer"}, ["pattern"]),
    ({"dispute", "tie", "thin"}, ["strength", "pattern", "climate"]),
    ({"balance"}, ["strength"]),
]
GRADES = ("有力", "受限", "受阻", "缺位", "中斷")
DETAIL = r"為什麼|為何|怎麼看|理由|依據|證據|詳細|展開|細說|具體"
YEAR_LIMIT = 10


def _t(text):
    return text.translate(_HANT).replace("合並", "合併").replace("其余", "其餘").replace("標准", "標準")


def _normal(question):
    return _t(question).replace("两", "兩").replace("甚麼", "什麼").replace("什么", "什麼").replace("优", "優").replace("采哪", "採哪")


def _names(elements):
    return "、".join(ZH[e] for e in elements)


def _finding(conclusion, evidence=(), counter=(), limits=(), rows=()):
    return dict(conclusion=conclusion, rows=list(rows), evidence=list(evidence),
                counter=list(counter), limits=list(limits))


# Natal tools. Each separates a finding from the evidence against it.

def _strength(chart, core, q):
    s = core["strength"]
    lines = [_t(x) for x in strength_lines(s, "中文")]
    helps = ("生扶 ·", "日主通根 ·", "天干生扶 ·")
    drains = ("克洩耗 ·",)
    against = {"strong": drains, "weak": helps}.get(s["status"], ())
    counter = [x for x in lines[1:] if x.startswith(against + ("根支逢沖",)) and "未見" not in x]
    if s["status"] in ("balanced", "review"):
        counter += ["生扶與克洩耗並存，不能只取一邊斷強弱"]
    limits = ["月令只是其中一項，不單憑得令或字數斷旺衰"]
    if s.get("possible"):
        limits.append("時辰未知，各候選時辰的初判為" + _t("、".join(STRENGTH[k][0] for k in s["possible"])))
    return _finding(lines[0], [x for x in lines[1:] if x not in counter], counter, limits)


def _pattern(chart, core, q):
    lines = [_t(x) for x in pattern_lines(core["pattern"], "中文")]
    evidence, counter, limits = [], [], []
    for line in lines[1:]:
        if line.startswith("待核"):
            limits.append(line)
            continue
        name, _, body = line.partition(" · ")
        head, _, rest = body.partition("反證：")
        objection, _, ruling = rest.partition("裁決：")
        if not rest:
            head, _, ruling = body.partition("裁決：")
        evidence.append(f"{name} · {head.strip()}")
        for label, text in (("反證", objection), ("裁決", ruling)):
            if text.strip():
                counter.append(f"{name} · {label} · {text.strip()}")
    asked = [g for g in ("正官", "七殺", "正財", "偏財", "正印", "偏印", "食神", "傷官") if g + "格" in q]
    present = {_t(c["god"]) for c in core["pattern"]["candidates"]}
    for god in asked:
        counter.insert(0, f"你問的{god}格" + ("在候選之列，成立與否看下列證據與裁決" if god in present
                                               else "不在本盤月令候選之列"))
    return _finding(lines[0], evidence, counter, limits)


def _exceptional(chart, core, q):
    x = core["exceptional"]
    lines = [_t(line) for line in exceptional_lines(x, "中文")]
    if x["status"] == "candidate":
        return _finding("外格屬候選，前提成立才可順其主勢", lines, ["任何一項前提不成立，即撤回外格並回到普通取法"])
    if x["status"] == "review":
        return _finding("外格仍有爭議，不能定為從格或專旺", lines, ["反證未排除，普通格與外格取法不可混用"])
    if core["structure"]["unknown_hour"]:
        return _finding("時辰未知，暫緩判斷外格", lines)
    return _finding("未見足以進入外格核查的條件，仍按普通格局看", lines or [_t(strength_lines(core["strength"], "中文")[0])])


def _climate(chart, core, q):
    lines = [_t(x) for x in climate_lines(core["climate"], "中文")]
    counter = [x for x in lines[1:] if "未見" in x]
    primary = core["conclusion"]["primary"]
    wanted = core["climate"].get("constraints") or []
    if len(wanted) > 1:
        counter.insert(0, lines[1])
    elif primary and wanted and primary not in wanted:
        counter.append(f"調候指向{_names(wanted)}，與原局候選{ZH[primary]}不同，兩者須分開看")
    return _finding(lines[0], [x for x in lines[1:] if x not in counter], counter,
                    ["見到調候五行不等於有力，仍須核根氣與生源"])


def _transform(chart, core, q):
    result = core["transform"]
    lines = [_t(x) for x in transform_lines(result, "中文")]
    if result["status"] == "withheld" or not result["events"]:
        return _finding(lines[0])
    states = [e["state"] for e in result["events"]]
    good = [x for x, s in zip(lines, states) if s in ("transformed", "bound", "combined")]
    n = states.count("transformed")
    head = (f"原局有 {n} 組在本項目規則下合化條件齊備" if n else
            f"原局有 {len(states)} 組相合關係，沒有一組可判為合化")
    return _finding(head, good, [x for x in lines if x not in good], ["見合不等於化，須同看月令、位置、爭合與沖克"])


def _flow(chart, core, q):
    lines = [_t(x) for x in flow_lines(core["flow"], "中文")]
    if core["flow"]["status"] == "withheld":
        return _finding(lines[0])
    good = [x for x in lines if x.startswith("流通有力")]
    rest = [x for x in lines if x not in good]
    return _finding(f"原局有 {len(good)} 條有力路徑，其餘 {len(rest)} 條須看限制" if good else
                    "原局未見毫無阻隔的有力流通路徑", good, rest, ["流通只說明五行能否傳遞，不能單獨定用神"])


def _remedy(chart, core, q):
    r = core["yongshen"]["remedy"]
    lines = [_t(x) for x in remedy_lines(r, "中文")]
    if r["hold"]:
        return _finding(lines[0], lines[1:])
    counter = [x for x in lines if any(k in x for k in ("受限", "受阻", "缺位", "反助"))]
    rest = [x for x in lines if x not in counter]
    if not r["pressures"]:
        return _finding(lines[0], lines[1:]) if not counter else _finding("只見條件性制化線索，未構成定論", rest, counter)
    good = [p for p in r["pressures"] if p["grade"] == "effective"]
    found = f"其中 {len(good)} 處制化有力" if good else "未見有力的制化路徑"
    return _finding(f"見 {len(r['pressures'])} 處失衡，{found}", rest, counter,
                    ["制化只說明作用，取用還須合看格局與調候"])


def _yongshen(chart, core, q):
    y, d = core["yongshen"], core["yongshen"]["decision"]
    lines = [_t(x) for x in yongshen_lines(y, "中文")]
    final = core["conclusion"]
    head = final["summary"]
    own = [_t(x) for x in decision_lines(d, "中文")]
    evidence = [comparison(final)] + ["既有取用 · " + x for x in own[1:] if not x.startswith("僅供")]
    evidence += [x for x in lines if x not in own and not x.startswith(("一般取用限制", "明見", "用神候選"))]
    counter = [f"{ZH[e]} · {_t(WHY[code][0])}" for e, codes in d["evidence"].items()
               for code in codes if code in NEGATIVE]
    primary = final["primary"]
    if primary:
        if y["balance"] and primary not in y["balance"]:
            counter.append(f"候選{ZH[primary]}不在扶抑方向（{_names(y['balance'])}）之內")
        if y["pattern_support"] and primary not in y["pattern_support"]:
            counter.append(f"格局相輔方向為{_names(y['pattern_support'])}，與候選{ZH[primary]}不同")
        if not counter:
            counter.append("若旺衰、成破或制化的前提被推翻，首選須撤回")
    else:
        counter.insert(0, "依據不足或互相牴觸，不指定單一用神")

    for zh in _asked_elements(q):
        e = ELEMENT[zh]
        if primary == e:
            text = "此方向的成立程度見上述結論"
        else:
            codes = d["evidence"].get(e, [])
            text = "；".join(_t(WHY[c][0]) for c in codes) or "未取得支持依據"
            text += "，但未列首選" + ("，既有取用列為次選" if e in d["alternatives"] else "")

        head += f"。就你問的{zh}，{text}"
    limits = ["既有取用 · " + x for x in lines if x.startswith("一般取用限制")]
    limits.append({"supported": "交叉支持仍是規則判斷，不是應驗保證",
                   "provisional": "條件性候選僅供覆核，不作補益建議"}.get(TIERS[final["status"]], "取用未決期間，不宜據此補益或避忌"))
    return _finding(head, evidence, counter, limits)


def _roles(chart, core, q):
    if core["conclusion"]["status"] != "agreed" and core["roles"]["scenarios"]:
        return _finding("取用尚未確定，暫不推定喜忌", [core["conclusion"]["summary"]])
    lines = [_t(x) for x in role_lines(core["roles"], "中文")]
    if not core["roles"]["scenarios"]:
        return _finding(lines[0])
    return _finding("喜忌只按已通過條件的候選逐案推演", lines[1:],
                    [x for x in lines[1:] if "不能據此避用" in x], [lines[0]])


NATAL = dict(strength=_strength, pattern=_pattern, exceptional=_exceptional, climate=_climate,
             transform=_transform, flow=_flow, remedy=_remedy, yongshen=_yongshen, roles=_roles)


def _asked_elements(q):
    """Elements the user names as a choice, not inside 水平, 金錢 or a day stem."""
    found = re.findall(r"(?:用神|不是|為何不|為什麼不|應該是|應為|是否|是不是|[用補選取喜忌缺行屬])[是為用選取喜忌]*"
                       r"([木火土金水])(?![平錢地星果額融局])", q)
    return list(dict.fromkeys(found))


def _domain_paths(topic, chart):
    male = chart["meta"].get("gender") == "Male"
    if topic == "婚姻":
        return ("wealth",) if male else ("authority",)
    if topic == "子女":
        return ("authority",) if male else ("output",)
    return DOMAINS[topic]


def _relations(role, branch, pillars):
    out = []
    for k, p in pillars.items():
        if p and k != role:
            out += [f"{ROLE[role]}支{branch}與{ROLE[k]}支{p['branch']} · {_t(x)}"
                    for x in branch_relations([branch, p["branch"]])]
    return out


def _domain(topic, chart, core):
    if topic == "健康":
        return _finding("命盤不能診斷疾病、推算壽命或決定治療", [],
                        ["五行偏枯與具體疾病之間沒有可在此驗證的對應"], ["身體不適請就醫，以專業診斷為準"])
    paths = _domain_paths(topic, chart)
    label = "、".join(PATHS[p] for p in paths)
    grade = dict(firm="有力", limited="有限", fragile="微弱", none="無根")
    evidence, weak, seen = [], [], set()
    for x in core["strength"]["support"] + core["strength"]["pressure"]:
        if x["path"] not in paths:
            continue
        seen.add(x["path"])
        line = f"{ROLE[x['role']]}{'干' if x['part'] == 'stem' else '支'}{x['glyph']} · {_t(x['god'])}"
        if x.get("effective"):
            line += " · 作用" + grade.get(x["effective"], "待核")
        (weak if x.get("effective") in ("fragile", "none") else evidence).append(line)
    for k, p in chart["pillars"].items():
        for h in (p["hidden"][1:] if p else ()):
            path = TEN_GOD_CATEGORY[h["ten_god"]]
            if path in paths and path not in seen:
                weak.append(f"{ROLE[k]}支{p['branch']}藏{h['stem']} · {_t(h['ten_god'])}，僅為藏氣")
    if topic == "婚姻":
        day = chart["pillars"]["day"]["branch"]
        evidence.append(f"夫妻宮為日支{day}")
        weak += _relations("day", day, chart["pillars"])
    d = core["conclusion"]
    if d["primary"]:
        path = next(p for p, e in _elements(chart).items() if e == d["primary"])
        note = f"原局候選{ZH[d['primary']]}屬{PATHS[path]}，" + (
            "與此題所看的星同類，但仍屬條件判斷" if path in paths else "不是此題所看的星，不能互相代替")
    else:
        note = "整體用神未決，不把相關十神直接列為喜或忌"
    limits = ["十神與宮位只提供觀察方向，不能斷定事件、對象或金額"]
    if topic in ("婚姻", "子女"):
        limits.append("配偶星與子女星按傳統男女取法，流派並不一致")
    if topic == "財運":
        limits.append("不構成投資建議")
    head = f"{topic}主要看{label}" + ("，原局有可核對的位置" if seen else "，原局主位未見，只能查藏氣")
    return _finding(head, evidence, weak + [note], limits)


def _elements(chart):
    day = chart["day_master"]["element"]
    return dict(peers=day, output=GENERATES[day], wealth=CONTROLS[day],
                authority=next(e for e in CONTROLS if CONTROLS[e] == day),
                resource=next(e for e in GENERATES if GENERATES[e] == day))


# Time references

_NUM = r"(?:[0-9]+|[零〇一二兩三四五六七八九十百千]+)"
_GZ = r"[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]"


def _number(text):
    if text.isascii():
        return int(text[:6])  # Larger numbers already exceed every supported range.
    digits = "零一二三四五六七八九"
    text = text.replace("兩","二").replace("〇","零")
    if len(text)==1 and text in digits:
        return digits.index(text)
    match = re.fullmatch(r"([一二三四五六七八九]?)十([一二三四五六七八九]?)", text)
    if match:
        return digits.index(match[1] or "一") * 10 + digits.index(match[2] or "零")
    return -1


def _segments(chart, year):
    return [(i, j) for i, c in enumerate(chart["luck"]["da_yun"])
            for j, a in enumerate(c["liu_nian"]) if a["year"] == year]


def _segment_on(chart, day):
    day = day.isoformat()
    return [(i, j) for i, c in enumerate(chart["luck"]["da_yun"])
            for j, a in enumerate(c["liu_nian"]) if a["start_date"] <= day < a["end_date"]]


def _period_reference(chart, q, last_year, today, last_segments=()):
    """Resolve an explicit cycle first. Never silently substitute another date."""
    cycles = chart["luck"]["da_yun"]
    compact = re.sub(r"\s+", "", q)
    named = re.findall(rf"({_GZ})(?:這一?步|那一?步)?大?運|大運(?:是|為)?({_GZ})(?!年|流年)", compact)
    ordinals = re.findall(rf"第({_NUM})(?:[步個]大?運|大運|步(?!驟))", compact)
    indices = {_number(n)-1 for n in ordinals}
    for pre, post in named:
        indices.add(next((i for i,c in enumerate(cycles) if c["ganzhi"] == (pre or post)), -1))
    relative = re.search(r"[上下]一?[步個]?(?:大運|運)|[上下]一步", compact)
    mentioned = re.search(r"[這那該]一?[步個]?大運", compact)
    if not indices and (relative or mentioned):
        prior = {seg[0] for seg in last_segments if isinstance(seg,(tuple,list)) and len(seg)==2
                 and type(seg[0]) is int and 0 <= seg[0] < len(cycles)}
        if len(prior)>1:
            return dict(years=[], segments=[], notes=["上一輪橫跨多步大運，請指定起算的大運"])
        now = next((i for i,_ in _segment_on(chart,today)),
                   len(cycles) if today.isoformat() >= cycles[-1]["end_date"] else -1)
        offset = 0 if not relative else -1 if relative[0][0] == "上" else 1
        indices.add(next(iter(prior), now) + offset)
    if any(i < 0 or i >= len(cycles) for i in indices):
        return dict(years=[], segments=[], notes=["所問大運不在已列範圍，請核對干支或步數"])
    if len(indices)>1:
        return dict(years=[], segments=[], notes=["指定了不同的大運，請分開查詢"])
    index = next(iter(indices), None)
    ref = _year_reference(chart, compact, last_year, today, index)
    if index is not None:
        if ref is None:
            return dict(years=[], segments=[(index,None)], notes=[])
        ref["segments"] = [s for s in ref["segments"] if s[0]==index]
        if not ref["segments"]:
            ref["notes"].append("所問時間與指定大運沒有重疊")
    return ref


def _year_reference(chart, q, last_year, today, index):
    """Explicit years, segments and disclosures, or None when no period is named."""
    cycles = chart["luck"]["da_yun"]
    q = re.sub(r"\d{4}(?:[年/-]\d{1,2}[月/-]\d{1,2}[日號]?|年)?\s*(?:出生|生(?=[的人，。,\s]|$))", "", q)
    match = re.search(r"(?<!\d)(\d{4})[年/-](\d{1,2})[月/-](\d{1,2})(?!\d)", q)
    if match:
        try:
            day = dt.date(*map(int, match.groups()))
        except ValueError:
            return dict(years=[], segments=[], notes=[f"{match.group()}不是有效日期"])
        segments = _segment_on(chart, day)
        # A January segment can belong to the previous solar year.
        year = cycles[segments[0][0]]["liu_nian"][segments[0][1]]["year"] if segments else day.year
        return dict(years=[year], segments=segments,
                    notes=[f"按 {day.isoformat()} 所在的交運與立春分段取一段"])
    notes = []
    if re.search(r"\d{1,2}月|流月|每個?月|哪個?月", q):
        notes.append("現有模組只到流年，未計流月")
    y4 = r"(?<!\d)((?:1[89]|2[01])\d\d)(?!\d)"
    span = re.search(y4 + r"年?\s*(?:到|至|-|–|—|~)\s*" + y4, q)
    years = []
    if span:
        a, b = sorted(map(int, span.groups()))
        years = list(range(a, b + 1))
    else:
        years = [int(y) for y in re.findall(y4, q)]
    if not years and re.search(r"(?<!\d)\d{4}年",q) and not re.search(r"未來|往後|接下來|今後|近",q):
        return dict(years=[], segments=[], notes=["年份超出可查範圍"])
    base = last_year or today.year
    for word, year in (("大前年", today.year - 3), ("大後年", today.year + 3), ("前年", today.year - 2),
                       ("後年", today.year + 2), ("去年", today.year - 1), ("今年", today.year),
                       ("本年", today.year), ("明年", today.year + 1),
                       (r"下一年|次年|隔年|後一年", base + 1), (r"上一年|前一年", base - 1)):
        if re.search(word, q) and not (word in ("前年", "後年") and "大" + word in q):
            years.append(year)
    match = re.search(r"(?:未來|往後|接下來|今後|近)的?(\d+|[兩一二三四五六七八九十])年", q)
    if match:
        n = min(YEAR_LIMIT + 1, max(1, _number(match.group(1))))
        years += range(today.year, today.year + n)
        notes.append(f"「{match.group()}」由 {today.year} 年起算")
    annuals = [a for c in cycles for a in c["liu_nian"]]
    for age in re.findall(rf"({_NUM})歲", q):
        hit = next((a["year"] for a in annuals if a["age"] == _number(age)), None)
        notes.append(f"{age} 歲按虛歲計" + ("" if hit else "，不在所列大運內"))
        if hit is None:
            return dict(years=[], segments=[], notes=notes)
        years.append(hit)
    for pre, post in re.findall(rf"({_GZ})(?:流年|年(?![柱干支生月]))|流年({_GZ})", q):
        gz = pre or post
        pool = annuals if index is None else cycles[index]["liu_nian"]
        hits = {a["year"] for a in pool if a["ganzhi"] == gz}
        if years:
            hits.intersection_update(years)
        if not hits:
            return dict(years=[], segments=[], notes=notes+[f"{gz}流年不在指定範圍，請核對年份"])
        year = min(hits, key=lambda y: (abs(y - today.year), y))
        years.append(year)
        if len(hits)>1:
            notes.append(f"{gz}年取最接近現在的 {year} 年")
    years = list(dict.fromkeys(years))
    if len(years) > YEAR_LIMIT:
        notes.append(f"一次只看 {YEAR_LIMIT} 年，已取 {years[0]} 年起的部分")
        years = years[:YEAR_LIMIT]
    if years:
        return dict(years=years, segments=[s for y in years for s in _segments(chart, y)], notes=notes)

    if index is not None:
        return None
    if re.search(r"(?:這|目前|現在|當前|現行)[一的]?[步個]?大?運", q):
        now = _segment_on(chart, today)
        if now:
            return dict(years=[], segments=[(now[0][0],None)], notes=notes)
        return dict(years=[], segments=[], notes=notes + ["所問大運不在已列範圍"])
    if re.search(r"[交換起]運|哪一?步|所有大運|各步大運|大運(?:排列|列表)", q):
        return dict(years=[], segments=[(i, None) for i in range(len(cycles))], notes=notes)
    if re.search(r"哪一?年|何時|什麼時候|時機", q):
        years = range(today.year, today.year + YEAR_LIMIT)
        return dict(years=[], segments=[s for y in years for s in _segments(chart, y)],
                    notes=notes + [f"只掃描 {today.year} 年起 {YEAR_LIMIT} 年，不作應期或優劣排名"])
    if notes:
        years = [last_year or today.year]
        return dict(years=years, segments=_segments(chart, years[0]), notes=notes)
    return None


def _coverage(chart, years):
    """Parts of a requested year that no listed luck cycle covers."""
    cycles = chart["luck"]["da_yun"]
    first, last = cycles[0], cycles[-1]
    out = []
    for year in years:
        hits = _segments(chart, year)
        if not hits:
            out.append(f"{year} 年不在所列大運（{first['start_date']} 至 {last['end_date']}，不含末日），不作判斷")
        elif hits[0] == (0, 0) and first["liu_nian"][0]["partial"]:
            out.append(f"{year} 年在 {first['start_date']} 起運前的部分未計入")
        elif hits[-1] == (len(cycles) - 1, len(last["liu_nian"]) - 1) and last["liu_nian"][-1]["partial"]:
            out.append(f"{year} 年在 {last['end_date']} 以後的部分超出所列大運")
    return out


def _dynamic_finding(readings, detail):
    rows, evidence, against = [], [], []
    for r in readings:
        prefix = f'{r["start"]} 至 {r["end"]}（不含末日） · '
        rows.append(prefix + "四法依據 · " + r["summary"])
        tag = r["start"] + " · " if len(readings)>1 else ""
        for m in r["methods"]:
            evidence.append(tag + m["name"] + " · " + m["summary"])
            if detail:
                evidence.extend(tag + m["name"] + " · " + x for x in m["evidence"])
                against.extend(tag + m["name"] + " · " + x for x in m["counter"] + m["conditions"])
        evidence.extend(tag + x for x in r["changes"])
        against.extend(tag + x for x in r["counter"] + r["conditions"])
    head = f"共 {len(rows)} 段，分別核對取法與翻案條件"
    evidence = rows + evidence
    return _finding(head, evidence, against, ["保留出生月令。四法為當期取用依據之一，不改寫原局。"])


def _period(chart, core, ref, topics, detail, readings, conclusions):
    """Every overlapping cycle and year is assessed on its own dates."""
    compact = len(ref["segments"]) > 4
    groups = []
    limits = ref["notes"] + _coverage(chart, ref["years"])
    paths = {p for t in topics if t in DOMAINS for p in _domain_paths(t, chart)}
    rows = []
    for i, j in ref["segments"]:
        r, ruling, final = period_assessment(chart, core, (i, j))
        readings.append(ruling)
        conclusions.append(dict(final, start=r["start"], end=r["end"]))
        cycle = chart["luck"]["da_yun"][i]
        parts = {"decade": cycle} | ({"annual": cycle["liu_nian"][j]} if j is not None else {})
        label = (f"{parts['annual']['year']} 年 · " if j is not None else f"第 {i + 1} 步大運 · ")
        label += " / ".join(ROLE[k] + p["ganzhi"] for k, p in parts.items())
        span = f"{r['start']} 至 {r['end']}（不含末日）"
        lines = [_t(x) for x in period_lines(r, "中文")]
        rows.append(f"{label} · {span} · {final['summary']}")
        if compact:
            continue
        evidence, counter = [comparison(final), "既有取用 · " + lines[0]], []
        groups.append((label, evidence, counter))
        gods = [f"{ROLE[k]}干{p['stem']}為{_t(p['ten_god'])}" for k, p in parts.items()]
        near = [g for g, p in zip(gods, parts.values()) if TEN_GOD_CATEGORY[p["ten_god"]] in paths]
        evidence.append("、".join(gods) + (f"；其中{'、'.join(near)}與所問主題相關" if near else ""))
        if r["status"] == "withheld":
            counter.append("原局前提未定，本期不取用")
            continue
        for line in lines[3:-1]:  # Span and selection are already in the row.
            before, arrow, after = line.partition(" → 有力 · ")
            bad = before not in GRADES and any(k in line for k in ("受限", "受阻", "缺位", "反助", "中斷"))
            (counter if bad else evidence).append(line)
        meets = [x for k, p in parts.items() for x in _relations(k, p["branch"], chart["pillars"])]
        counter += [x for x in meets if any(k in x for k in ("沖", "刑", "害", "破"))
                    and (detail or "婚姻" not in topics or "日支" in x)]
    many = len(groups) > 1
    evidence, counter = ([f"{label} · {x}" if many else x for turn in zip_longest(*(g[n] for g in groups))
                          for (label, *_), x in zip(groups, turn) if x] for n in (1, 2))
    if not readings:
        return _finding("沒有可評估的歲運分段，不作推斷", limits=limits)
    if chart["meta"].get("approximate_time"):
        limits.append("時辰未知，交運日期只是正午估算" + (
            "，起運日可能落在 {} 至 {}".format(*chart["meta"]["luck_start_range"])
            if chart["meta"].get("luck_start_range") else ""))
    if len(readings) > 1:
        statuses = {(r["status"], r["primary"], r["baseline"], tuple(r["schools"]), m["method"],m["status"])
                    for r,m in zip(conclusions,readings,strict=True)}
        head = f"共 {len(readings)} 段，須逐段看" + ("，各段判斷不同" if len(statuses) > 1 else "，各段取用狀態相同")
        for year in ref["years"]:
            cuts = [chart["luck"]["da_yun"][i]["start_date"] for i, j in _segments(chart, year)[1:]]
            if cuts:
                limits.append(f"{year} 年在 {cuts[0]} 交運，前後不可合併成一個結論")
    else:
        head = rows.pop()
    limits += ["流年以立春分界，年初至立春前屬上一流年",
               "歲運取用只供該段覆核，不改寫原局，也不等於吉凶或應期"]
    return _finding(head, evidence, counter, limits, rows)


def _audit(chart, core, history):
    """Look for reasons to withdraw a reading, including unresolved birth data."""
    meta, d = chart["meta"], core["yongshen"]["decision"]
    final = core["conclusion"]
    evidence = [f"旺衰 · {_t(STRENGTH[core['strength']['status']][0])}",
                "取用 · " + final["summary"]]
    counter, limits = [], []
    variants = time_variants(chart)
    if variants:
        seen = {}
        for v in variants:
            k = analyze_core(v)
            key = (_t(STRENGTH[k["strength"]["status"]][0]), conclude(arbitrate(v,k))["summary"])
            hour = v["pillars"]["hour"]["ganzhi"]
            seen.setdefault(key, [])
            if hour not in seen[key]:
                seen[key].append(hour)
        counter += [f"若時柱為{'、'.join(hours)} · 旺衰{s} · {u}" for (s, u), hours in seen.items()]
        limits.append("候選時辰只列可能結果，不按數目推算機率")
    if meta.get("ambiguous_pillars"):
        counter.append("年、月或日柱在當日有多種可能，須先定出生時刻")
    if (meta.get("solar") or {}).get("near_boundary"):
        counter.append("出生時刻接近時辰或換日邊界，須核對經度與鐘面時間")
    if meta.get("time_note_zh"):
        limits.append(_t(meta["time_note_zh"]))
    counter += [f"取用卡點 · {_t(WHY[c][0])}" for c in d["reasons"] if not d["primary"]]
    clashes = core["strength"].get("root_clashes") or []
    if clashes:
        counter.append("日主根支逢沖 · " + _t("、".join(clashes)))
    for c in core["pattern"]["candidates"]:
        major = [x for x in c["counterevidence"] if x.get("severity") == "major"]
        if major:
            counter.append(f"{_t(c['god'])}格候選有 {len(major)} 項主要反證")
    state = _state(core)
    past = [h["state"] for h in history if isinstance(h.get("state"), dict)]
    if past:
        evidence.append("原局旺衰、格局、取用與上一輪一致" if past[-1] == state else
                        "重算結果與上一輪不同，以本次為準")
    head = final["summary"]
    limits.append("覆核檢查同一套規則的前提與反證，不是獨立命理師意見")
    return _finding(head, evidence, counter, limits)


def _state(core):
    d = core["conclusion"]
    return dict(strength=core["strength"]["status"], pattern=core["pattern"]["decision"]["god"],
                tier=TIERS[d["status"]], primary=d["primary"])


# Planning

def _chart_key(chart):
    pillars = " ".join(p["ganzhi"] if p else "未知" for p in chart["pillars"].values())
    return f"{pillars} · {chart['luck']['start_solar_date']}"


def _plan(chart, q, history, today):
    last = history[-1] if history else {}
    last_topics = [t for t in last.get("topics") or [] if t in TOPICS]
    topics = [t for t, pattern in TOPICS.items() if re.search(pattern, q)]
    if "四法" not in topics and len(set(re.findall(r"扶抑|格局|調候|病藥", q))) >= 2 and re.search(
            r"比較|對照|差異|不同|分歧|衝突|一致|各自", q):
        topics.insert(0, "四法")
    if not topics and _asked_elements(q):
        topics = ["用神"]
    last_year = last.get("year") if type(last.get("year")) is int else None
    unresolved = "歲運" in last_topics and last.get("segments") == []
    ref = _period_reference(chart, q, last_year, today, last.get("segments") or [])
    if unresolved and re.search(r"[上下]一步|[這那該]一?[步個]?大運|下一年|上一年|次年", q):
        ref = None
    fresh = bool(ref)
    notes = []
    natal = not fresh and re.search(r"原局|本命|先天|不看(?:流年|大運|歲運)", q)
    if natal:
        topics = [t for t in topics if t != "歲運"]
        last_topics = [t for t in last_topics if t != "歲運"]
    subject = [t for t in topics if t not in ("覆核", "歲運")]
    kept = [t for t in last_topics if t not in ("覆核", "綜合")]
    if not subject and last_topics and (not topics or "覆核" in topics or fresh):
        # A new year after a report asks about that year, not the whole report again.
        inherit = kept or ([] if fresh or topics else last_topics)
        topics += [t for t in inherit if t not in topics]
        if inherit:
            notes.append("沿用上一輪主題：" + "、".join(inherit))
    if not natal and not ref:
        known = {(i, j) for i, c in enumerate(chart["luck"]["da_yun"]) for j in [None, *range(len(c["liu_nian"]))]}
        segments = [tuple(s) for s in last.get("segments") or []
                    if isinstance(s, (list, tuple)) and tuple(s) in known]
        if unresolved:
            ref = dict(years=[], segments=[], notes=["上一輪沒有可評估的歲運分段，請重新指定時間"])
            fresh = True
        elif last_year:
            years = [y for y in last.get("years") or [last_year] if type(y) is int]
            ref = dict(years=years, notes=[],
                       segments=segments or [s for y in years for s in _segments(chart, y)])
            notes.append("沿用指定年份：" + "、".join(map(str, years)))
        elif segments:
            ref = dict(years=[], notes=[], segments=segments)
            notes.append("沿用上一輪的歲運分段")
    if ref and not fresh and set(subject) & {"四法","用神","病藥","流通","合化"}:
        fresh = True
    if fresh and "歲運" not in topics:
        topics.append("歲運")
    if not topics:
        topics = ["綜合"]
        notes.append("問題未對應到特定模組，先給綜合判讀；命盤沒有依據的部分不作推測")
    if "歲運" in topics and not ref:
        now = _segment_on(chart, today)
        year = chart["luck"]["da_yun"][now[0][0]]["liu_nian"][now[0][1]]["year"] if now else today.year
        ref = dict(years=[year], segments=now, notes=[f"未指定年份，按 {today.isoformat()} 所在分段"])
    return topics, ref, notes


def _follow(tool, core, done):
    """Consult the modules behind this finding's stated reason or obstacle."""
    wanted = []
    if tool == "yongshen":
        if len(core["climate"]["constraints"]) > 1:
            wanted.append("climate")
        codes = set(core["yongshen"]["decision"]["reasons"])
        for keys, tools in FOLLOW:
            if codes & keys:
                wanted += tools
        wanted.append("strength")
        if core["roles"]["scenarios"] and core["conclusion"]["status"] == "agreed":
            wanted.append("roles")
    elif tool == "strength" and (core["strength"]["status"] == "review" or core["strength"].get("root_clashes")):
        wanted = ["transform"]
    elif tool == "pattern" and any(x["code"] in ("month_clash", "month_combination", "month_frame", "god_combined")
                                   for c in core["pattern"]["candidates"] for x in c["counterevidence"]):
        wanted = ["transform"]
    elif tool == "exceptional":
        wanted = ["strength"]
    elif tool == "remedy" and core["yongshen"]["remedy"]["bridge"]:
        wanted = ["flow"]
    return [t for t in dict.fromkeys(wanted) if t not in done]


def _queries(chart, core, topics, q):
    """Expand with chart terms. Birth date, place and gender never leave this module."""
    day, month = chart["day_master"], chart["pillars"]["month"]["branch"]
    base = f"{day['stem']}{ZH[day['element']]} {month}月"
    gods = [_t(c["god"]) for c in core["pattern"]["candidates"]][:2]
    primary = core["conclusion"]["primary"]
    asked = [ELEMENT[x] for x in _asked_elements(q)]
    focus = " ".join(ZH[e] for e in dict.fromkeys(([primary] if primary else []) + asked))
    climate = _names(core["climate"].get("constraints") or []).replace("、", " ")
    status = _t(STRENGTH[core["strength"]["status"]][0])
    kinds = {e["chars"][0] + e["chars"][1] for e in core["transform"].get("events", [])}
    terms = {
        "旺衰": f"旺衰 得令 通根 {status}",
        "格局": "格局 成敗 救應 " + " ".join(g + "格" for g in gods),
        "外格": "從格 專旺 化氣 真假",
        "用神": f"用神 扶抑 {status} {focus}",
        "調候": f"調候 寒暖 燥濕 {climate}",
        "合化": "合化 爭合 解沖 " + " ".join(sorted(kinds)[:3]),
        "病藥": "病藥 制化 救應 " + " ".join(gods),
        "流通": "流通 通關 五行相生",
        "歲運": f"大運 流年 歲運 喜忌 {focus}",
        "事業": "官殺 印 食傷 事業", "財運": "財星 食傷生財 比劫奪財",
        "婚姻": "夫妻宮 配偶星 婚姻", "子女": "子女星 時柱", "學業": "印星 食傷 學業",
    }
    if "四法" in topics:
        topics = ["旺衰", "格局", "調候", "病藥", "用神"] + [t for t in topics if t in DOMAINS or t == "歲運"]
    elif "綜合" in topics:
        topics = ["格局", "用神", "調候", "歲運"] + [t for t in topics if t in DOMAINS]
    elif topics == ["覆核"]:
        topics = ["用神", "格局"]
    return [" ".join(f"{base} {terms[t]}".split()) for t in dict.fromkeys(topics) if t in terms][:6]


def _cite(search, queries):
    citations, seen, failed = [], set(), 0
    for query in queries:
        try:
            rows = list(search(query, limit=4) or [])
        except Exception:  # A failed library must not discard the chart reading.
            failed += 1
            continue
        for row in rows[:4]:
            if not isinstance(row, dict) or row.get("id") is None or not row.get("book") or not row.get("excerpt"):
                continue
            if row["id"] not in seen:
                seen.add(row["id"])
                citations.append({k: row.get(k) for k in ("id", "book", "title", "line", "excerpt", "school")})
    return citations[:12], failed


def _render(title, f, cap):
    out = [f"【{title}】", "結論：" + f["conclusion"]]
    for label, key in (("分段", "rows"), ("命盤依據", "evidence"), ("反證", "counter"), ("限制", "limits")):
        rows = list(dict.fromkeys(f[key]))
        if rows:
            # Dated segments and limits are never shortened. Hiding one would overstate the reading.
            shown = rows if cap is None or key in ("rows", "limits") else rows[:cap]
            out.append(label + "：")
            out += ["・" + x for x in shown]
            if len(shown) < len(rows):
                out.append(f"・另有 {len(rows) - len(shown)} 項，可追問「詳細依據」")
    return "\n".join(out)


def ask(chart, question, history=(), *, search=None, today=None):
    """Answer one turn. `history` holds earlier results for the same chart, oldest first.

    `today` only fixes relative years. Entries carrying another chart's key are ignored.
    """
    if not isinstance(question, str) or not question.strip():
        raise ValueError("請輸入問題")
    today = today or dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    key = _chart_key(chart)
    past = [h for h in history or () if isinstance(h, dict)]
    # Switching away and back starts a new consultation, even for identical pillars.
    start = next((i + 1 for i in reversed(range(len(past))) if past[i].get("chart", key) != key), 0)
    same = past[start:]
    q = _normal(question)
    topics, ref, notes = _plan(chart, q, same, today)
    if len(same) < len(past):
        notes.append("部分過往回答屬另一張盤，已忽略")
    core = analyze_core(chart)
    schools = analyze_schools(chart, core) if "綜合" in topics or "四法" in topics else None
    ruling = arbitrate(chart, core, schools)
    final = core["conclusion"] = conclude(ruling)
    detail = bool(re.search(DETAIL, q))
    report = "綜合" in topics

    findings, linked = {}, []
    wanted = NATAL_ORDER if report else [TOOL[t] for t in topics if t in TOOL]
    if not report and (set(topics) & (DOMAINS.keys() - {"健康"} | {"歲運"}) or topics == ["覆核"]):
        wanted = wanted + ["yongshen"]
    for tool in dict.fromkeys(wanted):
        findings[tool] = NATAL[tool](chart, core, q)
    if "yongshen" in findings and not schools:
        findings["yongshen"]["evidence"].insert(1, "四法依據 · " + ruling["summary"])
    queue = list(findings)
    while queue:
        for tool in _follow(queue.pop(0), core, findings):
            findings[tool] = NATAL[tool](chart, core, q)
            linked.append(tool)
            queue.append(tool)
    sections = [(TITLE[t], f, t in linked) for t, f in findings.items()]
    tools = list(findings)

    if schools:
        methods = schools["methods"]
        names = {m["id"]: m["name"] for m in methods}
        conflicts = [names[c["left"]] + "與" + names[c["right"]] + " · " + c["reason"]
                     for c in schools["conflicts"]]
        focus = [m for m in methods if m["name"] in q]
        method = focus[0] if len(focus) == 1 and "四法" in topics else None
        comparison_finding = _finding(schools["summary"],
                              [m["name"] + " · " + m["summary"] for m in methods],
                              conflicts or [m["name"] + " · " + x for m in methods for x in m["counter"][:1]],
                              ["此欄比較原局，各法候選不以票數改寫用神。"])
        if method:
            comparison_finding["conclusion"] = method["summary"] + schools["summary"]
            comparison_finding["evidence"] = method["evidence"] + comparison_finding["evidence"]
            comparison_finding["counter"] = list(dict.fromkeys(method["counter"] + comparison_finding["counter"]))
            comparison_finding["limits"] += method["conditions"]
        sections.insert(len(sections) if report else 0, ("四法比較", comparison_finding, False))
        finding = _finding(final["summary"],
                           [comparison(final), "四法依據 · " + ruling["summary"], ruling["engine"]["note"]]
                           + [a["reason"] for a in ruling["assessments"]] + ruling["evidence"],
                           ruling["counter"], ruling["conditions"])
        first = re.search(r"裁決|優先|先用哪|先採哪", q)
        sections.insert(len(sections) if report else (0 if first else 1), ("分歧裁決", finding, False))
        tools.extend(("schools", "arbitration"))

    domains = [t for t in topics if t in DOMAINS]
    for topic in reversed(domains):
        sections.insert(0, (topic, _domain(topic, chart, core), False))
    if domains:
        tools.append("ten_gods")
    use_period = bool(ref) and (report or "歲運" in topics or not set(topics) <= NATAL_ONLY | {"覆核", "健康"})
    readings, conclusions = [], []
    if use_period:
        found = _period(chart, core, ref, topics, detail, readings, conclusions)
        at = 0 if "歲運" in topics and not domains and not report else len(domains) if not report else len(sections)
        sections.insert(at, (TITLE["period"], found, False))
        tools.append("period")
        if readings:
            if "四法" in topics and not report:
                sections = [(("原局" + t) if t in ("四法比較","分歧裁決") else t, f, extra)
                            for t,f,extra in sections]
            pos = at+1
            sections.insert(pos, ("歲運四法", _dynamic_finding(readings, detail), False))
            tools.append("period_schools")
    elif ref and ref["years"]:
        notes.append("本題屬原局判斷，不因所選年份改寫")
    if use_period:
        sections = [("原局用神" if t == "用神" else t, f, extra) for t,f,extra in sections]
    if report or "覆核" in topics:
        title = ("原局" if use_period else "") + TITLE["audit"]
        sections.insert(len(sections) if report else 0, (title, _audit(chart, core, same), False))
        tools.append("audit")

    if use_period and not readings and not report:
        sections, tools, linked = [(TITLE["period"], found, False)], ["period"], []
        schools = None
    citations, tail = [], []
    queries = _queries(chart, core, topics, q) if search and (not use_period or readings or report) else []
    if queries:
        citations, failed = _cite(search, queries)
        tools.append("search")
        if citations:
            books = "、".join(dict.fromkeys(f"《{c['book']}》" for c in citations))
            tail.append(f"檢索到 {len(citations)} 筆資料（{books}），列於引用供覆核。結論只由命盤規則得出，未以來源佐證。")
            if len({c["school"] for c in citations if c["school"]}) > 1:
                tail.append("來源涉及不同流派，取法可能互相牴觸。")
        elif failed < len(queries):
            tail.append("未檢索到可用資料，本回答沒有典籍引用。")
        if failed:
            tail.append(f"有 {failed} 次檢索失敗，引用可能不全。")

    pillars = "、".join(f"{ROLE[k]}柱{p['ganzhi'] if p else '未知'}" for k, p in chart["pillars"].items())
    main = [(t, f) for t, f, extra in sections if not extra]
    if use_period:
        # Always lead with the requested scope, including an out-of-range request.
        direct = [("歲運分段", found["conclusion"])] + [(t,f["conclusion"]) for t,f in main if t in domains]
    elif report:
        direct = [(t,f["conclusion"]) for t,f in main if t in ("旺衰","格局","用神")]
    elif "四法" in topics:
        direct = [("原局用神", final["summary"])]
        if method:
            direct.append((method["name"] + "依據", method["summary"]))
    else:
        direct = [(t,f["conclusion"]) for t,f in main[:4]]
    blocks = [("綜合報告：" if report else "直接回答：") +
              "；".join(f"{t} – {msg.rstrip('。')}" for t,msg in direct) + "。",
              f"命盤：{pillars}。日主{chart['day_master']['stem']}{ZH[chart['day_master']['element']]}。"]
    if notes:
        blocks.append("說明：" + "；".join(notes) + "。")
    cap = None if detail else 5
    blocks += [_render(title, f, cap) for title, f, extra in sections if not extra]
    if linked:
        rows = []
        for title, f, extra in sections:
            if extra:
                rows.append(f"・{title} · {f['conclusion']}")
                rows += ["　" + x for x in ((f["evidence"] + f["counter"]) if detail else (f["evidence"][:1] + f["counter"][:1]))]
        blocks.append("【連帶核查】\n" + "\n".join(rows))
    if tail:
        blocks.append("【來源】\n" + "\n".join(tail))
    years = ref["years"] if ref else []
    return dict(headline=blocks[0], notes=notes, schools=schools, arbitration=ruling, period_schools=readings,
                conclusion=final, period_conclusions=conclusions,
                sections=[dict(title=t, linked=extra, **f) for t, f, extra in sections],
                question=question, answer="\n\n".join(blocks), topics=topics, tools=tools, citations=citations,
                year=years[0] if years else None, years=list(years),
                segments=[list(s) for s in ref["segments"]] if ref else [], state=_state(core), chart=key)
