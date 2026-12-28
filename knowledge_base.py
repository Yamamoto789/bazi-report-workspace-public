"""Optional indexes for locally supplied text files.

No books or client records are distributed with the application. When no
local files are available, the index is empty and returns no citations.
A missing or undecodable file only drops that book; see KnowledgeBase.skipped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

_REF = Path(__file__).resolve().parent / "reference"
KNOWLEDGE_BASE_VERSION = "2026-07-19.1"


def _source_file(path: Path) -> str:
    """Return a portable source path, including for injected test books."""
    try:
        return path.relative_to(_REF).as_posix()
    except ValueError:
        return path.name

# --- per-book heading detection -------------------------------------------

# 渊海子平: 《论 日 为 主》 (leading 《 occasionally lost by the OCR).
_YHZP_HEAD = re.compile(r"^《?([^《》]{1,24})》")
_YHZP_ATTACHMENTS = {"诗诀", "又诗诀", "又曰", "诗曰"}

# 子平真诠: 一、论十干十二支 … 四十七、论杂格
_ZPZQ_HEAD = re.compile(r"^[一二三四五六七八九十]{1,3}、\s*(.{2,24})$")

# 千里命稿: 第七节 六神篇 / 第一部分 命学讲义上集
_QLMG_HEAD = re.compile(r"^第\s*[一二三四五六七八九十百]{1,4}\s*(?:节|部分)\s+(.{2,24})$")

def _norm(title: str) -> str:
    return re.sub(r"[\s　]+", "", title)


def _match_yhzp(line: str) -> str | None:
    m = _YHZP_HEAD.match(line)
    if m and _norm(m.group(1)) not in _YHZP_ATTACHMENTS:
        title = _norm(m.group(1))
        # The transcription uses the same title for the two inline headers
        # "《干 支 体 象》天 干" and "《干 支 体 象》地 支".
        if title == "干支体象":
            suffix = line.split("》", 1)[1].strip()
            if suffix:
                return f"{title}·{_norm(suffix)}"
        return title
    return None


def _match_zpzq(line: str) -> str | None:
    m = _ZPZQ_HEAD.match(line)
    return _norm(m.group(1)) if m else None


def _match_qlmg(line: str) -> str | None:
    m = _QLMG_HEAD.match(line)
    return _norm(m.group(1)) if m else None


def _inline_body(line: str, cfg: BookConfig) -> str:
    """Return正文 sharing a physical line with a detected heading."""
    if cfg.sid_prefix != "YHZP" or "》" not in line:
        return ""
    return line.split("》", 1)[1].strip()


@dataclass(frozen=True)
class BookConfig:
    title: str
    path: Path
    sid_prefix: str
    matcher: callable
    intro_title: str
    edition: str = ""
    authority: str = ""
    extraction: str = "text"


BOOKS = [
    BookConfig("渊海子平", _REF / "八字 - 渊海子平.txt", "YHZP", _match_yhzp,
               "基础", edition="TXT 转录本", authority="五行、日主与干支体象",
               extraction="curated_txt"),
    BookConfig("子平真诠", _REF / "extracted" / "子平真诠.txt", "ZPZQ",
               _match_zpzq, "前言", edition="沈孝瞻原著·PDF 提取",
               authority="用神、格局与行运", extraction="pdf_text"),
    BookConfig("千里命稿", _REF / "extracted" / "千里命稿.txt", "QLMG",
               _match_qlmg, "序", edition="简体 PDF 提取本",
               authority="强弱、六神、性情与事业", extraction="pdf_text"),
]


def _read_lines(cfg: BookConfig) -> list[str]:
    """Decode a book as UTF-8, else as GB18030 if its headings then appear.

    GB18030 accepts almost any bytes, so without a recognised heading the
    result is treated as mojibake and the book is rejected (UnicodeError).
    """
    raw = cfg.path.read_bytes()
    try:
        return raw.decode("utf-8-sig").splitlines()
    except UnicodeDecodeError:
        lines = raw.decode("gb18030").splitlines()
        if not any(cfg.matcher(line.strip()) for line in lines):
            raise
        return lines


@dataclass
class Section:
    sid: str
    book: str           # book title, e.g. "子平真诠"
    title: str          # normalized, e.g. "论用神"
    start_line: int     # 1-based line number in the source file
    lines: list[str] = field(default_factory=list)
    source_file: str = ""
    edition: str = ""
    extraction: str = "text"
    authority: str = ""

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def citation(self) -> str:
        return f"《{self.book}·{self.title}》"


class KnowledgeBase:
    """Sectioned index across the classical source texts."""

    def __init__(self, books: list[BookConfig] | None = None):
        self.sections: list[Section] = []
        self.books: list[str] = []
        self.skipped: list[str] = []  # present but undecodable
        for cfg in (books if books is not None else BOOKS):
            try:
                self._load_book(cfg)
                if cfg.title not in self.books:
                    self.books.append(cfg.title)
            except OSError:
                continue  # missing source → that book is skipped
            except UnicodeError:
                self.skipped.append(cfg.title)

    @property
    def available(self) -> bool:
        return bool(self.sections)

    def _load_book(self, cfg: BookConfig) -> None:
        raw = _read_lines(cfg)
        count = len([s for s in self.sections if s.book == cfg.title])
        current = Section(sid=f"{cfg.sid_prefix}-000", book=cfg.title,
                          title=cfg.intro_title, start_line=1,
                          source_file=_source_file(cfg.path),
                          edition=cfg.edition, extraction=cfg.extraction,
                          authority=cfg.authority)
        added = [current]
        for i, line in enumerate(raw, start=1):
            line = line.strip()
            if not line:
                continue
            title = cfg.matcher(line)
            if title:
                count += 1
                current = Section(sid=f"{cfg.sid_prefix}-{count:03d}",
                                  book=cfg.title, title=title, start_line=i,
                                  source_file=_source_file(cfg.path),
                                  edition=cfg.edition, extraction=cfg.extraction,
                                  authority=cfg.authority)
                body = _inline_body(line, cfg)
                if body:
                    current.lines.append(body)
                added.append(current)
            else:
                current.lines.append(line)

        # Preserve the complete two-part 干支体象 block for the plain source
        # query used by R-TH-01. The individual child sections remain available
        # for precise retrieval, while this aggregate keeps the citation and
        # its underlying source text together.
        if cfg.sid_prefix == "YHZP":
            group_lines: list[str] = []
            in_group = False
            saw_child = False
            for source_line in raw:
                source_line = source_line.strip()
                title = cfg.matcher(source_line) if source_line else None
                if title and title.startswith("干支体象·"):
                    in_group = True
                    group_lines.append(title.rsplit("·", 1)[1])
                    continue
                if in_group and title:
                    saw_child = True
                    body = _inline_body(source_line, cfg)
                    if body:
                        group_lines.append(body)
                    continue
                if in_group and saw_child:
                    break
                if in_group and source_line:
                    group_lines.append(source_line)
            if group_lines:
                added.insert(1, Section(sid="YHZP-GROUP-001",
                                        book=cfg.title, title="干支体象",
                                        start_line=1, lines=group_lines,
                                        source_file=_source_file(cfg.path),
                                        edition=cfg.edition,
                                        extraction=cfg.extraction,
                                        authority=cfg.authority))
        self.sections.extend(s for s in added if s.lines)

    def find(self, query: str, book: str | None = None) -> Section | None:
        """Section titled exactly `query`, else the first title containing it.

        A title that is merely a fragment of the query is a different section
        and must not be cited in its place.
        """
        q = _norm(query)
        if not q:
            return None
        pool = [s for s in self.sections if book is None or s.book == book]
        for s in pool:
            if q == s.title:
                return s
        for s in pool:
            if q in s.title:
                return s
        return None

    def anchor(self, query: str, book: str | None = None) -> str | None:
        """Citation anchor like 《子平真诠·论用神》 for report traceability."""
        s = self.find(query, book)
        return s.citation if s else None

    def reference(self, query: str, terms: tuple[str, ...] = (),
                  max_chars: int = 180,
                  book: str | None = None) -> dict | None:
        """Return a compact, auditable source record.

        The record intentionally contains only a short excerpt/passage. It is
        suitable for an internal review panel and source appendix, while the
        full book remains local and is never copied into a report prompt.
        """
        s = self.find(query, book)
        if not s:
            return None
        return {
            "sid": s.sid,
            "anchor": s.citation,
            "book": s.book,
            "title": s.title,
            "source_file": s.source_file,
            "edition": s.edition,
            "extraction": s.extraction,
            "authority": s.authority,
            "start_line": s.start_line,
            "excerpt": self.excerpt(query, max_chars=min(90, max_chars), book=book),
            "passage": self.passage(query, terms=terms, max_chars=max_chars,
                                    book=book),
        }

    def catalog(self) -> list[dict]:
        """Return a stable inventory for diagnostics and report metadata."""
        return [
            {
                "book": book,
                "sections": sum(s.book == book for s in self.sections),
                "edition": next((s.edition for s in self.sections
                                  if s.book == book), ""),
                "source_file": next((s.source_file for s in self.sections
                                      if s.book == book), ""),
                "extraction": next((s.extraction for s in self.sections
                                     if s.book == book), ""),
            }
            for book in self.books
        ]

    def excerpt(self, query: str, max_chars: int = 90,
                book: str | None = None) -> str | None:
        """A short opening excerpt for practitioner reference (never for
        direct client delivery — see module docstring)."""
        s = self.find(query, book)
        if not s:
            return None
        for line in s.lines:
            body = line.lstrip("《》★ ")
            if len(body) >= 8:
                return body[:max_chars] + ("……" if len(body) > max_chars else "")
        return None

    def passage(self, query: str, terms: tuple[str, ...] = (),
                max_chars: int = 180, book: str | None = None,
                require_terms: bool = False) -> str | None:
        """Return one compact source sentence, optionally preferring terms.

        With `require_terms`, None is returned unless a sentence contains one.

        Extracted PDFs contain hard line wraps, so this joins a section before
        splitting it into punctuation-bounded sentences. It is deliberately
        small: reports may show a traceable quotation, never dump a chapter.
        """
        s = self.find(query, book)
        if not s:
            return None
        compact = re.sub(r"\s+", "", "".join(s.lines)).strip("《》★ ")
        if not compact:
            return None
        sentences = [part.strip() for part in
                     re.split(r"(?<=[。！？；])", compact) if part.strip()]
        preferred = [part for part in sentences
                     if terms and any(term in part for term in terms)]
        if require_terms and not preferred:
            return None
        chosen = (preferred or sentences)[0]
        return chosen[:max_chars] + ("……" if len(chosen) > max_chars else "")


@lru_cache(maxsize=1)
def get_kb() -> KnowledgeBase:
    return KnowledgeBase()
