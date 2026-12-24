"""Assembler: validated input to dossier. Deterministic: no clock, no network, no language model, no random choice.

Text comes from three places only: fixed texts of this package, text the stages wrote (passed through as they wrote it), and templates filled with
identifiers. Nothing is summed, averaged, ranked or counted here, so no number in the dossier is produced by this package.
"""

from __future__ import annotations

import dataclasses
from typing import Any

from . import constants as C
from .canonical import sha256_hex
from .model import Dossier, DossierInput, Gap, Hashes, Resolution, Review, Row, Section, Step, parse_input, to_plain
from .wording import required_limits

_STRIPPED = dict(summary=None, note=None, limits=(), pins=(), prov=(), rows=(), gaps=())


def worst(statuses: list[str]) -> str:
    """The most severe of the given section states (DENIED over ABSTAINED over NOT_RUN over REPORTED); REPORTED for none."""
    return max(statuses, key=C.SEVERITY.__getitem__) if statuses else C.REPORTED


def _with_resolution(gap: Gap) -> Gap:
    """Make sure an abstention, denial or not-run gap says what would resolve it, using only the stage's own words or a fixed sentence."""
    if gap.kind == "limit" or gap.resolves_with:
        return gap
    if gap.blocked_by:
        steps = tuple(Resolution(C.BLOCKED_RESOLUTION.format(stage=stage), None) for stage in gap.blocked_by)
    else:
        steps = (Resolution(C.OWN["no_resolution"], None),)
    return dataclasses.replace(gap, resolves_with=steps)


def _prepare(step: Step) -> Step:
    return dataclasses.replace(step, gaps=tuple(_with_resolution(gap) for gap in step.gaps))


def _coverage_rows(inp: DossierInput) -> tuple[Row, ...]:
    rows = []
    for item in inp.coverage:
        text = C.COVERAGE_TEXT[item.state].format(gene=item.gene, ref=item.source, detail=item.detail or "")
        rows.append(Row("S02", item.gene, text, None, item.source, item.as_of, "reported_by_source", None, (), None))
    return tuple(rows)


def _review_gap() -> Gap:
    return Gap(C.REVIEW_STAGE, "not_run", "no_review_recorded", C.OWN["no_review"], (Resolution(C.OWN["no_review_resolution"], None),), (), {})


def _limits(section_id: str, steps: tuple[Step, ...]) -> tuple[str, ...]:
    """The required limits sentences of the section, then the limits its steps stated (first occurrence of each text only)."""
    out = list(required_limits(section_id))
    for step in steps:
        out.extend(text for text in step.limits if text not in out)
    return tuple(out)


def _section(spec_id: str, title: str, status: str, steps: tuple[Step, ...] = (), **extra: Any) -> Section:
    note = extra.pop("status_note", C.SECTION_STATUS_NOTES.get(status))
    base: dict[str, Any] = dict(notes=(), rows=(), reviews=(), gaps=())
    base.update(extra)
    return Section(spec_id, title, status, note, limits=_limits(spec_id, steps), steps=steps, **base)


def assemble(inp: DossierInput, input_sha256: str) -> Dossier:
    """Build the dossier from a validated input. `input_sha256` is the hash of the canonical parsed input (see `build`)."""
    steps = tuple(_prepare(step) for step in inp.steps)
    by_stage = {step.stage: step for step in steps}
    ledger = tuple(gap for step in steps for gap in step.gaps)
    review_gaps = () if inp.reviews else (_review_gap(),)
    sections = []
    for section_id, title, stages in C.SECTIONS:
        chosen = tuple(by_stage[stage] for stage in stages)
        status = worst([step.status for step in chosen])
        if section_id == "run_status":
            sections.append(
                _section(section_id, title, C.REPORTED, tuple(dataclasses.replace(step, **_STRIPPED) for step in steps), status_note=C.OWN["run_status_note"])
            )
        elif section_id == "abstentions_limits":
            sections.append(
                _section(section_id, title, C.REPORTED, gaps=ledger + review_gaps, status_note=None if ledger + review_gaps else C.OWN["ledger_empty"])
            )
        elif section_id == "coverage":
            rows = _coverage_rows(inp)
            sections.append(
                _section(
                    section_id,
                    title,
                    status,
                    chosen,
                    rows=rows,
                    status_note=C.SECTION_STATUS_NOTES.get(status) if status != C.REPORTED or rows else C.OWN["no_coverage"],
                )
            )
        elif section_id == "review":
            reviews = tuple(Review(r.variant_id, r.state, r.decision, r.reason_code, r.reviewer, r.decided_at) for r in inp.reviews)
            sections.append(
                _section(
                    section_id,
                    title,
                    C.REPORTED if reviews else C.NOT_RUN,
                    reviews=reviews,
                    gaps=review_gaps,
                    status_note=None if reviews else C.OWN["no_review"],
                )
            )
        elif section_id == "how_to_read":
            notes = tuple(
                C.FIXED[key] for key in ("research_report", "reading_negative", "reading_positive", "reading_abstain", "signoff_note", "secondary_not_sought")
            )
            notes += tuple(C.OWN[key] for key in ("status_reported", "status_abstained", "status_not_run", "status_denied"))
            sections.append(_section(section_id, title, C.REPORTED, notes=notes, status_note=None))
        elif section_id == "versions":
            versioned = tuple(dataclasses.replace(step, **_STRIPPED) for step in steps if step.model_version is not None or step.guarantee is not None)
            sections.append(_section(section_id, title, C.REPORTED, versioned, status_note=None))
        elif section_id == "provenance":
            sections.append(_section(section_id, title, C.REPORTED, status_note=None))
        else:
            sections.append(_section(section_id, title, status, chosen))
    body = Dossier(
        C.DOSSIER_SCHEMA,
        C.GENERATOR_NAME,
        C.GENERATOR_VERSION,
        "en",
        C.TITLE,
        C.RUO_NOTICE,
        C.OWN["ai_use"],
        C.OWN["sharing"],
        inp.synthetic,
        inp.synthetic_label,
        inp.run,
        inp.built_from,
        Hashes(input_sha256, ""),
        tuple(sections),
        inp.pins,
    )
    return dataclasses.replace(body, hashes=Hashes(input_sha256, content_hash(body)))


def content_hash(dossier: Dossier) -> str:
    """Hash of the dossier with its own content hash blanked, so the hash can sit inside the document it covers."""
    return sha256_hex(to_plain(dataclasses.replace(dossier, hashes=Hashes(dossier.hashes.input_sha256, ""))))


def verify_content_hash(dossier: Dossier) -> bool:
    """True when the dossier's content hash matches its content."""
    return dossier.hashes.content_sha256 == content_hash(dossier)


def assemble_raw(raw: Any) -> Dossier:
    """Validate a parsed input and assemble it, with no guard run (the guards are in `build`). Used by tests that probe the assembler alone."""
    return assemble(parse_input(raw), sha256_hex(raw))
