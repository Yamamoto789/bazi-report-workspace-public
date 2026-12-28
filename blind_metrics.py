"""雙人盲評與三套引擎輸出的比對統計；只對兩人共識計分。"""
ELEMENTS = frozenset({"wood", "fire", "earth", "metal", "water"})
DEFER = "defer"
MULTIPLE = "multiple"
STATUSES = ("agreed", "conditional", "conflict", "deferred")
METHODS = ("baseline", "schools", "final")


def _ratio(part, whole):
    return part / whole if whole else None


def _check(row):
    labels = row["labels"]
    if len(labels) != 2:
        raise ValueError("labels 必須恰有兩人")
    choices = ELEMENTS | {DEFER}
    for name, values, allowed in (
        ("labels", labels, choices | {None}),
        ("baseline", [row["baseline"]], choices),
        ("schools", [row["schools"]], choices | {MULTIPLE}),
        ("final", [row["final"]], choices),
        ("final_status", [row["final_status"]], STATUSES),
        ("alternatives", row["alternatives"], ELEMENTS),
    ):
        for value in values:
            if value not in allowed:
                raise ValueError(f"{name} 含未知值：{value!r}")


def _output(row, method):
    """final 以狀態為準：conflict 一律視為分歧，deferred 一律視為暫緩。"""
    if method == "baseline" and row.get("baseline_status") == "contested":
        return MULTIPLE
    if method == "final":
        if row["final_status"] == "conflict":
            return MULTIPLE
        if row["final_status"] == "deferred":
            return DEFER
    return row[method]


def _score(pairs):
    """pairs 為 (兩人共識, 引擎輸出)。"""
    selected = [(t, o) for t, o in pairs if t != DEFER]
    on_defer = [o for t, o in pairs if t == DEFER]
    hit = sum(t == o for t, o in selected)
    answered = sum(o in ELEMENTS for _, o in selected)
    return {
        "hit": hit,
        "wrong": answered - hit,
        "abstain": len(selected) - answered,
        "unresolved_on_selected": sum(o == MULTIPLE for _, o in selected),
        "both_defer": on_defer.count(DEFER),
        "overcall": sum(o in ELEMENTS for o in on_defer),
        "unresolved_on_defer": on_defer.count(MULTIPLE),
        "coverage": _ratio(answered, len(selected)),
        "precision": _ratio(hit, answered),
    }


def summarize(rows):
    rows = list(rows)
    for row in rows:
        _check(row)
    labelled = [r for r in rows if None not in r["labels"]]
    scored = [(r["labels"][0], r) for r in labelled if r["labels"][0] == r["labels"][1]]
    selected = [(t, r) for t, r in scored if t != DEFER]

    def pairs(method, status=None):
        return [(t, _output(r, method)) for t, r in scored
                if status is None or r["final_status"] == status]

    def versus_baseline(method):
        changes = [(t == r["baseline"], t == _output(r, method)) for t, r in selected]
        return {"gained": changes.count((False, True)), "lost": changes.count((True, False))}

    return {
        "total": len(rows),
        "missing": len(rows) - len(labelled),
        "comparable": len(labelled),
        "disputed": len(labelled) - len(scored),
        "consensus": len(scored),
        "selected": len(selected),
        "deferred": len(scored) - len(selected),
        "agreement": _ratio(len(scored), len(labelled)),
        "methods": {m: _score(pairs(m)) for m in METHODS},
        "baseline_alternative_hit": sum(
            t != r["baseline"] and t in r["alternatives"] for t, r in selected),
        "final_by_status": {s: _score(pairs("final", s)) for s in STATUSES},
        "vs_baseline": {m: versus_baseline(m) for m in ("schools", "final")},
    }
