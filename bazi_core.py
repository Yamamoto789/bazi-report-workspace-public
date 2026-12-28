"""Stateless natal assessment, independent of Streamlit, dates and report format."""
from bazi_engine import time_variants
from bazi_climate import analyze_climate, climate_lines
from bazi_exceptional import analyze_exceptional, exceptional_lines
from bazi_flow import analyze_flow, flow_lines
from bazi_transform import analyze_transform, transform_lines
from bazi_interactions import natal_flow
from bazi_remedy import remedy_lines
from bazi_peer import analyze_peer, peer_lines
from bazi_roles import analyze_roles, role_lines
from bazi_structure import natal_structure, structure_lines
from bazi_strength import LABELS, analyze_strength, strength_lines
from bazi_pattern import analyze_pattern, pattern_lines
from bazi_yongshen import analyze_yongshen, yongshen_lines


def analyze_core(chart: dict) -> dict:
    """Compute each stage once. Keep method-specific evidence for inspection."""
    structure = natal_structure(chart)
    strength = analyze_strength(chart, structure)
    pattern = analyze_pattern(chart, structure)
    if structure["unknown_hour"]:
        # Distinct outcomes, never probabilities. The hour samples have unequal durations.
        variants = time_variants(chart)
        strength["possible"] = sorted({analyze_strength(v)["status"] for v in variants})
    climate = analyze_climate(chart, structure)
    peer = analyze_peer(chart, structure, strength, pattern)
    exceptional = analyze_exceptional(chart, structure, strength)
    transform = analyze_transform(chart, structure)
    flow = natal_flow(analyze_flow(chart, structure), transform)
    useful = analyze_yongshen(chart, strength, pattern, climate=climate, peer=peer,
                              exceptional=exceptional, structure=structure, flow=flow)
    return dict(structure=structure, transform=transform, flow=flow, strength=strength, pattern=pattern, yongshen=useful,
                climate=climate, peer=peer, exceptional=exceptional, roles=analyze_roles(useful))


def core_sections(core, lang):
    """Same evidence in the practitioner panel and internal reports."""
    zh = lang == "中文"
    strength = core["strength"]
    lines = strength_lines(strength, lang)
    if strength.get("possible"):
        labels = [LABELS[k][0 if zh else 1] for k in strength["possible"]]
        lines.append(("候选时辰下的初判 · " if zh else "Possible readings across hours · ")
                     + ("、" if zh else ", ").join(labels))
    lines.extend(structure_lines(core["structure"], lang, include_patterns=False))
    sections = [
        ("旺衰依据" if zh else "Strength evidence", lines),
        ("格局与成破" if zh else "Pattern checks", pattern_lines(core["pattern"], lang)),
    ]
    peer = peer_lines(core["peer"], lang)
    exceptional = exceptional_lines(core["exceptional"], lang)
    if peer and core["peer"]["god"]:
        sections.append(("禄刃与月劫" if zh else "Peer months", peer))
    if exceptional:
        sections.append(("外格核查" if zh else "Exceptional configurations", exceptional))
    selection = yongshen_lines(core["yongshen"], lang)
    roles = role_lines(core["roles"], lang)
    if final := core.get("conclusion"):
        from bazi_conclusion import comparison
        selection[0] = comparison(final, lang)
        if final["status"] != "agreed":
            roles = ["取用尚未确定，暂不推定喜忌。" if zh else
                     "Element roles are deferred until the selection is settled."]
    return sections + [
        ("寒暖与燥湿" if zh else "Seasonal checks", climate_lines(core["climate"], lang)),
        ("干支合化" if zh else "Combination review", transform_lines(core["transform"], lang)),
        ("五行流通" if zh else "Elemental flow", flow_lines(core["flow"], lang)),
        ("病药取用" if zh else "Imbalance and remedies", remedy_lines(core["yongshen"]["remedy"], lang)),
        ("用神取舍依据（既有取用）" if zh else "Element selection evidence (original assessment)", selection),
        ("五行喜忌（条件分析）" if zh else "Conditional element roles", roles),
    ]
