"""Self-contained HTML renderer: one file, inline stylesheet, no script, no remote resource, no web font, no image.

Layout follows the SI1 design tokens (plain surfaces, no icons, no colour-only states: each state is a text label with its own border style).
The page has one h1, one h2 per section and h3 per step, tables with captions and header cells, a skip link, landmarks, and a print stylesheet
that repeats a short research-use-only header and footer on every printed page.
"""

from __future__ import annotations

import html

from .blocks import Block, Bullets, Cell, Para, Sub, Table, provenance_rows, section_blocks, toc
from .model import Dossier

# SI1 design tokens (SI1_examples/design_tokens.json); contrast of each declared text pair is checked by a test.
TOKENS = {
    "bg": "#ffffff",
    "surface": "#f6f7f8",
    "ink": "#14171a",
    "ink2": "#4a5159",
    "ink3": "#5f666f",
    "rule": "#d9dde1",
    "accent": "#1f4e79",
    "accent-tint": "#e8eef5",
    "warn": "#8a4b00",
    "warn-tint": "#fbf1e3",
}
CSS = """
:root{--bg:#ffffff;--surface:#f6f7f8;--ink:#14171a;--ink2:#4a5159;--ink3:#5f666f;--rule:#d9dde1;--accent:#1f4e79;--accent-tint:#e8eef5;--warn:#8a4b00;--warn-tint:#fbf1e3}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;line-height:1.5}
.wrap{max-width:64rem;margin:0 auto;padding:1rem 1.25rem 3rem}
.skip{position:absolute;left:-999rem}
.skip:focus{left:1rem;top:1rem;z-index:10;background:var(--accent-tint);color:var(--ink);padding:.5rem .75rem}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.ruo{border:2px solid var(--warn);background:var(--warn-tint);color:var(--ink);padding:.5rem 1rem;margin:1rem 0}
.ruo p{margin:.5rem 0}
.synthetic{border:2px dashed var(--accent);background:var(--accent-tint);padding:.5rem 1rem;margin:1rem 0}
h1{font-size:1.7rem;margin:1rem 0 .25rem}
h2{font-size:1.35rem;margin:2.25rem 0 .5rem;padding-top:1rem;border-top:1px solid var(--rule)}
h3{font-size:1.1rem;margin:1.25rem 0 .5rem}
.meta,.section-status{color:var(--ink2)}
nav.toc ol{margin:.5rem 0;padding-left:1.5rem}
table{border-collapse:collapse;width:100%;margin:.75rem 0;font-size:.92rem}
caption{text-align:left;font-weight:600;color:var(--ink2);padding:.25rem 0}
th,td{border:1px solid var(--rule);padding:.35rem .5rem;text-align:left;vertical-align:top;overflow-wrap:anywhere}
thead th{background:var(--surface);overflow-wrap:normal}
tbody th{font-weight:600;background:var(--surface)}
.state{display:inline-block;padding:0 .4rem;border:2px solid var(--ink);font-weight:600}
.state-ABSTAINED{border-style:dashed;border-color:var(--accent);color:var(--accent)}
.state-NOT_RUN{border-style:dotted;border-color:var(--ink3);color:var(--ink3)}
.state-DENIED{border-style:double;border-width:4px;border-color:var(--warn);color:var(--warn)}
.card{border:2px solid var(--rule);padding:.25rem 1rem .5rem;margin:1rem 0}
.card.card-ABSTAINED{border-style:dashed;border-color:var(--accent)}
.card.card-NOT_RUN{border-style:dotted;border-color:var(--ink3)}
.card.card-DENIED{border-style:double;border-width:4px;border-color:var(--warn)}
.limits{background:var(--surface);padding:.5rem 1rem .5rem 2rem;border-left:4px solid var(--accent)}
.limits-label{font-weight:600;margin-bottom:0}
footer{margin-top:3rem;border-top:2px solid var(--ink);padding-top:1rem}
dl.identity{display:grid;grid-template-columns:max-content 1fr;gap:.25rem 1rem}
dl.identity dt{font-weight:600}
dl.identity dd{margin:0;overflow-wrap:anywhere}
.print-head,.print-foot{display:none}
@page{margin:18mm 14mm 18mm}
@media print{
body{font-size:10.5pt;color:#000;background:#fff}
.skip,nav.toc{display:none}
.wrap{max-width:none;padding:0}
.print-head,.print-foot{display:block;position:fixed;left:0;right:0;font-size:8pt;background:#fff;border-color:#000}
.print-head{top:0;border-bottom:1px solid #000;padding-bottom:2pt}
.print-foot{bottom:0;border-top:1px solid #000;padding-top:2pt}
.ruo,.synthetic{background:#fff;border-color:#000}
table,tr,.card,.limits{break-inside:avoid}
h2,h3,caption,.section-status{break-after:avoid}
table{font-size:9pt}
th,td{padding:2pt 4pt}
h2{break-before:auto}
.state,.state-ABSTAINED,.state-NOT_RUN,.state-DENIED{color:#000;border-color:#000}
.card,.card.card-ABSTAINED,.card.card-NOT_RUN,.card.card-DENIED{border-color:#000}
.limits{background:#fff;border-left-color:#000}
}
"""


def esc(text: str) -> str:
    """Escape text for HTML content and attribute values."""
    return html.escape(text, quote=True)


def state_span(state: str) -> str:
    """A state as a text label with its border style (never colour alone)."""
    return f'<span class="state state-{esc(state)}">{esc(state)}</span>'


def notice_html(notice: str) -> str:
    """The research-use-only notice as a labelled note: headline in bold, then its paragraphs."""
    head, _, rest = notice.partition("\n\n")
    paras = "".join(f"<p>{esc(p)}</p>" for p in rest.split("\n\n"))
    return f'<div class="ruo" role="note" aria-label="Research use only notice"><p><strong>{esc(head)}</strong></p>{paras}</div>'


def _cell(cell: Cell, header: bool) -> str:
    inner = state_span(cell.state) if cell.state else esc(cell.text)
    return f'<th scope="row">{inner}</th>' if header else f"<td>{inner}</td>"


def _table(table: Table) -> str:
    head = "".join(f'<th scope="col">{esc(h)}</th>' for h in table.headers)
    body = "".join("<tr>" + "".join(_cell(cell, index == 0) for index, cell in enumerate(row)) + "</tr>" for row in table.rows)
    return f"<table><caption>{esc(table.caption)}</caption><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _para(para: Para) -> str:
    if para.state and para.text.startswith(f"Status: {para.state}"):
        rest = para.text[len(f"Status: {para.state}") :]
        return f"<p>Status: {state_span(para.state)}{esc(rest)}</p>"
    return f"<p>{esc(para.text)}</p>"


def _block(block: Block) -> str:
    if isinstance(block, Para):
        return _para(block)
    if isinstance(block, Bullets):
        label = f'<p class="limits-label">{esc(block.label)}</p>' if block.label else ""
        return f'{label}<ul class="limits">' + "".join(f"<li>{esc(item)}</li>" for item in block.items) + "</ul>"
    if isinstance(block, Table):
        return _table(block)
    assert isinstance(block, Sub)
    state = f" card-{esc(block.state)}" if block.state else ""
    inner = "".join(_block(item) for item in block.blocks)
    return f'<div class="card{state}"><h3 id="{esc(block.anchor)}">{esc(block.title)}</h3>{inner}</div>'


def render_html(dossier: Dossier) -> str:
    """Render the dossier as one self-contained HTML5 document. LF line ends, one final newline, no clock, no script, no remote resource."""
    run = dossier.run
    sections = []
    for section in dossier.sections:
        body = "".join(_block(block) for block in section_blocks(section, dossier))
        sections.append(
            f'<section id="sec-{esc(section.id)}" aria-labelledby="h-{esc(section.id)}"><h2 id="h-{esc(section.id)}">{esc(section.title)}</h2>'
            f'<p class="section-status">Section status: {state_span(section.status)}</p>{body}</section>'
        )
    contents = "".join(f'<li><a href="#{esc(anchor)}">{esc(title)}</a> {state_span(status)}</li>' for anchor, title, status in toc(dossier))
    identity = "".join(f"<dt>{esc(label)}</dt><dd>{esc(value)}</dd>" for label, value in provenance_rows(dossier))
    synthetic = f'<p class="synthetic" role="note">{esc(dossier.synthetic_label or "")}</p>' if dossier.synthetic else ""
    headline = dossier.ruo_notice.split("\n", 1)[0]
    title = f"{dossier.title} - {run.case_id}"
    parts = [
        "<!DOCTYPE html>",
        f'<html lang="{esc(dossier.language)}">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f'<meta name="generator" content="{esc(dossier.generator_name)} {esc(dossier.generator_version)}">',
        f"<title>{esc(title)}</title>",
        f"<style>{CSS}</style>",
        "</head>",
        "<body>",
        f'<div class="print-head" aria-hidden="true">{esc(headline)}. Case {esc(run.case_id)}; run {esc(run.run_id)}.</div>',
        f'<div class="print-foot" aria-hidden="true">{esc(headline)}. Run {esc(run.run_id)}; input hash {esc(dossier.hashes.input_sha256)}.</div>',
        '<a class="skip" href="#main">Skip to the report</a>',
        '<div class="wrap">',
        notice_html(dossier.ruo_notice),
        "<header>",
        f"<h1>{esc(dossier.title)}</h1>",
        f'<p class="meta">Case {esc(run.case_id)}; run {esc(run.run_id)}; knowledge as of {esc(run.knowledge_asof)}; assembled {esc(run.assembled_at)}.</p>',
        synthetic,
        f'<nav class="toc" aria-label="Sections of this document"><ol>{contents}</ol></nav>',
        "</header>",
        '<main id="main">',
        *sections,
        "</main>",
        "<footer>",
        notice_html(dossier.ruo_notice),
        f'<p class="ai-use">{esc(dossier.ai_use)}</p>',
        f'<p class="sharing">{esc(dossier.sharing_note)}</p>',
        f'<dl class="identity">{identity}</dl>',
        "</footer>",
        "</div>",
        "</body>",
        "</html>",
    ]
    return "\n".join(part for part in parts if part) + "\n"
