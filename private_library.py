"""Build and query a local-only hybrid index. Only the three configured texts are read."""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
from collections import Counter
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

import numpy as np
from opencc import OpenCC

import knowledge_base as kb


def home():
    if path := os.getenv("BAZI_LIBRARY_HOME"):
        return Path(path).expanduser().resolve()
    base = (Path.home() / "Library/Application Support" if sys.platform == "darwin"
            else Path(os.getenv("LOCALAPPDATA", Path.home() / ".local/share")))
    return base / "BaziReport"


def index_path():
    return home() / "library-v1.npz"


@lru_cache(maxsize=1)
def _converter():
    return OpenCC("t2s")


def normalize(text):
    return re.sub(r"\s+", "", _converter().convert(text))


# Concepts expand retrieval only. They never establish an interpretation.
CONCEPTS = (
    ("旺衰", "强弱", "身旺", "身强", "身弱", "得令", "失令"),
    ("格局", "取格", "成格", "破格", "败格", "救应", "成败"),
    ("调候", "寒暖", "燥湿", "气候", "寒热"),
    ("用神", "喜神", "喜忌", "取用", "忌神"),
    ("流年", "岁运", "太岁", "行运", "大运", "岁君"),
    ("通关", "流通", "生克制化", "相生"),
    ("病药", "制化", "救应", "去病"),
    ("合化", "合而不化", "合而不合", "化气"),
    ("官杀", "七杀", "偏官", "七煞", "官煞"),
    ("印星", "印绶", "正印", "偏印"),
)


def tokens(s):
    return [part[i:i+2] for part in re.findall("[一-鿿]+", s) for i in range(len(part)-1)]


def passages(cfg, *, verify=False):
    """Keep original line numbers. Empty headings and synthetic aggregate sections are skipped."""
    raw = kb._read_lines(cfg)
    section, title, lines, size = 0, cfg.intro_title, [], 0

    def pack():
        start, end = lines[0][0], lines[-1][0]
        text = "\n".join(s for _, s in lines)
        doc = dict(id=f"{cfg.sid_prefix}-{section:03d}-{start}", book=cfg.title,
                    title=title, line=start, end=end, school="子平", edition=cfg.edition,
                    source=cfg.path.name, text=text)
        if verify:
            doc.update(numbers=[i for i, _ in lines], section=section)
        else:
            doc.update(body=normalize(text), heading=normalize(title))
        return doc

    for number, raw_line in enumerate(raw, 1):
        line = raw_line.strip()
        if not line:
            continue
        heading = cfg.matcher(line)
        if lines and (heading or size + len(line) > 300):
            yield pack()
            lines, size = [], 0
        if heading:
            title, section = heading, section + 1
            line = kb._inline_body(line, cfg)
        if line:
            lines.append((number, line))
            size += len(line)
    if lines:
        yield pack()


def _unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-8)


def _fit(docs):
    """Corpus-trained latent semantic analysis over TF-IDF character bigrams."""
    counts = [Counter(tokens(d["body"]) + tokens(d["heading"])*3) for d in docs]
    freq = Counter(term for c in counts for term in c)
    vocab = [k for k, n in freq.most_common(3500) if n >= 2]
    lookup = {t:i for i,t in enumerate(vocab)}
    matrix = np.zeros((len(docs), len(vocab)), dtype="f")
    for i, terms in enumerate(counts):
        for t,n in terms.items():
            if t in lookup:
                matrix[i,lookup[t]] = 1 + math.log(n)
    idf = np.array([math.log(1 + len(docs)/freq[t]) for t in vocab], dtype="f")
    x = _unit(matrix * idf)
    # Deterministic randomized SVD keeps the offline build small.
    rank = min(96, *x.shape)
    probe = np.random.default_rng(42).standard_normal((x.shape[1],rank), dtype="f")
    q, _ = np.linalg.qr(x @ probe)
    for _ in range(2):
        q, _ = np.linalg.qr(x @ (x.T @ q))
    _, _, axes = np.linalg.svd(q.T @ x, full_matrices=False)
    return dict(vocab=vocab, projection=axes.T*idf[:,None], vectors=_unit(x @ axes.T))


def build():
    root = home()
    if (root.resolve().is_relative_to(Path(__file__).resolve().parent)
            or (root / "reference").is_symlink()):
        raise ValueError("Keep the private library outside the checkout.")
    docs = []
    for cfg in kb.BOOKS:
        path = root / "reference" / cfg.path.relative_to(kb._REF)
        if not path.resolve().is_relative_to((root / "reference").resolve()) or path.is_symlink():
            raise ValueError("Unexpected source path")
        if not path.is_file():
            continue
        parts = list(passages(replace(cfg, path=path)))
        if not parts or not any(d["title"] != cfg.intro_title for d in parts):
            raise ValueError("No recognizable chapters in " + cfg.sid_prefix)
        docs.extend(parts)
    if not docs:
        raise ValueError("No configured texts found. No index written.")
    dest = index_path()
    values = _fit(docs)
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as out:
        try:
            np.savez_compressed(out, docs=json.dumps(docs, ensure_ascii=False), **values)
            out.close()
            os.replace(out.name, dest)
        finally:
            Path(out.name).unlink(missing_ok=True)
    return dest


class Library:
    def __init__(self, path):
        with np.load(path, allow_pickle=False) as archive:
            self.docs = json.loads(archive["docs"].item())
            self.projection = archive["projection"]
            self.vectors = archive["vectors"]
            self.lookup = {t:i for i,t in enumerate(archive["vocab"].tolist())}
        self.catalog = []
        for book in dict.fromkeys(d["book"] for d in self.docs):
            items = [d for d in self.docs if d["book"] == book]
            self.catalog.append(dict(book=book, edition=items[0]["edition"],
                                     sections=len({d["id"].rsplit("-",1)[0] for d in items}),
                                     passages=len(items)))
        self.by_id = {d["id"]:d for d in self.docs}
        self.terms = [set(tokens(d["body"] + " " + d["heading"])) for d in self.docs]
        self.df = Counter(t for terms in self.terms for t in terms)

    def search(self, query, limit=4, *, book=None, school=None):
        if limit <= 0:
            return []
        query = normalize(query[:800])
        phrases = re.findall("[一-鿿]{2,}", query)
        named = {b["book"] for b in self.catalog if normalize(b["book"]) in query}
        direct = set(tokens(query))
        related = {v for group in CONCEPTS if any(t in query for t in group) for v in group}
        expanded = {term for v in related for term in tokens(v)} - direct
        words = direct | expanded
        if not words:
            return []
        weights = {t:math.log(1+len(self.docs)/(1+self.df[t])) *
                   (1 if t in direct else .27) for t in words}
        vector = np.zeros(self.projection.shape[1], dtype="f")
        for term in sorted(words):
            if term in self.lookup:
                vector += self.projection[self.lookup[term]] * (1 if term in direct else .27)
        cosine = self.vectors @ _unit(vector)
        ranked = []
        for i,d in enumerate(self.docs):
            if ((book and book != d["book"]) or (school and school != d["school"])
                    or (named and d["book"] not in named)):
                continue
            overlap = self.terms[i] & words
            if not overlap:
                continue
            h, b = d["heading"], d["body"]
            score = sum(weights[t]*(3 if t in h else 1) for t in sorted(overlap))
            score += 5*max(0,float(cosine[i]))
            score += max((12 if p in h else 4 if p in b else 0 for p in phrases),default=0)
            if len(h) >= 3 and h in query:
                score += 20
            ranked.append((score, i))
        found, seen = [], set()
        for score,i in sorted(ranked, reverse=True):
            d = self.docs[i]
            section = d["id"].rsplit("-", 1)[0]
            if section in seen:
                continue
            seen.add(section)
            meta = {k:v for k,v in d.items() if k not in ("body","text","heading")}
            # A contiguous source slice, never generated or translated.
            text = d["text"]
            hits = (m.start() for m in re.finditer("[一-鿿]", text)
                    if normalize(text[m.start():m.start()+2]) in direct)
            start = max(0, next(hits, 0)-35)
            found.append(dict(**meta, excerpt=text[start:start+145], score=round(score,3)))
            if len(found) >= max(1,min(12,limit)):
                break
        return found


@lru_cache(maxsize=1)
def _load(path, version):
    return Library(path)


def current():
    path = index_path()
    if not path.is_file():
        return None
    stat = path.stat()
    return _load(path, (stat.st_ino, stat.st_mtime_ns))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build","status","search"])
    parser.add_argument("query", nargs="?", default="")
    args = parser.parse_args()
    if args.action == "build":
        build()
    library = current()
    if not library:
        raise SystemExit("No index available")
    print(json.dumps(library.search(args.query) if args.action=="search" else library.catalog,
                     ensure_ascii=False, indent=2))
