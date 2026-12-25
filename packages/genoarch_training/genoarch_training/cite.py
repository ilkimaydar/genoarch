"""Citation text for what a run used: the "Cite this run" block (SL11 sections 2 and 4.2; backlog B13, offline part; acceptance test AT9).

Input: the dictionary form of a `genoarch_dag` run record (the one `genoarch_prov.build_run_crate` takes), optionally the run's provenance events, and a
citation table. Output: `CiteBlock` (platform, run, resources used), rendered as plain text and as Markdown.

Rules kept here:
* Only pins that were really used are cited: a pin whose as-of mode is `refused`, or that has no SHA-256, goes to `not_cited` with its reason (the run crate
  of `genoarch_prov` withholds the same pins).
* The record's `case_ref`, `governance_id` and input hashes never appear in the block (SF5 manifest item M14, as `genoarch_prov` keeps it). The case id is only
  printed when the caller passes one, which is for a SYNTHETIC demo case.
* Where no citation or attribution statement is on file for a resource, the block says UNVERIFIED and lists the resource under `missing`; nothing is guessed.
* When events are passed they are verified with `genoarch_prov.verify_events` first; a broken chain raises `CiteError`.

`ResourceCitation` is an **integration shim**: A10's resource table has `citation` and `attribution_req` fields, but `genoarch_resources.Resource` has neither,
so the citation table is this package's own (`CitationTable`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Optional

from genoarch_prov import verify_events
from pydantic import Field

from ._base import ShortText, StrictModel, md_code, md_text
from .docs import RUO_LINE

UNVERIFIED_CITATION = "UNVERIFIED: no citation is on file for this resource"
UNVERIFIED_STATEMENT = "UNVERIFIED: no attribution statement is on file for this resource"
# Wording is this package's draft: A9's approved research-use-only notice is awaiting legal review, so none is built in (see `genoarch_qa`).
DEFAULT_STATEMENTS = ("Research use only. Not for clinical use.", "Results are ranked hypotheses for research, not clinical findings.")
SYNTHETIC_STATEMENT = "Synthetic case: not a person."


class CiteError(ValueError):
    """The run record or its events cannot be cited (a broken provenance chain, a record without pins or run id)."""


class ResourceCitation(StrictModel):
    """What a block needs to cite one resource (integration shim for A10's `citation` and `attribution_req`): the citation string, the attribution statement
    the licence requires, and the terms line. Any of the three may be absent; the block then says UNVERIFIED."""

    resource: ShortText
    citation: Optional[ShortText] = None
    attribution_statement: Optional[ShortText] = None
    terms: Optional[ShortText] = None
    used_for: Optional[ShortText] = None


class CitationTable(StrictModel):
    """Citation records keyed by resource id. A file may start with a `_label` (the worked example's does)."""

    label: Optional[str] = Field(default=None, alias="_label")
    entries: list[ResourceCitation] = Field(default_factory=list)

    def get(self, resource: str) -> Optional[ResourceCitation]:
        """The entry for a resource id, or None."""
        for e in self.entries:
            if e.resource == resource:
                return e
        return None


class CitedResource(StrictModel):
    """One resource of a block: id, the pin as recorded, the citation and statement, and where they were missing."""

    id: ShortText
    pinned_version: ShortText
    pin_kind: ShortText
    retrieved: Optional[ShortText] = None
    licence_class: Optional[ShortText] = None
    citation: ShortText
    attribution_statement: ShortText
    terms: Optional[ShortText] = None
    used_for: Optional[ShortText] = None


class NotCited(StrictModel):
    """A pin of the run that is not cited, and why."""

    id: ShortText
    reason: ShortText


class PlatformInfo(StrictModel):
    """`platform` of the block (SL11 section 2: version and doi; the SL11 example file adds name and citation_file). Until the owner sets them (D-SL11-8) the
    values are the placeholders of the example file."""

    name: ShortText
    version: ShortText
    doi: ShortText
    citation_file: Optional[ShortText] = None


class RunInfo(StrictModel):
    """`run` of the block (SL11 section 2: run_id, spec_hash, as_of; the SL11 example file adds case_id and stages_run)."""

    run_id: ShortText
    spec_hash: ShortText
    as_of: ShortText
    case_id: Optional[ShortText] = None
    stages_run: list[ShortText]


class CiteBlock(StrictModel):
    """The "Cite this run" block. The nesting follows SL11 section 2: `platform`, `run`, `resources_used`; `not_cited`, `missing` and `statements` are this
    package's additions from the SL11 example file (statements) and from the rules above (not_cited, missing)."""

    platform: PlatformInfo
    run: RunInfo
    resources_used: list[CitedResource]
    not_cited: list[NotCited]
    missing: list[ShortText]
    statements: list[ShortText]


def build_cite_block(
    record: Mapping[str, Any],
    citations: CitationTable,
    *,
    platform_name: str = "<PLATFORM>",
    platform_version: str = "<release tag>",
    platform_doi: str = "<version DOI minted by Zenodo at release>",
    spec_hash: Optional[str] = None,
    case_id: Optional[str] = None,
    synthetic_case: bool = False,
    events: Optional[Sequence[Mapping[str, Any]]] = None,
    statements: Sequence[str] = DEFAULT_STATEMENTS,
) -> CiteBlock:
    """Build the block from a run record. Platform name, version and DOI are placeholders until the owner sets them (D-SL11-8); `spec_hash` comes from the
    case file, because the record keeps only hashes of case inputs and a case reference, which never leave."""
    if events is not None:
        report = verify_events(list(events))
        if not report.ok:
            raise CiteError("the provenance events do not verify, so the run is not cited from them")
    run_id = record.get("run_id")
    pins = record.get("resource_pins")
    if not isinstance(run_id, str) or not isinstance(pins, list):
        raise CiteError("the record needs a run_id and a resource_pins list")
    request = record.get("request") or {}
    as_of = request.get("knowledge_asof") or "latest"
    used: list[CitedResource] = []
    skipped: list[NotCited] = []
    missing: list[str] = []
    for pin in sorted(pins, key=lambda p: str(p.get("resource", ""))):
        rid = str(pin.get("resource", ""))
        if pin.get("asof_mode") == "refused":
            skipped.append(NotCited(id=rid, reason="the as-of mode was refused, so no output used this pin"))
            continue
        if not pin.get("sha256"):
            skipped.append(NotCited(id=rid, reason="the pin has no SHA-256, so it cannot be cited as a pinned version"))
            continue
        entry = citations.get(rid)
        citation = (entry.citation if entry and entry.citation else None) or UNVERIFIED_CITATION
        statement = (entry.attribution_statement if entry and entry.attribution_statement else None) or UNVERIFIED_STATEMENT
        if citation == UNVERIFIED_CITATION or statement == UNVERIFIED_STATEMENT:
            missing.append(rid)
        used.append(
            CitedResource(
                id=rid,
                pinned_version=str(pin.get("pin") or "UNVERIFIED"),
                pin_kind=str(pin.get("pin_kind", "UNVERIFIED")),
                retrieved=pin.get("retrieved"),
                licence_class=pin.get("licence_class"),
                citation=citation,
                attribution_statement=statement,
                terms=entry.terms if entry else None,
                used_for=entry.used_for if entry else None,
            )
        )
    stages = sorted({str(s.get("stage")) for s in record.get("stage_runs", []) if isinstance(s, Mapping) and s.get("status") == "SUCCEEDED" and s.get("stage")})
    texts = list(statements) + ([SYNTHETIC_STATEMENT] if synthetic_case else [])
    return CiteBlock(
        platform=PlatformInfo(name=platform_name, version=platform_version, doi=platform_doi),
        run=RunInfo(
            run_id=run_id,
            spec_hash=spec_hash or "UNVERIFIED: not supplied (the run record does not keep it)",
            as_of=str(as_of),
            case_id=case_id,
            stages_run=stages,
        ),
        resources_used=used,
        not_cited=skipped,
        missing=sorted(set(missing)),
        statements=texts,
    )


def render_plain_text(block: CiteBlock) -> str:
    """The block as plain text: one list, each resource one list item, no table (so a screen reader reads it in order)."""
    pf, run = block.platform, block.run
    lines = [
        f"Cite this run. {pf.name} version {pf.version}, {pf.doi}.",
        f"Run {run.run_id}" + (f", case {run.case_id}" if run.case_id else "") + f", spec hash {run.spec_hash}, knowledge as of {run.as_of}.",
        "Stages that produced an output: " + (", ".join(run.stages_run) or "none") + ".",
        "Resources used:",
    ]
    for r in block.resources_used:
        lines.append(f"- {r.id}, pinned {r.pinned_version} ({r.pin_kind}). {r.citation} {r.attribution_statement}" + (f" Terms: {r.terms}" if r.terms else ""))
    if not block.resources_used:
        lines.append("- none")
    for n in block.not_cited:
        lines.append(f"Not cited: {n.id} ({n.reason}).")
    lines += list(block.statements)
    return "\n".join(lines) + "\n"


def render_markdown(block: CiteBlock) -> str:
    """The same block as Markdown, every value escaped."""
    pf, run = block.platform, block.run
    lines = [
        "## Cite this run",
        "",
        md_text(RUO_LINE),
        "",
        f"{md_text(pf.name)} version {md_text(pf.version)}, {md_text(pf.doi)}.",
        "",
        f"Run {md_code(run.run_id)}" + (f", case {md_code(run.case_id)}" if run.case_id else "") + f", spec hash {md_code(run.spec_hash)}, "
        f"knowledge as of {md_text(run.as_of)}.",
        "",
        "Resources used:",
        "",
    ]
    for r in block.resources_used:
        lines.append(f"- {md_code(r.id)}, pinned {md_code(r.pinned_version)} ({md_text(r.pin_kind)}). {md_text(r.citation)} {md_text(r.attribution_statement)}")
    if not block.resources_used:
        lines.append("- none")
    lines.append("")
    for n in block.not_cited:
        lines.append(f"Not cited: {md_code(n.id)} ({md_text(n.reason)}).")
    lines += [""] + [md_text(s) for s in block.statements] + [""]
    return "\n".join(lines)
