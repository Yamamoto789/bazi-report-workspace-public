"""Conservative, on-device comparison of rule propositions and original source spans.

This is a small auditable grammar, not general textual entailment. A book can
support the method without saying anything about the current natal chart.
"""
from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass, replace
from itertools import groupby

import knowledge_base as kb
from bazi_agent import ZH
from bazi_strength import analyze_strength
from classical_reasoning import interpret, readings, proposition
from rule_graph import add_rule, direction_claim, extract_relations, finish
from private_library import home, passages

LABEL = {"supports": "支持", "opposes": "相反", "mixed": "正反並見",
         "insufficient": "證據不足", "unresolved": "條件待核", "analogy": "僅日月相似"}
# Only affirmative, bounded assertions. A word appearing in a title is not evidence.
METHODS = {
    "day": ("取日干作為日主", r"(?:以日(?:干)?为主|日干为主)", r"不以日(?:干)?为主"),
    "season": ("旺衰不能只憑得令決定",
               r"(?:得[时令](?:不一定|未必|不必|不)旺|失[时令](?:不一定|未必|不必|不)弱|不可(?:专|独|只)凭月令)",
               r"(?:得[时令](?:必|即为)旺|失[时令](?:必|即为)弱)"),
    "month": ("取格時先查月令",
              r"(?:取格(?:专|先|须|必)?(?:凭|看|以|求于)月令|格局(?:专|先|须|必)?(?:凭|看|以|求于)月令|以月令取格)",
              r"(?:取格|格局)(?:不看|不取|不凭|无关)月令"),
    "selection": ("取用時要考察月令",
                  r"用神(?:专|先|须|必)?(?:求于|取于|凭|看|在)月令",
                  r"用神(?:不看|不必看|不取于|不凭|无关)月令"),
    "combination": ("相合不保證成化",
                    r"(?:合而不化|合而未化|虽合不化|合未必化)", r"(?:有合必化|凡合必化)"),
    "climate": ("取用須考察寒暖燥濕", r"(?:取用|用神|论命)(?:先看|须察|须看|须兼顾|当审)(?:寒暖燥湿|调候)",
                r"(?:取用|用神|论命)(?:不必看|无须看|不看)(?:寒暖燥湿|调候)"),
    "balance": ("失衡時要檢查制化救應", r"(?:有病须药|以药治病)",
                r"(?:有病不须药|有病无须药)"),
}


@dataclass(frozen=True)
class Claim:
    code: str
    label: str
    scope: str
    positive: str
    negative: str
    exact: str = ""


def claims(chart, turn):
    tools = set(turn["tools"])
    if "schools" in tools:
        tools.update(("strength", "pattern", "yongshen", "remedy", "climate"))
    state = turn["state"]
    dm = chart["day_master"]["stem"]
    month = chart["pillars"]["month"]["branch"]
    stem = dm + ZH[chart["day_master"]["element"]]
    # A generic rule on the same month or element cannot establish a chart conclusion.
    scope = rf"^(?:{dm}|{stem})(?:日主?|日干|日元)?生(?:于)?{month}月[，、,:：]?"
    rows = []
    pillars = "、?".join(p["ganzhi"] for p in chart["pillars"].values() if p)
    exact = (rf"^(?:四柱|命造|此造)?[：:]?{pillars}[，,:：]" if all(chart["pillars"].values()) else "(?!)")
    primary = ZH.get(state.get("primary"))
    if primary and "yongshen" in tools:
        grade = "條件性候選" if state.get("tier") == "provisional" else "首選"
        rows.append(Claim("primary", f"本盤原局{grade}{primary}", "個案",
                          rf"(?:{scope}|{exact})(?:(?:首选|用神为|用神取|首取){primary}|(?:取|以){primary}为用神)$",
                          rf"(?:{scope}|{exact})(?:不宜用|忌用|忌|不喜|不宜|不可用){primary}$", exact))
    if "strength" in tools and state.get("strength") in ("strong", "weak"):
        strong = state["strength"] == "strong"
        rows.append(Claim("strength", "本盤日主" + ("偏強" if strong else "偏弱"), "個案",
                          rf"(?:{scope}|{exact})" + (r"身(?:强|旺)$" if strong else r"身弱$"),
                          rf"(?:{scope}|{exact})" + (r"身弱$" if strong else r"身(?:强|旺)$"), exact))
    codes = [c for tool,c in [("strength","season"),("pattern","month"),("yongshen","selection"),
                              ("transform","combination"),("climate","climate"),("remedy","balance")] if tool in tools]
    for code in [*codes, "day"]:
        label, yes, no = METHODS[code]
        rows.append(Claim(code, label, "通則", yes, no))
    return rows


def compare(claim, text):
    """An isolated text has no chart facts to satisfy conditional premises."""
    return [hit for frame in readings(text)
            if (hit := interpret(claim, frame, None, {})) and hit["status"] != "unresolved"]


def _verified_chapters(library, book, rejected):
    """Rebuild chunk boundaries to catch edits including adjacent exceptions."""
    configs = {c.title:replace(c,path=home()/"reference"/c.path.relative_to(kb._REF)) for c in kb.BOOKS}
    for name in dict.fromkeys(d["book"] for d in library.docs if not book or book == d["book"]):
        cfg = configs.get(name)
        old = [d for d in library.docs if d["book"] == name]
        live = []
        try:
            if cfg and not cfg.path.is_symlink() and cfg.path.resolve().is_relative_to(home().resolve()):
                live = list(passages(cfg, verify=True))
        except (OSError, UnicodeError):
            pass
        keys = ("id", "book", "edition", "title", "line", "end", "text", "school", "source")
        if len(old) != len(live) or any(a[k] != b[k] for a,b in zip(old, live) for k in keys):
            rejected.update(d["id"] for d in old)
            continue
        for _, docs in groupby(live, key=lambda d:d["section"]):
            yield list(docs)


def _chapter_frames(docs):
    text = "\n".join(d["text"] for d in docs)
    lines = [(n, d["id"]) for d in docs for n in d["numbers"]]
    starts = [0] + [m.end() for m in re.finditer("\n", text)]
    for frame in readings(text):
        first = bisect_right(starts, frame.offset)-1
        last = bisect_right(starts, frame.offset+len(frame.quote)-1)-1
        ids = list(dict.fromkeys(i for _,i in lines[first:last+1]))
        yield frame, dict(line=lines[first][0], end=lines[last][0], id=ids[0], ids=ids,
                          book=docs[0]["book"], title=docs[0]["title"], edition=docs[0]["edition"])


def review(chart, turn, library, book=None, *, graph=None):
    """Scan all verified chapters, independent of retrieval rank and book order."""
    checks = claims(chart, turn)
    rejected = set()
    for row in turn["citations"]:
        doc = library.by_id.get(row["id"])
        if (not doc or (book and doc["book"] != book) or row["excerpt"] not in doc["text"]
                or any(row[k] != doc[k] for k in ("book","line","title","school"))):
            rejected.add(row["id"])
    strength = analyze_strength(chart)
    facts = dict(turn["state"], in_season=strength.get("in_season"),
                 rooted=bool(strength["roots"]) if "roots" in strength else None)
    results = {c.code:{} for c in checks}
    methods = [Claim(k, label, "通則", yes, no) for k,(label,yes,no) in METHODS.items()]
    personal = [c for c in checks if c.scope == "個案"]
    for docs in _verified_chapters(library, book, rejected):
        for frame, provenance in _chapter_frames(docs):
            if graph is not None:
                extract_relations(graph, frame, provenance)
            for claim in personal:
                hit = interpret(claim, frame, chart, facts)
                if hit:
                    hit.pop("offset")
                    results[claim.code].setdefault(hit["status"], dict(**hit, **provenance))
            candidates = [(c, frame) for c in methods if c.code in results or graph is not None]
            if graph is not None and (extra := direction_claim(frame, Claim)):
                candidates.append(extra)
            for claim, statement in candidates:
                parsed = proposition(claim, statement)
                if not parsed:
                    continue
                if graph is not None:
                    add_rule(graph, claim, statement, provenance, chart, facts, parsed)
                if claim.code in results:
                    hit = interpret(claim, statement, chart, facts, parsed=parsed)
                    hit.pop("offset")
                    results[claim.code].setdefault(hit["status"], dict(**hit, **provenance))
    if graph is not None:
        finish(graph)
    reports = []
    for claim in checks:
        found = results[claim.code]
        decisive = set(found) & {"supports", "opposes"}
        status = "mixed" if len(decisive)>1 else next(iter(decisive), "insufficient")
        reports.append(dict(code=claim.code, claim=claim.label, scope=claim.scope,
                            status=status, evidence=list(found.values())))
    return reports, rejected
