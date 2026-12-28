"""Documentation generated from the registries, as Markdown (SL11 section 4.2; backlog B8, B12 and the manual script of B15).

Pages: one method card per stage (model-card pattern), the known-limitations page, the "understanding results" page from the explanation store (the same
catalogue the product uses), and the manual keyboard and screen-reader script. All text that comes from data is escaped with `md_text` or `md_code`; the
package writes no HTML, so the WCAG 2.2 AA checks of SL11 section 4.4 apply to whatever site tool turns these files into pages (backlog B1, not built).

The renderers are pure: same registry, same bytes. With `strict=True` (the default) a card with an empty required field raises `IncompleteCardError`, which is
the build failure of gate row DG01; with `strict=False` the page is still written, each empty field says UNVERIFIED, and the caller counts the gaps.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ._base import md_code, md_text
from .catalogue import PLAIN_PARTS, Catalogue
from .policy import Problem
from .registry import DocsRegistry, StageEntry, check_complete

RUO_LINE = "Research use only. This page describes software for researchers; it gives no clinical advice."
EMPTY_FIELD = "UNVERIFIED: no text has been supplied for this field."
PART_TITLES = {
    "headline": "In short",
    "what_happened": "What happened",
    "not_meaning": "What this does not mean",
    "what_would_change_it": "What would change it",
    "read_more": "Read more",
}


class IncompleteCardError(ValueError):
    """A method card lacks required fields (gate row DG01). `problems` lists each (stage, field)."""

    def __init__(self, problems: list[Problem]) -> None:
        super().__init__(
            f"{len(problems)} required card field(s) are empty: " + ", ".join(p.path for p in problems[:6]) + (" ..." if len(problems) > 6 else "")
        )
        self.problems = problems


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {md_text(i)}" for i in items) if items else f"- {EMPTY_FIELD}"


def render_method_card(entry: StageEntry) -> str:
    """One stage's method card as Markdown. Empty fields print the UNVERIFIED line."""
    lines = [f"# Method card: {md_code(entry.name)}", "", RUO_LINE]
    if entry.synthetic:
        lines += ["", "SYNTHETIC example stage: invented for tests and the worked example, not a platform stage."]
    lines += [
        "",
        "| Item | Value |",
        "|---|---|",
        f"| Step | {md_text(entry.step)} |",
        f"| Tier | {md_code(entry.tier)} |",
        f"| Typical cost | {md_text(entry.typical_cost) if entry.typical_cost else 'UNVERIFIED'} |",
        f"| Version | {md_text(entry.version) if entry.version else 'UNVERIFIED'} |",
        "",
    ]
    lines += [
        "## Inputs",
        "",
        _bullets(entry.inputs),
        "",
        "## Outputs",
        "",
        _bullets(entry.outputs),
        "",
        "## Resources touched",
        "",
        _bullets(entry.resources),
        "",
        "## Failure classes",
        "",
        _bullets(entry.failure_classes),
        "",
        "## Validation evidence",
        "",
        _bullets(entry.validation_evidence),
        "",
        "## Licences",
        "",
    ]
    if entry.licences:
        lines += ["| Resource | Licence (as in the licence register) |", "|---|---|"] + [
            f"| {md_text(r.resource)} | {md_text(r.licence)} |" for r in entry.licences
        ]
    else:
        lines.append(f"- {EMPTY_FIELD}")
    lines += [
        "",
        "## Version history",
        "",
        _bullets(entry.version_history),
        "",
        "## Limitations",
        "",
        _bullets(entry.limitations),
        "",
        "## AI-use disclosure",
        "",
        md_text(entry.ai_use_disclosure) if entry.ai_use_disclosure.strip() else EMPTY_FIELD,
        "",
    ]
    return "\n".join(lines)


def render_method_cards(registry: DocsRegistry, *, strict: bool = True) -> dict[str, str]:
    """All method cards plus an index, as {file name: text}, in stage order. Raises `IncompleteCardError` in strict mode when a required field is empty."""
    if strict:
        problems = [p for p in check_complete(registry) if p.rule == "RG-01"]
        if problems:
            raise IncompleteCardError(problems)
    pages: dict[str, str] = {}
    index = ["# Stage method cards", "", RUO_LINE, "", "| Step | Stage | Tier | Gaps |", "|---|---|---|---|"]
    for stage in registry.stages:
        pages[f"method_card_{stage.name}.md"] = render_method_card(stage)
        index.append(
            f"| {md_text(stage.step)} | [{md_text(stage.name)}](method_card_{stage.name}.md) | {md_code(stage.tier)} | {len(stage.missing_fields())} |"
        )
    pages["index.md"] = "\n".join(index) + "\n"
    return dict(sorted(pages.items()))


def render_limitations(registry: DocsRegistry) -> str:
    """The known-limitations page built from each stage's limitations (gate row DG13 also wants the UNVERIFIED register and the abstention ledger; those
    inputs are not built here, so the page says which stages have nothing listed)."""
    lines = ["# Known limitations", "", RUO_LINE, ""]
    for stage in registry.stages:
        lines += [f"## {md_code(stage.name)}", "", _bullets(stage.limitations), ""]
    return "\n".join(lines)


def render_understanding_results(cat: Catalogue) -> str:
    """The "understanding results" page: status labels and every card in the explanation store, in the order of the file. The product renders the same cards."""
    lines = ["# Understanding results", "", RUO_LINE, "", "## Step statuses", "", "| Status | Label | What it means |", "|---|---|---|"]
    for status, entry in cat.status_vocabulary.items():
        if isinstance(entry, Mapping):
            lines.append(f"| {md_code(status)} | {md_text(entry['label'])} | {md_text(entry['plain'])} |")
    lines += ["", "## Declined to answer and refusals", ""]
    for card in cat.cards:
        key = card["key"]
        lines += [f"### {md_text(card['plain']['headline'])}", "", f"Step {md_code(key['stage'])}, code {md_code(key['code'])}.", ""]
        for part in PLAIN_PARTS[1:4]:
            lines.append(f"- {PART_TITLES[part]}: {md_text(card['plain'][part])}")
        lines.append("")
    return "\n".join(lines)


def render_manual_script(gate: Mapping[str, Any]) -> str:
    """The manual keyboard and screen-reader script (gate row DG09): the six tasks of the gate file, to be run by a person on one Windows and one Apple
    screen reader and with the keyboard alone, with the tools and versions written in the log."""
    lines = [
        "# Manual accessibility script",
        "",
        RUO_LINE,
        "",
        "Run each task without sighted help: once with the keyboard alone, and once on each screen reader. "
        "Write the names and versions of the tools in the log.",
        "",
    ]
    for task in gate["manual_tasks"]:
        lines.append(f"1. {md_text(task)}")
    lines.append("")
    return "\n".join(lines)


def render_gate_table(gate: Mapping[str, Any]) -> str:
    """The fifteen docs-gate checks as one table: id, check, class."""
    lines = ["| Id | Check | Class |", "|---|---|---|"]
    for check in gate["checks"]:
        lines.append(f"| {md_code(check['id'])} | {md_text(check['name'])} | {md_code(check['class'])} |")
    return "\n".join(lines) + "\n"
