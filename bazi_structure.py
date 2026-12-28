"""Natal evidence shared by the rule engine, chart and report.

All positions are natal. A stem exposed on the year/month/hour is recorded
once per position. A root is recorded once per branch, even if the same
branch occurs in multiple pillars. No automatic transformation is applied.
"""
from __future__ import annotations

from bazi_engine import TEN_GOD_EN, prosperity
from bazi_forces import ROLES, command_evidence, stem_forces

ROLE_ZH = dict(zip(ROLES, "年月日时"))
SEASON_EN = {"旺": "in command", "相": "supported", "休": "resting",
             "囚": "constrained", "死": "at low ebb"}
PATTERNS = {"食神", "伤官", "正财", "偏财", "正官", "七杀", "正印", "偏印"}


def hidden_positions(chart):
    """Expose locations separately for lightweight cross-hour comparisons."""
    pillars = chart["pillars"]
    visible = [r for r in ROLES if r != "day" and pillars[r]]
    hidden = []
    for role in ROLES:
        p = pillars[role]
        if not p:
            continue
        for rank, h in enumerate(p["hidden"]):
            exposures = [r for r in visible if pillars[r]["stem"] == h["stem"]]
            hidden.append({**h, "role": role, "branch": p["branch"], "rank": rank,
                           "exposed_at": exposures})
    return hidden


def natal_structure(chart: dict) -> dict:
    """Trace month qi, roots, visible support and matching hidden stems.

    Use the full hidden-stem set for roots. Keep branch main qi and the
    secondary stems distinct. The day stem is the reference for ten gods,
    never its own additional exposure or supporting position.
    """
    pillars = chart["pillars"]
    month = pillars["month"]
    day_element = pillars["day"]["stem_element"]
    hidden = hidden_positions(chart)
    support = [{"role": r, "stem": p["stem"], "ten_god": p["ten_god"]}
               for r in ROLES if r != "day" and (p := pillars[r])
               and p["ten_god"] in ("比肩", "劫财", "偏印", "正印")]

    month_qi = [item for item in hidden if item["role"] == "month"]
    # Keep the principal qi available alongside exposed secondary qi.
    # Pattern evaluation adds special months and weighs these possibilities.
    main = month_qi[0]
    candidates = [item for item in month_qi if item["ten_god"] in PATTERNS
                  and (item["rank"] == 0 or item["exposed_at"])]
    if (not pillars["hour"] or chart["meta"].get("ambiguous_pillars")
            or chart["meta"].get("solar", {}).get("near_boundary")):
        candidates = []
    basis = ("mixed" if len(candidates) > 1 and not main["exposed_at"] and main in candidates
             else "exposed" if any(i["exposed_at"] for i in candidates) else "main_qi")
    season = prosperity(month["branch"])[day_element]
    command = command_evidence(chart, month_qi)
    forces = stem_forces(pillars, hidden, command)
    return {
        "month_branch": month["branch"], "season": season,
        "month_qi": month_qi, "roots": forces["day"]["roots"], "stem_support": support,
        "command": command, "forces": forces,
        "hidden": hidden, "candidates": candidates,
        "candidate_basis": basis,
        "peer_month": month_qi[0]["ten_god"] in ("比肩", "劫财"),
        "unknown_hour": pillars["hour"] is None,
        "multiple_charts": bool(chart["meta"].get("ambiguous_pillars")),
    }


_LEVEL_ZH = {"firm": "稳", "limited": "有限", "fragile": "微弱", "none": "无根"}


def _command_line(command, zh):
    label = "分日司令 · " if zh else "Monthly command · "
    if command["status"] == "unknown":
        possible = " / ".join(command["possible"])
        text = ("时刻未定，当日可见" if zh else "Time unknown. Possible stems for this date · ")
        return label + (text + possible if possible else ("待核" if zh else "pending"))
    if command["status"] != "known":
        return label + ("缺少匹配的交节资料" if zh else "Matching solar-term data unavailable")
    stem, jie = command["stem"], command["jie"]
    days, rest = divmod(command["elapsed_seconds"], 86400)
    hours, rest = divmod(rest, 3600)
    age = f"{days}d {hours:02d}:{rest // 60:02d}:{rest % 60:02d}"
    window = " – ".join(command[k].replace("T", " ") for k in ("start", "end"))
    if zh:
        note = "" if command["in_hidden"] else "。司令不在月支藏干中，不另增根"
        direction = "生扶" if command["supports"] else "克泄耗"
        return (f"{label}{jie}后{days}天{hours}时{rest // 60}分{rest % 60}秒，{stem}（{command['god']}）司令，"
                f"属{direction}{note}。本段 {window} UTC+8。")
    note = "" if command["in_hidden"] else " Outside the month’s hidden stems. No root added."
    direction = "support" if command["supports"] else "control or expenditure"
    return (f"{label}{age} after {jie}. {stem} ({TEN_GOD_EN[command['god']]}) gives {direction}."
            f"{note} Phase {window} UTC+8.")


def _force_lines(forces, zh):
    """Name the roots and constraints behind each visible stem's effective level."""
    def role(r):
        return ROLE_ZH[r] + "干" if zh else r + " stem"

    def level(key):
        return _LEVEL_ZH[key] if zh else key

    join = ("、" if zh else ", ").join
    for r, force in forces.items():
        roots = []
        for h in force["roots"]:
            at = (ROLE_ZH[h["role"]] + "支" if zh else h["role"] + " ") + h["branch"] + h["stem"]
            flags = [level(h["quality"])]
            if h["commanding"]:
                flags.append("司令" if zh else "in command")
            if h["distance"] > 1:
                flags.append("远" if zh else "distant")
            flags.extend(h["clashes"] + h["combinations"])
            roots.append(at + "(" + join(flags) + ")")
        parts = [join(roots) or ("未见根" if zh else "no root")]
        for key, title in (("bound_by", "合配" if zh else "paired with "),
                           ("checked_by", "受制于" if zh else "checked by "),
                           ("indirect_checks", "远克或弱克" if zh else "distant or weak control from ")):
            if force[key]:
                parts.append(title + join(map(role, force[key])))
        parts.append(("作用" if zh else "effective level ") + level(force["effective"]))
        yield role(r) + " " + force["stem"] + " · " + join(parts)


def structure_lines(data: dict, lang: str, *, include_patterns=True) -> list[str]:
    """Concise bilingual audit trail. No single pattern for ambiguous charts."""
    zh = lang == "中文"
    command = _command_line(data["command"], zh)
    if data["multiple_charts"]:
        return [command, "候选命盘不同，暂不取格或判定全局通根。" if zh else
                "Multiple charts are possible. Roots and pattern require a confirmed time."]

    def role(key):
        return ROLE_ZH[key] if zh else key

    def qi(item):
        rank = ("本气" if zh else "main") if not item["rank"] else ("藏气" if zh else "secondary")
        god = item["ten_god"] if zh else TEN_GOD_EN[item["ten_god"]]
        label = f"{item['stem']}（{rank}·{god}）" if zh else f"{item['stem']} ({rank}, {god})"
        if item["exposed_at"]:
            at = join([role(r) for r in item["exposed_at"]])
            return label + ("透于" + at + "干" if zh else " visible on " + at)
        return label + ("未透" if zh else " unexposed")

    join = ("、" if zh else ", ").join
    root_text = []
    for r in data["roots"]:
        rank = ("本气" if zh else "main") if not r["rank"] else ("藏气" if zh else "secondary")
        kind = ("同干" if zh else "same stem") if r["exact"] else ("同五行" if zh else "same element")
        root_text.append(f"{role(r['role'])}支{r['branch']}藏{r['stem']}（{rank}·{kind}）" if zh else
                         f"{role(r['role'])} {r['branch']} contains {r['stem']} ({rank}, {kind})")
    none = "已知柱中未见" if zh else "none in known pillars"
    roots = join(root_text) or none
    aid = join([f"{role(a['role'])}干{a['stem']}·{a['ten_god']}" if zh else
                f"{role(a['role'])} {a['stem']} ({TEN_GOD_EN[a['ten_god']]})"
                for a in data["stem_support"]]) or none
    details = join([qi(h) for h in data["month_qi"]])
    month, state = data["month_branch"], data["season"]
    if zh:
        lines = [f"月令与透干 · {month}月，日主处于{state}。{details}。",
                 f"日主通根 · {roots}。", f"天干生扶 · {aid}。"]
    else:
        lines = [f"Month and exposure · {month}, day master {SEASON_EN[state]}. {details}.",
                 f"Day-master roots · {roots}.", f"Visible support · {aid}."]
    lines.insert(1, command)
    lines.append("各干根气与制化 · 合只记配对，邻合或有根邻干克制降一级。" if zh else
                 "Root and stem checks · Adjacent binding or rooted control lowers the effective level once.")
    lines.extend(_force_lines(data["forces"], zh))
    if not include_patterns:
        return lines
    if data["unknown_hour"]:
        lines.append("时柱未知，仅列已知三柱，暂不取格。" if zh else
                     "Hour unknown. Only three pillars are shown. Pattern withheld.")
        return lines
    candidates = join([c["ten_god"] + "格" if zh else TEN_GOD_EN[c["ten_god"]]
                       for c in data["candidates"]])
    if candidates:
        basis = (("月令透干" if zh else "exposed month stems")
                 if data["candidate_basis"] == "exposed" else
                 ("月令本气未透" if zh else "unexposed principal qi"))
        if data["candidate_basis"] == "mixed":
            basis = "本气未透，另有藏气透出" if zh else "unexposed main qi and exposed secondary qi"
        lines.append(f"格局候选 · {candidates}（{basis}），仍须复核会合与制化。" if zh else
                     f"Pattern candidates · {candidates} ({basis}). Review interactions before deciding.")
    if data["peer_month"]:
        lines.append("月支本气为比劫，另核禄刃等条件，不自动定格。" if zh else
                     "Peer month. Check special configurations separately before assigning a pattern.")
    return lines
