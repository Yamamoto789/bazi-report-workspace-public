"""Offline city search. Only the public gazetteer is cached, never a query."""
from __future__ import annotations

import json
import unicodedata
from functools import cache
from pathlib import Path
from typing import NamedTuple

CATALOG = Path(__file__).with_name("data") / "cities.json"


class Place(NamedTuple):
    label: str
    zone: str
    longitude: float
    names: str


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if c.isalnum())


@cache
def places():
    return tuple(Place(*row) for row in json.loads(CATALOG.read_text(encoding="utf-8")))


def search(query):
    """Exact, prefix and substring matches in population order (also demo/input.js)."""
    key = normalize(query).replace("省", "")
    if not key:
        return []
    groups = [[], [], []]
    for place in places():
        if key not in place.names:
            continue
        rank = 0 if f"|{key}|" in place.names else 1 if f"|{key}" in place.names else 2
        if len(groups[rank]) < 20:
            groups[rank].append(place)
    return sum(groups, [])[:20]
