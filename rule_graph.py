"""Local, per-consultation graph. Only verified source spans enter the graph."""
from collections import defaultdict
from dataclasses import replace
import hashlib
import json
import re

from classical_reasoning import CHART, NATAL, exception_parts, interpret

# Restrict unpunctuated clauses to explicit subjects. A preference never proves
# a chart's primary, even for an otherwise identical set of pillars.
OBJECT = r"(?:[木火土金水]|正印|偏印|印绶|印星|比肩|劫财|食神|伤官|正官|七杀|正财|偏财|食伤|财星|官杀|比劫)"
DIRECTION = re.compile(rf"(?:宜用|喜用|喜|忌用|忌|不喜|不宜用|首取|首选|取|以)({OBJECT})(?:为用神|为用)?[也矣]?$")
IMPLICIT = re.compile(rf"((?:{NATAL}|(?:日主|身|日元)[旺强弱]|[子丑寅卯辰巳午未申酉戌亥]月))(?=喜|忌|宜用)")
RELATION = re.compile(rf"({OBJECT})(者|之)?(最|尤|须|宜|不宜|不|则|而|未能|能|不能|不可|可)?"
                      rf"(生|克|喜|忌|畏|制|泄|助|合|化|用)({OBJECT})")
RELATIONS = {"subject":"主體", "object":"對象", "source":"出處", "requires":"前提", "except":"例外", "supports":"支持",
             "opposes":"反向", "unresolved":"待核", "inactive":"不適用", "contradicts":"相反"}
STATUS = {"supports":"條件相符 · 正向", "opposes":"條件相符 · 反向",
          "unresolved":"語境待核", "inactive":"不適用"}


def direction_claim(frame, claim_type):
    match = DIRECTION.search(frame.body)
    if not match:
        return None
    target = match.group(1)
    statement = IMPLICIT.sub(r"\1，", frame.body, count=1)
    claim = claim_type("preference-" + target, "喜用" + target, "通則",
                       rf"(?:(?:宜用|喜用|喜|首取|首选){target}|(?:取|以){target}为用(?:神)?)",
                       rf"(?:忌用|忌|不喜|不宜用){target}")
    return claim, replace(frame, body=statement)


def new_graph():
    return dict(nodes={}, edges=[], rules=[], mentions=[], conflicts=[])


def _source(graph, frame, source):
    nodes = graph["nodes"]
    source_key = json.dumps([source["book"], source["edition"], source["ids"], source["line"],
                             frame.offset, frame.quote], ensure_ascii=False)
    sid = "s-" + hashlib.sha256(source_key.encode()).hexdigest()[:20]
    nodes[sid] = dict(kind="source", label=f"{source['book']} L{source['line']}–{source['end']}",
                      provenance=source, quote=frame.quote)
    return sid


def extract_relations(graph, frame, source):
    """A phrase inside a longer argument may be quoted or negated. Index, never infer."""
    for match in RELATION.finditer(frame.body):
        subject, _, qualifier, verb, obj = match.groups()
        sid = _source(graph, frame, source)
        rid = f"rel-{sid[2:]}-{match.start()}"
        nodes = graph["nodes"]
        if rid in nodes:
            continue
        nodes[rid] = dict(kind="mention", label=match.group(), topic="relation-"+verb, source=sid,
                          subject=subject, object=obj, predicate=verb, qualifier=qualifier or "",
                          premise=frame.premise, exception=frame.exception, override="",
                          status="unresolved", checks=[], reason="原文中的關係片語，須核對上下文與否定範圍")
        graph["mentions"].append(rid)
        for role, value in (("subject",subject), ("object",obj)):
            key = "term-" + value
            nodes[key] = dict(kind="term", label=value)
            graph["edges"].append(dict(start=rid, relation=role, end=key))
        graph["edges"].append(dict(start=rid, relation="source", end=sid))


def add_rule(graph, claim, frame, source, chart, facts, parsed):
    """Store literal direction separately from the chart-specific outcome."""
    prefix, direction = parsed
    result = interpret(claim, frame, chart, facts, parsed=parsed)
    if not result:
        return
    status = "inactive" if result["excluded"] else result["status"]
    # An isolated "喜火" without a subject is not a universal rule.
    if claim.code.startswith("preference-") and not prefix:
        status = "unresolved"
        result["reason"] = "缺少明確主語或適用範圍"
    if re.search(CHART, prefix):
        return  # Individual cases stay in the stricter, separate case review.
    unless, override = exception_parts(frame.exception)
    sid = _source(graph, frame, source)
    rid = "r-" + sid[2:] + "-" + claim.code
    nodes, edges = graph["nodes"], graph["edges"]
    if rid in nodes:
        return
    nodes[rid] = dict(kind="rule", label=f"規則 {len(graph['rules'])+1}", topic=claim.code,
                      source=sid, premise=prefix, direction=direction, exception=unless, override=override,
                      status=status, reason=result["reason"], checks=result["conditions"])
    graph["rules"].append(rid)
    def link(target, relation):
        edges.append(dict(start=rid, relation=relation, end=target))
    link(sid, "source")
    concept = "topic-" + claim.code
    nodes[concept] = dict(kind="topic", label=claim.label)
    link(concept, status)
    if claim.code.startswith("preference-"):
        target = claim.code.split("-")[1]
        nodes["term-" + target] = dict(kind="term", label=target)
        link("term-" + target, "object")
    for relation, expression in (("requires", prefix), ("except", unless or override)):
        if expression:
            key = "condition-" + expression
            nodes[key] = dict(kind="condition", label=expression)
            link(key, relation)


def finish(graph):
    """Index opposed *applicable* statements without a quadratic cross product."""
    by_topic = defaultdict(lambda: defaultdict(list))
    for rid in graph["rules"]:
        node = graph["nodes"][rid]
        by_topic[node["topic"]][node["status"]].append(rid)
    for topic, sides in by_topic.items():
        if sides["supports"] and sides["opposes"]:
            graph["conflicts"].append(dict(topic=topic, positive=sides["supports"], negative=sides["opposes"]))
            for rid in sides["supports"] + sides["opposes"]:
                other = sides["opposes"] if graph["nodes"][rid]["status"]=="supports" else sides["supports"]
                graph["edges"].append(dict(start=rid, relation="contradicts", end=other[0]))
    return graph


def neighborhood(graph, rid):
    """Return a small DOT diagram. Never interpolate source markup or URLs."""
    lines = ['digraph G { rankdir=LR; node [shape=box,style=rounded];']
    ids = {}
    def node(key):
        if key not in ids:
            ids[key] = f"n{len(ids)}"
            label = re.sub(r"[^一-鿿A-Za-z0-9 ·–]", "", graph["nodes"][key]["label"])[:25]
            lines.append(f'{ids[key]} [label="{label}"];')
        return ids[key]
    for edge in graph["edges"]:
        if edge["start"] == rid:
            label = RELATIONS[edge["relation"]]
            lines.append(f'{node(rid)} -> {node(edge["end"])} [label="{label}"];')
    return "\n".join(lines+["}"])
