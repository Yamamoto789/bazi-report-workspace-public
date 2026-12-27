"""Deterministic rule engine — Phase 3.

Consumes the normalized Chart JSON from bazi_engine.calculate_bazi and emits
language-neutral structured findings, then renders
them into calm, modern Chinese/English report paragraphs.

Finding schema:
    {
      "rule_id": "R-DM-01",          # stable, cited inline in the report
      "code": "day_master_strong",   # language-neutral finding code
      "strength": "high|medium|low", # prominence of the signal
      "evidence": ["month_branch_子_in_command", "supporters_5_of_7", ...],
      "source": "论日为主",           # knowledge-base section query (or None)
      "params": {...},               # values used by the language templates
      "source_ref": {...},            # compact internal citation record
      "review_state": "needs_practitioner_review",
    }

Safety: the default ``guarded`` mode uses no fatalistic
claims, medical diagnoses or fear-based wording. The explicit ``unfiltered``
mode preserves the severity of the historical material but translates it into
plain modern language, with source labels and clear reading boundaries.
"""

from __future__ import annotations

import datetime as dt
import re

from bazi_engine import branch_relations, stem_relations
from knowledge_base import get_kb

GEN = {"wood": "fire", "fire": "earth", "earth": "metal",
       "metal": "water", "water": "wood"}
CTRL = {"wood": "earth", "earth": "water", "water": "fire",
        "fire": "metal", "metal": "wood"}

ELEM_ZH = {"wood": "木", "fire": "火", "earth": "土", "metal": "金", "water": "水"}
ELEM_EN = {"wood": "Wood", "fire": "Fire", "earth": "Earth",
           "metal": "Metal", "water": "Water"}

TEN_GOD_CATEGORY = {
    "比肩": "peers", "劫财": "peers",
    "食神": "output", "伤官": "output",
    "正财": "wealth", "偏财": "wealth",
    "正官": "authority", "七杀": "authority",
    "正印": "resource", "偏印": "resource",
}

CAT_ZH = {"peers": "比劫", "output": "食伤", "wealth": "财星",
          "authority": "官杀", "resource": "印星"}
CAT_EN = {"peers": "Companion stars", "output": "Expression stars",
          "wealth": "Wealth stars", "authority": "Authority stars",
          "resource": "Resource stars"}

# Source anchors point at the most on-topic classical section across the
# indexed books ("书名·章节" pins the book explicitly).
CAT_SOURCE = {"peers": "千里命稿·比劫禄刃篇", "output": "子平真诠·论食神",
              "wealth": "子平真诠·论财", "authority": "子平真诠·论正官",
              "resource": "子平真诠·论印绶"}

REVIEW_STATES = ("system_generated", "needs_practitioner_review",
                 "confirmed", "rejected")

# Five-element industry hints (career guidance; deliberately broad and modern).
INDUSTRY_ZH = {
    "wood": "教育培训、出版文创、园艺环保、健康养生",
    "fire": "能源电力、传媒演艺、餐饮、电子科技",
    "earth": "建筑地产、农业食品、仓储物流管理、咨询顾问",
    "metal": "金融财务、法务合规、机械制造、精密工艺",
    "water": "贸易流通、运输旅游、传播咨询、水产饮品",
}
INDUSTRY_EN = {
    "wood": "education, publishing/creative work, horticulture, wellness",
    "fire": "energy, media and performance, hospitality, electronics",
    "earth": "construction/real estate, agrifood, operations, consulting",
    "metal": "finance, legal/compliance, machinery, precision crafts",
    "water": "trade, logistics/travel, communications, beverages/marine",
}

ELEMENT_TRAIT_ZH = {
    "wood": "主生发与同理,富规划心,亦须防固执己见",
    "fire": "主热情与表达,行动外显,亦须防急躁冒进",
    "earth": "主稳重与守信,耐力持久,亦须防因循守成",
    "metal": "主果断与条理,重原则,亦须防过于刚直",
    "water": "主聪敏与灵活,善沟通应变,亦须防心思过繁",
}
ELEMENT_TRAIT_EN = {
    "wood": "growth-oriented and empathetic, a natural planner, though watch a tendency to insist on one's own way",
    "fire": "warm and expressive with visible drive, though watch impatience",
    "earth": "steady and dependable with real staying power, though watch over-caution",
    "metal": "decisive and structured with strong principles, though watch rigidity",
    "water": "quick-minded and adaptable, a strong communicator, though watch overthinking",
}

# Day-master imagery (style learned from the practitioner sample; rooted in
# 渊海子平《干支体象》). Used to open the personality reading.
STEM_IMAGERY = {
    "甲": {"zh": "如参天之木,直而向上,自成气象",
           "en": "like towering timber — straight-growing, built to bear weight"},
    "乙": {"zh": "如藤萝花草,柔韧善绕,逢春即发",
           "en": "like vine and blossom — supple and resourceful, rising with the season"},
    "丙": {"zh": "如太阳之火,光明外放,普照不藏",
           "en": "like the sun's fire — radiant and open, impossible to hide"},
    "丁": {"zh": "如灯烛之火,温而持久,于细微处见光明",
           "en": "like lamplight — gentle, steady, luminous in the details"},
    "戊": {"zh": "如城墙大山,厚重可倚,安静如磐石",
           "en": "like mountain earth — massive, dependable, still as bedrock"},
    "己": {"zh": "如田园之土,低调滋养,静默成物",
           "en": "like garden earth — quiet soil that grows all things"},
    "庚": {"zh": "如剑戟顽铁,刚健果决,百炼成器",
           "en": "like raw iron and blade steel — forged strong through tempering"},
    "辛": {"zh": "如珠玉之金,清透通灵,玉在石中、愈磨愈亮",
           "en": "like gem-fine metal — jade in the stone, brighter with each polish"},
    "壬": {"zh": "如江河之水,奔流不息,汇百川而成其大",
           "en": "like river water — ever-moving, gathering streams into greatness"},
    "癸": {"zh": "如雨露之水,润物无声,至柔而能通达",
           "en": "like rain and dew — soft water that reaches everywhere"},
}

# 食神 vs 伤官 temperament nuance (from the style sample: 食神=稳步亲和,
# 伤官=爆发、以距离感保持独特).
OUTPUT_STYLE = {
    "sg": {"zh": "其中伤官居多——更具爆发力,所谓「不鸣则已,一鸣惊人」;"
                 "常以适度距离感保持独特性,外人眼中或显清冷",
           "en": "with Hurting Officer leading — capable of sudden breakthroughs "
                 "(silent long, then striking), keeping a cool distance that "
                 "protects its distinctiveness"},
    "ss": {"zh": "其中食神居多——温和亲和,稳步积累,以持续输出赢得口碑",
           "en": "with Eating God leading — warm and approachable, building "
                 "reputation through steady output"},
    "mix": {"zh": "食神伤官并见——既能稳步耕耘,亦有关键时刻的爆发力",
            "en": "with Eating God and Hurting Officer together — steady "
                  "cultivation plus bursts at the key moment"},
}

# Modern-language readings of the five categories (for the life-theme line).
CAT_MODERN_ZH = {"peers": "自身与同侪之力", "output": "才华表达与作品",
                 "wealth": "资源与回报", "authority": "话语权与担当",
                 "resource": "学识与支撑"}
CAT_MODERN_EN = {"peers": "one's own and peers' strength",
                 "output": "creative talent and its works",
                 "wealth": "resources and returns",
                 "authority": "authority and responsibility",
                 "resource": "learning and support"}

# Family-of-origin flavour by the ten-god category sitting in each pillar
# (年柱=祖辈家风, 月柱=父母与成长环境; cf. 渊海子平·论月令, 千里命稿·六亲篇).
FAMILY_PHRASE = {
    "year": {
        "peers": {"zh": "同辈手足之缘较深,早岁自立,家中讲求平等相待",
                  "en": "strong sibling/peer bonds, early self-reliance, a household of equals"},
        "output": {"zh": "家风灵动开明,长辈鼓励表达,童年想象力有滋养",
                   "en": "an open, lively family style — elders encouraged expression and imagination"},
        "wealth": {"zh": "出身务实经营之家,长辈重实干与积累",
                   "en": "practical, enterprise-minded roots — elders valued hard work and accumulation"},
        "authority": {"zh": "家风严谨有度,长辈期望明确,教养偏严",
                      "en": "a disciplined family style with clear expectations from elders"},
        "resource": {"zh": "长辈庇荫明显,书香重教之家,得照拂较多",
                     "en": "visible shelter from elders — a household that prized learning and care"},
    },
    "month": {
        "peers": {"zh": "成长期同侪影响大,兄弟朋友如手足,亦有比较与竞争",
                  "en": "peers shaped the growing years — friends like siblings, with some rivalry"},
        "output": {"zh": "青年期以表达与才艺立足,父母予以空间",
                   "en": "the youth years ran on expression and talent, with room given by parents"},
        "wealth": {"zh": "成长环境重实际,少年早知人间烟火,理财意识早",
                   "en": "a practical upbringing — worldly early, money-aware early"},
        "authority": {"zh": "成长于规范与要求之中,父母管教有力,自律成习",
                      "en": "raised amid standards and expectations — firm parenting bred self-discipline"},
        "resource": {"zh": "父母师长扶持得力,求学之路有靠,古谓「慷慨聪明、见识高人」之象",
                     "en": "well supported by parents and teachers — the classical mark of a generous, discerning mind"},
    },
}

# Children-palace flavour (时柱=子女宫) by its main-qi category.
CHILD_PALACE_PHRASE = {
    "peers": {"zh": "与子女如友,亲子之间平等自在",
              "en": "parent and child as friends — an easy, equal bond"},
    "output": {"zh": "亲子缘分亲昵灵动,教养重表达与陪伴",
               "en": "a close, lively bond — parenting through expression and presence"},
    "wealth": {"zh": "子女务实早慧,后辈与晚景互益",
               "en": "practical, early-maturing children; the later years and the younger generation help each other"},
    "authority": {"zh": "对后代期望明确而有度,子女自律有成",
                  "en": "clear, measured expectations — children grow disciplined and capable"},
    "resource": {"zh": "子女贴心念旧,晚景有所依托",
                 "en": "devoted, remembering children — real support in later years"},
}

# Pillar-position life stages (year/month/hour stems; the day stem is the DM).
POSITION_NOTE_ZH = {"year": "其势见于年柱,早岁根基即显",
                    "month": "其势当令于月柱,青年事业期最盛",
                    "hour": "其势归于时柱,随成长渐次被发掘而显达"}
POSITION_NOTE_EN = {"year": "seated in the year pillar — its roots show early",
                    "month": "commanding the month pillar — strongest in the "
                             "career-building years",
                    "hour": "resting in the hour pillar — uncovered gradually "
                            "as life unfolds"}

# Heavenly-stem combinations (天干五合) and their transformation elements.
STEM_COMBINATION = {"甲": "己", "己": "甲", "乙": "庚", "庚": "乙",
                    "丙": "辛", "辛": "丙", "丁": "壬", "壬": "丁",
                    "戊": "癸", "癸": "戊"}
COMBINATION_ELEMENT = {frozenset("甲己"): "earth", frozenset("乙庚"): "metal",
                       frozenset("丙辛"): "water", frozenset("丁壬"): "wood",
                       frozenset("戊癸"): "fire"}


ELEMENT_TIP_ZH = {
    "wood": "多接触绿植与晨间户外,培养长期规划与循序渐进的习惯",
    "fire": "增加运动与表达型活动,为日程保留“亮度”与节奏感",
    "earth": "建立稳定作息与储蓄习惯,注重把想法落实到步骤",
    "metal": "借助清单与规则训练条理与取舍,定期复盘",
    "water": "保持学习与信息流动,留出安静思考与休整的空间",
}
ELEMENT_TIP_EN = {
    "wood": "spend time with greenery and morning outdoor routines; practise long-range planning",
    "fire": "add movement and expressive activities; keep brightness and rhythm in the schedule",
    "earth": "build steady routines and saving habits; turn ideas into concrete steps",
    "metal": "use checklists and rules to train structure and decisiveness; review regularly",
    "water": "keep learning and information flowing; protect quiet time to think and rest",
}


# ---------------------------------------------------------------------------
# Analysis — chart JSON in, findings out
# ---------------------------------------------------------------------------

def _other_positions(chart: dict) -> list[tuple[str, str]]:
    """(element, token) for the 3 non-day stems + all 4 branch main-qi."""
    out = []
    for role in ("year", "month", "hour"):
        p = chart["pillars"][role]
        if p is not None:
            out.append((p["stem_element"], f"{role}_stem_{p['stem']}"))
    for role in ("year", "month", "day", "hour"):
        p = chart["pillars"][role]
        if p is not None:
            out.append((p["branch_element"], f"{role}_branch_{p['branch']}"))
    return out


def _day_master_finding(chart: dict) -> dict:
    day_el = chart["day_master"]["element"]
    positions = _other_positions(chart)
    total = len(positions)
    supporters = sum(1 for el, _ in positions if el == day_el or GEN[el] == day_el)
    month_p = chart["pillars"]["month"]
    month_el = month_p["branch_element"]
    in_command = month_el == day_el or GEN[month_el] == day_el
    ratio = supporters / total if total else 0.0

    if (in_command and ratio >= 0.45) or ratio >= 0.65:
        code = "day_master_strong"
        strength = "high" if ratio >= 0.6 else "medium"
    elif (not in_command and ratio <= 0.3) or ratio <= 0.15:
        code = "day_master_weak"
        strength = "high" if ratio <= 0.15 else "medium"
    else:
        code = "day_master_balanced"
        strength = "medium"

    return {
        "rule_id": "R-DM-01",
        "code": code,
        "strength": strength,
        "evidence": [
            f"day_master_{chart['day_master']['stem']}_{day_el}",
            f"month_branch_{month_p['branch']}_"
            f"{'in_command' if in_command else 'not_in_command'}",
            f"supporters_{supporters}_of_{total}",
        ],
        "source": "千里命稿·强弱篇",
        "params": {"day_stem": chart["day_master"]["stem"], "element": day_el,
                   "supporters": supporters, "total": total,
                   "in_command": in_command},
    }


def _element_findings(chart: dict) -> list[dict]:
    counts = chart["element_counts"]
    total = sum(counts.values())
    dominant_min = max(3, round(total / 2))
    out = []
    for i, (el, n) in enumerate(counts.items()):
        if n >= dominant_min:
            out.append({
                "rule_id": f"R-EL-{i + 1:02d}",
                "code": "element_dominant",
                "strength": "high" if n >= total * 0.6 else "medium",
                "evidence": [f"{el}_count_{n}", f"total_chars_{total}"],
                "source": "渊海子平·论五行生剋制化",
                "params": {"element": el, "count": n, "total": total},
            })
        elif n == 0:
            out.append({
                "rule_id": f"R-EL-{i + 1:02d}",
                "code": "element_missing",
                "strength": "medium",
                "evidence": [f"{el}_count_0", f"total_chars_{total}"],
                "source": "渊海子平·论五行生剋制化",
                "params": {"element": el, "count": 0, "total": total},
            })
    return out


def _ten_god_slots(chart: dict) -> list[tuple[str, str]]:
    """(category, token) for non-day stems and all branch main-qi ten gods."""
    slots: list[tuple[str, str]] = []
    for role in ("year", "month", "hour"):
        p = chart["pillars"][role]
        if p is not None:
            slots.append((TEN_GOD_CATEGORY[p["ten_god"]],
                          f"{role}_stem_{p['ten_god']}"))
    for role in ("year", "month", "day", "hour"):
        p = chart["pillars"][role]
        if p is not None:
            main = p["hidden"][0]
            slots.append((TEN_GOD_CATEGORY[main["ten_god"]],
                          f"{role}_branch_{main['ten_god']}"))
    return slots


def _ten_god_findings(chart: dict) -> list[dict]:
    slots = _ten_god_slots(chart)
    total = len(slots)
    out = []
    for i, cat in enumerate(("peers", "output", "wealth", "authority", "resource")):
        tokens = [t for c, t in slots if c == cat]
        n = len(tokens)
        if n >= 3:
            params = {"category": cat, "count": n, "total": total}
            if cat == "output":  # 食神/伤官 temperament nuance
                sg = sum(1 for t in tokens if "伤官" in t)
                ss = sum(1 for t in tokens if "食神" in t)
                params["sub"] = "sg" if sg > ss else ("ss" if ss > sg else "mix")
            out.append({
                "rule_id": f"R-TG-{i + 1:02d}",
                "code": f"{cat}_prominent",
                "strength": "high" if n >= total / 2 else "medium",
                "evidence": tokens + [f"count_{n}_of_{total}"],
                "source": CAT_SOURCE[cat],
                "params": params,
            })
        elif n == 0:
            out.append({
                "rule_id": f"R-TG-{i + 1:02d}",
                "code": f"{cat}_absent",
                "strength": "medium",
                "evidence": [f"count_0_of_{total}"],
                "source": CAT_SOURCE[cat],
                "params": {"category": cat, "count": 0, "total": total},
            })
    return out


def _combination_finding(chart: dict) -> dict:
    """Timing hint from the day master's heavenly-stem combination (五合)."""
    dm_stem = chart["day_master"]["stem"]
    day_el = chart["day_master"]["element"]
    partner = STEM_COMBINATION[dm_stem]
    hua = COMBINATION_ELEMENT[frozenset(dm_stem + partner)]
    return {
        "rule_id": "R-CO-01",
        "code": "stem_combination",
        "strength": "low",
        "evidence": [f"day_stem_{dm_stem}", f"partner_{partner}",
                     f"transforms_to_{hua}"],
        "source": "子平真诠·论十干合而不合",
        "params": {"day_stem": dm_stem, "partner": partner, "element": hua,
                   "category": _element_category(day_el, hua)},
    }


def _element_category(day_el: str, el: str) -> str:
    """Ten-God category of an element relative to the day master's element."""
    if el == day_el:
        return "peers"
    if GEN[day_el] == el:
        return "output"
    if GEN[el] == day_el:
        return "resource"
    if CTRL[day_el] == el:
        return "wealth"
    return "authority"


def _life_theme_finding(chart: dict) -> dict | None:
    """The chart's main storyline in three registers (五行→十神→白话)."""
    from collections import Counter

    slots = _ten_god_slots(chart)
    counts = Counter(cat for cat, _ in slots)
    if len(counts) < 2:
        return None
    (cat1, n1), (cat2, n2) = counts.most_common(2)
    day_el = chart["day_master"]["element"]
    cat_el = {"peers": day_el, "output": GEN[day_el],
              "wealth": CTRL[day_el],
              "authority": next(e for e in CTRL if CTRL[e] == day_el),
              "resource": next(e for e in GEN if GEN[e] == day_el)}
    el1, el2 = cat_el[cat1], cat_el[cat2]
    if GEN[el1] == el2:
        relation = "gen"
    elif CTRL[el1] == el2:
        relation = "ctrl"
    else:
        relation = "none"
    position = next((t.split("_")[0] for c, t in slots
                     if c == cat1 and "_stem_" in t), "")
    return {
        "rule_id": "R-TH-01",
        "code": "life_theme",
        "strength": "medium",
        "evidence": [f"top_{cat1}_{n1}", f"second_{cat2}_{n2}",
                     f"relation_{relation}"],
        "source": "渊海子平·干支体象",
        "params": {"cat1": cat1, "cat2": cat2, "el1": el1, "el2": el2,
                   "relation": relation, "position": position},
    }


def _spouse_palace_finding(chart: dict) -> dict:
    day_p = chart["pillars"]["day"]
    main = day_p["hidden"][0]
    cat = TEN_GOD_CATEGORY[main["ten_god"]]
    return {
        "rule_id": "R-SP-01",
        "code": f"spouse_palace_{cat}",
        "strength": "low",
        "evidence": [f"day_branch_{day_p['branch']}",
                     f"main_qi_{main['stem']}_{main['ten_god']}"],
        "source": "子平真诠·论妻子",
        "params": {"category": cat, "branch": day_p["branch"]},
    }


def _spouse_star_finding(chart: dict) -> dict:
    """配偶星: wealth stars for male charts, authority stars for female."""
    star_cat = "wealth" if chart["meta"]["gender"] == "Male" else "authority"
    slots = _ten_god_slots(chart)
    tokens = [t for c, t in slots if c == star_cat]
    n = len(tokens)
    return {
        "rule_id": "R-SP-02",
        "code": "spouse_star_strong" if n >= 2 else (
            "spouse_star_faint" if n == 0 else "spouse_star_present"),
        "strength": "medium" if n >= 2 or n == 0 else "low",
        "evidence": (tokens or ["count_0"]) + [f"star_category_{star_cat}"],
        "source": "子平真诠·论妻子",
        "params": {"category": star_cat, "count": n},
    }


def _family_origin_findings(chart: dict) -> list[dict]:
    """年柱=祖辈家风, 月柱=父母与成长环境."""
    out = []
    for i, (role, rid) in enumerate((("year", "R-FO-01"), ("month", "R-FO-02"))):
        p = chart["pillars"][role]
        cat = TEN_GOD_CATEGORY[p["ten_god"]]
        out.append({
            "rule_id": rid,
            "code": f"family_origin_{role}",
            "strength": "low",
            "evidence": [f"{role}_stem_{p['ten_god']}",
                         f"{role}_ganzhi_{p['ganzhi']}"],
            "source": "千里命稿·六亲篇",
            "params": {"category": cat, "slot": role},
        })
    return out


def _children_findings(chart: dict) -> list[dict]:
    """时柱=子女宫; 子女星: output for female charts, authority for male."""
    out = []
    hour_p = chart["pillars"]["hour"]
    if hour_p is not None:
        main = hour_p["hidden"][0]
        cat = TEN_GOD_CATEGORY[main["ten_god"]]
        out.append({
            "rule_id": "R-CH-01",
            "code": "children_palace",
            "strength": "low",
            "evidence": [f"hour_branch_{hour_p['branch']}",
                         f"main_qi_{main['stem']}_{main['ten_god']}"]
                        + (["hour_branch_void"] if hour_p["is_void"] else []),
            "source": "千里命稿·六亲篇",
            "params": {"category": cat, "palace": True,
                       "void": hour_p["is_void"]},
        })
    star_cat = "output" if chart["meta"]["gender"] == "Female" else "authority"
    slots = _ten_god_slots(chart)
    n = sum(1 for c, _ in slots if c == star_cat)
    out.append({
        "rule_id": "R-CH-02",
        "code": "children_star_strong" if n >= 2 else (
            "children_star_faint" if n == 0 else "children_star_present"),
        "strength": "low",
        "evidence": [f"star_category_{star_cat}", f"count_{n}"],
        "source": "子平真诠·论妻子",
        "params": {"category": star_cat, "count": n},
    })
    return out


def _favorable_finding(chart: dict, dm: dict) -> dict:
    day_el = chart["day_master"]["element"]
    if dm["code"] == "day_master_strong":
        basis = "strong"
        elements = [GEN[day_el], CTRL[day_el],
                    next(e for e, t in CTRL.items() if t == day_el)]
    elif dm["code"] == "day_master_weak":
        basis = "weak"
        elements = [next(e for e, t in GEN.items() if t == day_el), day_el]
    else:
        basis = "balanced"
        elements = []
    return {
        "rule_id": "R-FAV-01",
        "code": "favorable_elements",
        "strength": "medium",
        "evidence": [f"basis_{dm['code']}"] + [f"favor_{e}" for e in elements],
        "source": "子平真诠·论用神",
        "params": {"basis": basis, "elements": elements},
    }


def _current_luck_finding(chart: dict, today: dt.date | None = None) -> dict | None:
    today = today or dt.date.today()
    for d in chart["luck"]["da_yun"]:
        if d["start_year"] <= today.year < d["start_year"] + 10:
            return {
                "rule_id": "R-LK-01",
                "code": "current_luck_cycle",
                "strength": "low",
                "evidence": [f"da_yun_{d['ganzhi']}",
                             f"years_{d['start_year']}_{d['start_year'] + 9}"],
                "source": "千里命稿·行运篇",
                "params": {"ganzhi": d["ganzhi"], "ten_god": d["ten_god"],
                           "category": TEN_GOD_CATEGORY[d["ten_god"]],
                           "start_year": d["start_year"],
                           "end_year": d["start_year"] + 9,
                           "start_age": d["start_age"]},
            }
    return None


def _relation_finding(chart: dict) -> dict | None:
    """Expose deterministic natal 合冲刑害 results in the report layer."""
    relations = chart.get("relations", {})
    stems = list(relations.get("stems", ()))
    branches = list(relations.get("branches", ()))
    all_relations = stems + branches
    if not all_relations:
        return None
    return {
        "rule_id": "R-REL-01",
        "code": "natal_relations",
        "strength": "medium" if len(all_relations) >= 2 else "low",
        "evidence": ([f"stem_relation_{v}" for v in stems]
                     + [f"branch_relation_{v}" for v in branches]),
        "source": "子平真诠·论刑冲会合解法",
        "params": {"stems": stems, "branches": branches,
                   "relations": all_relations},
    }


def _source_reference(source: str | None) -> dict | None:
    """Resolve a rule source into a compact internal evidence record."""
    if not source:
        return None
    kb = get_kb()
    if "·" in source:
        book, query = source.split("·", 1)
        return kb.reference(query, book=book, max_chars=180)
    return kb.reference(source, max_chars=180)


def _enrich_findings(findings: list[dict]) -> list[dict]:
    """Attach provenance and review metadata without changing rule semantics."""
    interpretive = {
        "favorable_elements", "family_origin_year", "family_origin_month",
        "children_palace", "children_star_strong", "children_star_present",
        "children_star_faint", "spouse_palace_peers", "spouse_palace_output",
        "spouse_palace_wealth", "spouse_palace_authority",
        "spouse_palace_resource", "spouse_star_strong", "spouse_star_present",
        "spouse_star_faint", "life_theme", "natal_relations",
    }
    for finding in findings:
        code = finding["code"]
        finding.setdefault("review_state", (
            "needs_practitioner_review" if code in interpretive
            else "system_generated"
        ))
        finding.setdefault("review_note", (
            "候选判断：需结合全局与面谈事实复核。"
            if code == "favorable_elements"
            else "建议由执业者结合客户事实确认。"
            if code in interpretive else "由确定性排盘数据直接生成。"
        ))
        finding["source_ref"] = _source_reference(finding.get("source"))
    return findings


def analyze(chart: dict, today: dt.date | None = None) -> list[dict]:
    """All deterministic findings for a chart, in report order."""
    dm = _day_master_finding(chart)
    findings = [dm]
    findings += _element_findings(chart)
    findings += _ten_god_findings(chart)
    findings.append(_spouse_palace_finding(chart))
    findings.append(_spouse_star_finding(chart))
    findings += _family_origin_findings(chart)
    findings += _children_findings(chart)
    findings.append(_favorable_finding(chart, dm))
    findings.append(_combination_finding(chart))
    luck = _current_luck_finding(chart, today)
    if luck:
        findings.append(luck)
    relation = _relation_finding(chart)
    if relation:
        findings.append(relation)
    theme = _life_theme_finding(chart)
    if theme:
        findings.append(theme)
    return _enrich_findings(findings)


# ---------------------------------------------------------------------------
# Rendering — findings to calm bilingual prose, routed to report sections
# ---------------------------------------------------------------------------

SECTIONS = ("personality", "wealth", "marriage", "family_origin", "career",
            "children", "guidance")

# code -> lang -> section -> template (format keys from _display()).
TEMPLATES: dict[str, dict[str, dict[str, str]]] = {
    "day_master_strong": {
        "zh": {
            "personality": "日主{day_stem}{el_zh},{imagery_zh}。月令得势、生扶充足(同类与生我共 {supporters}/{total} 处),整体呈身强之象:主动有担当,能扛事,行事自有主见。({rule})",
            "guidance": "身强之局宜有出口——以规范约束其力、以表达输出其才、以实务运用其能;具体取用请结合全局斟酌。({rule})",
        },
        "en": {
            "personality": "The day master {day_stem} ({el_en}) is {imagery_en}. Well supported — in season, with {supporters}/{total} supporting positions — it points to a robust, self-directed disposition that carries responsibility comfortably. ({rule})",
            "guidance": "A strong chart benefits from outlets: structure to channel its force, expression to release its talent, practical work to apply its capacity. Final weighting rests with the practitioner. ({rule})",
        },
    },
    "day_master_weak": {
        "zh": {
            "personality": "日主{day_stem}{el_zh},{imagery_zh}。月令不得令、生扶较少({supporters}/{total} 处),呈身弱之象:为人审慎周到,善于借力而行,宜稳扎稳打。({rule})",
            "guidance": "身弱之局宜得生扶:师长贵人的支持与同侪协作尤为重要;避免多线作战,建好自己的支持系统。({rule})",
        },
        "en": {
            "personality": "The day master {day_stem} ({el_en}) is {imagery_en}. Lightly supported ({supporters}/{total} positions, out of season), it suggests a careful, considered nature that works well by leveraging support and building steadily. ({rule})",
            "guidance": "A lighter chart benefits from nourishment: mentors, allies and steady routines matter; avoid fighting on too many fronts at once. ({rule})",
        },
    },
    "day_master_balanced": {
        "zh": {
            "personality": "日主{day_stem}{el_zh},{imagery_zh}。强弱大致中和({supporters}/{total} 处生扶),性格调适力较好,刚柔可济,顺势而为即可。({rule})",
            "guidance": "中和之局重在顺势:岁运的喜忌与取用,请结合具体格局判断。({rule})",
        },
        "en": {
            "personality": "The day master {day_stem} ({el_en}) is {imagery_en}. Sitting close to balance ({supporters}/{total} supporting positions), it makes for an adaptable temperament able to flex between firmness and ease. ({rule})",
            "guidance": "A balanced chart rewards going with the season; timing preferences should be weighed against the full configuration. ({rule})",
        },
    },
    "element_dominant": {
        "zh": {"personality": "{el_zh}气偏旺(八字可见 {count}/{total} 处):{trait_zh}。({rule})"},
        "en": {"personality": "The {el_en} element is prominent ({count}/{total} visible positions): {trait_en}. ({rule})"},
    },
    "element_missing": {
        "zh": {"guidance": "{el_zh}气不显(0/{total} 处),可在环境与习惯上温和补益:{tip_zh}。({rule})"},
        "en": {"guidance": "The {el_en} element is not visible (0/{total} positions); it can be gently reinforced through habit and environment: {tip_en}. ({rule})"},
    },
    "peers_prominent": {
        "zh": {
            "personality": "比劫并见({count}/{total} 处):独立自主、行动力强,同侪之间既有助力也有竞争。({rule})",
            "wealth": "比劫旺则财易分流:合作宜先明规则,财务宜专户专管、权责清晰。({rule})",
            "marriage": "重朋友情义;伴侣相处宜留意边界与分工,给彼此空间。({rule})",
        },
        "en": {
            "personality": "Companion stars are prominent ({count}/{total}): independent and action-oriented, with peers who both help and compete. ({rule})",
            "wealth": "Strong companion stars can divide resources: agree rules before partnering, and keep finances clearly separated and accountable. ({rule})",
            "marriage": "Friendship loyalty runs deep; in partnership, clear boundaries and division of roles keep things healthy. ({rule})",
        },
    },
    "peers_absent": {
        "zh": {"personality": "比劫不显:凡事多亲力亲为;宜主动经营同侪与伙伴网络,不必事事独扛。({rule})"},
        "en": {"personality": "Companion stars are absent: much gets done single-handedly; deliberately cultivating peers and allies lightens the load. ({rule})"},
    },
    "output_prominent": {
        "zh": {
            "personality": "食伤得势({count}/{total} 处):才思外露,表达与创造欲强;{style_note_zh}。({rule})",
            "career": "宜创作、企划、教学、技艺研发等以输出见长的方向;注意言辞分寸即可。({rule})",
        },
        "en": {
            "personality": "Expression stars are strong ({count}/{total}): ideas flow readily, {style_note_en}. ({rule})",
            "career": "Directions that reward output suit well — creative work, planning, teaching, craft and R&D; mind tact in delivery. ({rule})",
        },
    },
    "output_absent": {
        "zh": {"personality": "食伤不显:表达偏内敛,成果宜刻意呈现与记录,以免才华被低估。({rule})"},
        "en": {"personality": "Expression stars are absent: a quieter style — make a habit of showcasing and documenting results so ability is not underestimated. ({rule})"},
    },
    "wealth_prominent": {
        "zh": {
            "wealth": "财星有力({count}/{total} 处):对机会与资源敏感,务实肯干;若日主偏弱,则宜量力分批,不宜贪多。({rule})",
            "career": "与资源流转相关的领域较为顺手,如经营、销售、财务与项目落地。({rule})",
        },
        "en": {
            "wealth": "Wealth stars are strong ({count}/{total}): alert to opportunity and practical about resources; if the day master is light, pace commitments rather than over-extending. ({rule})",
            "career": "Fields tied to the flow of resources come naturally — operations, sales, finance, delivery-focused roles. ({rule})",
        },
    },
    "wealth_absent": {
        "zh": {"wealth": "财星不显:并非与财无缘,而是财缘多经由他星转化;理财宜制度化、自动化,少凭临场感觉。({rule})"},
        "en": {"wealth": "Wealth stars are absent: resources tend to arrive indirectly through other strengths; systematic, automated money habits beat improvisation. ({rule})"},
    },
    "authority_prominent": {
        "zh": {
            "personality": "官杀明显({count}/{total} 处):自律负责,规则意识强,能在压力中成长;宜留意松弛与授权。({rule})",
            "career": "适合管理、公共事务、法务、工程等重规范与责任的领域。({rule})",
        },
        "en": {
            "personality": "Authority stars are marked ({count}/{total}): disciplined and responsible, growing under pressure; remember to delegate and decompress. ({rule})",
            "career": "Fields with clear rules and accountability fit well — management, public service, legal, engineering. ({rule})",
        },
    },
    "authority_absent": {
        "zh": {"personality": "官杀不显:不喜束缚,适合弹性自主的环境;自律机制宜自建,如目标复盘与外部承诺。({rule})"},
        "en": {"personality": "Authority stars are absent: constraint chafes — flexible, autonomous settings work best, with self-built discipline such as reviews and external commitments. ({rule})"},
    },
    "resource_prominent": {
        "zh": {
            "personality": "印星得力({count}/{total} 处):好学善思,易得长辈贵人扶持;印重者虑多,决断宜果。({rule})",
            "career": "宜学术研究、教育文化、专业认证类领域,资历会持续增值。({rule})",
        },
        "en": {
            "personality": "Resource stars are strong ({count}/{total}): studious and reflective, often supported by seniors and mentors; with much resource, guard against over-deliberation. ({rule})",
            "career": "Scholarly, educational and credential-based fields suit — expertise compounds over time. ({rule})",
        },
    },
    "resource_absent": {
        "zh": {"guidance": "印星不显:学习多靠实践自悟;请重视休息与支持系统,阶段性向前辈请教,勿事事硬扛。({rule})"},
        "en": {"guidance": "Resource stars are absent: learning comes mainly by doing; protect rest, build a support system, and seek out mentors at key stages. ({rule})"},
    },
    "spouse_palace_peers": {
        "zh": {"marriage": "配偶宫见比劫:伴侣如友、平等独立;相处之道在边界清晰、分工明确。({rule})"},
        "en": {"marriage": "The spouse palace holds companion stars: partnership as friendship between equals — clarity of boundaries and roles keeps it strong. ({rule})"},
    },
    "spouse_palace_output": {
        "zh": {"marriage": "配偶宫见食伤:家庭氛围重表达与情趣;沟通宜多鼓励、少苛责。({rule})"},
        "en": {"marriage": "The spouse palace holds expression stars: a lively, communicative home life — encouragement lands better than critique. ({rule})"},
    },
    "spouse_palace_wealth": {
        "zh": {"marriage": "配偶宫见财星:伴侣务实肯付出;共同经营具体目标最能增进感情。({rule})"},
        "en": {"marriage": "The spouse palace holds wealth stars: a practical, giving partner — building concrete goals together deepens the bond. ({rule})"},
    },
    "spouse_palace_authority": {
        "zh": {"marriage": "配偶宫见官杀:伴侣多有主见与原则;相互尊重、明确商量机制是相处关键。({rule})"},
        "en": {"marriage": "The spouse palace holds authority stars: a principled partner with clear views — mutual respect and agreed ways of deciding matter most. ({rule})"},
    },
    "spouse_palace_resource": {
        "zh": {"marriage": "配偶宫见印星:伴侣具包容照顾之质,重安全感与信任的经营。({rule})"},
        "en": {"marriage": "The spouse palace holds resource stars: a caring, sheltering partner — nurture trust and a sense of safety. ({rule})"},
    },
    "favorable_elements": {
        "zh": {
            "guidance": "综合日主强弱({basis_zh}),可优先留意「{els_zh}」属性的环境、节律与方向;此为简化取用,正式用神请执业者结合全局定夺。({rule})",
            "career": "行业气质参考:{industries_zh}。仅作方向提示,请结合专业与志趣取舍。({rule})",
        },
        "en": {
            "guidance": "Given the day-master assessment ({basis_en}), environments and rhythms of the {els_en} element(s) deserve first attention; this is a simplified reading — the formal useful god remains the practitioner's call. ({rule})",
            "career": "Industry flavour to consider: {industries_en}. A directional hint only, to be weighed against skill and interest. ({rule})",
        },
    },
    "favorable_balanced": {
        "zh": {"guidance": "日主中和,取用弹性较大;顺当前格局之势即可,不必强补。({rule})"},
        "en": {"guidance": "With the day master near balance, preferences are flexible — follow the grain of the chart rather than forcing corrections. ({rule})"},
    },
    "current_luck_cycle": {
        "zh": {"guidance": "当前大运 {ganzhi}({start_year}–{end_year},{ten_god}):此阶段的主题多与{cat_zh}相关,规划节奏时可作参考。({rule})"},
        "en": {"guidance": "The current luck cycle is {ganzhi} ({start_year}–{end_year}, {ten_god_en}): its themes lean toward the {cat_en}; useful context when pacing plans. ({rule})"},
    },
    "spouse_star_strong": {
        "zh": {"marriage": "配偶星({cat_zh})明朗有力({count} 处可见):姻缘线索清晰,伴侣形象具体;经营之道在珍惜与专注。({rule})"},
        "en": {"marriage": "The spouse star ({cat_en}) is clear and present ({count} positions): the thread of partnership is easy to trace — tend it with focus and appreciation. ({rule})"},
    },
    "spouse_star_present": {
        "zh": {"marriage": "配偶星({cat_zh})一位可见:姻缘信号温和,细水长流型;相处日久,其意自明。({rule})"},
        "en": {"marriage": "The spouse star ({cat_en}) shows once: a gentle signal — the slow-burning kind that clarifies with time together. ({rule})"},
    },
    "spouse_star_faint": {
        "zh": {"marriage": "配偶星({cat_zh})不显:姻缘多由相处日久、自然而然而生,不必急于定形;晚一些反而更稳。({rule})"},
        "en": {"marriage": "The spouse star ({cat_en}) is faint: partnership tends to grow out of long familiarity rather than instant certainty — later often means steadier. ({rule})"},
    },
    "family_origin_year": {
        "zh": {"family_origin": "年柱见{cat_zh},主祖辈与家风:{fo_zh}。({rule})"},
        "en": {"family_origin": "The year pillar holds {cat_en} — the family root: {fo_en}. ({rule})"},
    },
    "family_origin_month": {
        "zh": {"family_origin": "月柱为提纲,亦主父母与成长环境:{fo_zh}。({rule})"},
        "en": {"family_origin": "The month pillar — the frame of upbringing: {fo_en}. ({rule})"},
    },
    "children_palace": {
        "zh": {"children": "子女宫(时柱)见{cat_zh}:{child_zh}{void_note_zh}。({rule})"},
        "en": {"children": "The children palace (hour pillar) holds {cat_en}: {child_en}{void_note_en}. ({rule})"},
    },
    "children_star_strong": {
        "zh": {"children": "子女星({cat_zh})有力({count} 处):与后代的缘分主题清晰,培养上顺势引导即可。({rule})"},
        "en": {"children": "The children star ({cat_en}) is strong ({count} positions): the thread to the next generation is clear — guide with the grain. ({rule})"},
    },
    "children_star_present": {
        "zh": {"children": "子女星({cat_zh})一位可见:后代之缘平和自然,相处重陪伴。({rule})"},
        "en": {"children": "The children star ({cat_en}) shows once: a calm, natural bond — presence matters most. ({rule})"},
    },
    "children_star_faint": {
        "zh": {"children": "子女星({cat_zh})不显:后代之缘顺其自然;「后代」亦可作广义解——作品、学生与传承,皆是生命的延续。({rule})"},
        "en": {"children": "The children star ({cat_en}) is faint: let this unfold naturally — and read 'legacy' broadly, for works, students and what one passes on are also continuations of a life. ({rule})"},
    },
    "stem_combination": {
        "zh": {"guidance": "应期参考:日主{day_stem}与{partner}有天干五合之缘,"
                           "逢{partner}之大运或流年,易触发合化{el_zh}"
                           "({cat_zh})的主题转换;具体利弊请结合全局细断。({rule})"},
        "en": {"guidance": "Timing note: the day master {day_stem} forms a stem "
                           "combination with {partner}; cycles or years led by "
                           "{partner} tend to trigger themes of the combined "
                           "{el_en} ({cat_en}) — weigh the specifics against "
                           "the whole chart. ({rule})"},
    },
    "natal_relations": {
        "zh": {"guidance": "本命可见的合冲刑害：{relations_zh}。这类关系只提示主题张力与互动方式，需结合强弱、岁运及现实经历复核。({rule})"},
        "en": {"guidance": "Natal combinations and tensions: {relations_en}. These patterns suggest themes to examine, not fixed outcomes; weigh them with strength, timing and lived facts. ({rule})"},
    },
    "life_theme": {
        "zh": {"guidance": "生命气象:{theme_zh}。({rule})"},
        "en": {"guidance": "The chart's storyline: {theme_en}. ({rule})"},
    },
}

TEN_GOD_EN_SHORT = {
    "比肩": "Friend", "劫财": "Rob Wealth", "食神": "Eating God",
    "伤官": "Hurting Officer", "偏财": "Indirect Wealth", "正财": "Direct Wealth",
    "七杀": "Seven Killings", "正官": "Direct Officer",
    "偏印": "Indirect Resource", "正印": "Direct Resource",
}

TITLES = {
    "day_master_strong": {"zh": "身强", "en": "Strong day master"},
    "day_master_weak": {"zh": "身弱", "en": "Light day master"},
    "day_master_balanced": {"zh": "中和", "en": "Balanced day master"},
    "element_dominant": {"zh": "{el_zh}旺", "en": "{el_en} prominent"},
    "element_missing": {"zh": "缺{el_zh}", "en": "{el_en} missing"},
    "peers_prominent": {"zh": "比劫旺", "en": "Companions prominent"},
    "peers_absent": {"zh": "比劫不显", "en": "Companions absent"},
    "output_prominent": {"zh": "食伤旺", "en": "Expression prominent"},
    "output_absent": {"zh": "食伤不显", "en": "Expression absent"},
    "wealth_prominent": {"zh": "财星旺", "en": "Wealth stars prominent"},
    "wealth_absent": {"zh": "财星不显", "en": "Wealth stars absent"},
    "authority_prominent": {"zh": "官杀旺", "en": "Authority prominent"},
    "authority_absent": {"zh": "官杀不显", "en": "Authority absent"},
    "resource_prominent": {"zh": "印星旺", "en": "Resource prominent"},
    "resource_absent": {"zh": "印星不显", "en": "Resource absent"},
    "spouse_palace_peers": {"zh": "配偶宫·比劫", "en": "Spouse palace: companions"},
    "spouse_palace_output": {"zh": "配偶宫·食伤", "en": "Spouse palace: expression"},
    "spouse_palace_wealth": {"zh": "配偶宫·财星", "en": "Spouse palace: wealth"},
    "spouse_palace_authority": {"zh": "配偶宫·官杀", "en": "Spouse palace: authority"},
    "spouse_palace_resource": {"zh": "配偶宫·印星", "en": "Spouse palace: resource"},
    "favorable_elements": {"zh": "喜用参考", "en": "Favorable elements"},
    "favorable_balanced": {"zh": "取用从势", "en": "Flexible preferences"},
    "current_luck_cycle": {"zh": "当前大运", "en": "Current luck cycle"},
    "stem_combination": {"zh": "五合应期", "en": "Stem combination"},
    "natal_relations": {"zh": "本命关系", "en": "Natal relations"},
    "life_theme": {"zh": "生命气象", "en": "Life theme"},
    "spouse_star_strong": {"zh": "配偶星有力", "en": "Spouse star strong"},
    "spouse_star_present": {"zh": "配偶星可见", "en": "Spouse star present"},
    "spouse_star_faint": {"zh": "配偶星不显", "en": "Spouse star faint"},
    "family_origin_year": {"zh": "年柱·家风", "en": "Family roots (year)"},
    "family_origin_month": {"zh": "月柱·成长", "en": "Upbringing (month)"},
    "children_palace": {"zh": "子女宫", "en": "Children palace"},
    "children_star_strong": {"zh": "子女星有力", "en": "Children star strong"},
    "children_star_present": {"zh": "子女星可见", "en": "Children star present"},
    "children_star_faint": {"zh": "子女星不显", "en": "Children star faint"},
}

BASIS_ZH = {"strong": "身强宜泄耗", "weak": "身弱宜生扶", "balanced": "中和顺势"}
BASIS_EN = {"strong": "strong — favour release and application",
            "weak": "light — favour nourishment and support",
            "balanced": "balanced — follow the flow"}

# Neutral fallbacks so no report section is ever empty.
NEUTRAL = {
    "personality": {
        "zh": "五行与十神信号较为均衡,无单一特质独大;性格全貌宜由执业者结合面谈补充。",
        "en": "Element and Ten-God signals sit in balance, with no single trait dominating; the fuller picture is best completed in consultation.",
    },
    "career": {
        "zh": "事业方向无单一强信号,可依志趣与专长自由选择;关键行运节点另行参详。",
        "en": "No single career signal stands out — direction can follow interest and skill, with key timing reviewed separately.",
    },
    "wealth": {
        "zh": "财星信号平实,无特别偏旺偏弱之象;财务上稳健规划、顺势而为即可。",
        "en": "Wealth-star signals are moderate; steady planning and a natural pace serve well.",
    },
    "marriage": {
        "zh": "婚缘信号平和;经营之道在真诚沟通与相互尊重。",
        "en": "Marriage signals are gentle; sincerity and mutual respect remain the heart of it.",
    },
    "family_origin": {
        "zh": "原生家庭信号平实:家宅安和,各安其分;细节宜结合面谈补充。",
        "en": "Family-of-origin signals are moderate: a settled household, each in their place; details are best filled in through consultation.",
    },
    "children": {
        "zh": "子女宫信号平实或时柱未起;后代之缘顺其自然,亦可在作品与传承中延伸。",
        "en": "Children-palace signals are moderate (or the hour pillar is not cast); let this unfold naturally — legacy also lives in one's works and students.",
    },
    "guidance": {
        "zh": "整体格局平稳,保持良好作息与自身节律即可。",
        "en": "The overall configuration is steady; keeping good routines and one's own rhythm is enough.",
    },
}


def _display(f: dict) -> dict:
    """Format values shared by both language templates."""
    p = f.get("params", {})
    d = {"rule": f["rule_id"], **p}
    if "element" in p:
        el = p["element"]
        d.update(el_zh=ELEM_ZH[el], el_en=ELEM_EN[el],
                 trait_zh=ELEMENT_TRAIT_ZH[el], trait_en=ELEMENT_TRAIT_EN[el],
                 tip_zh=ELEMENT_TIP_ZH[el], tip_en=ELEMENT_TIP_EN[el])
    if "category" in p:
        d.update(cat_zh=CAT_ZH[p["category"]], cat_en=CAT_EN[p["category"]])
    if "day_stem" in p and p["day_stem"] in STEM_IMAGERY:
        d.update(imagery_zh=STEM_IMAGERY[p["day_stem"]]["zh"],
                 imagery_en=STEM_IMAGERY[p["day_stem"]]["en"])
    if "sub" in p:
        d.update(style_note_zh=OUTPUT_STYLE[p["sub"]]["zh"],
                 style_note_en=OUTPUT_STYLE[p["sub"]]["en"])
    if "slot" in p:  # family-of-origin pillar flavour
        phrase = FAMILY_PHRASE[p["slot"]][p["category"]]
        d.update(fo_zh=phrase["zh"], fo_en=phrase["en"])
    if p.get("palace"):  # children palace flavour + void note
        phrase = CHILD_PALACE_PHRASE[p["category"]]
        d.update(
            child_zh=phrase["zh"], child_en=phrase["en"],
            void_note_zh=(";时柱带空亡之象,子女之缘展开较晚,顺其自然为宜"
                          if p.get("void") else ""),
            void_note_en=(" — with the hour pillar void, this bond unfolds "
                          "late; let it take its time" if p.get("void") else ""),
        )
    if "cat1" in p:  # life theme: three registers 五行 → 十神 → 白话
        c1, c2 = p["cat1"], p["cat2"]
        e1z, e2z = ELEM_ZH[p["el1"]], ELEM_ZH[p["el2"]]
        e1e, e2e = ELEM_EN[p["el1"]], ELEM_EN[p["el2"]]
        m1z, m2z = CAT_MODERN_ZH[c1], CAT_MODERN_ZH[c2]
        m1e, m2e = CAT_MODERN_EN[c1], CAT_MODERN_EN[c2]
        if p["relation"] == "gen":
            theme_zh = (f"{e1z}生{e2z}——{CAT_ZH[c1]}生{CAT_ZH[c2]}——"
                        f"{m1z}转化为{m2z}")
            theme_en = (f"{e1e} feeds {e2e} — {CAT_EN[c1]} give rise to "
                        f"{CAT_EN[c2]} — {m1e} turn into {m2e}")
        elif p["relation"] == "ctrl":
            theme_zh = (f"{e1z}制{e2z}——{CAT_ZH[c1]}制{CAT_ZH[c2]}——"
                        f"{m1z}驾驭{m2z}")
            theme_en = (f"{e1e} tempers {e2e} — {CAT_EN[c1]} govern "
                        f"{CAT_EN[c2]} — {m1e} take charge of {m2e}")
        else:
            theme_zh = (f"{e1z}{e2z}并立——{CAT_ZH[c1]}与{CAT_ZH[c2]}并举——"
                        f"{m1z}与{m2z}相辅而行")
            theme_en = (f"{e1e} and {e2e} stand together — {CAT_EN[c1]} and "
                        f"{CAT_EN[c2]} in parallel — {m1e} and {m2e} advance "
                        f"side by side")
        if p.get("position"):
            theme_zh += ";" + POSITION_NOTE_ZH[p["position"]]
            theme_en += "; " + POSITION_NOTE_EN[p["position"]]
        d.update(theme_zh=theme_zh, theme_en=theme_en)
    if "ten_god" in p:
        d.update(ten_god_en=TEN_GOD_EN_SHORT.get(p["ten_god"], p["ten_god"]))
    if "basis" in p:
        d.update(basis_zh=BASIS_ZH[p["basis"]], basis_en=BASIS_EN[p["basis"]])
    if "elements" in p:
        els = p["elements"]
        d.update(
            els_zh="、".join(ELEM_ZH[e] for e in els),
            els_en=" and ".join(ELEM_EN[e] for e in els),
        )
        d["industries_zh"] = ";".join(INDUSTRY_ZH[e] for e in els[:2])
        d["industries_en"] = "; ".join(INDUSTRY_EN[e] for e in els[:2])
    if "relations" in p:
        d["relations_zh"] = "、".join(p["relations"]) or "无明显关系"
        d["relations_en"] = ", ".join(p["relations"]) or "no major relation"
    return d


def render_sections(findings: list[dict], lang: str) -> dict[str, str]:
    """Route findings into report-section markdown paragraphs.

    lang: "中文" or "English" (matches the app's report-language values).
    """
    lkey = "zh" if lang == "中文" else "en"
    out: dict[str, list[str]] = {s: [] for s in SECTIONS}
    for f in findings:
        code = f["code"]
        if code == "favorable_elements" and not f["params"]["elements"]:
            code = "favorable_balanced"
        tpl = TEMPLATES.get(code)
        if not tpl:
            continue
        disp = _display(f)
        for section, text in tpl[lkey].items():
            out[section].append(text.format(**disp))
    return {s: ("\n\n".join(paras) if paras else NEUTRAL[s][lkey])
            for s, paras in out.items()}


# ---------------------------------------------------------------------------
# Version-matrix helpers (audience × depth report variants)
# ---------------------------------------------------------------------------

_RULE_ID_RE = re.compile(r"\s*[((]R-[A-Z]{2,4}-\d{2}[))]")


def strip_rule_ids(text: str) -> str:
    """Remove inline rule-ID citations for client-facing report versions."""
    return _RULE_ID_RE.sub("", text)


_STRENGTH_ORDER = {"high": 0, "medium": 1, "low": 2}


def brief_points(findings: list[dict], lang: str, limit: int = 4) -> list[str]:
    """Core one-line takeaways for the brief report version.

    Picks the strongest findings (stable order within each strength tier) and
    renders each finding's primary template sentence.
    """
    lkey = "zh" if lang == "中文" else "en"
    points = []
    for f in sorted(findings, key=lambda x: _STRENGTH_ORDER[x["strength"]]):
        code = f["code"]
        if code == "favorable_elements" and not f["params"]["elements"]:
            code = "favorable_balanced"
        tpl = TEMPLATES.get(code)
        if not tpl:
            continue
        first_text = next(iter(tpl[lkey].values()))
        points.append(first_text.format(**_display(f)))
        if len(points) == limit:
            break
    return points


# Per-category phase themes for the detailed luck-cycle walkthrough.
DAYUN_THEME = {
    "peers": {
        "zh": "自立与同侪并进的阶段:宜广结盟友、明确边界,合作先定规则",
        "en": "a phase of self-reliance and peer momentum — build alliances, keep boundaries clear, agree rules before partnering",
    },
    "output": {
        "zh": "才华输出与表达活跃的阶段:宜创作、进修、把成果呈现出来",
        "en": "an expressive, output-rich phase — create, study, and put your work on display",
    },
    "wealth": {
        "zh": "资源与机会流动的阶段:宜务实经营、量入为出、分批推进",
        "en": "a phase of flowing resources and opportunity — run things practically and pace commitments",
    },
    "authority": {
        "zh": "责任与规范加身的阶段:宜担当历练,同时留意张弛有度",
        "en": "a phase of responsibility and structure — grow through duty while minding recovery",
    },
    "resource": {
        "zh": "学习与贵人扶持的阶段:宜积累资历、养精蓄锐、多向前辈请益",
        "en": "a nourishing phase of learning and support — build credentials, conserve energy, seek mentors",
    },
}


def dayun_details(chart: dict, lang: str, today: dt.date | None = None) -> str:
    """Step-by-step luck-cycle walkthrough for the detailed report version."""
    zh = lang == "中文"
    today = today or dt.date.today()
    if zh:
        lines = ["以下按大运顺序给出各阶段的主题参考(以事理倾向为主,"
                 "吉凶细断请结合流年与全局另行推详):"]
    else:
        lines = ["Phase themes for each luck cycle, in order (directional "
                 "tendencies only; finer timing calls for the annual cycles "
                 "and the full configuration):"]
    for d in chart["luck"]["da_yun"]:
        end_year = d["start_year"] + 9
        current = d["start_year"] <= today.year <= end_year
        cat = TEN_GOD_CATEGORY[d["ten_god"]]
        theme = DAYUN_THEME[cat]["zh" if zh else "en"]
        if zh:
            mark = "(当前)" if current else ""
            lines.append(f"- **{d['ganzhi']}**({d['start_year']}–{end_year},"
                         f"{d['start_age']}岁起,{d['ten_god']}){mark}:{theme}。")
        else:
            mark = " (current)" if current else ""
            tg_en = TEN_GOD_EN_SHORT.get(d["ten_god"], d["ten_god"])
            lines.append(f"- **{d['ganzhi']}** ({d['start_year']}–{end_year}, "
                         f"from age {d['start_age']}, {tg_en}){mark}: {theme}.")
    return "\n".join(lines)


def _resolve_anchor(source: str | None) -> str | None:
    """Resolve a source query to a citation anchor.

    A "书名·章节" source pins the book explicitly; a bare query searches all
    indexed books (exact title match first).
    """
    if not source:
        return None
    kb = get_kb()
    if "·" in source:
        book, query = source.split("·", 1)
        return kb.anchor(query, book=book) or kb.anchor(query)
    return kb.anchor(source)


_ROLE_ZH = {"year": "年", "month": "月", "day": "日", "hour": "时"}
_BASIS_ZH = {"day_master_strong": "身强", "day_master_weak": "身弱",
             "day_master_balanced": "中和"}

# (regex, renderer) pairs — first match wins. Tokens stay language-neutral in
# the finding dicts; this is display-only rendering.
_EVIDENCE_ZH_PATTERNS: list[tuple[re.Pattern, object]] = [
    (re.compile(r"^day_master_(.)_(\w+)$"),
     lambda m: f"日主{m[1]}({ELEM_ZH[m[2]]})"),
    (re.compile(r"^month_branch_(.)_(in|not_in)_command$"),
     lambda m: f"月支{m[1]}·{'得令' if m[2] == 'in' else '不得令'}"),
    (re.compile(r"^supporters_(\d+)_of_(\d+)$"),
     lambda m: f"生扶 {m[1]}/{m[2]}"),
    (re.compile(r"^(wood|fire|earth|metal|water)_count_(\d+)$"),
     lambda m: f"{ELEM_ZH[m[1]]}{m[2]}个"),
    (re.compile(r"^total_chars_(\d+)$"), lambda m: f"共{m[1]}字"),
    (re.compile(r"^(year|month|day|hour)_ganzhi_(..)$"),
     lambda m: f"{_ROLE_ZH[m[1]]}柱{m[2]}"),
    (re.compile(r"^(year|month|day|hour)_stem_(..)$"),
     lambda m: f"{_ROLE_ZH[m[1]]}干·{m[2]}" if m[2] in TEN_GOD_CATEGORY
     else f"{_ROLE_ZH[m[1]]}干{m[2][0]}"),
    (re.compile(r"^(year|month|day|hour)_branch_void$"),
     lambda m: f"{_ROLE_ZH[m[1]]}支空亡"),
    (re.compile(r"^(year|month|day|hour)_branch_(..)$"),
     lambda m: f"{_ROLE_ZH[m[1]]}支·{m[2]}" if m[2] in TEN_GOD_CATEGORY
     else f"{_ROLE_ZH[m[1]]}支{m[2][0]}"),
    (re.compile(r"^(year|month|day|hour)_(stem|branch)_(.)$"),
     lambda m: f"{_ROLE_ZH[m[1]]}{'干' if m[2] == 'stem' else '支'}{m[3]}"),
    (re.compile(r"^main_qi_(.)_(..)$"), lambda m: f"主气{m[1]}·{m[2]}"),
    (re.compile(r"^count_(\d+)_of_(\d+)$"), lambda m: f"共见 {m[1]}/{m[2]}"),
    (re.compile(r"^count_0$"), lambda m: "未见"),
    (re.compile(r"^count_(\d+)$"), lambda m: f"见{m[1]}个"),
    (re.compile(r"^partner_(.)$"), lambda m: f"合神{m[1]}"),
    (re.compile(r"^transforms_to_(\w+)$"), lambda m: f"合化{ELEM_ZH[m[1]]}"),
    (re.compile(r"^top_(\w+)_(\d+)$"),
     lambda m: f"最旺·{CAT_ZH[m[1]]}×{m[2]}"),
    (re.compile(r"^second_(\w+)_(\d+)$"),
     lambda m: f"次旺·{CAT_ZH[m[1]]}×{m[2]}"),
    (re.compile(r"^relation_(gen|ctrl|none)$"),
     lambda m: {"gen": "两者相生", "ctrl": "两者相剋",
                "none": "无直接生剋"}[m[1]]),
    (re.compile(r"^star_category_(\w+)$"), lambda m: f"星类·{CAT_ZH[m[1]]}"),
    (re.compile(r"^basis_(day_master_\w+)$"),
     lambda m: f"依据·{_BASIS_ZH[m[1]]}"),
    (re.compile(r"^favor_(\w+)$"), lambda m: f"喜{ELEM_ZH[m[1]]}"),
    (re.compile(r"^da_yun_(..)$"), lambda m: f"大运{m[1]}"),
    (re.compile(r"^years_(\d+)_(\d+)$"), lambda m: f"{m[1]}–{m[2]}年"),
    (re.compile(r"^(stem|branch)_relation_(.+)$"),
     lambda m: f"{'天干' if m[1] == 'stem' else '地支'}·{m[2]}"),
]


def evidence_zh(token: str) -> str:
    """Render one language-neutral evidence token as practitioner Chinese.

    Unknown tokens fall through unchanged so new rules degrade gracefully.
    """
    for pat, render in _EVIDENCE_ZH_PATTERNS:
        m = pat.match(token)
        if m:
            return render(m)
    return token


def findings_table(findings: list[dict], ui_lang: str = "zh") -> list[dict]:
    """Rows for the practitioner review panel with evidence and review state."""
    lkey = "zh" if ui_lang == "zh" else "en"
    rows = []
    for f in findings:
        title_tpl = TITLES.get(f["code"], {}).get(lkey, f["code"])
        title = title_tpl.format(**_display(f))
        if lkey == "zh":
            evidence = "、".join(evidence_zh(t) for t in f["evidence"])
        else:
            evidence = ", ".join(f["evidence"])
        rows.append({
            "rule_id": f["rule_id"],
            "finding": title,
            "strength": f["strength"],
            "evidence": evidence,
            "source": _resolve_anchor(f["source"]) or "—",
            "source_excerpt": (f.get("source_ref") or {}).get("passage") or "—",
            "review_state": f.get("review_state", "system_generated"),
            "review_note": f.get("review_note", ""),
        })
    return rows


def source_details(findings: list[dict]) -> list[dict]:
    """Return deduplicated source records for an internal appendix."""
    out = []
    seen = set()
    for f in findings:
        ref = f.get("source_ref")
        if not ref or ref["anchor"] in seen:
            continue
        seen.add(ref["anchor"])
        out.append({
            "anchor": ref["anchor"],
            "rule_id": f["rule_id"],
            "edition": ref.get("edition", ""),
            "source_file": ref.get("source_file", ""),
            "start_line": ref.get("start_line"),
            "passage": ref.get("passage") or ref.get("excerpt") or "",
        })
    return out


def source_appendix(findings: list[dict]) -> list[tuple[str, str]]:
    """(rule_id, anchor) pairs for the report's traceability appendix."""
    seen = set()
    out = []
    for f in findings:
        anchor = _resolve_anchor(f["source"])
        if anchor and (f["rule_id"], anchor) not in seen:
            seen.add((f["rule_id"], anchor))
            out.append((f["rule_id"], anchor))
    return out


CLASSICAL_MODES = ("guarded", "unfiltered")

_CLASSICAL_BODY_ZH = {
    "wood": "肝胆、筋脉以及情绪疏泄",
    "fire": "心脉、血液循环以及精神状态",
    "earth": "脾胃、消化吸收以及体力恢复",
    "metal": "肺部、呼吸系统以及皮肤",
    "water": "肾脏、泌尿系统以及水液代谢",
}
_CLASSICAL_BODY_EN = {
    "wood": "the liver, gallbladder, sinews and emotional regulation",
    "fire": "the heart, circulation and mental state",
    "earth": "the spleen-stomach system, digestion and recovery",
    "metal": "the lungs, breathing system and skin",
    "water": "the kidneys, urinary system and fluid metabolism",
}

_RISK_RELATION_WEIGHT = {
    "三刑": 4, "相冲": 3, "相刑": 3, "自刑": 3,
    "相害": 2, "相破": 1,
}


def _risk_relation_weight(relation: str) -> int:
    return next((weight for token, weight in _RISK_RELATION_WEIGHT.items()
                 if token in relation), 0)


def _relation_en(relation: str) -> str:
    out = relation
    for zh, en in (("三刑", " three-way punishment"), ("相冲", " clash"),
                   ("相刑", " punishment"), ("自刑", " self-punishment"),
                   ("相害", " harm"), ("相破", " break")):
        if zh in out:
            return out.replace(zh, en)
    return out


def _classical_risk_windows(chart: dict, high: str | None, low: str | None,
                            as_of_year: int, limit: int = 6) -> list[dict]:
    """Rank concrete annual windows from deterministic luck-cycle data.

    The score is an auditable prioritisation device, not a probability. It
    counts imbalance reinforcement plus *new* clash/punishment/harm/break
    relations introduced by the major cycle and annual pillar.
    """
    pillars = [p for p in chart.get("pillars", {}).values() if p]
    natal_stems = [p["stem"] for p in pillars]
    natal_branches = [p["branch"] for p in pillars]
    natal_stem_rel = set(stem_relations(natal_stems))
    natal_branch_rel = set(branch_relations(natal_branches))
    low_controller = (next((src for src, target in CTRL.items()
                            if target == low), None) if low else None)
    low_drainer = GEN.get(low) if low else None

    all_windows: list[dict] = []
    for dayun in chart.get("luck", {}).get("da_yun", []):
        dy_stems = natal_stems + [dayun["stem"]]
        dy_branches = natal_branches + [dayun["branch"]]
        dy_stem_rel = set(stem_relations(dy_stems))
        dy_branch_rel = set(branch_relations(dy_branches))
        new_dy_rel = sorted((dy_stem_rel - natal_stem_rel) |
                            (dy_branch_rel - natal_branch_rel))

        for annual in dayun.get("liu_nian", []):
            year = annual["year"]
            if not as_of_year - 2 <= year <= as_of_year + 20:
                continue
            score = 0
            reasons: list[str] = []
            reasons_en: list[str] = []

            dy_elements = (dayun["stem_element"], dayun["branch_element"])
            annual_elements = (annual["stem_element"], annual["branch_element"])
            dy_high_hits = sum(el == high for el in dy_elements)
            annual_high_hits = sum(el == high for el in annual_elements)
            if high and (dy_high_hits or annual_high_hits):
                score += dy_high_hits + annual_high_hits * 2
                parts = []
                if dy_high_hits:
                    parts.append(f"大运再见{ELEM_ZH[high]}气")
                if annual_high_hits:
                    parts.append(f"流年再添{ELEM_ZH[high]}气")
                reasons.append("、".join(parts) + "，偏旺一端继续受力")
                reasons_en.append(
                    f"{ELEM_EN[high]} is reinforced by "
                    + ("the major cycle and annual pillar" if dy_high_hits and annual_high_hits
                       else "the major cycle" if dy_high_hits else "the annual pillar"))

            pressure_hits = sum(el in {low_controller, low_drainer}
                                for el in annual_elements if el)
            if low and pressure_hits:
                score += pressure_hits
                reasons.append(f"流年五行对偏弱的{ELEM_ZH[low]}气形成克泄压力")
                reasons_en.append(
                    f"annual elements control or drain the lighter {ELEM_EN[low]}")

            annual_stem_rel = set(stem_relations(dy_stems + [annual["stem"]]))
            annual_branch_rel = set(branch_relations(dy_branches + [annual["branch"]]))
            new_year_rel = sorted((annual_stem_rel - dy_stem_rel) |
                                  (annual_branch_rel - dy_branch_rel))

            dy_risks = [r for r in new_dy_rel if _risk_relation_weight(r)]
            year_risks = [r for r in new_year_rel if _risk_relation_weight(r)]
            for relation in dy_risks:
                score += max(1, _risk_relation_weight(relation) - 1)
            for relation in year_risks:
                score += _risk_relation_weight(relation)
            if dy_risks:
                reasons.append("大运触发" + "、".join(dy_risks))
                reasons_en.append("major cycle introduces " +
                                  ", ".join(_relation_en(r) for r in dy_risks))
            if year_risks:
                reasons.append("流年新增" + "、".join(year_risks))
                reasons_en.append("annual pillar introduces " +
                                  ", ".join(_relation_en(r) for r in year_risks))

            if (high and annual_high_hits and dy_high_hits):
                score += 1
                reasons.append("大运与流年同向叠加本命偏旺五行")
                reasons_en.append("major and annual cycles jointly reinforce the natal excess")

            all_windows.append({
                "year": year, "age": annual["age"],
                "ganzhi": annual["ganzhi"], "dayun": dayun["ganzhi"],
                "dayun_start": dayun["start_year"], "score": score,
                "reasons": reasons[:3],
                "reasons_en": reasons_en[:3],
            })

    if not all_windows:
        return []
    eligible = [w for w in all_windows if w["score"] >= 3] or all_windows
    near = sorted((w for w in eligible
                   if as_of_year <= w["year"] <= as_of_year + 3),
                  key=lambda w: (-w["score"], w["year"]))[:min(2, limit)]
    near_years = {w["year"] for w in near}
    strongest = sorted((w for w in eligible if w["year"] not in near_years),
                       key=lambda w: (-w["score"],
                                      abs(w["year"] - as_of_year),
                                      w["year"]))[:max(0, limit - len(near))]
    return sorted(near + strongest, key=lambda w: w["year"])


def _risk_windows_text(windows: list[dict], zh: bool, guarded: bool,
                       as_of_year: int) -> str:
    if not windows:
        return ("目前排盘范围内没有足够的流年资料可列出具体年份。" if zh else
                "There is not enough annual-cycle data to list specific years.")
    years = f"{min(w['year'] for w in windows)}–{max(w['year'] for w in windows)}"
    if zh:
        intro = (f"**具体时间窗（公历）** 以下从{as_of_year - 2}–{as_of_year + 20}年"
                 f"的真实大运与流年中，列出触发项较集中的 {len(windows)} 个年份"
                 f"（本次入选年份跨度 {years}）。这不是简单的名词解释。")
    else:
        intro = (f"**Specific Gregorian windows.** From the actual major and annual "
                 f"cycles for {as_of_year - 2}–{as_of_year + 20}, the {len(windows)} "
                 f"most concentrated trigger years are listed below (selected span: "
                 f"{years}).")
    blocks = [intro]
    for window in windows:
        score = window["score"]
        if zh:
            level = "重点" if score >= 8 else "较高" if score >= 5 else "提醒"
            reasons = "；".join(window["reasons"]) or "岁运五行与本命平衡出现叠加"
            label = (f"{window['year']}年 · {window['ganzhi']}流年"
                     f"（{window['dayun']}大运，虚岁{window['age']}）｜{level}")
            if guarded:
                reading = (f"触发依据：{reasons}。限制器版把这一年列为节律与风险管理"
                           "提醒：宜重视体检、睡眠、出行安全与财务缓冲；若身体已有"
                           "症状，应以正规医疗意见为准。")
            else:
                severe = ("重病、刑伤、重大损失乃至生死风险" if score >= 8 else
                          "疾病、刑伤、损失或灾祸")
                reading = (f"触发依据：{reasons}。按古籍的峻烈白话分级，这类叠加会把"
                           f"{severe}说得较重；但“{level}”只代表术数触发项较集中，"
                           "不表示事件必然发生。现实上宜提前安排体检、降低高风险活动、"
                           "谨慎驾驶出行，并预留保险与资金缓冲。")
        else:
            level = "focus" if score >= 8 else "elevated" if score >= 5 else "watch"
            reasons = "; ".join(window["reasons_en"]) or "luck-cycle imbalance"
            label = (f"{window['year']} · {window['ganzhi']} annual pillar "
                     f"({window['dayun']} major cycle, age {window['age']}) | {level}")
            if guarded:
                reading = (f"Triggers: {reasons}. The limiter treats this as a year "
                           "for health routines, safer travel and financial buffers; "
                           "medical symptoms belong with qualified care.")
            else:
                severe = ("grave illness, injury, major loss or even life-and-death risk"
                          if score >= 8 else "illness, injury, loss or calamity")
                reading = (f"Triggers: {reasons}. In the severe plain-language scale of "
                           f"the classical texts, {severe} would be stated more strongly. "
                           "The level counts symbolic triggers; it is not certainty. Use "
                           "health checks, lower-risk travel and financial buffers.")
        blocks.append(f"**{label}**\n> {reading}")
    return "\n\n".join(blocks)


def classical_risk_section(chart: dict, findings: list[dict], lang: str,
                           mode: str = "guarded",
                           as_of_year: int | None = None,
                           client_safe: bool = False) -> str:
    """Render the report's classical-risk layer.

    ``guarded`` keeps the historical risk material behind the limiter. When
    ``client_safe`` is true, even the limiter explanation avoids repeating the
    harsh source vocabulary used for internal review.
    ``unfiltered`` retains its illness/death/disaster severity but presents the
    meaning in accessible modern language rather than reproducing the original
    literary Chinese. Each interpretation remains linked to the matching local
    source chapter and separated from a personalised factual verdict.
    """
    if mode not in CLASSICAL_MODES:
        raise ValueError(f"unknown classical mode: {mode}")
    zh = lang == "中文"
    counts = chart.get("element_counts", {})
    ranked = sorted(counts, key=lambda key: (counts[key], key)) if counts else []
    low = ranked[0] if ranked else None
    high = ranked[-1] if ranked else None
    as_of_year = as_of_year or dt.date.today().year
    windows = _classical_risk_windows(chart, high, low, as_of_year)

    if mode == "guarded":
        if zh:
            balance = (f"本命以{ELEM_ZH[high]}气较显、{ELEM_ZH[low]}气较弱为观察重点。"
                       if high and low else "本命五行强弱以命盘数据为观察重点。")
            intro = (("**限制器已开启。** 古籍中的极端风险断语不直接进入报告。"
                      if client_safe else
                      "**限制器已开启。** 古籍中涉及疾病、死亡、灾祸、刑伤的峻烈断语"
                      "不直接进入报告。") + balance +
                     "这里只作生活节律、压力管理与风险意识的文化性提示，不构成医学、"
                     "安全或寿命判断。")
            return intro + "\n\n" + _risk_windows_text(windows, True, True, as_of_year)
        balance = (f"The chart's stronger {ELEM_EN[high]} and lighter "
                   f"{ELEM_EN[low]} are the main balance markers. "
                   if high and low else "Element balance is read from the chart. ")
        intro = (("**Limiter enabled.** Extreme-risk classical wording is withheld. "
                  if client_safe else
                  "**Limiter enabled.** Harsh classical statements about illness, "
                  "death, calamity and injury are withheld. ") + balance +
                 "This remains a cultural prompt for reflection and risk awareness, "
                 "not a medical, safety or longevity assessment.")
        return intro + "\n\n" + _risk_windows_text(windows, False, True, as_of_year)

    kb = get_kb()
    if not kb.available:
        return ("未加载本地古籍，无法提供历史语境解读。"
                if zh else "Historical context is unavailable without local source texts.")
    passages: list[tuple[str, str, str]] = []
    seen_elements: set[str] = set()
    for el in (high, low):
        if not el or el in seen_elements:
            continue
        seen_elements.add(el)
        el_zh = ELEM_ZH[el]
        source_text = kb.passage("疾病", terms=(f"{el_zh}太过", f"{el_zh}不及"),
                                 book="千里命稿")
        anchor = kb.anchor("疾病", book="千里命稿")
        if source_text and anchor:
            role = "偏显" if el == high else "偏弱"
            label = f"{el_zh}气{role}" if zh else f"{ELEM_EN[el]} imbalance"
            if zh:
                plain = (f"白話解讀：命盘中的{el_zh}气{role}。按照古籍的思路，"
                         f"{el_zh}气过旺或不足，都可能被视为{_CLASSICAL_BODY_ZH[el]}"
                         "较容易失衡的讯号，传统断法会把它列为疾病警讯；如果再遇到"
                         "明显不利的岁运，古人会把后果判断得更重。这里保留的是"
                         "古籍的风险层级，不等于现代医学诊断。")
            else:
                plain = (f"Plain-language reading: the chart shows {ELEM_EN[el]} "
                         f"as {('more prominent' if el == high else 'lighter')}. "
                         "Classical theory treats either excess or deficiency as a "
                         f"possible warning around {_CLASSICAL_BODY_EN[el]}. In a "
                         "strongly adverse luck cycle, older writers would describe "
                         "the possible outcome more severely. This preserves their "
                         "risk scale; it is not a medical diagnosis.")
            passages.append((label, anchor, plain))

    luck_source = kb.passage("论大运", terms=("灾病恶疾", "死", "凶"),
                             book="渊海子平")
    luck_anchor = kb.anchor("论大运", book="渊海子平")
    if luck_source and luck_anchor:
        if zh:
            plain = ("白話解讀：古籍认为，大运如果进一步破坏命局平衡，原局本就"
                     "不稳时，古人最严重甚至可能把结果判断为死亡；即使原局较稳，也可能"
                     "被判断为重大疾病、损失或灾祸。这是古代命理的高风险分级，"
                     "不是对命主必然事件或寿命的预告。")
        else:
            plain = ("Plain-language reading: classical authors held that a luck "
                     "cycle which further damages an already unstable chart could, "
                     "at the most severe level, be read as death. Even a steadier "
                     "chart might be read as major illness, loss or calamity. This is "
                     "a historical risk scale, not a prediction of an inevitable "
                     "event or lifespan.")
        passages.append(("岁运峻辞" if zh else "Luck-cycle warning",
                         luck_anchor, plain))

    general_source = kb.passage("贫贱凶夭篇", terms=("夭", "刑伤", "灾祸", "凶"),
                                book="千里命稿")
    general_anchor = kb.anchor("贫贱凶夭篇", book="千里命稿")
    if general_source and general_anchor:
        if zh:
            plain = ("白話解讀：古书所谓的“凶夭”，白话来说，就是人生走势受阻，"
                     "并把重病、刑伤、重大灾祸或早亡列作最严重的可能结果。"
                     "这里是在说明该章采用的历史判断框架，并不表示本命已经触发"
                     "其中任何一项。")
        else:
            plain = ("Plain-language reading: the old category often translated as "
                     "misfortune and early death describes a life course under severe "
                     "obstruction, with grave illness, injury, major calamity or early "
                     "death placed at the extreme end. This explains the chapter's "
                     "historical framework; it does not mean this chart has triggered "
                     "any of those outcomes.")
        passages.append(("凶夭章法" if zh else "Harsh chapter context",
                         general_anchor, plain))

    if zh:
        intro = ("**古籍峻辞已转为白话。** 以下按本报告涉及的五行强弱与岁运主题"
                 "检索，保留古籍关于疾病、死亡、灾祸及刑伤的判断强度，但不直接"
                 "展示文言原句，改用与报告一致的现代白话说明。")
        context = ("每项均标明古籍出处，并区分“历史文本的原意”与“对本命的"
                   "现代阅读边界”；这些内容不构成医学诊断、事件预告或寿命结论。")
    else:
        intro = ("**Harsh classical material, translated into plain language.** The "
                 "following keeps the historical severity around illness, death, "
                 "calamity and injury, but does not reproduce literary-source wording.")
        context = ("Each item identifies its source and separates historical meaning "
                   "from a modern reading. It is not a medical diagnosis, event "
                   "forecast or longevity conclusion.")
    blocks = [intro, context, _risk_windows_text(
        windows, zh, False, as_of_year)]
    for label, anchor, plain in passages:
        blocks.append(f"**{label} · {anchor}**\n> {plain}")
    return "\n\n".join(blocks)
