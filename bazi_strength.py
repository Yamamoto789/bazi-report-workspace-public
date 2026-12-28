"""Day-master strength: season, roots and the rest of the natal chart.

These screens are explicit review conventions, not measured probabilities.
The month is used once as the seasonal axis, never as an extra vote in
the outside tally. Hidden stems qualify roots, never extra visible slots.
"""
from __future__ import annotations

from bazi_engine import TEN_GOD_CATEGORY, TEN_GOD_EN
from bazi_structure import ROLES, ROLE_ZH, SEASON_EN, natal_structure

LABELS = {"strong": ("偏强", "strong"), "weak": ("偏弱", "light"),
          "balanced": ("中和", "balanced"), "review": ("待复核", "open")}
REASONS = {
    "pressure_outside": ("月令与司令相反，月外无本气根，另有得根克泄耗而无有力生扶", "Month and command disagree. Outside the month, no main root or effective aid offsets rooted pressure"),
    "aid_outside": ("月外本气有根，另有两处独立生扶，未见有力克泄耗透干", "A main root and two independently supported stems outside the month face no effective opposing stem"),
    "minor_pressure": ("失令，仅余非司令藏气根，克泄耗有根而生扶受限", "Out of season, only secondary roots remain against rooted pressure and insufficient support"),
    "root_and_aid": ("本气或司令根稳，生扶与克泄耗透干均有根", "An intact principal or commanding root and rooted aid offset rooted pressure"),
    "anchor_against_pressure": ("本气或司令根与有根克泄耗相持", "Principal or commanding roots counter rooted pressure"),
    "no_intact": ("没有未受冲且可用的根，保留分歧", "No viable unclashed root remains. Keep the conflict open"),
    "inconclusive": ("根与透干未形成独立佐证，仍待核", "Roots and exposed stems do not independently resolve the conflict"),
    "variable_season": ("月支与分日司令方向不同，旺衰依赖月令取法", "The month and its active phase give different strength readings"),
    "thin_support": ("明见生扶虽多，根气或透干助力不足，尚不足定强", "Visible support lacks effective roots or is constrained"),
    "root_relief": ("多支通根且得有力生扶，克泄耗未占明显优势", "Multiple viable roots and effective support offset the pressure"),
    "root_damage": ("根支均受冲或仅有远处微根，另见有力克泄耗", "All roots are fragile and effective pressure is present"),
    "rooted_aid": ("根气稳，生扶透干有力，分日司令也助身", "A firm root, effective stem support and a supporting phase coincide"),
    "several_roots": ("明见生扶少，但至少两支有根", "Sparse visible support but roots in at least two branches"),
    "no_root": ("明见生扶多，但地支无根", "Numerous supporting positions but no root"),
    "all_clashed": ("根支全部逢冲，生扶与克泄耗相争", "All root branches clash and the support signals are mixed"),
    "root_clash": ("唯一根支逢冲，需核实根力", "The sole root is in a clash. Check its effective support"),
    "one_sided": ("明见生扶全有或全无，须另核专旺或从势条件", "One-sided support. Review exceptional configurations"),
    "unknown_hour": ("时柱未知，仅展示已知三柱", "Hour unknown. Only known pillars are shown"),
    "multiple_charts": ("当天有不同候选盘，不能固定月令或日主", "Several charts are possible on this date"),
    "clock_edge": ("真太阳时接近时辰或换日边界", "Solar time is near a boundary"),
    "supported": ("月令生扶，有根且月支以外另见助力", "In season, rooted and supported outside the month branch"),
    "outside": ("有根且月支以外生扶集中", "Rooted with substantial support outside the month branch"),
    "sparse": ("月支之外生扶不足，克泄耗占多", "Control and expenditure dominate outside the month branch"),
    "mixed": ("生扶与克泄耗并见，未达偏强或偏弱条件", "Mixed signals meet neither directional screen"),
}


def _reassess(reason, roots, forces, outside, aid, drain, in_season, active):
    """Resolve only a conflict left by the first pass. Never add hidden votes."""
    if reason not in {"several_roots", "thin_support", "variable_season"}:
        return None
    # One root position can qualify several stems. Do not treat those stems
    # as independent if they all depend on the same branch.
    intact = [r for r in roots if not r["clashes"] and r["quality"] != "fragile"]
    primary = [r["role"] for r in intact if r["rank"] == 0 or r["commanding"]]
    minor = [r["role"] for r in intact if r["role"] not in primary]

    def backing(roles):
        paths = {}
        for role in roles:
            f = forces[role]
            if f["checked_by"] or any(abs(ROLES.index(role) - ROLES.index(other)) == 1
                                      for other in f["bound_by"]):
                continue
            positions = [r["role"] for r in f["roots"] if r["quality"] != "fragile"
                         and not (reason == "variable_season" and r["role"] == "month")]
            if positions:
                paths[role] = positions
        return paths

    help_paths, pressure_paths = backing(aid), backing(drain)

    def independent(paths):
        return len(paths) >= 2 and len({r for roles in paths.values() for r in roles}) >= 2

    secondary = dict(trigger=reason, status="review", rule="inconclusive",
                     primary=primary, secondary=minor, aid=help_paths, pressure=pressure_paths)
    if not intact:
        secondary["rule"] = "no_intact"
        return secondary
    firm = forces["day"]["effective"] == "firm"
    if reason == "variable_season":
        # Neither the month nor its command can decide their own disagreement.
        outside_anchor = any(r["role"] != "month" and r["rank"] == 0 for r in intact)
        if outside <= 2 and not outside_anchor and pressure_paths and not aid and not firm:
            secondary.update(status="weak", rule="pressure_outside")
        elif outside == 3 and outside_anchor and firm and independent(help_paths) and not drain:
            secondary.update(status="strong", rule="aid_outside")
        elif outside_anchor and firm and independent(pressure_paths) and not aid:
            secondary.update(status="balanced", rule="anchor_against_pressure")
    elif reason == "several_roots" and not in_season and active is not True:
        if not primary and pressure_paths and not aid:
            secondary.update(status="weak", rule="minor_pressure")
        elif not primary and not firm and independent(pressure_paths) and not help_paths:
            secondary.update(status="weak", rule="minor_pressure")
        elif primary and firm and outside == 2 and pressure_paths and help_paths:
            secondary.update(status="balanced", rule="root_and_aid")
        elif len(primary) >= 2 and firm and outside == 2 and pressure_paths and not aid:
            secondary.update(status="balanced", rule="anchor_against_pressure")
    elif reason == "thin_support" and len(primary) >= 2 and pressure_paths and not aid:
        secondary.update(status="balanced", rule="anchor_against_pressure")
    return secondary


def analyze_strength(chart: dict, structure=None) -> dict:
    data = structure if structure is not None else natal_structure(chart)
    support, pressure = [], []
    forces = data["forces"]
    for role in ROLES:
        pillar = chart["pillars"][role]
        if not pillar:
            continue
        for part in ("stem", "branch"):
            if part == "stem" and role == "day":
                continue
            god = (pillar if part == "stem" else pillar["hidden"][0])["ten_god"]
            path = TEN_GOD_CATEGORY[god]
            item = dict(role=role, part=part, glyph=pillar[part], god=god,
                        element=pillar[part + "_element"], path=path)
            if part == "stem":
                item["effective"] = forces[role]["effective"]
            (support if path in ("peers", "resource") else pressure).append(item)
    in_season = data["season"] in ("旺", "相")
    outside = sum((i["role"], i["part"]) != ("month", "branch") for i in support)
    roots = data["roots"]
    clashes = list(dict.fromkeys(rel for root in roots for rel in root["clashes"]))
    viable = [r for r in roots if r["quality"] in ("limited", "firm")]
    anchored = any(r["quality"] == "firm" for r in roots) or len(viable) >= 2
    command = data["command"]
    active = command.get("supports")
    # Qualify the visible stems already present in the six positions. Neither
    # roots nor command add extra positions to the outside tally.
    aid, drain = [[i["role"] for i in items if i.get("effective") in ("firm", "limited")]
                  for items in (support, pressure)]
    weak = outside == 0 or (not in_season and outside <= 2)
    strong = outside >= 5 or (in_season and outside >= 3)
    # At the two thresholds where season alone changes direction, require
    # independent rooted backing before following either side.
    disputed = active is not None and active != in_season and outside in (1, 2, 3)
    rooted_aid = (forces["day"]["effective"] == "firm" and bool(aid) and not drain
                  and active is True and outside == 3)
    if data["multiple_charts"]:
        verdict, reason = "review", "multiple_charts"
    elif data["unknown_hour"]:
        verdict, reason = "review", "unknown_hour"
    elif chart["meta"].get("solar", {}).get("near_boundary"):
        verdict, reason = "review", "clock_edge"
    elif strong and not roots:
        verdict, reason = "review", "no_root"
    elif not weak and len(roots) == 1 and clashes:
        verdict, reason = "review", "root_clash"
    elif not weak and not strong and len(roots) > 1 and all(r["clashes"] for r in roots):
        verdict, reason = "review", "all_clashed"
    elif rooted_aid:
        verdict, reason = "strong", "rooted_aid"
    elif disputed and not (outside <= 2 and not viable and drain and not aid):
        verdict, reason = "review", "variable_season"
    elif weak and len(roots) >= 2:
        if not viable and drain and not aid:
            verdict, reason = "weak", "root_damage"
        elif outside == 2 and anchored and aid and not drain:
            verdict, reason = "balanced", "root_relief"
        else:
            verdict, reason = "review", "several_roots"
    elif (strong or (anchored and outside >= 4)) and (
            not viable or (outside <= 4 and not aid and drain)):
        verdict, reason = "review", "thin_support"
    elif strong or (anchored and outside >= 4):
        verdict, reason = "strong", "supported" if in_season else "outside"
    elif weak and not (anchored and outside == 2):
        verdict, reason = "weak", "sparse"
    else:
        verdict, reason = "balanced", "mixed"
    second = _reassess(reason, roots, forces, outside, aid, drain, in_season, active)
    if second and second["status"] != "review":
        verdict, reason = second["status"], second["rule"]
    review = [reason] if verdict == "review" else []
    if not data["unknown_hour"] and (not support or not pressure):
        review.append("one_sided")
    return dict(status=verdict, reason=reason, second_pass=second, season=data["season"],
                month_branch=data["month_branch"], in_season=in_season,
                roots=roots, root_clashes=clashes, outside_support=outside,
                active_support=active, effective_aid=aid, effective_pressure=drain,
                root_level=forces["day"]["root_level"],
                support=support, pressure=pressure, review_reasons=review)


def strength_lines(result, lang):
    zh = lang == "中文"
    idx = 0 if zh else 1
    why = REASONS[result["reason"]][idx]
    if result["reason"] == "multiple_charts":
        return [why]

    def positions(items):
        if zh:
            return "、".join(ROLE_ZH[i["role"]] + ("干" if i["part"] == "stem" else "支")
                            + i["glyph"] + "·" + i["god"] for i in items) or "未见"
        return ", ".join(f"{i['role']} {i['part']} {i['glyph']} ({TEN_GOD_EN[i['god']]})"
                         for i in items) or "none"

    verdict = LABELS[result["status"]][idx]
    season = result["season"]
    lines = [f"旺衰初判 · {verdict}。{why}。月令{result['month_branch']}，日主为{season}。"
             if zh else f"Strength · {verdict}. {why}. Month {result['month_branch']}, {SEASON_EN[season]}.",
             ("生扶 · " if zh else "Support · ") + positions(result["support"]),
             ("克泄耗 · " if zh else "Control and expenditure · ") + positions(result["pressure"])]
    if result["reason"] != "unknown_hour":
        outside = result["outside_support"]
        lines.append(f"另看月支以外六处，生扶 {outside} 处。月支仅作月令判断。" if zh else
                     f"Support outside the month branch · {outside}/6. The month branch sets the season.")
    if second := result.get("second_pass"):
        def where(roles):
            return " / ".join(ROLE_ZH[r] if zh else r for r in roles) or "—"
        trigger = REASONS[second["trigger"]][idx]
        outcome = REASONS[second["rule"]][idx] if second["status"] == "review" else verdict
        lines.append(("旺衰复判 · " if zh else "Strength reassessment · ") + trigger + " → " + outcome)
        lines.append(" · ".join((label[idx] + " " + where(second[key])) for key, label in (
            ("primary", ("本气或司令根", "Main or commanding roots")), ("secondary", ("其余可用根", "Other viable roots")),
            ("aid", ("另核生扶干", "Supporting stems")), ("pressure", ("另核克泄耗干", "Opposing stems")))))
    if result["root_clashes"]:
        lines.append(("根支逢冲，保留原根待核 · " if zh else "Root clashes, roots retained · ")
                     + ", ".join(result["root_clashes"]))
    if "one_sided" in result["review_reasons"]:
        lines.append(REASONS["one_sided"][idx])
    return lines
