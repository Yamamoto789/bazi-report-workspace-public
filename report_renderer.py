"""Polished HTML rendering for the editable deterministic report draft.

The editor keeps a plain, predictable source format for versioning and AI
assistance. Delivery uses this renderer, so clients see a designed report
rather than Markdown syntax.
"""

from __future__ import annotations

import html
import re


_STRONG_RE = re.compile(r"\*\*(.+?)\*\*")
_RULE_RE = re.compile(r"\b(R-[A-Z]{2,4}-\d{2})\b")


REPORT_CSS = """
.bz-report { box-sizing:border-box; }
.bz-report * { box-sizing:border-box; }
.bz-report {
  --paper:#f6f0e4; --paper-2:#fbf6ec; --card:#fffdf8;
  --ink:#2a2317; --ink-soft:#4e4538; --muted:#665b4b;
  --line:#e6dac3; --line-strong:#d8c7a6;
  --cinnabar:#b23a28; --cinnabar-dark:#8c2e20; --cinnabar-soft:#f1ded6;
  --gold:#805d05; --quote:#f5e9dc;
  --risk-bg-a:#fff8ee; --risk-bg-b:#faeee3; --risk-border:#e4c7ae;
  color-scheme:light;
  position:relative; max-width:920px; margin:0 auto; padding:56px 64px 64px;
  background:
    radial-gradient(circle at 18% 8%, rgba(178,58,40,.055), transparent 28%),
    linear-gradient(135deg, rgba(166,124,26,.035), transparent 42%), var(--card);
  border:1px solid var(--line); border-radius:22px;
  box-shadow:0 18px 54px rgba(90,68,30,.11);
  font-family:"Noto Serif SC","Source Han Serif SC","Songti SC","STSong",serif;
  line-height:1.82;
}
/* Dark palette. Applies through the server-rendered theme class, the synced
   attribute on the card itself, or — inside the Streamlit app — the live
   `data-bz-theme` attribute the theme-sync component keeps on <html>, so a
   freshly rerendered card is dark even before its own class is reconciled. */
.bz-report.theme-dark,
.bz-report[data-bz-theme="dark"],
:root[data-bz-theme="dark"] .bz-report {
  --paper:#16120C; --paper-2:#1C1710; --card:#221C13;
  --ink:#EDE4D2; --ink-soft:#B6A788; --muted:#8A7D65;
  --line:#352D20; --line-strong:#463A28;
  --cinnabar:#DA6349; --cinnabar-dark:#E7876F; --cinnabar-soft:#38201A;
  --gold:#D6B45A; --quote:#2A2116;
  --risk-bg-a:#2A2116; --risk-bg-b:#241A15; --risk-border:#684634;
  color-scheme:dark;
  color:#EDE4D2 !important;
}
/* The preview is embedded in Streamlit, whose global theme rules can otherwise
   wash out inherited text colors. Keep every report text role explicit; the
   colors resolve through the palette variables, so both modes stay readable. */
.bz-report, .bz-report p, .bz-report li, .bz-report blockquote,
.bz-report strong, .bz-report h1, .bz-report h2, .bz-report h3,
.bz-report .report-quote.classical, .bz-report .classical-risk,
.bz-report .classical-risk p, .bz-report .classical-risk blockquote,
.bz-report .classical-risk strong { color:var(--ink) !important; opacity:1 !important; text-shadow:none; }
.bz-report .meta-row, .bz-report .report-quote, .bz-report .disclaimer,
.bz-report .report-signoff { color:var(--ink-soft) !important; }
.bz-report .report-section h2 { color:var(--cinnabar-dark) !important; }
.bz-report .report-section h3 { color:var(--gold) !important; }
.bz-report::before {
  content:"命"; position:absolute; top:28px; right:34px; width:48px; height:48px;
  display:grid; place-items:center; color:#fff9ef; background:var(--cinnabar);
  border:2px solid var(--cinnabar-dark); border-radius:8px; font-size:25px;
  font-weight:700; box-shadow:inset 0 0 0 3px rgba(255,255,255,.18);
}
.report-title { margin:0 72px 10px 0; color:var(--ink); font-size:clamp(1.7rem,4vw,2.7rem); line-height:1.2; letter-spacing:.04em; }
.title-rule { width:100%; height:3px; margin:18px 0 24px; border:0; background:linear-gradient(90deg,var(--cinnabar),var(--gold) 34%,transparent 82%); }
.report-meta { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px 18px; margin:0 0 22px; padding:16px 18px; background:var(--paper-2); border:1px solid var(--line); border-radius:12px; }
.meta-row { color:var(--ink-soft); font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif; font-size:.91rem; }
.meta-row strong { color:var(--ink); font-weight:650; }
.report-section { margin:32px 0 0; padding-top:4px; }
.report-section h2 { display:flex; align-items:center; gap:12px; margin:0 0 15px; color:var(--cinnabar-dark); font-size:1.27rem; letter-spacing:.06em; }
.report-section h2::before { content:""; width:8px; height:18px; background:var(--cinnabar); clip-path:polygon(0 0,100% 50%,0 100%); }
.report-section h2::after { content:""; flex:1; height:1px; background:linear-gradient(90deg,var(--line-strong),transparent); }
.report-section h3 { margin:22px 0 10px; color:var(--gold); font-size:1.04rem; }
.report-section p { margin:0 0 13px; text-align:justify; }
.report-section ul { margin:8px 0 16px; padding:0; list-style:none; }
.report-section li { position:relative; margin:7px 0; padding:8px 12px 8px 31px; background:var(--paper-2); border-radius:8px; }
.report-section li::before { content:"◆"; position:absolute; left:12px; top:9px; color:var(--cinnabar); font-size:.72em; }
.report-quote { margin:13px 0 18px; padding:14px 18px; color:var(--ink-soft); background:var(--quote); border-left:4px solid var(--cinnabar); border-radius:0 10px 10px 0; }
.report-quote.classical { color:var(--ink); font-size:1.01rem; letter-spacing:.025em; }
.classical-risk { padding:20px 22px 4px; background:linear-gradient(135deg,var(--risk-bg-a),var(--risk-bg-b)); border:1px solid var(--risk-border); border-radius:14px; }
.classical-risk h2 { margin-top:0; }
.disclaimer { padding:18px 20px 6px; color:var(--ink-soft); background:var(--paper-2); border:1px dashed var(--line-strong); border-radius:12px; font-size:.92rem; }
.rule-id { display:inline-block; padding:0 6px; color:var(--cinnabar-dark); background:var(--cinnabar-soft); border-radius:999px; font-family:ui-monospace,Consolas,monospace; font-size:.78em; }
.report-divider { height:1px; margin:24px 0; border:0; background:var(--line); }
.report-signoff { margin-top:30px; padding-top:18px; color:var(--muted); border-top:1px solid var(--line); text-align:right; font-style:italic; }
@media (max-width:680px) {
  .bz-report { padding:38px 22px 42px; border-radius:14px; }
  .bz-report::before { width:40px; height:40px; top:20px; right:20px; }
  .report-meta { grid-template-columns:1fr; }
}
@media print {
  .bz-report { max-width:none; margin:0; padding:16mm 15mm; border:0; border-radius:0; box-shadow:none; }
  .bz-report, .bz-report * { background:#fff !important; box-shadow:none !important; }
  .bz-report.bz-report, .bz-report.bz-report * {
    --ink:#211f1b; --ink-soft:#413b33; --muted:#504839;
    --cinnabar-dark:#782c20; --gold:#674b08;
    color:#211f1b !important; color-scheme:light;
  }
  .report-section h2, .report-section h3 { break-after:avoid; }
  .report-section li, .report-quote { break-inside:avoid; }
}
"""


def _inline(text: str) -> str:
    escaped = html.escape(text, quote=True)
    escaped = _STRONG_RE.sub(r"<strong>\1</strong>", escaped)
    return _RULE_RE.sub(r'<span class="rule-id">\1</span>', escaped)


def draft_to_html_fragment(draft_text: str, theme: str = "light") -> str:
    """Convert the controlled draft syntax into a styled, safe HTML fragment."""
    mode = "dark" if theme == "dark" else "light"
    report_tag = f'<article class="bz-report theme-{mode}" data-bz-theme="{mode}">'
    out: list[str] = [f"<style>{REPORT_CSS}</style>", report_tag]
    list_open = False
    meta_open = False
    section_open = False
    current_classical = False
    after_title = False

    def close_list() -> None:
        nonlocal list_open
        if list_open:
            out.append("</ul>")
            list_open = False

    def close_meta() -> None:
        nonlocal meta_open
        if meta_open:
            out.append("</div>")
            meta_open = False

    def close_section() -> None:
        nonlocal section_open, current_classical
        close_list()
        close_meta()
        if section_open:
            out.append("</section>")
            section_open = False
        current_classical = False

    lines = draft_text.splitlines()
    for raw in lines:
        line = raw.strip()
        if not line:
            close_list()
            continue
        if line in ("—", "---"):
            close_list(); close_meta()
            out.append('<hr class="report-divider">')
            continue
        if line.startswith("# "):
            close_section()
            out.append(f'<h1 class="report-title">{_inline(line[2:])}</h1>')
            out.append('<hr class="title-rule">')
            after_title = True
            continue
        if line.startswith("## "):
            close_section()
            label = line[3:]
            special = ""
            if "古籍" in label or "Classical" in label:
                special = " classical-risk"
                current_classical = True
            elif "免责声明" in label or "Disclaimer" in label:
                special = " disclaimer"
            out.append(f'<section class="report-section{special}"><h2>{_inline(label)}</h2>')
            section_open = True
            after_title = False
            continue
        if line.startswith("### "):
            close_list(); close_meta()
            out.append(f"<h3>{_inline(line[4:])}</h3>")
            continue
        if line.startswith("> "):
            close_list(); close_meta()
            classical = " classical" if current_classical else ""
            out.append(f'<blockquote class="report-quote{classical}">{_inline(line[2:])}</blockquote>')
            continue
        if line.startswith("- "):
            close_meta()
            if not list_open:
                out.append("<ul>")
                list_open = True
            out.append(f"<li>{_inline(line[2:])}</li>")
            continue
        if after_title and line.startswith("**") and line.count("**") >= 2:
            close_list()
            if not meta_open:
                out.append('<div class="report-meta">')
                meta_open = True
            out.append(f'<div class="meta-row">{_inline(line)}</div>')
            continue
        close_list(); close_meta()
        css = "report-signoff" if line.startswith(("本报告由", "Prepared and reviewed", "Generated locally")) else ""
        out.append(f'<p class="{css}">{_inline(line)}</p>')

    close_section()
    out.append("</article>")
    return "\n".join(out)


def draft_to_html_document(draft_text: str, lang: str = "中文",
                           theme: str = "light") -> str:
    """Return a standalone UTF-8 HTML report suitable for print or delivery."""
    title = "八字命理咨询报告" if lang == "中文" else "Bazi Consultation Report"
    mode = "dark" if theme == "dark" else "light"
    paper = "#16120C" if mode == "dark" else "#f6f0e4"
    # Page-level styles live here (not in REPORT_CSS) so the embedded Streamlit
    # preview never restyles the host app's body or :root.
    page_css = (
        "* { box-sizing:border-box; }"
        f"body {{ margin:0; padding:28px 14px; background:{paper};"
        f" color-scheme:{mode}; }}"
        "@media print { body { background:#fff; padding:0; } }"
    )
    return "\n".join([
        "<!doctype html>",
        f'<html lang="{"zh" if lang == "中文" else "en"}">',
        "<head>", '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        f"<title>{html.escape(title)}</title>",
        f"<style>{page_css}</style>", "</head>",
        "<body>", draft_to_html_fragment(draft_text, theme), "</body>", "</html>",
    ])
