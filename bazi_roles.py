"""Conditional five-role maps. Never merge alternative useful elements."""
from bazi_engine import GENERATES, CONTROLS

ZH = dict(zip(GENERATES, "木火土金水"))
LABELS = {"useful": ("用神", "Useful"), "helpful": ("喜神", "Helpful"),
          "adverse": ("忌神", "Adverse"), "hostile": ("仇神", "Hostile"),
          "neutral": ("闲神", "Neutral")}
BEGETS = {v: k for k, v in GENERATES.items()}
CHECKS = {v: k for k, v in CONTROLS.items()}


def analyze_roles(yongshen):
    """One hypothesis per agreed candidate. No strengths or probabilities."""
    result = dict(status=yongshen["status"], scenarios=[], common={})
    if result["status"] != "candidate":
        return result
    for use in yongshen["elements"]:
        avoid = CHECKS[use]
        roles = dict(useful=use, helpful=BEGETS[use], adverse=avoid,
                     hostile=BEGETS[avoid], neutral=GENERATES[use])
        # A role in the cycle alone cannot settle a contrary seasonal signal.
        checks = [e for e in (roles["adverse"], roles["hostile"])
                  if e in yongshen["climate"] + yongshen["bridge"] + yongshen["pattern_support"]]
        result["scenarios"].append(dict(roles=roles, recheck=checks))
    for key in LABELS:
        values = {s["roles"][key] for s in result["scenarios"]}
        if len(values) == 1:
            result["common"][key] = values.pop()
    return result


def role_lines(result, lang):
    zh = lang == "中文"
    if not result["scenarios"]:
        return ["未通过严格取用条件，暂不分喜忌仇闲。" if zh else "Strict selection criteria are unmet. Roles are withheld."]
    lines = ["每个候选各列一案，按生用、克用、生忌推演。闲神仅表示此法未赋予其他角色。" if zh else
             "Each candidate is a separate hypothesis. Roles follow generation and control. Neutral is the remaining element."]
    for n, case in enumerate(result["scenarios"], 1):
        pairs = [LABELS[k][0] + ZH[v] if zh else f"{LABELS[k][1]} {v}"
                 for k, v in case["roles"].items()]
        lines.append((f"假设 {n} · " if zh else f"Scenario {n} · ") + " / ".join(pairs))
        if case["recheck"]:
            names = " / ".join(ZH[e] if zh else e for e in case["recheck"])
            lines.append(names + ("另有调候、通关或格局作用，不能据此避用。" if zh else
                                  " also has a seasonal, bridging or pattern role. Review before excluding it."))
    return lines
