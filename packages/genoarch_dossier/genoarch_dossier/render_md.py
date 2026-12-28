"""Markdown renderer: deterministic text from the dossier blocks. Text from stages is escaped so it cannot make links, emphasis, tables or HTML."""

from __future__ import annotations

from .blocks import Block, Bullets, Para, Sub, Table, provenance_rows, section_blocks
from .model import Dossier

_ESCAPES = str.maketrans({"\\": "\\\\", "*": "\\*", "`": "\\`", "[": "\\[", "]": "\\]", "<": "&lt;", ">": "&gt;"})


def md_text(text: str) -> str:
    """Escape Markdown and HTML syntax in a text and collapse its white space to single spaces."""
    return " ".join(text.translate(_ESCAPES).split())


def md_cell(text: str) -> str:
    """Escape a table cell: as `md_text`, and the pipe character."""
    return md_text(text).replace("|", "\\|")


def notice_block(notice: str) -> list[str]:
    """The research-use-only notice as a block quote, headline in bold."""
    lines = notice.split("\n")
    out = [f"> **{lines[0]}**"]
    out.extend(f"> {line}" if line else ">" for line in lines[1:])
    return out


def _block(block: Block, level: int) -> list[str]:
    if isinstance(block, Para):
        return [md_text(block.text), ""]
    if isinstance(block, Bullets):
        head = [f"**{md_text(block.label)}**", ""] if block.label else []
        return head + [f"- {md_text(item)}" for item in block.items] + [""]
    if isinstance(block, Table):
        out = [
            f"**{md_text(block.caption)}**",
            "",
            "| " + " | ".join(md_cell(h) for h in block.headers) + " |",
            "| " + " | ".join("---" for _ in block.headers) + " |",
        ]
        out.extend("| " + " | ".join(md_cell(cell.text) for cell in row) + " |" for row in block.rows)
        return out + [""]
    assert isinstance(block, Sub)
    out = [f"{'#' * level} {md_text(block.title)}", ""]
    for inner in block.blocks:
        out.extend(_block(inner, level + 1))
    return out


def render_markdown(dossier: Dossier) -> str:
    """Render the dossier as Markdown: notice, title, contents, sections, notice again, disclosure and identity lines. LF line ends, one final newline."""
    lines = notice_block(dossier.ruo_notice) + ["", f"# {md_text(dossier.title)}", ""]
    run = dossier.run
    lines += [md_text(f"Case {run.case_id}; run {run.run_id}; knowledge as of {run.knowledge_asof}; assembled {run.assembled_at}."), ""]
    if dossier.synthetic and dossier.synthetic_label:
        lines += [f"> {md_text(dossier.synthetic_label)}", ""]
    lines += ["**Contents and section states**", ""] + [f"- {md_text(s.title)}: {s.status}" for s in dossier.sections] + [""]
    for section in dossier.sections:
        lines += [f"## {md_text(section.title)}", "", f"Section status: {section.status}", ""]
        for block in section_blocks(section, dossier):
            lines.extend(_block(block, 3))
    lines += ["---", ""] + notice_block(dossier.ruo_notice) + ["", md_text(dossier.ai_use), "", md_text(dossier.sharing_note), ""]
    lines += ["**Provenance footer**", ""] + [f"- {md_text(label)}: {md_text(value)}" for label, value in provenance_rows(dossier)]
    return "\n".join(lines) + "\n"


__all__ = ["md_cell", "md_text", "notice_block", "render_markdown"]
