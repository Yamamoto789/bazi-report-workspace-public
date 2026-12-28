"""Conservative, on-device comparison of rule propositions and original source spans.

This is a small auditable grammar, not general textual entailment. A book can
support the method without saying anything about the current natal chart.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import re

import knowledge_base as kb
from bazi_agent import ZH
from private_library import home, normalize

LABEL = {"supports": "支持", "opposes": "相反", "mixed": "正反並見",
         "insufficient": "證據不足", "analogy": "僅日月相似"}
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
    "balance": ("失衡時要檢查制化救應", r"(?:有病须药|以药治病)",
                r"(?:有病不须药|有病无须药)"),
}
CONDITIONAL = re.compile(r"若|倘|或|设使|假如|除非|反之|然而|未必然|岂|何以|何谓|云何|不可谓|莫谓|非谓|譬如|例如|但凡|惟有")
NEGATED = re.compile(r"(?:不|非|莫|未|忌|无|勿|难|不宜|不必|不能|不须|未尝|不当|并非|不应|不可|未可)$")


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
    state = turn["state"]
    dm = chart["day_master"]["stem"]
    month = chart["pillars"]["month"]["branch"]
    stem = dm + ZH[chart["day_master"]["element"]]
    # A generic rule on the same month or element cannot establish a chart conclusion.
    scope = rf"^(?:{dm}|{stem})(?:日主?|日干|日元)?生(?:于)?{month}月[，、,:：]?"
    rows = []
    pillars = "、?".join(p["ganzhi"] for p in chart["pillars"].values() if p)
    exact = (rf"^(?:四柱|命造)?[：:]?{pillars}[，,:：]" if all(chart["pillars"].values()) else "(?!)")
    primary = ZH.get(state.get("primary"))
    if primary and "yongshen" in tools:
        rows.append(Claim("primary", f"本盤原局首選{primary}", "個案",
                          rf"(?:{scope}|{exact})(?:(?:首选|用神为|用神取|首取){primary}|(?:取|以){primary}为用神)$",
                          rf"(?:{scope}|{exact})(?:不宜用|忌用|忌|不喜|不宜|不可用){primary}$", exact))
    if "strength" in tools and state.get("strength") in ("strong", "weak"):
        strong = state["strength"] == "strong"
        rows.append(Claim("strength", "本盤日主" + ("偏強" if strong else "偏弱"), "個案",
                          rf"(?:{scope}|{exact})" + (r"身(?:强|旺)$" if strong else r"身弱$"),
                          rf"(?:{scope}|{exact})" + (r"身弱$" if strong else r"身(?:强|旺)$"), exact))
    codes = [c for tool,c in [("strength","season"),("pattern","month"),("yongshen","selection"),
                              ("transform","combination"),("remedy","balance")] if tool in tools]
    for code in [*codes, "day"]:
        label, yes, no = METHODS[code]
        rows.append(Claim(code, label, "通則", yes, no))
    return rows


def compare(claim, text):
    """Do not start or end a sentence at an arbitrary retrieval-window edge."""
    hits = []
    for part in re.finditer(r"[^。！？；!?;]+[。！？；!?;]", text):
        sentence = normalize(part.group()[:-1]).replace("於","于")
        if not sentence or part.group()[-1] in "？?" or CONDITIONAL.search(sentence):
            continue
        if len(sentence) > 180 or re.search(r"但|除外|则否|方可|之说有误|不可信|不尽然|不然|者也非", sentence):
            continue
        signs = set()
        for verdict, pattern in (("opposes",claim.negative),("supports",claim.positive)):
            for match in re.finditer(pattern, sentence):
                if not NEGATED.search(sentence[:match.start()]):
                    signs.add(verdict)
        if signs:
            if claim.scope == "個案" and not re.match(claim.exact, sentence):
                signs = {"analogy"}
            hits.append(dict(status="mixed" if len(signs)>1 else signs.pop(),
                             quote=part.group().strip(), offset=part.start()))
    return hits


def _verified_doc(lib, row, configs, cache):
    doc = lib.by_id.get(row["id"])
    if not doc or any(doc[k] != row[k] for k in ("book","line","title")) or row["excerpt"] not in doc["text"]:
        return None
    cfg = configs.get(doc["book"])
    if not cfg or cfg.path.is_symlink() or not cfg.path.resolve().is_relative_to(home().resolve()):
        return None
    if cfg.title not in cache:
        try:
            lines = kb._read_lines(cfg)
            # Also verify chapter identities. Duplicate headings remain distinct.
            title = cfg.intro_title
            entries = {}
            for number, raw in enumerate(lines, 1):
                value = raw.strip()
                heading = cfg.matcher(value) if value else None
                if heading:
                    title = heading
                    value = kb._inline_body(value, cfg)
                if value:
                    entries[number] = (title,value)
            cache[cfg.title] = entries
        except (OSError, UnicodeError):
            cache[cfg.title] = {}
    entries = cache[cfg.title]
    numbers = [i for i in range(doc["line"], doc["end"]+1) if i in entries]
    if not numbers or numbers[0] != doc["line"] or numbers[-1] != doc["end"]:
        return None
    if any(entries[i][0] != doc["title"] for i in numbers):
        return None
    if "\n".join(entries[i][1] for i in numbers) != doc["text"]:
        return None
    return doc, numbers, entries


def review(chart, turn, library, book=None):
    """Recheck source files independently of the cached search index before quoting."""
    configs = {c.title:replace(c,path=home()/"reference"/c.path.relative_to(kb._REF)) for c in kb.BOOKS}
    cache, verified, rejected = {}, {}, set()
    checks = claims(chart, turn)
    rows = list(turn["citations"])
    # Also scan beyond the top-ranked retrievals. A less similar passage may
    # contradict a claim. The stored normalized text is only a prefilter.
    patterns = [re.compile(c.positive + "|" + c.negative) for c in checks]
    for doc in library.docs:
        if book and doc["book"] != book:
            continue
        if any(p.search(doc["body"]) for p,c in zip(patterns,checks) if c.scope=="通則") or any(
                p.search(s) for s in re.split("[。！？；!?;]",doc["body"])
                for p,c in zip(patterns,checks) if c.scope=="個案"):
            rows.append(dict(id=doc["id"],book=doc["book"],line=doc["line"],title=doc["title"],
                             excerpt=doc["text"]))
    for row in rows:
        key = row["id"]
        if key in verified or key in rejected:
            continue
        result = _verified_doc(library, row, configs, cache)
        if not result:
            rejected.add(key)
            continue
        doc, numbers, entries = result
        # Omit an incomplete leading sentence carried from the previous chunk.
        prior = next((entries[i] for i in range(numbers[0]-1,0,-1) if i in entries),None)
        skip = 0
        if prior and prior[0] == doc["title"] and prior[1][-1] not in "。！？；?!;":
            end = re.search("[。！？；?!;]", doc["text"])
            skip = end.end() if end else len(doc["text"])
        verified[key] = doc,numbers,skip

    reports = []
    for claim, pattern in zip(checks, patterns):
        evidence = []
        for doc, numbers, skip in verified.values():
            if claim.scope == "通則" and not pattern.search(doc["body"]):
                continue
            for hit in compare(claim, doc["text"][skip:]):
                pos = skip + hit["offset"]
                quote = hit["quote"]
                pos = doc["text"].index(quote,pos)
                first = numbers[doc["text"][:pos].count("\n")]
                last = numbers[doc["text"][:pos+len(quote)].count("\n")]
                evidence.append(dict(status=hit["status"],quote=quote,line=first,end=last,
                                     id=doc["id"],book=doc["book"],title=doc["title"],edition=doc["edition"]))
        found = {e["status"] for e in evidence}
        decisive = found - {"analogy"}
        status = "mixed" if len(decisive)>1 else next(iter(decisive), "insufficient")
        selected = [next(e for e in evidence if e["status"]==s)
                    for s in sorted(found)]
        reports.append(dict(code=claim.code, claim=claim.label, scope=claim.scope,
                            status=status, evidence=selected))
    return reports, rejected
