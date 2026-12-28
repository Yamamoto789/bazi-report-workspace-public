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
      "provisional": False,          # True: changes across unknown birth hours
    }

Every rule is built in. A classical source is cited only when the pinned book
and section are actually present in the local index; otherwise the finding is
labelled as a built-in rule.

Safety: the default ``guarded`` mode uses no fatalistic
claims, medical diagnoses or fear-based wording. The explicit ``unfiltered``
mode preserves the severity of the historical material but translates it into
plain modern language, with source labels and clear reading boundaries.
"""

from __future__ import annotations

import datetime as dt
import re

from bazi_engine import (CONTROLS as CTRL, GENERATES as GEN, TEN_GOD_CATEGORY, TEN_GOD_EN,
                         branch_relations, current_luck_index,
                         stem_relations, time_variants)
from knowledge_base import get_kb
from bazi_core import analyze_core
from bazi_pattern import pattern_lines
from bazi_decision import summary as decision_summary, WHY
from bazi_strength import REASONS
from bazi_structure import hidden_positions
from bazi_yongshen import LIMITS, yongshen_lines

ELEM_ZH = {"wood": "木", "fire": "火", "earth": "土", "metal": "金", "water": "水"}
ELEM_EN = {"wood": "Wood", "fire": "Fire", "earth": "Earth",
           "metal": "Metal", "water": "Water"}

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
                    "month": "见于月干",
                    "hour": "其势归于时柱,随成长渐次被发掘而显达"}
POSITION_NOTE_EN = {"year": "seated in the year pillar — its roots show early",
                    "month": "visible on the month stem",
                    "hour": "resting in the hour pillar — uncovered gradually "
                            "as life unfolds"}

# Heavenly-stem combinations (天干五合) and their transformation elements.
STEM_COMBINATION = {"甲": "己", "己": "甲", "乙": "庚", "庚": "乙",
                    "丙": "辛", "辛": "丙", "丁": "壬", "壬": "丁",
                    "戊": "癸", "癸": "戊"}
COMBINATION_ELEMENT = {frozenset("甲己"): "earth", frozenset("乙庚"): "metal",
                       frozenset("丙辛"): "water", frozenset("丁壬"): "wood",
                       frozenset("戊癸"): "fire"}


# ---------------------------------------------------------------------------
# Analysis — chart JSON in, findings out
# ---------------------------------------------------------------------------

def _core_findings(chart: dict, core: dict) -> tuple[dict, dict, dict]:
    """Adapt structured natal decisions to the report's finding schema."""
    strength, pattern, useful = core["strength"], core["pattern"], core["yongshen"]
    n = len(strength["support"])
    total = n + len(strength["pressure"])
    stem, element = chart["day_master"]["stem"], chart["day_master"]["element"]
    common = dict(source=None, review_state="needs_practitioner_review",
                  review_note="内置分析口径，须结合月令、通根、透干与会合复核。")
    dm = dict(common, rule_id="R-DM-01", code="day_master_" + strength["status"],
              strength="low" if strength["review_reasons"] or strength.get("second_pass") else "medium",
              structure=core["structure"], core=core,
              params=dict(day_stem=stem, element=element, supporters=n, total=total,
                          in_command=strength["in_season"]),
              evidence=[
                  f"day_master_{stem}_{element}",
                  f"month_branch_{strength['month_branch']}_"
                  f"{'in_command' if strength['in_season'] else 'not_in_command'}",
                  f"supporters_{n}_of_{total}",
                  f"root_count_{len(strength['roots'])}",
                  *[f"root_{r['role']}_{r['branch']}_{r['stem']}" for r in strength["roots"]],
                  *[f"{r['role']}_{r['part']}_{r['god']}" for r in strength["support"]],
              ])
    pattern_finding = dict(common, rule_id="R-PT-01", code="pattern_assessment",
                           strength="medium" if pattern["status"] == "supported" else "low",
                           assessment=pattern, params={"status": pattern["status"]},
                           evidence=[v["god"] for v in pattern["candidates"]])
    basis = useful["basis"] if useful["status"] == "candidate" else "review"
    if useful["review_reasons"] == ["balanced"]:
        basis = "balanced"
    favorable = dict(common, rule_id="R-FAV-01", code="favorable_elements",
                     strength="medium" if useful["elements"] else "low",
                     assessment=useful, params=dict(basis=basis, elements=useful["elements"]),
                     evidence=[f"basis_{dm['code']}", *[f"favor_{e}" for e in useful["elements"]]])
    return dm, pattern_finding, favorable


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


def _combination_finding(chart: dict) -> dict | None:
    """Timing hint from the day master's heavenly-stem combination (五合)."""
    dm_stem = chart["day_master"]["stem"]
    day_el = chart["day_master"]["element"]
    partner = STEM_COMBINATION[dm_stem]
    positions = [r for r, p in chart["pillars"].items() if p and p["stem"] == partner]
    if not positions:
        return None
    hua = COMBINATION_ELEMENT[frozenset(dm_stem + partner)]
    return {
        "rule_id": "R-CO-01",
        "code": "stem_combination",
        "strength": "low",
        "evidence": [f"day_stem_{dm_stem}", f"partner_{partner}",
                     *[f"{r}_stem_{partner}" for r in positions]],
        "source": "子平真诠·论十干合而不合",
        "params": {"day_stem": dm_stem, "partner": partner, "element": hua,
                   "category": _element_category(day_el, hua), "positions": positions},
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
    # Two distinct elements always generate or control one another.
    if GEN[el1] == el2:
        relation = "gen"
    elif GEN[el2] == el1:
        relation = "gen_rev"
    elif CTRL[el1] == el2:
        relation = "ctrl"
    else:
        relation = "ctrl_rev"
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


def _current_luck_finding(chart: dict, today: dt.date | None = None) -> dict | None:
    index = current_luck_index(chart, today)
    if index < 0:
        return None
    d = chart["luck"]["da_yun"][index]
    estimated = chart["meta"]["approximate_time"]
    return {
        "rule_id": "R-LK-01",
        "code": "current_luck_cycle",
        "strength": "low",
        "evidence": [f"da_yun_{d['ganzhi']}",
                     f"from_about_{d['start_year']}" if estimated else
                     f"dates_{d['start_date']}_{_last_day(d)}"],
        "source": "千里命稿·行运篇",
        "params": {"ganzhi": d["ganzhi"], "ten_god": d["ten_god"],
                   "category": TEN_GOD_CATEGORY[d["ten_god"]],
                   "start_date": d["start_date"], "last_day": _last_day(d),
                   "start_age": d["start_age"], "estimated": estimated},
    }


def _last_day(dayun: dict) -> str:
    """Inclusive final date of a luck cycle (end_date opens the next one)."""
    end = dt.date.fromisoformat(dayun["end_date"])
    return (end - dt.timedelta(days=1)).isoformat()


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
    """Resolve a rule source into a compact internal evidence record.

    A "书名·章节" source pins the book: another book is never substituted.
    """
    if not source:
        return None
    kb = get_kb()
    if "·" in source:
        book, query = source.split("·", 1)
        return kb.reference(query, book=book, max_chars=180)
    return kb.reference(source, max_chars=180)


def _mark_provisional(findings: list[dict], chart: dict,
                      today: dt.date | None) -> None:
    """Flag findings that do not hold for every possible birth hour."""
    # The core withholds pattern and preferences for incomplete births.
    # Only secondary findings need a full cross-hour consistency check.
    variants = [_collect_findings(v, today, compare_hour=True) for v in time_variants(chart)]
    tallies = {"count", "total", "supporters", "relations", "stems", "branches",
               "start_date", "last_day", "start_age", "estimated"}

    def claim(f: dict) -> tuple:
        return (f["rule_id"], f["code"],
                {k: v for k, v in f["params"].items() if k not in tallies})

    def holds(f: dict, others: list[dict]) -> bool:
        relations = set(f["params"].get("relations", ()))
        return any(claim(o) == claim(f)
                   and relations <= set(o["params"].get("relations", ()))
                   for o in others)

    for f in findings:
        if all(holds(f, others) for others in variants):
            continue
        f.update(provisional=True, strength="low",
                 review_state="needs_practitioner_review",
                 review_note="时辰未知，核实出生时刻前保留待审。")


def _enrich_findings(findings: list[dict]) -> list[dict]:
    """Attach provenance and review metadata without changing rule semantics."""
    interpretive = {
        "favorable_elements", "stem_combination", "family_origin_year", "family_origin_month",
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
        finding.setdefault("provisional", False)
        finding["source_ref"] = _source_reference(finding.get("source"))
    return findings


def _collect_findings(chart: dict, today: dt.date | None, *, compare_hour=False) -> list[dict]:
    if compare_hour:
        hidden = hidden_positions(chart)
        findings, wanted, basis = [], [], "review"
    else:
        core = analyze_core(chart)
        hidden = core["structure"]["hidden"]
        dm, pattern, favorable = _core_findings(chart, core)
        findings = [dm, pattern, favorable]
        wanted = favorable["params"]["elements"]
        basis = favorable["params"]["basis"]
    for f in _element_findings(chart):
        if f["code"] == "element_missing":  # only recommend what the chart wants
            f["params"]["supplement"] = (
                "review" if basis == "review"
                else "flexible" if not wanted
                else "yes" if f["params"]["element"] in wanted else "no")
        findings.append(f)
    findings += _ten_god_findings(chart)
    findings.append(_spouse_palace_finding(chart))
    findings.append(_spouse_star_finding(chart))
    findings += _family_origin_findings(chart)
    findings += _children_findings(chart)
    combination = _combination_finding(chart)
    if combination:
        findings.append(combination)
    luck = _current_luck_finding(chart, today)
    if luck:
        findings.append(luck)
    relation = _relation_finding(chart)
    if relation:
        findings.append(relation)
    # A secondary stem is hidden, not absent. Keep the original seven
    # primary positions as the denominator for prominence.
    for finding in findings:
        code = finding["code"]
        if not (code.endswith("_absent") or code.endswith("_faint") or code == "element_missing"):
            continue
        params = finding["params"]
        matches = [h for h in hidden if h["rank"] and
                   (h["element"] == params["element"] if "element" in params else
                    TEN_GOD_CATEGORY[h["ten_god"]] == params["category"])]
        if matches:
            params["hidden_at"] = [(h["role"], h["branch"], h["stem"]) for h in matches]
            finding["evidence"] += [f"hidden_{r}_{b}_{s}" for r, b, s in params["hidden_at"]]
            if code != "element_missing":
                finding["code"] = ("category_hidden" if code.endswith("_absent")
                                   else code.replace("_faint", "_hidden"))
                finding["source"] = None
    theme = _life_theme_finding(chart)
    if theme:
        findings.append(theme)
    return findings


def analyze(chart: dict, today: dt.date | None = None) -> list[dict]:
    """All deterministic findings for a chart, in report order.

    With an unknown birth time, findings that depend on the missing hour carry
    ``provisional: True`` and are rendered as open questions, not conclusions.
    """
    findings = _collect_findings(chart, today)
    if chart["meta"]["approximate_time"]:
        _mark_provisional(findings, chart, today)
    return _enrich_findings(findings)


# ---------------------------------------------------------------------------
# Rendering — findings to calm bilingual prose, routed to report sections
# ---------------------------------------------------------------------------

SECTIONS = ("personality", "wealth", "marriage", "family_origin", "career",
            "children", "guidance")

# code -> lang -> section -> template (format keys from _display()).
TEMPLATES: dict[str, dict[str, dict[str, str]]] = {
    "day_master_review": {
        "zh": {"personality": "日主{day_stem}{el_zh}，明见生扶 {supporters}/{total} 处，{reason_zh}，暂缓判定旺衰。({rule})"},
        "en": {"personality": "For {day_stem} ({el_en}), visible support is {supporters}/{total}. {reason_en}. Strength is left open. ({rule})"},
    },
    "category_hidden": {
        "zh": {"personality": "{cat_zh}未见于天干及地支本气，另见于{hidden_zh}。({rule})"},
        "en": {"personality": "{cat_en} appear in secondary stems only, at {hidden_en}. ({rule})"},
    },
    "spouse_star_hidden": {
        "zh": {"marriage": "配偶星（{cat_zh}）藏于{hidden_zh}，不能由此推断婚期。({rule})"},
        "en": {"marriage": "The spouse indicator ({cat_en}) occurs in {hidden_en}. This gives no timing for a relationship. ({rule})"},
    },
    "children_star_hidden": {
        "zh": {"children": "子女星（{cat_zh}）藏于{hidden_zh}，仅记录其位置。({rule})"},
        "en": {"children": "The children indicator ({cat_en}) occurs in {hidden_en}. This only records its position. ({rule})"},
    },
    "favorable_conditional": {
        "zh": {"guidance": "{choice_zh}。{why_zh}。此方向有待复核，不据此补益。({rule})"},
        "en": {"guidance": "{choice_en}. {why_en}. Subject to review. No reinforcement is advised. ({rule})"},
    },
    "favorable_review": {
        "zh": {"guidance": "{review_zh}，暂不按一般扶抑法指定喜用。({rule})"},
        "en": {"guidance": "{review_en}. No preferred element is assigned. ({rule})"},
    },
    "day_master_strong": {
        "zh": {"personality": "日主{day_stem}{el_zh}，{imagery_zh}。{season_zh}，明见生扶 {supporters}/{total} 处，结合通根初判偏强。({rule})"},
        "en": {"personality": "The day master {day_stem} ({el_en}) is {imagery_en}. It appears strong when roots, season ({season_en}) and {supporters}/{total} supporting positions are considered together. ({rule})"},
    },
    "day_master_weak": {
        "zh": {"personality": "日主{day_stem}{el_zh}，{imagery_zh}。{season_zh}，明见生扶 {supporters}/{total} 处，综合初判偏弱。({rule})"},
        "en": {"personality": "The day master {day_stem} ({el_en}) is {imagery_en}. With {supporters}/{total} supporting positions and the month {season_en}, the overall reading suggests limited strength. ({rule})"},
    },
    "day_master_balanced": {
        "zh": {"personality": "日主{day_stem}{el_zh}，{imagery_zh}。{season_zh}，明见生扶 {supporters}/{total} 处，强弱初判中和。({rule})"},
        "en": {"personality": "The day master {day_stem} ({el_en}) is {imagery_en}. It appears close to balance with {supporters}/{total} supporting positions and the month {season_en}. ({rule})"},
    },
    "element_dominant": {
        "zh": {"personality": "{el_zh}出现较多(八字可见 {count}/{total} 处):{trait_zh}。({rule})"},
        "en": {"personality": "The {el_en} element is prominent ({count}/{total} visible positions): {trait_en}. ({rule})"},
    },
    "element_missing": {
        "zh": {"guidance": "{el_zh}气不显(0/{total} 处,不计藏干);{hidden_note_zh}{supplement_zh}。({rule})"},
        "en": {"guidance": "The {el_en} element is not visible (0/{total} positions, hidden stems aside); {hidden_note_en}{supplement_en}. ({rule})"},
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
            "guidance": "{selection_zh}结合扶抑（{basis_zh}），候选为「{els_zh}」。仍须结合全局复核。({rule})",
        },
        "en": {
            "guidance": "{selection_en}Balance ({basis_en}) and pattern checks suggest {els_en} for review. No final useful element is assigned. ({rule})",
        },
    },
    "favorable_balanced": {
        "zh": {"guidance": "日主初判中和，单凭旺衰无法指定喜用。({rule})"},
        "en": {"guidance": "The day master appears balanced. Strength alone gives no element preference. ({rule})"},
    },
    "current_luck_cycle": {
        "zh": {"guidance": "当前大运 {ganzhi}({span_zh},{ten_god}):此阶段的主题多与{cat_zh}相关,规划节奏时可作参考。({rule})"},
        "en": {"guidance": "The current luck cycle is {ganzhi} ({span_en}, {ten_god_en}): its themes lean toward the {cat_en}; useful context when pacing plans. ({rule})"},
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
        "zh": {"guidance": "日干{day_stem}与{positions_zh}的{partner}构成五合配对，须复核隔位、争合和月令，暂不论化。({rule})"},
        "en": {"guidance": "Day stem {day_stem} pairs with {partner} on {positions_en}. Check separation, competing stems and season before inferring any transformation. ({rule})"},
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
    "day_master_review": {"zh": "强弱待复核", "en": "Strength needs review"},
    "category_hidden": {"zh": "{cat_zh}藏于支中", "en": "{cat_en} in hidden stems"},
    "spouse_star_hidden": {"zh": "配偶星藏支", "en": "Hidden spouse indicator"},
    "children_star_hidden": {"zh": "子女星藏支", "en": "Hidden children indicator"},
    "day_master_strong": {"zh": "身强", "en": "Strong day master"},
    "day_master_weak": {"zh": "身弱", "en": "Light day master"},
    "day_master_balanced": {"zh": "中和", "en": "Balanced day master"},
    "element_dominant": {"zh": "{el_zh}明见较多", "en": "{el_en} prominent"},
    "element_missing": {"zh": "{el_zh}未明见", "en": "{el_en} not visible"},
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
    "pattern_assessment": {"zh": "格局复核", "en": "Pattern review"},
    "favorable_elements": {"zh": "喜用参考", "en": "Favorable elements"},
    "favorable_balanced": {"zh": "取用从势", "en": "Flexible preferences"},
    "current_luck_cycle": {"zh": "当前大运", "en": "Current luck cycle"},
    "stem_combination": {"zh": "原局五合配对", "en": "Stem combination"},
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

BASIS_ZH = {"review": "待复核", "strong": "偏强，核克泄耗", "weak": "偏弱，核生扶", "balanced": "中和顺势"}
BASIS_EN = {"review": "review", "strong": "strong, check control and expenditure",
            "weak": "light, check resources and peers",
            "balanced": "balanced — follow the flow"}

# Seasonal wording must match the month_branch evidence, which is independent of
# the overall verdict: a chart can be strong out of season or weak in season.
SEASON_ZH = {("day_master_strong", True): "月令得令、生扶充足",
             ("day_master_strong", False): "月令虽不得令,而生扶充足",
             ("day_master_weak", True): "月令虽得令,而其余生扶较少",
             ("day_master_weak", False): "月令不得令、生扶较少",
             ("day_master_balanced", True): "月令得令",
             ("day_master_balanced", False): "月令不得令"}
SEASON_EN = {True: "in season", False: "out of season"}

# A missing element is only recommended when the favorable reading wants it.
SUPPLEMENT_ZH = {
    "review": "取用尚待复核，不据此补益",
    "yes": "此项也列入候选，复核后才考虑温和补益，不因缺少而直接增补",
    "no": "未列入候选，无须仅因缺少而增补",
    "flexible": "日主中和——「缺」不等于要补,顺势即可,不必强补",
}
SUPPLEMENT_EN = {
    "review": "element preferences await review, so no reinforcement is suggested",
    "yes": "it is a candidate and should only be gently reinforced after review",
    "no": "it is outside the candidate set. Its absence alone gives no reason to reinforce it",
    "flexible": "with the day master near balance, absent does not mean needed "
                "— no deliberate reinforcement is called for",
}

PROVISIONAL = {
    "zh": "以下仅为依已知三柱所作的暂判——出生时辰未知,不同候选时辰下会改变,"
          "核实时刻前不作定论:{items}。",
    "en": "Provisional only — the birth time is unknown and these readings change "
          "across the possible hours, so nothing is concluded until it is "
          "verified: {items}.",
}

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


NEUTRAL_UNKNOWN_TIME = {
    "zh": "出生时辰未知,本节没有在各候选时辰下都成立的结论;核实时刻后再评估。",
    "en": "The birth time is unknown and no reading here holds across every "
          "possible hour; reassess once the time is verified.",
}


def _display(f: dict) -> dict:
    """Format values shared by both language templates."""
    p = f.get("params", {})
    d = {"rule": f["rule_id"], **p}
    if f["code"] == "day_master_review":
        d["reason_zh"], d["reason_en"] = REASONS[f["core"]["strength"]["reason"]]
    if f["code"] == "favorable_elements":
        decision = f["assessment"]["decision"]
        if decision["tier"] == "provisional":
            zh, en = WHY[decision["reasons"][0]]
            d.update(choice_zh=decision_summary(decision, "中文"), choice_en=decision_summary(decision, "English"),
                     why_zh=zh, why_en=en)
    if f["code"] == "favorable_elements" and p["basis"] == "review":
        reasons = [LIMITS[k] for k in f["assessment"]["review_reasons"]]
        d["review_zh"] = "，".join(pair[0] for pair in reasons)
        d["review_en"] = ". ".join(pair[1] for pair in reasons)
    if f["code"] == "favorable_elements" and p["elements"]:
        y = f["assessment"]
        d.update(selection_zh="", selection_en="")
        if y.get("selection") == "peer":
            d.update(selection_zh=f"按{y['pattern_god']}月令另核。",
                     selection_en="A separate peer-month check applies. ")
        if y.get("selection") == "preferred":
            god = y["pattern_god"]
            d.update(selection_zh=f"多格并见，暂以{god}格为先。",
                     selection_en=f"Among competing patterns, {TEN_GOD_EN[god]} is provisionally preferred. ")
    if "element" in p:
        el = p["element"]
        d.update(el_zh=ELEM_ZH[el], el_en=ELEM_EN[el],
                 trait_zh=ELEMENT_TRAIT_ZH[el], trait_en=ELEMENT_TRAIT_EN[el])
    if "positions" in p:
        d.update(positions_zh="、".join(_ROLE_ZH[r]+"干" for r in p["positions"]),
                 positions_en=", ".join(p["positions"]))
    if "hidden_at" in p:
        d["hidden_zh"] = "、".join(f"{_ROLE_ZH[r]}支{b}中{h}" for r, b, h in p["hidden_at"])
        d["hidden_en"] = ", ".join(f"{r} branch {b} ({h})" for r, b, h in p["hidden_at"])
    if "in_command" in p and f["code"] != "day_master_review":
        d.update(season_zh=SEASON_ZH[f["code"], p["in_command"]],
                 season_en=SEASON_EN[p["in_command"]])
        strength = f["core"]["strength"]
        if strength.get("second_pass"):
            d["season_zh"] += "，根力复判后仍需核实"
            d["season_en"] += ", subject to a second check of the roots"
    if "supplement" in p:
        d.update(hidden_note_zh=("另藏于" + d["hidden_zh"] + "。" if "hidden_at" in p else ""),
                 hidden_note_en=("Found in " + d["hidden_en"] + ". " if "hidden_at" in p else ""))
        d.update(
            supplement_zh=SUPPLEMENT_ZH[p["supplement"]],
            supplement_en=SUPPLEMENT_EN[p["supplement"]])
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
        c1, c2, el1, el2 = p["cat1"], p["cat2"], p["el1"], p["el2"]
        if p["relation"].endswith("_rev"):  # the second theme acts on the first
            c1, c2, el1, el2 = c2, c1, el2, el1
        e1z, e2z = ELEM_ZH[el1], ELEM_ZH[el2]
        e1e, e2e = ELEM_EN[el1], ELEM_EN[el2]
        m1z, m2z = CAT_MODERN_ZH[c1], CAT_MODERN_ZH[c2]
        m1e, m2e = CAT_MODERN_EN[c1], CAT_MODERN_EN[c2]
        if p["relation"].startswith("gen"):
            theme_zh = (f"{e1z}生{e2z}——{CAT_ZH[c1]}生{CAT_ZH[c2]}——"
                        f"{m1z}转化为{m2z}")
            theme_en = (f"{e1e} feeds {e2e} — {CAT_EN[c1]} give rise to "
                        f"{CAT_EN[c2]} — {m1e} turn into {m2e}")
        else:
            theme_zh = (f"{e1z}制{e2z}——{CAT_ZH[c1]}制{CAT_ZH[c2]}——"
                        f"{m1z}驾驭{m2z}")
            theme_en = (f"{e1e} tempers {e2e} — {CAT_EN[c1]} govern "
                        f"{CAT_EN[c2]} — {m1e} take charge of {m2e}")
        if p.get("position"):
            theme_zh += f";{CAT_ZH[p['cat1']]}" + POSITION_NOTE_ZH[p["position"]]
            theme_en += (f"; {CAT_EN[p['cat1']]}: "
                         + POSITION_NOTE_EN[p["position"]])
        d.update(theme_zh=theme_zh, theme_en=theme_en)
    if "estimated" in p:
        d.update(
            span_zh=(f"约 {p['start_date'][:4]} 年起" if p["estimated"]
                     else f"{p['start_date']} 至 {p['last_day']}"),
            span_en=(f"from about {p['start_date'][:4]}" if p["estimated"]
                     else f"{p['start_date']} to {p['last_day']}"))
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
    if "relations" in p:
        d["relations_zh"] = "、".join(p["relations"]) or "无明显关系"
        d["relations_en"] = ", ".join(p["relations"]) or "no major relation"
    return d


def _title(f: dict, lkey: str) -> str:
    title = TITLES.get(f["code"], {}).get(lkey, f["code"])
    return title.format(**_display(f))


def _preference_template(f):
    if f["assessment"]["decision"]["tier"] == "provisional":
        return "favorable_conditional"
    if f["params"]["elements"]:
        return "favorable_elements"
    return "favorable_review" if f["params"]["basis"] == "review" else "favorable_balanced"


def render_sections(findings: list[dict], lang: str) -> dict[str, str]:
    """Route findings into report-section markdown paragraphs.

    lang: "中文" or "English" (matches the app's report-language values).
    """
    lkey = "zh" if lang == "中文" else "en"
    out: dict[str, list[str]] = {s: [] for s in SECTIONS}
    pending: dict[str, list[str]] = {s: [] for s in SECTIONS}
    for f in findings:
        code = f["code"]
        if code == "favorable_elements":
            code = _preference_template(f)
        tpl = TEMPLATES.get(code)
        if not tpl:
            continue
        if f.get("provisional"):
            pending[next(iter(tpl[lkey]))].append(
                f"{_title(f, lkey)} ({f['rule_id']})")
            continue
        disp = _display(f)
        for section, text in tpl[lkey].items():
            out[section].append(text.format(**disp))
    for section, items in pending.items():
        if items:
            out[section].append(PROVISIONAL[lkey].format(
                items=("、" if lkey == "zh" else ", ").join(items)))
    open_time = any(f.get("provisional") for f in findings)
    return {s: ("\n\n".join(paras) if paras
                else NEUTRAL_UNKNOWN_TIME[lkey] if open_time
                else NEUTRAL[s][lkey])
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
        if code == "favorable_elements":
            code = _preference_template(f)
        tpl = TEMPLATES.get(code)
        if not tpl or f.get("provisional"):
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
    meta = chart["meta"]
    if meta["ambiguous_pillars"]:
        return meta["time_note_zh" if zh else "time_note_en"] + (
            "各候选盘的大运序列不同,故不逐步列出。" if zh else
            " The candidates have different luck cycles, so none are listed here.")
    if zh:
        lines = ["以下按大运顺序给出各阶段的主题参考(以事理倾向为主,"
                 "吉凶细断请结合流年与全局另行推详):"]
    else:
        lines = ["Phase themes for each luck cycle, in order (directional "
                 "tendencies only; finer timing calls for the annual cycles "
                 "and the full configuration):"]

    cycles = chart["luck"]["da_yun"]
    now = current_luck_index(chart, today)
    approximate = meta["approximate_time"]
    if approximate:
        earliest, latest = meta["luck_start_range"]
        lines.append(
            f"时辰未知,以下年份按 12:00 估算;首步大运实际起于 {earliest} 至 "
            f"{latest} 之间,其后各步同幅移动。" if zh else
            "Birth time unknown: the years below are estimated at 12:00. The first "
            f"cycle really starts between {earliest} and {latest}, and later "
            "cycles shift equally.")
        if any(current_luck_index(v, today) != now for v in time_variants(chart)):
            now = -1  # the unknown hour decides which cycle is current
    for i, d in enumerate(cycles):
        cat = TEN_GOD_CATEGORY[d["ten_god"]]
        theme = DAYUN_THEME[cat]["zh" if zh else "en"]
        if zh:
            span = (f"约 {d['start_year']} 年起" if approximate else
                    f"{d['start_date']} 至 {_last_day(d)}")
            mark = "(当前)" if i == now else ""
            lines.append(f"- **{d['ganzhi']}**({span},虚岁{d['start_age']}起,"
                         f"{d['ten_god']}){mark}:{theme}。")
        else:
            span = (f"from about {d['start_year']}" if approximate else
                    f"{d['start_date']} to {_last_day(d)}")
            mark = " (current)" if i == now else ""
            tg_en = TEN_GOD_EN_SHORT.get(d["ten_god"], d["ten_god"])
            lines.append(f"- **{d['ganzhi']}** ({span}, from nominal age "
                         f"{d['start_age']}, {tg_en}){mark}: {theme}.")
    return "\n".join(lines)


BUILTIN_SOURCE = {"zh": "内置规则(未匹配到本地古籍章节)",
                  "en": "Built-in rule (no matching local source text)"}


def _resolve_anchor(source: str | None) -> str | None:
    """Citation anchor for a source query, or None if it is not indexed."""
    ref = _source_reference(source)
    return ref["anchor"] if ref else None


_ROLE_ZH = {"year": "年", "month": "月", "day": "日", "hour": "时"}
_BASIS_ZH = {"day_master_review": "待复核", "day_master_strong": "身强", "day_master_weak": "身弱",
             "day_master_balanced": "中和"}

# (regex, renderer) pairs — first match wins. Tokens stay language-neutral in
# the finding dicts; this is display-only rendering.
_EVIDENCE_ZH_PATTERNS: list[tuple[re.Pattern, object]] = [
    (re.compile(r"^root_count_(\d+)$"), lambda m: f"同五行根 {m[1]} 支"),
    (re.compile(r"^(?:hidden|root)_(year|month|day|hour)_(.)_(.)$"),
     lambda m: f"{_ROLE_ZH[m[1]]}支{m[2]}藏{m[3]}"),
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
    (re.compile(r"^relation_(gen|ctrl)(_rev)?$"),
     lambda m: ("次旺{}最旺" if m[2] else "最旺{}次旺").format(
         "生" if m[1] == "gen" else "剋")),
    (re.compile(r"^star_category_(\w+)$"), lambda m: f"星类·{CAT_ZH[m[1]]}"),
    (re.compile(r"^basis_(day_master_\w+)$"),
     lambda m: f"依据·{_BASIS_ZH[m[1]]}"),
    (re.compile(r"^favor_(\w+)$"), lambda m: f"喜{ELEM_ZH[m[1]]}"),
    (re.compile(r"^da_yun_(..)$"), lambda m: f"大运{m[1]}"),
    (re.compile(r"^dates_([\d-]+)_([\d-]+)$"), lambda m: f"{m[1]} 至 {m[2]}"),
    (re.compile(r"^from_about_(\d+)$"), lambda m: f"约{m[1]}年起"),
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
        title = _title(f, lkey)
        if f.get("provisional"):
            title += "(暂定)" if lkey == "zh" else " (provisional)"
        if f["code"] == "pattern_assessment":
            evidence = " · ".join(pattern_lines(f["assessment"], "中文" if lkey == "zh" else "English"))
        elif f["code"] == "favorable_elements":
            evidence = " · ".join(yongshen_lines(f["assessment"], "中文" if lkey == "zh" else "English"))
        elif lkey == "zh":
            evidence = "、".join(evidence_zh(t) for t in f["evidence"])
        else:
            evidence = ", ".join(f["evidence"])
        rows.append({
            "rule_id": f["rule_id"],
            "finding": title,
            "strength": f["strength"],
            "evidence": evidence,
            "source": _resolve_anchor(f["source"]) or BUILTIN_SOURCE[lkey],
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


def source_appendix(findings: list[dict],
                    lang: str | None = None) -> list[tuple[str, str]]:
    """(rule_id, anchor) pairs for the report's traceability appendix.

    Rules without an indexed source are gathered in one closing entry that
    names them as built-in; its label is bilingual unless `lang` is given.
    """
    seen = set()
    out = []
    builtin: list[str] = []
    for f in findings:
        anchor = _resolve_anchor(f["source"])
        if anchor is None:
            if f["rule_id"] not in builtin:
                builtin.append(f["rule_id"])
        elif (f["rule_id"], anchor) not in seen:
            seen.add((f["rule_id"], anchor))
            out.append((f["rule_id"], anchor))
    if builtin:
        label = (" / ".join(BUILTIN_SOURCE.values()) if lang is None
                 else BUILTIN_SOURCE["zh" if lang == "中文" else "en"])
        out.append((", ".join(builtin), label))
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


def _element_extremes(counts: dict) -> tuple[list[str], list[str]]:
    """Elements at the highest and lowest visible count, ties included."""
    if not counts or min(counts.values()) == max(counts.values()):
        return [], []
    return tuple([el for el in ELEM_ZH if counts.get(el, 0) == edge]
                 for edge in (max(counts.values()), min(counts.values())))


_RISK_THRESHOLD = 3


def _classical_risk_windows(chart: dict, high: str | None, low: str | None,
                            as_of_year: int, limit: int = 6) -> list[dict]:
    """Rank concrete annual windows from deterministic luck-cycle data.

    The score is an auditable prioritisation device, not a probability. It
    counts imbalance reinforcement plus *new* clash/punishment/harm/break
    relations introduced by the major cycle and annual pillar. `high` / `low`
    are None when elements tie, so no arbitrary one is favoured. Years below
    the threshold are never used to pad the list.
    """
    pillars = [p for p in chart.get("pillars", {}).values() if p]
    natal_stems = [p["stem"] for p in pillars]
    natal_branches = [p["branch"] for p in pillars]
    natal_stem_rel = set(stem_relations(natal_stems))
    natal_branch_rel = set(branch_relations(natal_branches))
    low_controller = (next((src for src, target in CTRL.items()
                            if target == low), None) if low else None)
    low_drainer = GEN.get(low) if low else None

    best: dict[int, dict] = {}
    cycles = chart.get("luck", {}).get("da_yun", [])
    for dayun in cycles:
        dy_stems = natal_stems + [dayun["stem"]]
        dy_branches = natal_branches + [dayun["branch"]]
        dy_stem_rel = set(stem_relations(dy_stems))
        dy_branch_rel = set(branch_relations(dy_branches))
        new_dy_rel = sorted((dy_stem_rel - natal_stem_rel) |
                            (dy_branch_rel - natal_branch_rel))

        # The engine already splits shared years at the cycle boundary.
        for annual in dayun["liu_nian"]:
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

            if year in best and best[year]["score"] >= score:
                continue
            best[year] = {
                "year": year, "age": annual["age"],
                "ganzhi": annual["ganzhi"], "dayun": dayun["ganzhi"],
                "dayun_from": (dayun["start_date"]
                               if annual["partial"] and annual["start_date"] == dayun["start_date"] else ""),
                "dayun_until": (_last_day(dayun)
                                if annual["partial"] and annual["end_date"] == dayun["end_date"] else ""),
                "score": score,
                "reasons": reasons[:3],
                "reasons_en": reasons_en[:3],
            }

    eligible = [w for w in best.values() if w["score"] >= _RISK_THRESHOLD]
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
        span = f"{as_of_year - 2}–{as_of_year + 20}"
        return (f"**具体时间窗（公历）** {span}年的岁运中没有年份达到列示门槛"
                f"（{_RISK_THRESHOLD} 分），故不列年份。" if zh else
                f"**Specific Gregorian windows.** No year in {span} reaches the "
                f"listing threshold ({_RISK_THRESHOLD} points), so none is listed.")
    years = f"{min(w['year'] for w in windows)}–{max(w['year'] for w in windows)}"
    if zh:
        intro = (f"**具体时间窗（公历）** 以下从{as_of_year - 2}–{as_of_year + 20}年"
                 f"的真实大运与流年中，列出触发项较集中的 {len(windows)} 个年份"
                 f"（本次入选年份跨度 {years}）。触发项由内置规则计分，"
                 "只作排序，不是古籍原文结论，也不是发生概率。")
    else:
        intro = (f"**Specific Gregorian windows.** From the actual major and annual "
                 f"cycles for {as_of_year - 2}–{as_of_year + 20}, the {len(windows)} "
                 f"most concentrated trigger years are listed below (selected span: "
                 f"{years}). Triggers are scored by built-in rules for ranking "
                 "only; they are neither source quotations nor probabilities.")
    blocks = [intro]
    for window in windows:
        score = window["score"]
        if zh:
            level = "重点" if score >= 8 else "较高" if score >= 5 else "提醒"
            reasons = "；".join(window["reasons"]) or "岁运五行与本命平衡出现叠加"
            part = (f"自{window['dayun_from']}起" if window["dayun_from"] else
                    f"至{window['dayun_until']}止" if window["dayun_until"] else "")
            label = (f"{window['year']}年 · {window['ganzhi']}流年"
                     f"（{window['dayun']}大运{part}，虚岁{window['age']}）｜{level}")
            if guarded:
                reading = (f"触发依据：{reasons}。这一年仅列为节律与风险管理"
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
            part = (f" from {window['dayun_from']}" if window["dayun_from"] else
                    f" until {window['dayun_until']}" if window["dayun_until"] else "")
            label = (f"{window['year']} · {window['ganzhi']} annual pillar "
                     f"({window['dayun']} major cycle{part}, nominal age "
                     f"{window['age']}) | {level}")
            if guarded:
                reading = (f"Triggers: {reasons}. Treat this simply as a year "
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
    unknown_time = chart.get("meta", {}).get("approximate_time", False)
    highs, lows = (([], []) if unknown_time
                   else _element_extremes(chart.get("element_counts", {})))
    high = highs[0] if len(highs) == 1 else None
    low = lows[0] if len(lows) == 1 else None
    as_of_year = as_of_year or dt.date.today().year

    def windows_text(guarded: bool) -> str:
        if unknown_time:
            return ("**具体时间窗（公历）** 出生时辰未知，时柱与交运日期未定，"
                    "不列具体年份；核实时刻后再评估。" if zh else
                    "**Specific Gregorian windows.** The birth time is unknown, so "
                    "the hour pillar and cycle dates are open and no years are "
                    "listed; reassess once the time is verified.")
        return _risk_windows_text(
            _classical_risk_windows(chart, high, low, as_of_year),
            zh, guarded, as_of_year)

    if mode == "guarded":
        if zh:
            balance = (f"本命以{'、'.join(ELEM_ZH[e] for e in highs)}气较显、"
                       f"{'、'.join(ELEM_ZH[e] for e in lows)}气较弱为观察重点"
                       + ("" if high and low else "（并列五行不单取其一加权）")
                       + "。" if highs else
                       "出生时辰未知，五行强弱未定，不据此延伸。" if unknown_time
                       else "本命五行强弱以命盘数据为观察重点。")
            intro = (("**限制器已开启。** 古籍中的极端风险断语不直接进入报告。"
                      if client_safe else
                      "**限制器已开启。** 古籍中涉及疾病、死亡、灾祸、刑伤的峻烈断语"
                      "不直接进入报告。") + balance +
                     "这里只作生活节律、压力管理与风险意识的文化性提示，不构成医学、"
                     "安全或寿命判断。")
            return intro + "\n\n" + windows_text(True)
        balance = (f"The chart's stronger {'/'.join(ELEM_EN[e] for e in highs)} and "
                   f"lighter {'/'.join(ELEM_EN[e] for e in lows)} are the main "
                   "balance markers"
                   + ("" if high and low else " (tied elements carry no extra weight)")
                   + ". " if highs else
                   "With the birth time unknown, element balance is left open. "
                   if unknown_time else "Element balance is read from the chart. ")
        intro = (("**Limiter enabled.** Extreme-risk classical wording is withheld. "
                  if client_safe else
                  "**Limiter enabled.** Harsh classical statements about illness, "
                  "death, calamity and injury are withheld. ") + balance +
                 "This remains a cultural prompt for reflection and risk awareness, "
                 "not a medical, safety or longevity assessment.")
        return intro + "\n\n" + windows_text(True)

    kb = get_kb()
    passages: list[tuple[str, str, str]] = []
    for el in highs + lows:
        el_zh = ELEM_ZH[el]
        source_text = kb.passage("疾病", terms=(f"{el_zh}太过", f"{el_zh}不及"),
                                 book="千里命稿", require_terms=True)
        anchor = kb.anchor("疾病", book="千里命稿")
        if source_text and anchor:
            role = "偏显" if el in highs else "偏弱"
            label = f"{el_zh}气{role}" if zh else f"{ELEM_EN[el]} imbalance"
            if zh:
                plain = (f"白話解讀：命盘中的{el_zh}气{role}。按照古籍的思路，"
                         f"{el_zh}气过旺或不足，都可能被视为{_CLASSICAL_BODY_ZH[el]}"
                         "较容易失衡的讯号，传统断法会把它列为疾病警讯；如果再遇到"
                         "明显不利的岁运，古人会把后果判断得更重。这里保留的是"
                         "古籍的风险层级，不等于现代医学诊断。")
            else:
                plain = (f"Plain-language reading: the chart shows {ELEM_EN[el]} "
                         f"as {('more prominent' if el in highs else 'lighter')}. "
                         "Classical theory treats either excess or deficiency as a "
                         f"possible warning around {_CLASSICAL_BODY_EN[el]}. In a "
                         "strongly adverse luck cycle, older writers would describe "
                         "the possible outcome more severely. This preserves their "
                         "risk scale; it is not a medical diagnosis.")
            passages.append((label, anchor, plain))

    luck_source = kb.passage("论大运", terms=("灾病恶疾", "死", "凶"),
                             book="渊海子平", require_terms=True)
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
                                book="千里命稿", require_terms=True)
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

    if not passages:
        return ("未在本地古籍中匹配到对应章节，不提供历史语境解读；"
                "本报告结论均出自内置规则。" if zh else
                "Historical context is unavailable: no matching section was found "
                "in the local source texts. This report rests on built-in rules.")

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
    # Severe wording is attributed to the classics, so it needs that section.
    blocks = [intro, context, windows_text(guarded=not luck_source)]
    for label, anchor, plain in passages:
        blocks.append(f"**{label} · {anchor}**\n> {plain}")
    return "\n\n".join(blocks)
