"""Bounded, local reading of conditions, contrasts and references within a chapter."""
from __future__ import annotations

import re
from dataclasses import dataclass

from bazi_engine import TEN_GOD_CATEGORY
from private_library import normalize

STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
SEASON = dict(zip("寅卯辰巳午未申酉戌亥子丑", "春春春夏夏夏秋秋秋冬冬冬"))
CATEGORIES = {"比劫":"peers", "食伤":"output", "财":"wealth", "财星":"wealth", "官杀":"authority",
              "印":"resource", "印星":"resource", "印绶":"resource"}
MONTH = rf"[{BRANCHES}]月"
DAY = rf"[{STEMS}](?:[木火土金水]|日主?|日元|日干)?"
NATAL = rf"(?:{DAY})?生于?(?:{MONTH}|[春夏秋冬]季?)"
CHART = rf"(?:四柱|命造|此造)?[：:]?(?:[{STEMS}][{BRANCHES}]、?){{4}}"
INTRO = r"(?:若夫|若|倘若|倘|苟|凡|如|设使|假如)"
EXCEPT = r"(?:惟有|惟|唯有|唯|但若|但|然而|然若|然|除非|反之|却)"
STOP = re.compile(r"岂|何以|何谓|云何|不可谓|莫谓|非谓|譬如|例如|之说有误|不可信|不尽然|不然|谬|误矣|未必然|(?:或|俗|人)云|或曰|[「」『』“”]|未可遽")
SENTENCE = re.compile(r"[^。！？；!?;]+[。！？；!?;]")
REFER = r"(?:此造|是造|此命|其|此时|是时|此则|故|是故|则)"
# Equivalences are proposition-specific. They never normalize a source quote.
PARAPHRASE = (
    (r"月提|提纲", "月令"), (r"日元为主|日主为主", "日干为主"),
    (r"取用(?:神)?|用神之取", "用神"),
    (r"取格之法|立格|定格", "取格"),
    (r"燥湿寒暖", "寒暖燥湿"),
    (r"首重|首察|先察|先观|先于|先取诸|必审|先审|先论|首看|必先察|首求于", "先看"),
    (r"不独以月令论旺衰|不可专恃月令|不可专以月令定旺衰", "不可专凭月令"),
    (r"当令未必强|得令未必强|得时不必为旺", "得令未必旺"),
    (r"虽合而未必能化|合非必化|相合未必能化", "合未必化"),
    (r"有病方须药|病重须药|有病当以药医之", "有病须药"),
)


@dataclass(frozen=True)
class Reading:
    body: str
    offset: int
    quote: str
    premise: str = ""
    exception: str = ""
    uncertain: bool = False


def readings(text):
    """Retain exact spans, even when a reference or exception crosses an index cut."""
    parts = [(m.start(), m.end(), normalize(m[0][:-1]).replace("於", "于"), m[0][-1])
             for m in SENTENCE.finditer(text)]
    for i, (start, end, body, mark) in enumerate(parts):
        if not body or len(body) > 180 or mark in "？?" or re.match(EXCEPT, body):
            continue
        premise = exception = ""
        uncertain = bool(STOP.search(body))
        if i:
            a, _, prev, punct = parts[i-1]
            if re.fullmatch(rf"(?:{INTRO})?(?:{NATAL}|{CHART}|身[强弱旺]|{MONTH})者?", prev):
                premise, start = prev, a
                uncertain |= punct in "?？"
                body = re.sub("^" + REFER, "", body)
            elif re.match(REFER, body):
                uncertain = True
        split = re.split(r"[，,](?=" + EXCEPT + ")", body, maxsplit=1)
        body = split[0]
        if len(split) > 1:
            exception = split[1]
        if i + 1 < len(parts):
            _, b, following, punct = parts[i+1]
            if re.match(EXCEPT + r"|此说|此言|是说|斯言|此论", following):
                uncertain |= bool(exception) or punct in "?？" or len(following) > 100
                exception, end = following, b
                if i + 2 < len(parts) and re.match(EXCEPT + r"|此说|此言", parts[i+2][2]):
                    uncertain, end = True, parts[i+2][1]
                elif i + 2 == len(parts) and re.match(EXCEPT, normalize(text[b:])):
                    uncertain = True
        elif re.match(EXCEPT + r"|此说|此言", normalize(text[end:])):
            uncertain = True
        if end-start > 340:
            continue
        quote = text[start:end].strip()
        yield Reading(body, text.index(quote, start), quote, premise, exception, uncertain)


def _fact(token, chart, state):
    """True, False or None. Absence requires all four pillars."""
    month = chart["pillars"]["month"]["branch"]
    dm = chart["day_master"]["stem"]
    if re.fullmatch(r"(?:日主|日元)?(?:当令|得令|失令|通根|有根|无根)", token):
        if "令" in token:
            season = state.get("in_season")
            return None if season is None else season == (not token.endswith("失令"))
        rooted = state.get("rooted")
        return None if rooted is None else rooted == (not token.endswith("无根"))
    exposed = re.fullmatch(r"(.{1,2}?)(透干|透出|透|未透|不透|藏于月令|藏于月支)", token)
    if exposed:
        name, action = exposed.groups()
        if name not in TEN_GOD_CATEGORY and name not in CATEGORIES and not (len(name) == 1 and name in STEMS):
            return None
        if action.startswith("藏"):
            positions = chart["pillars"]["month"]["hidden"]
        else:
            positions = [p for role,p in chart["pillars"].items() if role != "day" and p]
        found = any(p["stem"] == name or p["ten_god"] == name or
                    (name in CATEGORIES and TEN_GOD_CATEGORY.get(p["ten_god"]) == CATEGORIES[name])
                    for p in positions)
        if not found and not all(chart["pillars"].values()):
            return None
        return found != (action in ("未透", "不透"))
    if re.fullmatch(NATAL, token):
        day, season = token.split("生")
        if day and (dm != day[0] or (day[-1] in "木火土金水" and
                day[-1] != "木木火火土土金金水水"[STEMS.index(dm)])):
            return False
        return _fact(season.lstrip("于"), chart, state)
    if re.fullmatch(CHART, token):
        pillars = chart["pillars"].values()
        if not all(pillars):
            return None
        return token.replace("、", "").endswith("".join(p["ganzhi"] for p in pillars))
    if re.fullmatch(MONTH, token):
        return token[0] == month
    if re.fullmatch("[春夏秋冬]季?", token):
        return SEASON[month] == token[0]
    if re.fullmatch("(?:日主|身|日元)[强旺弱]", token):
        if state["strength"] not in ("strong", "weak"):
            return None
        return (state["strength"] == "weak") == (token[-1] == "弱")
    match = re.fullmatch(rf"([年月日时])?(干|支)(?:见|为|逢|透)?([{STEMS}{BRANCHES}])", token)
    if match:
        pos, part, value = match.groups()
        key = "stem" if part == "干" else "branch"
        if value not in (STEMS if key == "stem" else BRANCHES):
            return None
        if pos:
            p = chart["pillars"][dict(zip("年月日时", ("year","month","day","hour")))[pos]]
            return p[key] == value if p else None
        token = "见" + value
    match = re.fullmatch(rf"(?:局中|四柱|天干)?(不见|无|见|逢|有|透)([{STEMS}{BRANCHES}])", token)
    if match:
        op, value = match.groups()
        if (op == "透" or "天干" in token) and value not in STEMS:
            return None
        if op == "透":
            return _fact(value + "透干", chart, state)
        pillars = chart["pillars"].values()
        found = any(p and value in p["ganzhi"] for p in pillars)
        if not found and not all(pillars):
            return None
        return found != (op in ("无", "不见"))
    return None


def _conditions(prefix, chart, state):
    if not prefix:
        return True, []
    if (not chart or chart["meta"].get("approximate_time") or chart["meta"].get("ambiguous_pillars")
            or (chart["meta"].get("solar") or {}).get("near_boundary")):
        return None, ["命盤或時界待核"]
    notes, values = [], []
    for term in re.split("[，,、]|且|并|而", prefix):
        term = re.sub("^" + INTRO, "", term).removesuffix("者")
        result = _fact(term, chart, state)
        notes.append(term + " · " + {True:"符合", False:"不符", None:"未能判定"}[result])
        values.append(result)
    return (False if False in values else None if None in values else True), notes


def _stance(claim, body):
    if claim.scope == "通則":
        # An explicit inference closes an argument. Conditions in the argument
        # still have to be parsed before we can treat it as a general rule.
        if claim.code == "season" and "，是" in body and not re.search(
                INTRO + r"|不|非|莫|未|或|除|则|但|倘", body.rsplit("，是", 1)[0]):
            body = body.rsplit("，是", 1)[1]
        if claim.code == "day" and re.match(r"^以日(?:干)?为主，", body) and not re.search(
                r"若|或|不|非|误|谬|除|但|则|未|岂|疑|错|否", body):
            body = body.split("，", 1)[0]
        if claim.code == "selection" and re.fullmatch(
                r"八字" + claim.positive + r"，月无用神，[^，非误谬不]{1,12}", body):
            # Only priority of the month is at issue, not the fallback method.
            body = "用神先看月令"
        for pattern, target in PARAPHRASE:
            body = re.sub(pattern, target, body)
        body = re.sub(r"^(?:凡论|夫|盖|凡(?!合)|故论|八字|论(?!命))", "", body)
        body = re.sub(r"[也矣耳]$", "", body)
        # Only an explicit necessity, not an ambiguous negation of preference.
        body = re.sub(r"^(用神|取格)不可不(?:察|看|审)月令$", r"\1先看月令", body)
    for status, pattern in (("opposes", claim.negative), ("supports", claim.positive)):
        if re.fullmatch(pattern, body):
            return status
    return None


def proposition(claim, frame):
    """Return the premise and the direction *before* applying any exception."""
    status = _stance(claim, frame.body)
    if status:
        return frame.premise, status
    match = re.fullmatch(r"(.+?)(?:[，,](?:则|当|乃)?|则)([^，,]+)", frame.body)
    if not match:
        return None
    cond, assertion = match.groups()
    status = _stance(claim, assertion)
    if status:
        return "，".join(x for x in (frame.premise, cond) if x), status
    return None


def exception_parts(text):
    exc = re.sub("^" + EXCEPT, "", text)
    match = re.fullmatch(r"(.+?)(?:[，,]?(?:则|反)|[，,])(.+)", exc)
    if match:
        return match.groups()
    if exc.endswith("除外"):
        return exc[:-2], "除外"
    return "", exc


def interpret(claim, frame, chart, state, *, parsed=None):
    """Resolve a bounded proposition. Unparsed qualifications cannot vote."""
    subject = frame.premise
    body = frame.body
    exact = None
    if claim.scope == "個案":
        if subject:
            body = subject + "，" + body
        exact = re.match(claim.exact, body)
        status = _stance(claim, body)
        conditional = ""
        if not status and exact:
            clause = re.fullmatch(r"(.+?)(?:[，,]则?|则)([^，,]+)", body[exact.end():])
            if clause:
                conditional, assertion = clause.groups()
                status = _stance(claim, exact.group() + assertion)
        if not status:
            return None
        if not exact:
            status = "analogy"
        applicable, notes = _conditions(conditional, chart, state)
        notes.insert(0, "四柱依序相符" if exact else "僅日干與月支相符")
        if chart and (chart["meta"].get("approximate_time") or chart["meta"].get("ambiguous_pillars")
                      or (chart["meta"].get("solar") or {}).get("near_boundary")):
            applicable = None
    else:
        parsed = parsed or proposition(claim, frame)
        if not parsed:
            return None
        prefix, status = parsed
        applicable, notes = _conditions(prefix, chart, state)
    reason = "明示取捨" if claim.scope == "個案" else "條件符合" if notes else "通則陳述"
    if status == "analogy":
        reason = "缺少完整四柱，不能推定個案"
    if claim.code == "strength" and any(re.search("身[强弱旺]|日[元主][强弱旺]", n) for n in notes):
        applicable = None  # A strength premise cannot independently verify itself.
    excluded = applicable is False
    if applicable is not True:
        status, reason = "unresolved", "前提不符或未明"
    if frame.exception:
        cond, consequence = exception_parts(frame.exception)
        active, tests = _conditions(cond, chart, state)
        notes += ["例外 · " + t for t in tests]
        if claim.code == "strength" and re.search("身[强弱旺]|日[元主][强弱旺]", cond):
            active = None
        if active is False:
            reason += "，例外不符"
        elif active is None or not cond or status in ("unresolved", "analogy"):
            status, reason = "unresolved", "例外或轉折待核"
        else:
            revised = _stance(claim, (exact.group() if exact else "") + consequence)
            excluded = consequence == "除外"
            status = revised or "unresolved"
            reason = ("例外成立，依後句" if revised else
                      "例外成立，原句不適用" if excluded else "例外成立，後句尚待核對")
    if claim.code == "selection" and "月无用神" in body and status == "supports":
        notes.append("另列月令無用神時的取法，僅核對先查月令")
    if frame.uncertain:
        status, reason = "unresolved", "語境或指代未明"
    return dict(status=status, reason=reason, conditions=notes, quote=frame.quote, offset=frame.offset,
                excluded=excluded and not frame.uncertain)
