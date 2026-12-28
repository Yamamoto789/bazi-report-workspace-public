"""Monthly command by elapsed time since the opening jie, in fixed UTC+8.

The first table in 三命通會 卷二 論人元司事 is one convention among several.
Use 戊 for both earth openings (艮土 and 坤土), consistent with 寅申 hidden
stems. Do not silently replace the table's storage or carry-over stems with
the chart's hidden stems. Last phase ends at the next jie, not day 30.
"""
import datetime as dt

METHOD = "sanming-v1"
# (stem, start offset in complete 24-hour days)
PHASES = {
    "寅": (("戊", 0), ("丙", 5), ("甲", 10)),
    "卯": (("甲", 0), ("乙", 7)),
    "辰": (("乙", 0), ("壬", 7), ("戊", 12)),
    "巳": (("戊", 0), ("庚", 7), ("丙", 12)),
    "午": (("丙", 0), ("丁", 7)),
    "未": (("丁", 0), ("甲", 7), ("己", 12)),
    "申": (("戊", 0), ("壬", 5), ("庚", 10)),
    "酉": (("庚", 0), ("辛", 7)),
    "戌": (("辛", 0), ("丙", 7), ("戊", 12)),
    "亥": (("戊", 0), ("甲", 5), ("壬", 10)),
    "子": (("壬", 0), ("癸", 7)),
    "丑": (("癸", 0), ("庚", 7), ("己", 12)),
}


def month_command(moment, ganzhi, jie, start, end):
    """All instants are naive UTC+8 and all intervals are half-open."""
    if not start <= moment < end:
        return dict(status="unavailable", stem=None, method=METHOD)
    phases = PHASES[ganzhi[1]]
    days = (moment - start).days
    index = max(i for i, (_, offset) in enumerate(phases) if offset <= days)
    stem, offset = phases[index]
    until = (start + dt.timedelta(days=phases[index + 1][1])
             if index + 1 < len(phases) else end)
    return dict(status="known", method=METHOD, month=ganzhi, jie=jie,
                jie_start=start.isoformat(), next_jie=end.isoformat(),
                elapsed_seconds=int((moment - start).total_seconds()),
                phase=index + 1, stem=stem,
                start=(start + dt.timedelta(days=offset)).isoformat(),
                end=until.isoformat())
