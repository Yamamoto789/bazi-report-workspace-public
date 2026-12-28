"""Deterministic Bazi (Four Pillars) calculation engine — Phase 2.

Calendar core (pillar strings, luck-cycle timing) is delegated to the
`lunar_python` library, which computes exact solar-term instants (Li Chun year
boundary, jie-qi month boundaries). All derived semantics — Ten Gods, hidden
stems, element mapping, void (Kong Wang) branches — are computed here from
small deterministic tables so they stay language-neutral, testable, and
independent of any single backend.

Time-zone handling (hybrid, astronomically correct):
  - Year and month pillars depend on absolute solar-term instants. The birth
    instant is converted to fixed UTC+8 (lunar_python's reference frame)
    before comparison. Asia/Shanghai is deliberately not used for this: it
    carries LMT before 1901 and daylight saving in the 1940s and 1986–1991.
  - Day and hour pillars follow the local civil clock at the birthplace, so
    they are computed from the unconverted local date/time. Daylight saving is
    disclosed in meta["time_note_*"] rather than silently subtracted.
  - Clock times skipped or repeated by a clock change are rejected unless the
    caller picks the occurrence with `fold`.
  - An explicit longitude selects approximate solar time for day/hour only.

No LLM is involved anywhere in this module.
"""

from __future__ import annotations

import datetime as dt
from functools import lru_cache
from zoneinfo import ZoneInfo

from lunar_python import Solar
from lunar_python.util import ShouXingUtil
from solar_clock import apparent_clock
from bazi_command import month_command

try:
    from importlib.metadata import version as _pkg_version

    _BACKEND = f"lunar_python {_pkg_version('lunar_python')}"
except Exception:  # pragma: no cover
    _BACKEND = "lunar_python"

ENGINE_VERSION = "0.9.0"
_UTC8 = dt.timezone(dt.timedelta(hours=8))
# lunar_python reads earlier dates as Julian while Python's are proleptic
# Gregorian, so the first full Gregorian year is the earliest supported.
_MIN_YEAR = 1583

GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"

STEM_ELEMENT = dict(zip(GAN, [
    "wood", "wood", "fire", "fire", "earth",
    "earth", "metal", "metal", "water", "water",
]))

BRANCH_ELEMENT = dict(zip(ZHI, [
    "water", "earth", "wood", "wood", "earth", "fire",
    "fire", "earth", "metal", "metal", "earth", "water",
]))

# Hidden stems per branch (standard Ziping set, principal qi first).
HIDDEN_STEMS = {
    "子": ["癸"], "丑": ["己", "癸", "辛"], "寅": ["甲", "丙", "戊"], "卯": ["乙"],
    "辰": ["戊", "乙", "癸"], "巳": ["丙", "庚", "戊"], "午": ["丁", "己"],
    "未": ["己", "丁", "乙"], "申": ["庚", "壬", "戊"], "酉": ["辛"],
    "戌": ["戊", "辛", "丁"], "亥": ["壬", "甲"],
}

GENERATES = {"wood": "fire", "fire": "earth", "earth": "metal",
              "metal": "water", "water": "wood"}
CONTROLS = {"wood": "earth", "earth": "water", "water": "fire",
             "fire": "metal", "metal": "wood"}

TEN_GOD_CATEGORY = {
    "比肩": "peers", "劫财": "peers",
    "食神": "output", "伤官": "output",
    "正财": "wealth", "偏财": "wealth",
    "正官": "authority", "七杀": "authority",
    "正印": "resource", "偏印": "resource",
}

TEN_GOD_EN = {
    "比肩": "Friend", "劫财": "Rob Wealth",
    "食神": "Eating God", "伤官": "Hurting Officer",
    "偏财": "Indirect Wealth", "正财": "Direct Wealth",
    "七杀": "Seven Killings", "正官": "Direct Officer",
    "偏印": "Indirect Resource", "正印": "Direct Resource",
    "日主": "Day Master",
}


def ten_god(day_stem: str, other_stem: str) -> str:
    """Ten God of `other_stem` relative to the day master `day_stem`."""
    de, oe = STEM_ELEMENT[day_stem], STEM_ELEMENT[other_stem]
    same_polarity = (GAN.index(day_stem) % 2) == (GAN.index(other_stem) % 2)
    if de == oe:
        return "比肩" if same_polarity else "劫财"
    if GENERATES[de] == oe:
        return "食神" if same_polarity else "伤官"
    if GENERATES[oe] == de:
        return "偏印" if same_polarity else "正印"
    if CONTROLS[de] == oe:
        return "偏财" if same_polarity else "正财"
    return "七杀" if same_polarity else "正官"


def ganzhi_index(gz: str) -> int:
    """Sexagenary index 0..59 (甲子 = 0)."""
    return (GAN.index(gz[0]) * 6 - ZHI.index(gz[1]) * 5) % 60


def day_void_branches(day_gz: str) -> tuple[str, str]:
    """The two Kong Wang (void) branches of the day pillar's decade (旬空)."""
    start_branch = (ganzhi_index(day_gz) // 10 * 10) % 12
    return ZHI[(start_branch + 10) % 12], ZHI[(start_branch + 11) % 12]


void_pair = day_void_branches  # per-pillar 空亡: works on any ganzhi


# --- Na Yin (纳音) — standard 60-cycle table, one name per ganzhi pair -------

_NA_YIN_NAMES = [
    "海中金", "炉中火", "大林木", "路旁土", "剑锋金",
    "山头火", "涧下水", "城头土", "白蜡金", "杨柳木",
    "泉中水", "屋上土", "霹雳火", "松柏木", "长流水",
    "沙中金", "山下火", "平地木", "壁上土", "金箔金",
    "覆灯火", "天河水", "大驿土", "钗钏金", "桑柘木",
    "大溪水", "沙中土", "天上火", "石榴木", "大海水",
]


def na_yin(gz: str) -> str:
    """Na Yin name of any sexagenary pair, e.g. 壬午 → 杨柳木."""
    return _NA_YIN_NAMES[ganzhi_index(gz) // 2]


# --- Twelve growth stages (十二长生) ----------------------------------------

TWELVE_STAGES = ["长生", "沐浴", "冠带", "临官", "帝旺", "衰",
                 "病", "死", "墓", "绝", "胎", "养"]

# 长生 branch per stem; yang stems run forward through ZHI, yin stems reverse.
_CHANG_SHENG = {"甲": "亥", "乙": "午", "丙": "寅", "丁": "酉", "戊": "寅",
                "己": "酉", "庚": "巳", "辛": "子", "壬": "申", "癸": "卯"}


def twelve_stage(stem: str, branch: str) -> str:
    """Growth stage (长生…养) of `stem` sitting on `branch`."""
    start = ZHI.index(_CHANG_SHENG[stem])
    step = ZHI.index(branch) - start
    if GAN.index(stem) % 2 == 1:  # yin stems count backwards
        step = -step
    return TWELVE_STAGES[step % 12]


# --- Stem / branch relations (合冲刑害) -------------------------------------

_STEM_COMBINE = {frozenset("甲己"): "土", frozenset("乙庚"): "金",
                 frozenset("丙辛"): "水", frozenset("丁壬"): "木",
                 frozenset("戊癸"): "火"}
_STEM_CLASH = [frozenset("甲庚"), frozenset("乙辛"),
               frozenset("丙壬"), frozenset("丁癸")]

_BRANCH_SIX_COMBINE = {frozenset("子丑"): "土", frozenset("寅亥"): "木",
                       frozenset("卯戌"): "火", frozenset("辰酉"): "金",
                       frozenset("巳申"): "水", frozenset("午未"): "土"}
_BRANCH_CLASH = [frozenset("子午"), frozenset("丑未"), frozenset("寅申"),
                 frozenset("卯酉"), frozenset("辰戌"), frozenset("巳亥")]
_BRANCH_HARM = [frozenset("子未"), frozenset("丑午"), frozenset("寅巳"),
                frozenset("卯辰"), frozenset("申亥"), frozenset("酉戌")]
_BRANCH_BREAK = [frozenset("子酉"), frozenset("午卯"), frozenset("巳申"),
                 frozenset("寅亥"), frozenset("辰丑"), frozenset("戌未")]
# 三合局 (order: 生-旺-墓; the middle branch is required for a 半合).
_TRINES = [("申子辰", "水"), ("寅午戌", "火"), ("巳酉丑", "金"), ("亥卯未", "木")]
# 三会方局.
_MEETINGS = [("寅卯辰", "木"), ("巳午未", "火"), ("申酉戌", "金"), ("亥子丑", "水")]
# 三刑 groups + the mutual 子卯 pair; 辰午酉亥 self-punish.
_TRI_PUNISH = ["寅巳申", "丑戌未"]
_SELF_PUNISH = "辰午酉亥"


def _pair_str(a: str, b: str, group: str) -> str:
    """Order the two branches as they appear in the canonical group string."""
    return "".join(sorted((a, b), key=group.index))


def stem_relations(stems: list[str]) -> list[str]:
    """Pairwise 五合/相冲 among the given stems, deduped, e.g. ['丙辛合水']."""
    out: list[str] = []
    seen: set[str] = set()
    for i, a in enumerate(stems):
        for b in stems[i + 1:]:
            pair = frozenset((a, b))
            if len(pair) < 2:
                continue
            if pair in _STEM_COMBINE:
                s = f"{min(a, b, key=GAN.index)}{max(a, b, key=GAN.index)}合{_STEM_COMBINE[pair]}"
            elif pair in _STEM_CLASH:
                s = f"{min(a, b, key=GAN.index)}{max(a, b, key=GAN.index)}相冲"
            else:
                continue
            if s not in seen:
                seen.add(s)
                out.append(s)
    return out


def branch_relations(branches: list[str]) -> list[str]:
    """合/会/冲/刑/害/破 among the given branches, deduped.

    Full 三合/三会 suppress their component pairs; a 半合 needs the middle
    (帝旺) branch of the trine. Order: 会/合 → 冲 → 刑 → 害 → 破.
    """
    present = set(branches)
    out: list[str] = []

    def add(s: str) -> None:
        if s not in out:
            out.append(s)

    for group, elem in _MEETINGS:
        if set(group) <= present:
            add(f"{group}三会{elem}")
        else:
            for i, a in enumerate(group):
                for b in group[i + 1:]:
                    if a in present and b in present:
                        add(f"{_pair_str(a, b, group)}半会{elem}")
    for group, elem in _TRINES:
        if set(group) <= present:
            add(f"{group}三合{elem}")
        else:
            mid = group[1]
            for other in (group[0], group[2]):
                if mid in present and other in present:
                    add(f"{_pair_str(mid, other, group)}半合{elem}")
    for pair, elem in _BRANCH_SIX_COMBINE.items():
        if pair <= present:
            a, b = sorted(pair, key=ZHI.index)
            add(f"{a}{b}六合{elem}")
    for pair in _BRANCH_CLASH:
        if pair <= present:
            a, b = sorted(pair, key=ZHI.index)
            add(f"{a}{b}相冲")
    for group in _TRI_PUNISH:
        if set(group) <= present:
            add(f"{group}三刑")
        else:
            for i, a in enumerate(group):
                for b in group[i + 1:]:
                    if a in present and b in present:
                        add(f"{_pair_str(a, b, group)}相刑")
    if "子" in present and "卯" in present:
        add("子卯相刑")
    for b in _SELF_PUNISH:
        if branches.count(b) >= 2:
            add(f"{b}{b}自刑")
    for pair in _BRANCH_HARM:
        if pair <= present:
            a, b = sorted(pair, key=ZHI.index)
            add(f"{a}{b}相害")
    for pair in _BRANCH_BREAK:
        if pair <= present:
            a, b = sorted(pair, key=ZHI.index)
            add(f"{a}{b}相破")
    return out


# --- Seasonal prosperity 旺相休囚死 (by month branch) ------------------------

_PROSPERITY_STATES = ["旺", "相", "休", "囚", "死"]


def prosperity(month_branch: str) -> dict[str, str]:
    """Element → 旺/相/休/囚/死 for the season of the given month branch."""
    season = BRANCH_ELEMENT[month_branch]
    inv_gen = {v: k for k, v in GENERATES.items()}
    inv_ctl = {v: k for k, v in CONTROLS.items()}
    return {
        season: "旺",
        GENERATES[season]: "相",
        inv_gen[season]: "休",
        inv_ctl[season]: "囚",
        CONTROLS[season]: "死",
    }


# --- Symbolic stars 神煞 (curated classical subset, table-driven) ------------
#
# Bases follow the common Ziping conventions: 天乙/文昌/禄神/羊刃 from the day
# stem; 桃花/驿马/华盖/将星 from both the year and day branch trines;
# 孤辰/寡宿 from the year branch; 天德/月德 from the month branch. Schools
# differ on extended sets; this list stays small and auditable.

_TIANYI = {"甲": "丑未", "戊": "丑未", "乙": "子申", "己": "子申",
           "丙": "亥酉", "丁": "亥酉", "庚": "午寅", "辛": "午寅",
           "壬": "卯巳", "癸": "卯巳"}
_WENCHANG = {"甲": "巳", "乙": "午", "丙": "申", "丁": "酉", "戊": "申",
             "己": "酉", "庚": "亥", "辛": "子", "壬": "寅", "癸": "卯"}
_LU = {"甲": "寅", "乙": "卯", "丙": "巳", "丁": "午", "戊": "巳",
       "己": "午", "庚": "申", "辛": "酉", "壬": "亥", "癸": "子"}
_YANGREN = {"甲": "卯", "丙": "午", "戊": "午", "庚": "酉", "壬": "子"}
_TRINE_OF = {b: group for group, _ in _TRINES for b in group}
_TAOHUA = {"申子辰": "酉", "寅午戌": "卯", "巳酉丑": "午", "亥卯未": "子"}
_YIMA = {"申子辰": "寅", "寅午戌": "申", "巳酉丑": "亥", "亥卯未": "巳"}
_HUAGAI = {"申子辰": "辰", "寅午戌": "戌", "巳酉丑": "丑", "亥卯未": "未"}
_JIANGXING = {"申子辰": "子", "寅午戌": "午", "巳酉丑": "酉", "亥卯未": "卯"}
_TIANDE = {"寅": "丁", "卯": "申", "辰": "壬", "巳": "辛", "午": "亥",
           "未": "甲", "申": "癸", "酉": "寅", "戌": "丙", "亥": "乙",
           "子": "巳", "丑": "庚"}
_YUEDE = {"寅午戌": "丙", "申子辰": "壬", "亥卯未": "甲", "巳酉丑": "庚"}
_GUCHEN_GUASU = {"亥子丑": ("寅", "戌"), "寅卯辰": ("巳", "丑"),
                 "巳午未": ("申", "辰"), "申酉戌": ("亥", "未")}


def shensha(pillar_gz: dict[str, str | None], day_stem: str) -> dict[str, list[str]]:
    """Symbolic stars per pillar role, e.g. {'day': ['禄神', '将星'], …}.

    `pillar_gz` maps role → ganzhi string (hour may be None).
    """
    roles = [r for r in ("year", "month", "day", "hour") if pillar_gz.get(r)]
    stars: dict[str, list[str]] = {r: [] for r in ("year", "month", "day", "hour")}

    def mark(role: str, name: str) -> None:
        if name not in stars[role]:
            stars[role].append(name)

    year_branch = pillar_gz["year"][1]
    month_branch = pillar_gz["month"][1]

    # day-stem based stars, matched against every pillar branch
    day_stem_stars = [("天乙贵人", _TIANYI[day_stem]),
                      ("文昌贵人", _WENCHANG[day_stem]),
                      ("禄神", _LU[day_stem]),
                      ("羊刃", _YANGREN.get(day_stem, ""))]
    # trine stars from year & day branch
    trine_stars = []
    for base in (year_branch, pillar_gz["day"][1]):
        group = _TRINE_OF[base]
        trine_stars += [("将星", _JIANGXING[group]), ("华盖", _HUAGAI[group]),
                        ("驿马", _YIMA[group]), ("桃花", _TAOHUA[group])]
    gu, gua = next(v for k, v in _GUCHEN_GUASU.items() if year_branch in k)
    tian_de = _TIANDE[month_branch]
    yue_de = next(v for k, v in _YUEDE.items() if month_branch in k)

    for role in roles:
        stem, branch = pillar_gz[role][0], pillar_gz[role][1]
        if tian_de in (stem, branch):
            mark(role, "天德贵人")
        if yue_de == stem:
            mark(role, "月德贵人")
        for name, hits in day_stem_stars:
            if branch and branch in hits:
                mark(role, name)
        for name, hit in trine_stars:
            if branch == hit:
                mark(role, name)
        if branch == gu:
            mark(role, "孤辰")
        if branch == gua:
            mark(role, "寡宿")
    return stars


@lru_cache(maxsize=128)
def _eight_char(moment: dt.datetime, sect: int):
    """Private read-only backend object. Each sect owns a distinct instance."""
    ec = Solar.fromYmdHms(moment.year, moment.month, moment.day,
                          moment.hour, moment.minute, moment.second
                          ).getLunar().getEightChar()
    ec.setSect(sect)
    return ec


def _pillar(gz: str, day_stem: str, role: str, na_yin_s: str,
            void: tuple[str, str]) -> dict:
    stem, branch = gz[0], gz[1]
    return {
        "role": role,
        "ganzhi": gz,
        "stem": stem,
        "branch": branch,
        "stem_element": STEM_ELEMENT[stem],
        "branch_element": BRANCH_ELEMENT[branch],
        "ten_god": "日主" if role == "day" else ten_god(day_stem, stem),
        "hidden": [
            {"stem": h, "element": STEM_ELEMENT[h], "ten_god": ten_god(day_stem, h)}
            for h in HIDDEN_STEMS[branch]
        ],
        "na_yin": na_yin_s,
        "is_void": branch in void,
        "void_pair": list(void_pair(gz)),
        "stage_day": twelve_stage(day_stem, branch),
        "stage_self": twelve_stage(stem, branch),
    }


def derive_column(gz: str, day_stem: str, role: str = "luck") -> dict:
    """Pillar-shaped dict for a non-natal column (大运/流年/流月 …).

    Same keys as a natal pillar; na_yin comes from the 60-cycle table and the
    void pair is the column's own decade.
    """
    return _pillar(gz, day_stem, role, na_yin(gz), day_void_branches(gz))


# --- Flowing months / days (流月 / 流日) -------------------------------------
#
# 流年 (annual pillars) are computed in calculate_bazi. The deeper cascade —
# 流月 and 流日 — is computed on demand here (too large to precompute for every
# year). Month ganzhi follow the deterministic 五虎遁 rule; the boundary of each
# 流月 is the exact 节 (major solar term) instant, and 流日 pillars come from the
# calendar backend. Verified against the reference-app screenshots (2026 丙午
# 流月 庚寅…辛丑; 2026-07-16 日柱 辛卯).

# The twelve 节 that open each 流月, 寅月(立春) first.
_JIE_ORDER = ["立春", "惊蛰", "清明", "立夏", "芒种", "小暑",
              "立秋", "白露", "寒露", "立冬", "大雪", "小寒"]


def _naive(solar) -> dt.datetime:
    """lunar_python Solar → naive datetime in the fixed UTC+8 frame."""
    return dt.datetime(solar.getYear(), solar.getMonth(), solar.getDay(),
                       solar.getHour(), solar.getMinute(), solar.getSecond())


@lru_cache(maxsize=512)
def _jie_moment(year: int, name: str) -> dt.datetime:
    """UTC+8 instant of the named 节 in `year` (from the calendar backend)."""
    # Ask the backend for just one term rather than constructing a full
    # lunar year for each of the ~82 years covered by a single chart.
    if 1600 <= year <= 2200 and name in _JIE_ORDER:
        month = (_JIE_ORDER.index(name) + 1) % 12 + 1
        seed = Solar.fromYmd(year, month, 6).getJulianDay() - Solar.J2000
        return _naive(Solar.fromJulianDay(Solar.J2000 + ShouXingUtil.qiAccurate2(seed)))
    v = Solar.fromYmd(year, 6, 1).getLunar().getJieQiTable().get(name)
    if v is None:  # pragma: no cover — every 节 is present in the table
        raise ValueError(f"solar term {name!r} not found for {year}")
    return _naive(v)


def flow_year(day: dt.date) -> int:
    """The 流年 in force on a UTC+8 date (years turn at 立春, not 1 January).

    A plain date on 立春 itself counts as the new year. A datetime is compared
    with the exact 立春 instant instead (naive means UTC+8).
    """
    if isinstance(day, dt.datetime):
        moment = _utc8(day) if day.tzinfo else day
        return moment.year - (moment < _jie_moment(moment.year, "立春"))
    return day.year if day >= _jie_moment(day.year, "立春").date() else day.year - 1


def _month_start_end(year: int, i: int) -> tuple[dt.datetime, dt.datetime]:
    """[start, end) UTC+8 instants of the i-th 流月 (0=寅月) of 流年 `year`."""
    start = _jie_moment(year if i < 11 else year + 1, _JIE_ORDER[i])
    if i < 11:
        end = _jie_moment(year if i < 10 else year + 1, _JIE_ORDER[i + 1])
    else:  # 丑月 ends at the next 立春
        end = _jie_moment(year + 1, "立春")
    return start, end


@lru_cache(maxsize=256)
def liu_yue(year: int, day_stem: str) -> tuple:
    """The twelve 流月 (monthly pillars) of 流年 `year`, 寅月 first.

    Ganzhi via 五虎遁 (甲己之年丙作首 …); each entry also carries the opening
    节 name and its [start, end) as fixed UTC+8 dates plus HH:MM times.
    Returned as a tuple for lru_cache; each item is a dict shaped like a luck
    column (ganzhi/stem/branch/elements/ten_god).
    """
    year_stem = (year - 4) % 10
    base = (2 + 2 * (year_stem % 5)) % 10  # stem of 寅月
    out = []
    for i in range(12):
        gz = GAN[(base + i) % 10] + ZHI[(2 + i) % 12]
        start, end = _month_start_end(year, i)
        out.append({
            "index": i,
            "jie": _JIE_ORDER[i],
            "start": start.date().isoformat(),
            "start_time": start.strftime("%H:%M"),
            "end": end.date().isoformat(),
            "end_time": end.strftime("%H:%M"),
            "ganzhi": gz,
            "stem": gz[0],
            "branch": gz[1],
            "stem_element": STEM_ELEMENT[gz[0]],
            "branch_element": BRANCH_ELEMENT[gz[1]],
            "ten_god": ten_god(day_stem, gz[0]),
        })
    return tuple(out)


@lru_cache(maxsize=64)
def liu_ri(year: int, month_index: int, day_stem: str) -> tuple:
    """The 流日 (daily pillars) of one 流月, from its 节 up to the next 节.

    Anchor the 60-day sequence once at noon on the first day. Each item is a luck-column
    dict plus the UTC+8 date and a short M.D label. `start_time`–`end_time` is
    00:00–24:00 except on the two 节 days: the 流月 begins at the first instant
    and ends at the second, so a 节 day is shared by two adjacent 流月.
    """
    if month_index not in range(12):
        raise ValueError(f"month_index must be 0 (寅月) to 11 (丑月), got {month_index!r}")
    start, end = _month_start_end(year, month_index)
    out = []
    d = start.date()
    index = ganzhi_index(_eight_char(dt.datetime.combine(d, dt.time(12)), 2).getDay())
    while dt.datetime.combine(d, dt.time()) < end.replace(second=0):
        gz = GAN[index % 10] + ZHI[index % 12]
        index += 1
        out.append({
            "date": d.isoformat(),
            "start_time": (start.strftime("%H:%M") if d == start.date()
                           else "00:00"),
            "end_time": (end.strftime("%H:%M") if d == end.date()
                         else "24:00"),
            "md": f"{d.month}.{d.day}",
            "ganzhi": gz,
            "stem": gz[0],
            "branch": gz[1],
            "stem_element": STEM_ELEMENT[gz[0]],
            "branch_element": BRANCH_ELEMENT[gz[1]],
            "ten_god": ten_god(day_stem, gz[0]),
        })
        d += dt.timedelta(days=1)
    return tuple(out)


# --- Local clock → instant ---------------------------------------------------

def _zone(tz_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name)
    except Exception as exc:
        raise ValueError(f"Unknown IANA time zone: {tz_name!r}") from exc


def local_time_status(birth_date: dt.date, birth_time: dt.time,
                      tz_name: str) -> str:
    """How a local clock time maps to real instants.

    "ok" — exactly one instant; "ambiguous" — the clock was turned back, so it
    occurred twice (pass fold=0 for the first, fold=1 for the second); "gap" —
    the clock jumped ahead and the time never existed.
    """
    local = dt.datetime.combine(birth_date, birth_time.replace(tzinfo=None),
                                _zone(tz_name))
    first = local.replace(fold=0).utcoffset()
    second = local.replace(fold=1).utcoffset()
    if first == second:
        return "ok"
    return "ambiguous" if first > second else "gap"


def _resolve_instant(birth_date: dt.date, birth_time: dt.time, tz_name: str,
                     fold: int | None) -> dt.datetime:
    status = local_time_status(birth_date, birth_time, tz_name)
    clock = f"{birth_date.isoformat()} {birth_time.strftime('%H:%M')} ({tz_name})"
    if status == "gap":
        raise ValueError(
            f"{clock} 不存在:当地时钟当时向前拨快,跳过了这一时刻,请核对出生时间。 / "
            "This local time never existed: the clock jumped ahead over it. "
            "Please check the birth time.")
    if status == "ambiguous" and fold is None:
        raise ValueError(
            f"{clock} 出现过两次:当地时钟当时向后拨回,请选择第一次(fold=0)或"
            "第二次(fold=1)。 / This local time occurred twice because the clock "
            "was turned back; choose the first (fold=0) or second (fold=1) "
            "occurrence.")
    return dt.datetime.combine(birth_date, birth_time.replace(tzinfo=None),
                               _zone(tz_name)).replace(fold=fold or 0)


def _utc8(instant: dt.datetime) -> dt.datetime:
    return instant.astimezone(_UTC8).replace(tzinfo=None)


# --- Chart assembly ----------------------------------------------------------

def _add_years(day: dt.date, years: int) -> dt.date:
    try:
        return day.replace(year=day.year + years)
    except ValueError:  # 29 February → 28 February
        return day.replace(year=day.year + years, day=28)


def _luck_start(beijing: dt.datetime, gender: str) -> dt.date:
    yun = _eight_char(beijing, 2).getYun(1 if gender == "Male" else 0)
    return _naive(yun.getStartSolar()).date()


def _luck(ec_term, birth_flow_year: int, gender: str, day_stem: str) -> dict:
    """起运 data plus eight 大运, each [start_date, end_date) in UTC+8 dates.

    Ages are 虚岁 counted by 流年 (立春 years), so a January birth is already
    one year older than its Gregorian year difference suggests.

    Each cycle lists every 流年 it touches, usually eleven: the change-over
    rarely falls on 立春, so the first and last are shared with the neighbouring
    cycles. Their [start_date, end_date) is the part inside this cycle, and
    `partial` marks years the cycle does not cover in full.
    """
    yun = ec_term.getYun(1 if gender == "Male" else 0)
    first = _naive(yun.getStartSolar()).date()

    def column(gz: str) -> dict:
        return {
            "ganzhi": gz,
            "stem": gz[0],
            "branch": gz[1],
            "stem_element": STEM_ELEMENT[gz[0]],
            "branch_element": BRANCH_ELEMENT[gz[1]],
            "ten_god": ten_god(day_stem, gz[0]),
        }

    def annual(year: int, start: dt.date, end: dt.date) -> dict:
        opens = _jie_moment(year, "立春").date()
        closes = _jie_moment(year + 1, "立春").date()
        return {
            "year": year,
            "age": year - birth_flow_year + 1,
            **column(GAN[(year - 4) % 10] + ZHI[(year - 4) % 12]),  # 甲子 = 1984
            "start_date": max(start, opens).isoformat(),
            "end_date": min(end, closes).isoformat(),
            "partial": start > opens or end < closes,
        }

    da_yun = []
    # cycle 0 is the pre-luck period between birth and the start date
    for i, cycle in enumerate(yun.getDaYun(9)[1:]):
        start, end = _add_years(first, i * 10), _add_years(first, (i + 1) * 10)
        last_year = flow_year(end - dt.timedelta(days=1))
        da_yun.append({
            **column(cycle.getGanZhi()),
            "start_age": flow_year(start) - birth_flow_year + 1,
            "start_year": start.year,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "liu_nian": [annual(y, start, end)
                         for y in range(flow_year(start), last_year + 1)],
        })
    return {
        "direction": "forward" if yun.isForward() else "reverse",
        "start_solar_date": first.isoformat(),
        "start_elapsed": {
            "years": yun.getStartYear(),
            "months": yun.getStartMonth(),
            "days": yun.getStartDay(),
        },
        "da_yun": da_yun,
    }


def current_luck_index(chart: dict, today: dt.date | None = None) -> int:
    """Index of the 大运 in force on `today`, or -1 before/after all of them.

    Cycles change on their exact start_date, not on 1 January.
    """
    today = today or dt.datetime.now(_UTC8).date()
    day = today.strftime("%Y-%m-%d")
    for i, d in enumerate(chart["luck"]["da_yun"]):
        if d["start_date"] <= day < d["end_date"]:
            return i
    return -1


def _build_chart(instant: dt.datetime, tz_name: str, gender: str, sect: int,
                 hour_known: bool, pillar_clock: dt.datetime | None = None) -> dict:
    """Assemble the chart of one resolved instant at the birthplace."""
    local_naive = instant.replace(tzinfo=None)
    beijing = _utc8(instant)

    ec_term = _eight_char(beijing, sect)       # year + month + luck
    ec_local = _eight_char(pillar_clock or local_naive, sect)  # day + hour

    year_gz, month_gz = ec_term.getYear(), ec_term.getMonth()
    day_gz = ec_local.getDay()
    hour_gz = ec_local.getTime() if hour_known else None

    day_stem = day_gz[0]
    void = day_void_branches(day_gz)

    pillars = {
        "year": _pillar(year_gz, day_stem, "year", ec_term.getYearNaYin(), void),
        "month": _pillar(month_gz, day_stem, "month", ec_term.getMonthNaYin(), void),
        "day": _pillar(day_gz, day_stem, "day", ec_local.getDayNaYin(), void),
        "hour": (None if hour_gz is None
                 else _pillar(hour_gz, day_stem, "hour", ec_local.getTimeNaYin(), void)),
    }

    counts = {"wood": 0, "fire": 0, "earth": 0, "metal": 0, "water": 0}
    for p in pillars.values():
        if p is not None:
            counts[p["stem_element"]] += 1
            counts[p["branch_element"]] += 1

    natal_gz = {"year": year_gz, "month": month_gz, "day": day_gz, "hour": hour_gz}
    stars = shensha(natal_gz, day_stem)
    for role, p in pillars.items():
        if p is not None:
            p["shensha"] = stars[role]
    natal_stems = [gz[0] for gz in natal_gz.values() if gz]
    natal_branches = [gz[1] for gz in natal_gz.values() if gz]

    # The 节气 in force at the birth instant and how long after it the birth
    # fell — mirrors the reference app's "出生于大雪…后". Compared by instant:
    # a birth earlier on a term's own date still belongs to the previous term.
    term = ec_term.getLunar().getPrevJieQi(False)
    term_dt = _naive(term.getSolar())
    elapsed = beijing - term_dt

    birth_flow_year = beijing.year - (
        (beijing.year - 4) % 60 != ganzhi_index(year_gz))

    month_index = (ZHI.index(month_gz[1]) - 2) % 12
    command = (month_command(beijing, month_gz, _JIE_ORDER[month_index],
                             *_month_start_end(birth_flow_year, month_index))
               if hour_known else dict(status="unknown", stem=None))
    return {
        "meta": {
            "month_command": command,
            "engine": f"bazi_engine {ENGINE_VERSION}",
            "backend": _BACKEND,
            "sect": sect,
            "tz": tz_name,
            "gender": gender,
            "local_time": local_naive.strftime("%Y-%m-%d %H:%M"),
            "beijing_time": beijing.strftime("%Y-%m-%d %H:%M"),
            "approximate_time": not hour_known,
            "ambiguous_pillars": False,
            "time_note_zh": "",
            "time_note_en": "",
            "birth_term": {
                "name": term.getName(),
                "datetime": term_dt.strftime("%Y-%m-%d %H:%M"),
                "days_after": elapsed.days,
                "hours_after": elapsed.seconds // 3600,
            },
        },
        "day_master": {
            "stem": day_stem,
            "element": STEM_ELEMENT[day_stem],
            "polarity": "yang" if GAN.index(day_stem) % 2 == 0 else "yin",
        },
        "pillars": pillars,
        "day_void_branches": list(void),
        "element_counts": counts,
        "relations": {
            "stems": stem_relations(natal_stems),
            "branches": branch_relations(natal_branches),
        },
        "prosperity": prosperity(month_gz[1]),
        "luck": _luck(ec_term, birth_flow_year, gender, day_stem),
    }


# --- Unknown birth time ------------------------------------------------------

def _day_segments(birth_date: dt.date, tz_name: str,
                  sect: int) -> list[tuple[dt.datetime, dt.datetime]]:
    """[first, last] minutes of the local day between pillar changes.

    A 节 inside the day moves the month (and at 立春 the year) pillar; the
    sect-1 school also moves the day pillar at 23:00.
    """
    tz = _zone(tz_name)
    minute = dt.timedelta(minutes=1)

    def utc(day: dt.date, time: dt.time) -> dt.datetime:
        return dt.datetime.combine(day, time, tz).astimezone(dt.timezone.utc)

    start = utc(birth_date, dt.time(0, 0))
    end = utc(birth_date + dt.timedelta(days=1), dt.time(0, 0))
    jie = _naive(_eight_char(_utc8(start), sect).getLunar().getNextJie().getSolar()
                 ).replace(tzinfo=_UTC8).astimezone(dt.timezone.utc)
    # Clock input has minute precision: take the first local minute after the 节
    # (local mean time offsets carry seconds, so UTC minutes would not line up).
    jie += dt.timedelta(seconds=-jie.astimezone(tz).second % 60)
    cuts = {jie}
    if sect == 1:
        cuts.add(utc(birth_date, dt.time(23, 0)))
    edges = [start] + sorted(c for c in cuts if start < c < end) + [end]
    return [(a.astimezone(tz), (b - minute).astimezone(tz))
            for a, b in zip(edges, edges[1:])]


@lru_cache(maxsize=64)
def _time_candidates(birth_date: dt.date, tz_name: str, gender: str,
                     sect: int) -> tuple[tuple[dict, tuple], ...]:
    """(summary, charts) per day segment, sampled through every 时辰."""
    out = []
    for first, last in _day_segments(birth_date, tz_name, sect):
        lo, hi = (t.astimezone(dt.timezone.utc) for t in (first, last))
        hours = int((hi - lo).total_seconds() // 3600)
        moments = [(lo + dt.timedelta(hours=h)).astimezone(first.tzinfo)
                   for h in range(hours + 1)] + [last]
        # A change of command can occur in the middle of a two-hour slot.
        # Sample the exact switch and the minute before, without turning this
        # into a fictitious change of year/month/day pillar or luck interval.
        first_chart = _build_chart(first, tz_name, gender, sect, hour_known=True)
        command = first_chart["meta"]["month_command"]
        switch = None
        if command["status"] == "known" and command["end"] != command["next_jie"]:
            switch = dt.datetime.fromisoformat(command["end"]).replace(tzinfo=_UTC8)
            switch = switch.astimezone(dt.timezone.utc)
            switch += dt.timedelta(seconds=-switch.astimezone(first.tzinfo).second % 60)
            if lo < switch <= hi:
                moments.extend(t.astimezone(first.tzinfo) for t in
                               (switch - dt.timedelta(minutes=1), switch))
                moments.sort(key=lambda t: t.astimezone(dt.timezone.utc))
            else:
                switch = None
        starts = []
        charts, seen = [], set()
        for m in moments:
            # The segment fixes year, month and day. Keep early/late 子
            # separate. Only the luck start needs every hourly sample.
            slot = ((m.hour + 1) // 2, switch is not None and m.astimezone(dt.timezone.utc) >= switch)
            if slot in seen:
                starts.append(_luck_start(_utc8(m), gender))
                continue
            seen.add(slot)
            chart = first_chart if not charts else _build_chart(m, tz_name, gender, sect, hour_known=True)
            starts.append(dt.date.fromisoformat(chart["luck"]["start_solar_date"]))
            charts.append(chart)
        natal = charts[0]["pillars"]
        out.append(({
            "from": first.strftime("%H:%M"),
            "to": last.strftime("%H:%M"),
            "year": natal["year"]["ganzhi"],
            "month": natal["month"]["ganzhi"],
            "day": natal["day"]["ganzhi"],
            "luck_direction": charts[0]["luck"]["direction"],
            "luck_start_earliest": min(starts).isoformat(),
            "luck_start_latest": max(starts).isoformat(),
        }, tuple(charts)))
    return tuple(out)


def time_variants(chart: dict) -> list[dict]:
    """Every distinct chart an unknown birth time could stand for.

    Empty for charts with a known time. Treat the results as read-only: they
    are cached and shared.
    """
    meta = chart["meta"]
    if not meta["approximate_time"]:
        return []
    day = dt.date.fromisoformat(meta["local_time"][:10])
    return [c for _, charts in _time_candidates(day, meta["tz"], meta["gender"],
                                                meta["sect"]) for c in charts]


def _unknown_time_meta(candidates: list[dict]) -> dict:
    """Bilingual disclosure for a chart cast without a birth time."""
    ambiguous = len({(c["year"], c["month"], c["day"]) for c in candidates}) > 1
    earliest = min(c["luck_start_earliest"] for c in candidates)
    latest = max(c["luck_start_latest"] for c in candidates)
    if ambiguous:
        rows_zh = ";".join(
            f"{c['from']}–{c['to']} 为{c['year']}年 {c['month']}月 {c['day']}日、"
            f"大运{'顺行' if c['luck_direction'] == 'forward' else '逆行'}、起运"
            f" {c['luck_start_earliest']} 至 {c['luck_start_latest']}"
            for c in candidates)
        rows_en = "; ".join(
            f"{c['from']}–{c['to']}: year {c['year']}, month {c['month']}, day "
            f"{c['day']}, luck cycles {c['luck_direction']}, starting between "
            f"{c['luck_start_earliest']} and {c['luck_start_latest']}"
            for c in candidates)
        zh = ("出生时辰未知,且当日年、月、日柱会随出生时刻改变,不能凭单一命盘下结论。"
              f"候选盘(出生地时间):{rows_zh}。现有命盘仅按 12:00 暂列,时柱从缺,"
              "请先核实出生时刻。")
        en = ("Birth time unknown, and the year, month or day pillar changes during "
              "this date, so no single chart is conclusive. Candidates (birthplace "
              f"time): {rows_en}. The chart shown is a 12:00 placeholder without an "
              "hour pillar; please verify the birth time first.")
    else:
        zh = ("出生时辰未知:时柱从缺,年、月、日柱当日全天不变。大运日期暂按 12:00 "
              f"估算,实际起运日依出生时刻落在 {earliest} 至 {latest} 之间,"
              "其后各步交运日同幅移动。")
        en = ("Birth time unknown: the hour pillar is omitted, while the year, month "
              "and day pillars hold for the whole date. Luck-cycle dates are "
              "estimated at 12:00; depending on the real time the first cycle starts "
              f"between {earliest} and {latest}, and later cycles shift equally.")
    return {
        "ambiguous_pillars": ambiguous,
        "pillar_candidates": candidates,
        "luck_start_range": [earliest, latest],
        "time_note_zh": zh,
        "time_note_en": en,
    }


def _dst_meta(chart: dict, instant: dt.datetime, sect: int) -> dict:
    """Disclose daylight saving and what standard time would change."""
    shift = instant.dst() or dt.timedelta(0)
    minutes = int(shift.total_seconds() // 60)
    if minutes <= 0:
        return {"dst_minutes": 0}
    standard = instant.replace(tzinfo=None) - shift
    ec = _eight_char(standard, sect)
    day, hour = (chart["pillars"][r]["ganzhi"] for r in ("day", "hour"))
    if (ec.getDay(), ec.getTime()) == (day, hour):
        alt_zh = "扣除后日柱、时柱不变。"
        alt_en = "Removing it leaves the day and hour pillars unchanged."
    else:
        alt_zh = (f"若按标准时 {standard:%H:%M} 计,则为{ec.getDay()}日 "
                  f"{ec.getTime()}时(现为{day}日 {hour}时),请执业者择定口径。")
        alt_en = (f"On standard time ({standard:%H:%M}) they would be day "
                  f"{ec.getDay()}, hour {ec.getTime()} (shown: day {day}, hour "
                  f"{hour}); the practitioner should choose the convention.")
    return {
        "dst_minutes": minutes,
        "time_note_zh": (f"出生时当地实行夏令时,钟面比标准时快 {minutes} 分钟。"
                         "本盘日柱、时柱按当地钟面时间排定;" + alt_zh),
        "time_note_en": (f"Daylight saving was in force at birth ({minutes} minutes "
                         "ahead of standard time). The day and hour pillars follow "
                         "the local clock. " + alt_en),
    }


def _unknown_time_dst(birth_date: dt.date, tz_name: str, sect: int) -> dict:
    """Disclose daylight saving on a date without a birth time.

    On standard time the day pillar would change later on the clock, so births
    just after the clock's own day boundary belong to the other day.
    """
    tz = _zone(tz_name)

    def shift(time: dt.time) -> dt.timedelta:
        return max(dt.datetime.combine(birth_date, time, tz).dst() or dt.timedelta(0),
                   dt.timedelta(0))

    shifts = {shift(dt.time(0, 0)), shift(dt.time(23, 59))}
    minutes = int(max(shifts).total_seconds() // 60)
    if not minutes:
        return {"dst_minutes": 0, "zh": "", "en": ""}
    zh = (f"当日{'部分时段' if len(shifts) > 1 else ''}实行夏令时,钟面比标准时快 "
          f"{minutes} 分钟;以上均按当地钟面时间。")
    en = (f" Daylight saving was in force for {'part' if len(shifts) > 1 else 'all'} "
          f"of this date ({minutes} minutes ahead of standard time); everything "
          "above follows the local clock.")
    boundary = dt.time(23 if sect == 1 else 0, 0)
    if ahead := shift(boundary):
        first = dt.datetime.combine(birth_date, boundary)
        last = first + ahead - dt.timedelta(minutes=1)
        other = _eight_char(first - ahead, sect).getDay()
        zh += (f"若按标准时计,钟面 {first:%H:%M}–{last:%H:%M} 出生者日柱应为"
               f"{other}日,请执业者择定口径。")
        en += (f" On standard time, births at {first:%H:%M}–{last:%H:%M} on the "
               f"clock would have day pillar {other}; the practitioner should "
               "choose the convention.")
    return {"dst_minutes": minutes, "zh": zh, "en": en}


def calculate_bazi(birth_date: dt.date, birth_time: dt.time | None,
                   tz_name: str, gender: str, sect: int = 2,
                   fold: int | None = None, *, longitude: float | None = None) -> dict:
    """Calculate a normalized, language-neutral Bazi chart.

    Args:
        birth_date: local calendar date at the birthplace.
        birth_time: local clock time; None if unknown (hour pillar omitted,
            instant-based pillars shown for a neutral 12:00, and every other
            possibility disclosed in meta).
        tz_name: IANA time zone of the birthplace, e.g. "Asia/Shanghai".
        gender: "Male" or "Female" (luck-cycle direction).
        sect: late-Zi-hour school for the day boundary; 2 (default) keeps the
            23:00–24:00 day pillar on the same day, 1 rolls it to the next day.
            Any other value is rejected.
        fold: which occurrence of a clock time repeated when the clock was
            turned back: 0 first, 1 second. Ignored for unrepeated times.
        longitude: degrees east for optional apparent solar time, known hours only.

    Returns:
        A JSON-able dict: meta, day_master, pillars (hour may be None),
        day_void_branches, element_counts, luck (start + up to 8 da yun).
        meta["time_note_zh"/"time_note_en"] is "" when there is nothing to
        disclose; meta["ambiguous_pillars"] is True only when an unknown time
        leaves more than one possible year/month/day pillar.

    Raises:
        ValueError: invalid input, a clock time that never existed, or a
            repeated one without `fold`.
    """
    if gender not in ("Male", "Female"):
        raise ValueError(f"gender must be 'Male' or 'Female', got {gender!r}")
    if fold not in (None, 0, 1):
        raise ValueError(f"fold must be None, 0 or 1, got {fold!r}")
    if sect not in (1, 2):
        raise ValueError(f"sect must be 1 or 2, got {sect!r}")
    if birth_time is not None and birth_time.tzinfo is not None:
        raise ValueError("birth_time must be a plain local clock time; "
                         "give the zone as tz_name")
    if birth_date.year < _MIN_YEAR:
        raise ValueError(f"birth_date must be in {_MIN_YEAR} or later (Gregorian calendar)")

    if birth_time is not None:
        instant = _resolve_instant(birth_date, birth_time, tz_name, fold)
        if longitude is not None:
            clock, solar = apparent_clock(instant, longitude)
            chart = _build_chart(instant, tz_name, gender, sect, True, clock)
            shift = int((instant.dst() or dt.timedelta()).total_seconds() / 60)
            chart["meta"].update(solar=solar, dst_minutes=shift)
            zh = (f"日时柱按近似真太阳时 {solar['solar_time']} 排定，"
                  f"经度 {longitude:+.4f}°，相对当地钟面 {solar['correction_minutes']:+.2f} 分钟。"
                  "已按实际时区偏移换算，无需另扣夏令时。")
            en = (f"Day/hour use approximate apparent solar time {solar['solar_time']} "
                  f"at {longitude:+.4f}° longitude ({solar['correction_minutes']:+.2f} minutes from civil time). "
                  "The UTC offset already includes any daylight saving.")
            if solar["near_boundary"]:
                zh += "接近时辰或换日边界，请复核经度与出生时刻。"
                en += " Near a clock boundary. Check longitude and birth time."
            chart["meta"].update(time_note_zh=zh, time_note_en=en)
            return chart
        chart = _build_chart(instant, tz_name, gender, sect, hour_known=True)
        chart["meta"].update(_dst_meta(chart, instant, sect))
        return chart

    if longitude is not None:
        raise ValueError("真太阳时需要出生时刻 / Solar time requires a known birth time.")
    noon = _resolve_instant(birth_date, dt.time(12, 0), tz_name, fold or 0)
    chart = _build_chart(noon, tz_name, gender, sect, hour_known=False)
    segments = _time_candidates(birth_date, tz_name, gender, sect)
    chart["meta"].update(_unknown_time_meta([dict(summary) for summary, _ in segments]))
    chart["meta"]["month_command"]["possible"] = list(dict.fromkeys(
        v["meta"]["month_command"]["stem"] for _, variants in segments for v in variants
        if v["meta"]["month_command"]["status"] == "known"))
    dst = _unknown_time_dst(birth_date, tz_name, sect)
    chart["meta"]["dst_minutes"] = dst["dst_minutes"]
    chart["meta"]["time_note_zh"] += dst["zh"]
    chart["meta"]["time_note_en"] += dst["en"]
    return chart
