"""Deterministic Bazi (Four Pillars) calculation engine — Phase 2.

Calendar core (pillar strings, luck-cycle timing) is delegated to the
`lunar_python` library, which computes exact solar-term instants (Li Chun year
boundary, jie-qi month boundaries). All derived semantics — Ten Gods, hidden
stems, element mapping, void (Kong Wang) branches — are computed here from
small deterministic tables so they stay language-neutral, testable, and
independent of any single backend.

Time-zone handling (hybrid, astronomically correct):
  - Year and month pillars depend on absolute solar-term instants. The birth
    instant is converted to China Standard Time (lunar_python's reference
    frame) before comparison.
  - Day and hour pillars follow the local civil clock at the birthplace, so
    they are computed from the unconverted local date/time.
  - True solar time (needs birthplace longitude) is a future enhancement.

No LLM is involved anywhere in this module.
"""

from __future__ import annotations

import datetime as dt
from functools import lru_cache
from zoneinfo import ZoneInfo

from lunar_python import Solar

try:
    from importlib.metadata import version as _pkg_version

    _BACKEND = f"lunar_python {_pkg_version('lunar_python')}"
except Exception:  # pragma: no cover
    _BACKEND = "lunar_python"

ENGINE_VERSION = "0.1.0"
_CST = ZoneInfo("Asia/Shanghai")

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

_GENERATES = {"wood": "fire", "fire": "earth", "earth": "metal",
              "metal": "water", "water": "wood"}
_CONTROLS = {"wood": "earth", "earth": "water", "water": "fire",
             "fire": "metal", "metal": "wood"}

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
    if _GENERATES[de] == oe:
        return "食神" if same_polarity else "伤官"
    if _GENERATES[oe] == de:
        return "偏印" if same_polarity else "正印"
    if _CONTROLS[de] == oe:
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
    inv_gen = {v: k for k, v in _GENERATES.items()}
    inv_ctl = {v: k for k, v in _CONTROLS.items()}
    return {
        season: "旺",
        _GENERATES[season]: "相",
        inv_gen[season]: "休",
        inv_ctl[season]: "囚",
        _CONTROLS[season]: "死",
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


def _eight_char(moment: dt.datetime, sect: int):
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


@lru_cache(maxsize=512)
def _jie_date(year: int, name: str) -> dt.date:
    """Solar date of the named 节 in `year` (from the calendar backend)."""
    v = Solar.fromYmd(year, 6, 1).getLunar().getJieQiTable().get(name)
    if v is None:  # pragma: no cover — every 节 is present in the table
        raise ValueError(f"solar term {name!r} not found for {year}")
    return dt.date(v.getYear(), v.getMonth(), v.getDay())


def _month_start_end(year: int, i: int) -> tuple[dt.date, dt.date]:
    """[start, end) solar dates of the i-th 流月 (0=寅月) of 流年 `year`."""
    start = _jie_date(year if i < 11 else year + 1, _JIE_ORDER[i])
    if i < 11:
        end = _jie_date(year if i < 10 else year + 1, _JIE_ORDER[i + 1])
    else:  # 丑月 ends at the next 立春
        end = _jie_date(year + 1, "立春")
    return start, end


@lru_cache(maxsize=256)
def liu_yue(year: int, day_stem: str) -> tuple:
    """The twelve 流月 (monthly pillars) of 流年 `year`, 寅月 first.

    Ganzhi via 五虎遁 (甲己之年丙作首 …); each entry also carries the opening
    节 name and its solar date. Returned as a tuple for lru_cache; each item is
    a dict shaped like a luck column (ganzhi/stem/branch/elements/ten_god).
    """
    year_stem = (year - 4) % 10
    base = (2 + 2 * (year_stem % 5)) % 10  # stem of 寅月
    out = []
    for i in range(12):
        gz = GAN[(base + i) % 10] + ZHI[(2 + i) % 12]
        start, _ = _month_start_end(year, i)
        out.append({
            "index": i,
            "jie": _JIE_ORDER[i],
            "start": start.isoformat(),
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

    Day pillars come from the calendar backend (computed at local noon so the
    late-Zi-hour convention never affects the date). Each item is a luck-column
    dict plus the solar date and a short M.D label.
    """
    start, end = _month_start_end(year, month_index)
    out = []
    d = start
    while d < end:
        ec = Solar.fromYmdHms(d.year, d.month, d.day, 12, 0, 0
                              ).getLunar().getEightChar()
        gz = ec.getDay()
        out.append({
            "date": d.isoformat(),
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


def calculate_bazi(birth_date: dt.date, birth_time: dt.time | None,
                   tz_name: str, gender: str, sect: int = 2) -> dict:
    """Calculate a normalized, language-neutral Bazi chart.

    Args:
        birth_date: local calendar date at the birthplace.
        birth_time: local clock time; None if unknown (hour pillar omitted and
            instant-based pillars are computed with a neutral 12:00).
        tz_name: IANA time zone of the birthplace, e.g. "Asia/Shanghai".
        gender: "Male" or "Female" (luck-cycle direction).
        sect: late-Zi-hour school for the day boundary; 2 (default) keeps the
            23:00–24:00 day pillar on the same day, 1 rolls it to the next day.

    Returns:
        A JSON-able dict: meta, day_master, pillars (hour may be None),
        day_void_branches, element_counts, luck (start + up to 8 da yun).
    """
    if gender not in ("Male", "Female"):
        raise ValueError(f"gender must be 'Male' or 'Female', got {gender!r}")
    try:
        tz = ZoneInfo(tz_name)
    except Exception as exc:
        raise ValueError(f"Unknown IANA time zone: {tz_name!r}") from exc

    approximate = birth_time is None
    local_naive = dt.datetime.combine(birth_date, birth_time or dt.time(12, 0))
    beijing = local_naive.replace(tzinfo=tz).astimezone(_CST)

    ec_term = _eight_char(beijing.replace(tzinfo=None), sect)   # year + month + luck
    ec_local = _eight_char(local_naive, sect)                   # day + hour

    year_gz, month_gz = ec_term.getYear(), ec_term.getMonth()
    day_gz = ec_local.getDay()
    hour_gz = None if approximate else ec_local.getTime()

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

    year_is_yang = GAN.index(year_gz[0]) % 2 == 0
    forward = year_is_yang == (gender == "Male")

    birth_year = local_naive.year

    def _liu_nian(start_year: int) -> list[dict]:
        """Ten annual pillars covering one luck cycle (age = 虚岁)."""
        years = []
        for y in range(start_year, start_year + 10):
            gz = GAN[(y - 4) % 10] + ZHI[(y - 4) % 12]  # 甲子 = 1984
            years.append({
                "year": y,
                "age": y - birth_year + 1,
                "ganzhi": gz,
                "stem": gz[0],
                "branch": gz[1],
                "stem_element": STEM_ELEMENT[gz[0]],
                "branch_element": BRANCH_ELEMENT[gz[1]],
                "ten_god": ten_god(day_stem, gz[0]),
            })
        return years

    yun = ec_term.getYun(1 if gender == "Male" else 0)
    da_yun = []
    for cycle in yun.getDaYun():
        gz = cycle.getGanZhi()
        if not gz:
            continue  # the pre-luck period between birth and the start date
        da_yun.append({
            "ganzhi": gz,
            "stem": gz[0],
            "branch": gz[1],
            "stem_element": STEM_ELEMENT[gz[0]],
            "branch_element": BRANCH_ELEMENT[gz[1]],
            "ten_god": ten_god(day_stem, gz[0]),
            "start_age": cycle.getStartAge(),
            "start_year": cycle.getStartYear(),
            "liu_nian": _liu_nian(cycle.getStartYear()),
        })
        if len(da_yun) == 8:
            break

    natal_gz = {"year": year_gz, "month": month_gz, "day": day_gz, "hour": hour_gz}
    stars = shensha(natal_gz, day_stem)
    for role, p in pillars.items():
        if p is not None:
            p["shensha"] = stars[role]
    natal_stems = [gz[0] for gz in natal_gz.values() if gz]
    natal_branches = [gz[1] for gz in natal_gz.values() if gz]

    # Birth solar term (节): the 节 in force at the birth instant, with how
    # long after it the birth fell — mirrors the reference app's "出生于大雪…后".
    bj = beijing.replace(tzinfo=None)
    _pj = Solar.fromYmdHms(bj.year, bj.month, bj.day, bj.hour, bj.minute,
                           bj.second).getLunar().getPrevJieQi(True)
    _ps = _pj.getSolar()
    _term_dt = dt.datetime(_ps.getYear(), _ps.getMonth(), _ps.getDay(),
                           _ps.getHour(), _ps.getMinute())
    _elapsed = bj - _term_dt
    birth_term = {
        "name": _pj.getName(),
        "datetime": _term_dt.strftime("%Y-%m-%d %H:%M"),
        "days_after": _elapsed.days,
        "hours_after": _elapsed.seconds // 3600,
    }

    return {
        "meta": {
            "engine": f"bazi_engine {ENGINE_VERSION}",
            "backend": _BACKEND,
            "sect": sect,
            "tz": tz_name,
            "gender": gender,
            "local_time": local_naive.strftime("%Y-%m-%d %H:%M"),
            "beijing_time": beijing.strftime("%Y-%m-%d %H:%M"),
            "approximate_time": approximate,
            "birth_term": birth_term,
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
        "luck": {
            "direction": "forward" if forward else "reverse",
            "start_solar_date": yun.getStartSolar().toYmd(),
            "start_elapsed": {
                "years": yun.getStartYear(),
                "months": yun.getStartMonth(),
                "days": yun.getStartDay(),
            },
            "da_yun": da_yun,
        },
    }
