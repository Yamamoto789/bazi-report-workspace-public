"""One public conclusion per scope, preserving both underlying assessments."""
from bazi_schools import ZH

# A blocked prerequisite cannot be cleared by the other reader.
_HOLDS = {
    "jie_edge": ("出生時刻緊貼交節，須先核實月柱", "Verify the birth time near the solar term boundary"),
    "hour_unknown": ("須先確認出生時辰", "Verify the birth hour"),
    "time_approximate": ("須先確認出生時刻", "Verify the estimated birth time"),
    "multiple_charts": ("出生時刻對應多張命盤", "Resolve the possible birth charts"),
    "clock_edge": ("真太陽時接近時辰或換日邊界", "Check the solar time near the clock boundary"),
    "exceptional": ("須先核實外格", "Review the exceptional configuration first"),
    "guard": ("須先核實原局、外格或時刻", "Verify natal, exceptional or time prerequisites"),
    "outside_range": ("不在所列大運內", "Outside the listed cycles"),
    "withheld": ("原局取用前提未定", "Natal prerequisites remain open"),
    "adverse": ("候選可能加重本期失衡", "The candidate could worsen the period imbalance"),
    "open": ("兩法都未定方向", "Neither assessment has a direction"),
}
TIERS = {"agreed": "supported", "conditional": "provisional", "conflict": "contested", "deferred": "withheld"}


def conclude(ruling, period=None):
    """Combine an arbitration and its baseline, with no new scoring or votes."""
    natal = period is None
    base = ruling["engine"] if natal else period
    left, right = base["primary"], ruling["elements"]
    hold = ruling["reason"] if ruling["reason"] in _HOLDS else None
    if not hold and natal and base["tier"] == "withheld":
        hold = "withheld"
    if not hold and not natal and base["status"] == "withheld":
        hold = base["reason"]
    if (not hold and not natal and len(right) == 1 and (not left or left in right)
            and right[0] in (period["remedy"] or {}).get("adverse", [])):
        hold = "adverse"

    primary = None
    if hold or not (left or right):
        status, reason = "deferred", hold or "open"
    elif left and right and left not in right:
        status, reason = "conflict", "different"
    elif len(right) > 1:
        status, reason = "conflict", "multiple"
    elif not left or not right:
        status, reason = "conditional", "baseline_only" if left else "schools_only"
        primary = left or right[0]
    else:
        primary, reason = left, "same"
        strong = base["tier"] == "supported" if natal else (
            base["status"] == "retained" and ruling["natal"]["status"] == "preferred")
        status = "agreed" if strong and ruling["status"] == "preferred" else "conditional"
    result = dict(status=status, primary=primary, reason=reason, baseline=left, schools=list(right))
    result["summary"] = describe(result)
    return result


def describe(result, lang="中文"):
    zh = lang == "中文"
    reason, element = result["reason"], result["primary"]
    if result["status"] == "deferred":
        a, b = _HOLDS[reason]
        return f"暫緩，{a}，不指定用神" if zh else f"Deferred. {b}. No preferred element"
    if result["status"] == "conflict":
        if reason == "multiple":
            return "四法有多個候選，未分先後，不指定用神" if zh else "Multiple unranked candidates. No preferred element"
        return "兩法取向分歧，不指定用神" if zh else "Assessments disagree. No preferred element"
    if result["status"] == "agreed":
        return "兩法一致，首選" + ZH[element] if zh else "Agreement. First choice " + element
    why = {"same": ("兩法同向，前提待核", "Both agree subject to review"),
           "baseline_only": ("僅既有取用提出方向", "Only the original assessment proposes a direction"),
           "schools_only": ("僅四法提出方向", "Only the four-method assessment proposes a direction")}[reason]
    return (why[0] + "，條件性候選為" + ZH[element] if zh else
            f"{why[1]}. Conditional candidate {element}")


def comparison(result, lang="中文"):
    """Label raw positions explicitly, including a multi-element assessment."""
    left, right = result["baseline"], result["schools"]
    if lang == "中文":
        return f"取用依據 · 既有取用 {ZH.get(left,'未定')}，四法 {'、'.join(ZH[e] for e in right) or '未定'}"
    return f"Evidence · Original assessment {left or 'open'}, four methods {', '.join(right) or 'open'}"


def period_assessment(chart, core, segment):
    """Compute both readings once for the exact requested interval."""
    if segment is None:
        return dict(status="withheld", reason="outside_range", primary=None), None, None
    from bazi_period import analyze_period
    from bazi_period_schools import analyze_period_schools
    period = analyze_period(chart, core, *segment)
    methods = analyze_period_schools(chart, core, *segment, period=period)
    return period, methods, conclude(methods, period)


def period_summary(period, final, lang):
    from bazi_period import period_lines
    lines = period_lines(period, lang)
    if final is None:
        return lines
    return [describe(final, lang), *lines[1:2], comparison(final, lang), *lines[3:]]
