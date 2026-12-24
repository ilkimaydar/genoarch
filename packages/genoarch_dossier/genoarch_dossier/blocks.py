"""Neutral document blocks: the one place that decides what each section shows. The Markdown and HTML renderers only serialise these blocks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Union

from .canonical import format_number
from .model import Dossier, Gap, Pin, Row, Section, Step


@dataclass(frozen=True)
class Cell:
    """A table cell: its text and, for a status cell, the state that styles it."""

    text: str
    state: Optional[str] = None


@dataclass(frozen=True)
class Para:
    """A paragraph. `state` styles a status line."""

    text: str
    state: Optional[str] = None


@dataclass(frozen=True)
class Bullets:
    """A bulleted list. `label` is a short lead-in shown above it."""

    items: tuple[str, ...]
    label: Optional[str] = None


@dataclass(frozen=True)
class Table:
    """A table with a caption, header cells and rows. The first cell of each row is its row header."""

    caption: str
    headers: tuple[str, ...]
    rows: tuple[tuple[Cell, ...], ...]


@dataclass(frozen=True)
class Sub:
    """A subsection (a heading one level below the section) holding blocks."""

    anchor: str
    title: str
    blocks: "tuple[Block, ...]"
    state: Optional[str] = None


Block = Union[Para, Bullets, Table, Sub]


def value_text(row: Row) -> str:
    """The value of a row as written: numbers by `format_number`, text as given."""
    return row.value if isinstance(row.value, str) else format_number(row.value)


def resolves_text(gap: Gap) -> str:
    """What would resolve a gap, one sentence per action; empty for a stated limit."""
    parts = [r.action + (f" ({r.detail})" if r.detail else "") for r in gap.resolves_with]
    return " ".join(part if part.endswith((".", ")")) else part + "." for part in parts) if parts else ""


def source_text(row: Row) -> str:
    """The source of a row with its pin and provenance ids."""
    extra = ([f"pin {row.pin}"] if row.pin else []) + list(row.prov)
    return row.source + (f" [{'; '.join(extra)}]" if extra else "")


def gaps_table(caption: str, gaps: tuple[Gap, ...], with_stage: bool) -> Table:
    """Table of gaps: why nothing is shown, and what would resolve it."""
    headers = (("Step",) if with_stage else ()) + ("Kind", "Code", "Reason", "What would resolve it")
    rows = []
    for gap in gaps:
        lead = (Cell(gap.stage),) if with_stage else ()
        rows.append(lead + (Cell(gap.kind), Cell(gap.code), Cell(gap.detail), Cell(resolves_text(gap) or "Not applicable to a stated limit.")))
    return Table(caption, headers, tuple(rows))


def rows_table(step: Step) -> Table:
    """Evidence rows of one step."""
    rows = tuple(
        (Cell(r.label), Cell(value_text(r)), Cell(r.unit or ""), Cell(source_text(r)), Cell(r.as_of), Cell(r.basis), Cell(r.note or "")) for r in step.rows
    )
    return Table(f"Evidence rows from {step.stage}", ("Evidence", "Value", "Unit", "Source", "As of", "Basis", "Note"), rows)


def step_block(step: Step) -> Sub:
    """One step inside an evidence section: its state, note, summary, evidence rows and gaps."""
    blocks: list[Block] = [Para(f"Status: {step.status} (upstream status {step.upstream_status})", step.status)]
    if step.note:
        blocks.append(Para(step.note))
    if step.summary:
        blocks.append(Para(step.summary))
    if step.rows:
        blocks.append(rows_table(step))
    if step.gaps:
        blocks.append(gaps_table(f"Reasons and limits stated by {step.stage}", step.gaps, False))
    return Sub(f"step-{step.stage}", f"{step.stage} {step.title}", tuple(blocks), step.status)


def pins_table(pins: tuple[Pin, ...]) -> Table:
    """Resource versions read: version, kind, dates, licence class and the attribution as the registry states it."""
    rows = tuple(
        (
            Cell(p.resource),
            Cell(p.version_label),
            Cell(p.version_kind),
            Cell(p.published_at),
            Cell(p.retrieved_at),
            Cell(p.licence_class),
            Cell(p.attribution),
            Cell(p.pin_id),
        )
        for p in pins
    )
    return Table(
        "Resource versions read for this run",
        ("Resource", "Version", "Version kind", "Published or observed", "Retrieved", "Licence class", "Attribution", "Pin"),
        rows,
    )


def provenance_rows(dossier: Dossier) -> tuple[tuple[str, str], ...]:
    """The identity of the run and of this document, as label and value pairs."""
    return (
        ("Case id", dossier.run.case_id),
        ("Run id", dossier.run.run_id),
        ("Knowledge as of", dossier.run.knowledge_asof),
        ("Assembled at", dossier.run.assembled_at),
        ("Input hash (sha256)", dossier.hashes.input_sha256),
        ("Content hash (sha256)", dossier.hashes.content_sha256),
        ("Generator", f"{dossier.generator_name} {dossier.generator_version}"),
        ("Schema", dossier.schema),
    )


def section_blocks(section: Section, dossier: Dossier) -> tuple[Block, ...]:
    """The blocks of one section, in reading order. Every non-reported step keeps its own reason and its resolution here."""
    blocks: list[Block] = []
    if section.status_note:
        blocks.append(Para(section.status_note))
    if section.id == "run_status":
        rows = tuple((Cell(s.stage), Cell(s.title), Cell(s.status, s.status), Cell(s.upstream_status)) for s in section.steps)
        blocks.append(Table("Status of each step in this run", ("Step", "Name", "Status", "Upstream status"), rows))
    elif section.id == "abstentions_limits":
        if section.gaps:
            blocks.append(gaps_table("Abstentions, denials, steps not run and stated limits", section.gaps, True))
    elif section.id == "versions":
        rows = tuple((Cell(s.stage), Cell(s.title), Cell(s.model_version or "not stated"), Cell(s.guarantee or "not stated")) for s in section.steps)
        blocks.append(Table("Models and guarantees as each step reported them", ("Step", "Name", "Model version", "Guarantee"), rows))
        blocks.append(pins_table(dossier.pins))
    elif section.id == "provenance":
        blocks.append(
            Table("Identity of the run and of this document", ("Item", "Value"), tuple((Cell(label), Cell(value)) for label, value in provenance_rows(dossier)))
        )
        if dossier.built_from:
            blocks.append(Bullets(dossier.built_from, "Inputs this document was built from"))
    elif section.id == "review":
        if section.reviews:
            rows = tuple(
                (Cell(r.variant_id), Cell(r.state), Cell(r.decision), Cell(r.reason_code), Cell(r.reviewer), Cell(r.decided_at)) for r in section.reviews
            )
            blocks.append(
                Table("Research decisions recorded by named investigators", ("Variant", "State", "Decision", "Reason code", "Reviewer", "Decided on"), rows)
            )
        else:
            blocks.append(gaps_table("Why no review is shown", section.gaps, False))
    elif section.id == "how_to_read":
        blocks.append(Bullets(section.notes))
    else:
        if section.rows:
            rows = tuple((Cell(r.label), Cell(value_text(r)), Cell(r.source), Cell(r.as_of)) for r in section.rows)
            blocks.append(Table("Coverage by gene, as the source reported it", ("Gene", "Statement", "Source", "As of"), rows))
        blocks.extend(step_block(step) for step in section.steps)
    if section.limits:
        blocks.append(Bullets(section.limits, "Limits of this section"))
    return tuple(blocks)


def toc(dossier: Dossier) -> tuple[tuple[str, str, str], ...]:
    """(anchor, title, status) of each section."""
    return tuple((f"sec-{s.id}", s.title, s.status) for s in dossier.sections)


__all__ = ["Block", "Bullets", "Cell", "Para", "Sub", "Table", "provenance_rows", "section_blocks", "toc", "value_text"]
