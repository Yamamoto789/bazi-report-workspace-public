"""Apply adjudicated constraints without rewriting the original pillars."""
from copy import deepcopy
from bazi_flow import paths_for


def resolve_nodes(nodes, transform):
    by_position = {}
    for event in transform["events"]:
        for pos in event["positions"]:
            by_position.setdefault(pos, []).append(event)
    for node in nodes:
        pos = node["position"]
        for event in by_position.get(pos, []):
            state = event["state"]
            if state == "released":
                node["limits"] = [x for x in node["limits"] if not (
                    x["code"] in ("stem_bound", "branch_bound") and x["by"] in event["positions"])]
            elif state == "transformed" and event["element"] != node["element"]:
                node["limits"].append(dict(code="redirected", by=None, by_element=None, cap=1))
            elif state == "contested":
                node["limits"].append(dict(code="disputed", by=None, by_element=None, cap=1))
    return nodes


def natal_flow(flow, transform):
    if not any(e["state"] in ("transformed", "contested", "released") for e in transform["events"]):
        return flow
    return paths_for(resolve_nodes(deepcopy(flow["nodes"]), transform))
