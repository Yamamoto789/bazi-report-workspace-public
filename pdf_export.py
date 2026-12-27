"""Designed PDF export for approved Bazi reports."""

from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (HRFlowable, Paragraph, SimpleDocTemplate,
                                    Spacer, Table, TableStyle)

    PDF_AVAILABLE = True
except ImportError:  # pragma: no cover
    PDF_AVAILABLE = False

_FONT = "BaziReportCJK"
_CID_FALLBACK = "STSong-Light"
_INK = "#29241C"
_MUTED = "#857B69"
_ACCENT = "#B04A2F"
_ACCENT_DARK = "#7E2E20"
_PAPER = "#F6F0E4"
_PAPER_2 = "#FBF6EC"
_LINE = "#E2D3BA"
_RISK_BG = "#F8E9DF"


def _register_font() -> str:
    """Embed a real CJK font when available; fall back to the PDF CID font."""
    if _FONT in pdfmetrics.getRegisteredFontNames():
        return _FONT
    candidates = [
        Path(r"C:\Windows\Fonts\NotoSerifSC-VF.ttf"),
        Path(r"C:\Windows\Fonts\simsunb.ttf"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
    ]
    for path in candidates:
        if path.exists():
            pdfmetrics.registerFont(TTFont(_FONT, str(path)))
            pdfmetrics.registerFontFamily(
                _FONT, normal=_FONT, bold=_FONT, italic=_FONT, boldItalic=_FONT)
            return _FONT
    pdfmetrics.registerFont(UnicodeCIDFont(_CID_FALLBACK))
    return _CID_FALLBACK


def _styles() -> dict:
    return {
        "eyebrow": ParagraphStyle("eyebrow", fontName=_FONT, fontSize=8.5,
                                   leading=11, textColor=colors.HexColor(_ACCENT),
                                   alignment=TA_CENTER, spaceAfter=5),
        "title": ParagraphStyle("title", fontName=_FONT, fontSize=22, leading=30,
                                textColor=colors.HexColor(_INK), alignment=TA_CENTER,
                                spaceAfter=5),
        "heading": ParagraphStyle("heading", fontName=_FONT, fontSize=12.5,
                                  leading=18, textColor=colors.white,
                                  spaceBefore=0, spaceAfter=0),
        "subheading": ParagraphStyle("subheading", fontName=_FONT, fontSize=11,
                                     leading=16, textColor=colors.HexColor(_ACCENT_DARK),
                                     spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("body", fontName=_FONT, fontSize=10.6, leading=18,
                               textColor=colors.HexColor(_INK), spaceAfter=7),
        "meta": ParagraphStyle("meta", fontName=_FONT, fontSize=9.2, leading=14,
                               textColor=colors.HexColor(_INK), spaceAfter=0),
        "quote": ParagraphStyle("quote", fontName=_FONT, fontSize=9.7, leading=16,
                                textColor=colors.HexColor(_MUTED),
                                leftIndent=5 * mm, rightIndent=3 * mm,
                                borderColor=colors.HexColor(_ACCENT), borderWidth=1,
                                borderPadding=7, backColor=colors.HexColor(_PAPER_2),
                                spaceBefore=3, spaceAfter=8),
        "classical_quote": ParagraphStyle(
            "classical_quote", fontName=_FONT, fontSize=10, leading=17,
            textColor=colors.HexColor(_ACCENT_DARK), leftIndent=5 * mm,
            rightIndent=3 * mm, borderColor=colors.HexColor(_ACCENT_DARK),
            borderWidth=1, borderPadding=8, backColor=colors.HexColor(_RISK_BG),
            spaceBefore=3, spaceAfter=9),
        "bullet": ParagraphStyle("bullet", fontName=_FONT, fontSize=10.5,
                                 leading=17, textColor=colors.HexColor(_INK),
                                 leftIndent=7 * mm, firstLineIndent=-3 * mm,
                                 bulletIndent=1 * mm, spaceAfter=4),
        "footer_note": ParagraphStyle("footer_note", fontName=_FONT, fontSize=8.5,
                                      leading=13, textColor=colors.HexColor(_MUTED),
                                      alignment=TA_RIGHT),
    }


def _inline(text: str) -> str:
    """Escape XML then map the tiny markdown subset we emit to reportlab tags."""
    text = (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = text.replace("`", "")
    return text


def _section_bar(text: str, style: ParagraphStyle, risk: bool = False) -> Table:
    bg = _ACCENT_DARK if risk else _ACCENT
    bar = Table([[Paragraph(_inline(text), style)]], colWidths=[170 * mm])
    bar.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg)),
        ("LEFTPADDING", (0, 0), (-1, -1), 5 * mm),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4 * mm),
        ("TOPPADDING", (0, 0), (-1, -1), 3 * mm),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3 * mm),
    ]))
    return bar


def _meta_table(items: list[str], style: ParagraphStyle) -> Table:
    cells = [Paragraph(_inline(item), style) for item in items]
    rows = [cells[i:i + 2] for i in range(0, len(cells), 2)]
    if rows and len(rows[-1]) == 1:
        rows[-1].append(Paragraph("", style))
    table = Table(rows, colWidths=[84 * mm, 84 * mm], hAlign="CENTER")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(_PAPER_2)),
        ("BOX", (0, 0), (-1, -1), .6, colors.HexColor(_LINE)),
        ("INNERGRID", (0, 0), (-1, -1), .35, colors.HexColor(_LINE)),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4 * mm),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4 * mm),
        ("TOPPADDING", (0, 0), (-1, -1), 3 * mm),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3 * mm),
    ]))
    return table


def draft_to_pdf(draft_text: str, footer: str = "Bazi Report Workspace") -> bytes:
    """Render the markdown-ish draft into PDF bytes."""
    if not PDF_AVAILABLE:  # pragma: no cover
        raise RuntimeError("reportlab is not installed")
    font_name = _register_font()
    global _FONT
    _FONT = font_name
    st = _styles()
    story = [Paragraph("四柱 · 命理 · 咨询", st["eyebrow"])]
    meta_items: list[str] = []
    current_risk = False
    seen_section = False

    def flush_meta() -> None:
        if meta_items:
            story.append(_meta_table(meta_items[:], st["meta"]))
            story.append(Spacer(1, 5 * mm))
            meta_items.clear()

    for raw in draft_text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped or stripped in ("—", "---"):
            flush_meta()
            story.append(Spacer(1, 2.5 * mm))
            continue
        if stripped.startswith("# "):
            flush_meta()
            story.append(Paragraph(_inline(stripped[2:]), st["title"]))
            story.append(HRFlowable(width="56%", thickness=1.5,
                                    color=colors.HexColor(_ACCENT),
                                    hAlign="CENTER", spaceBefore=2,
                                    spaceAfter=8 * mm))
        elif stripped.startswith("## "):
            flush_meta()
            seen_section = True
            heading = stripped[3:]
            current_risk = ("古籍" in heading or "Classical" in heading)
            story.append(Spacer(1, 4 * mm))
            story.append(_section_bar(heading, st["heading"], current_risk))
            story.append(Spacer(1, 3.5 * mm))
        elif stripped.startswith("### "):
            flush_meta()
            story.append(Paragraph(_inline(stripped[4:]), st["subheading"]))
        elif stripped.startswith("> "):
            flush_meta()
            quote_style = st["classical_quote"] if current_risk else st["quote"]
            story.append(Paragraph(_inline(stripped[2:]), quote_style))
        elif stripped.startswith("- "):
            flush_meta()
            story.append(Paragraph("•  " + _inline(stripped[2:]), st["bullet"]))
        elif stripped.startswith("**") and stripped.count("**") >= 2:
            if not seen_section:
                meta_items.append(stripped)
            elif re.fullmatch(r"\*\*.+\*\*", stripped):
                story.append(Paragraph(_inline(stripped), st["subheading"]))
            else:
                story.append(Paragraph(_inline(stripped), st["body"]))
        else:
            flush_meta()
            story.append(Paragraph(_inline(stripped), st["body"]))
    flush_meta()

    buf = BytesIO()

    def _footer(canvas, doc):
        canvas.saveState()
        width, height = A4
        canvas.setFillColor(colors.HexColor(_PAPER))
        canvas.rect(0, 0, width, 10 * mm, fill=1, stroke=0)
        canvas.setStrokeColor(colors.HexColor(_ACCENT))
        canvas.setLineWidth(.8)
        canvas.line(20 * mm, height - 12 * mm, 190 * mm, height - 12 * mm)
        canvas.setFont(_FONT, 7.5)
        canvas.setFillColor(colors.HexColor(_MUTED))
        canvas.drawString(20 * mm, height - 9 * mm, "八字命理咨询报告 · Bazi Consultation")
        canvas.setFont(_FONT, 8)
        canvas.setFillColor(colors.HexColor(_MUTED))
        canvas.drawString(20 * mm, 12 * mm, footer)
        canvas.drawRightString(190 * mm, 12 * mm, f"— {canvas.getPageNumber()} —")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=18 * mm, bottomMargin=21 * mm,
                            title=footer)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
