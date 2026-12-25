"""S07 backlog task 3: the reference registry and the resource classes of section 3 (research use only).

The rows are S07 section 3's own: the researcher's rows (class D), Zenodo record 4646823 (CC BY 4.0, class B), and the rest class D, controlled or excluded.
`genoarch_resources.resource` only declares which register rows a function uses and enforces nothing; `reference_resource` here applies that declaration and
adds the runtime gate A10 describes (section 4.1): a reference cannot claim a better class than the registry gives, a controlled source is never ingested, an
excluded source is refused, an as-of run needs a datable pin, and class D content is never persisted (it composes `genoarch_omics.persistence_decision`).

Owner flags of the task: the class of the GTEx open tier and the class of HPA under decision D1. Both are taken from the register's defaults and labelled
DEFAULT_ASSUMED: GTEx summaries stay class D and nothing depends on them (section 3, point 5), HPA stays class C (OD-017). A source whose terms are UNVERIFIED
is class D under OD-031 option A, blocked under B and excluded under C. Nothing here reads terms or accepts them.
"""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Optional, TypeVar

from genoarch_omics import PersistenceDecision, Reference, persistence_decision
from genoarch_resources import ResourceDeclarations, resource
from genoarch_schema.runs import Denial

from .defaults import ASSUMED, AssumedDefaults

F = TypeVar("F", bound=Callable[..., Any])
ORDER = {"A": 0, "B": 1, "C": 2, "D": 3}
"""Restrictiveness of the platform letters (A10 section 4.1): a higher number binds more."""


@dataclass(frozen=True)
class RefResource:
    """One row of the S07 section 3 registry."""

    resource_id: str
    name: str
    status: str
    spec_class: str
    ingest: bool
    published_at: Optional[date]
    note: str
    attribution_required: bool = False


def _row(
    rid: str, name: str, status: str, klass: str, note: str, *, ingest: bool = True, published: Optional[str] = None, attribution: bool = False
) -> RefResource:
    return RefResource(rid, name, status, klass, ingest, date.fromisoformat(published) if published else None, note, attribution)


REGISTRY: dict[str, RefResource] = {
    r.resource_id: r
    for r in (
        _row("byo_rows", "Researcher's own cohort and rows", "SPEC_STATED", "D", "request-scoped, deleted at job end, never re-served (section 3, point 1)"),
        _row(
            "zenodo_4646823",
            "Fibroblast count matrix, Zenodo record 4646823 (file fib_ns--hg19--gencode34, 154 samples, hg19, GENCODE 34, paired-end poly(A))",
            "SPEC_READ",
            "B",
            "CC BY 4.0 on the record page; v1 published 2021-03-30; a newer version exists (section 6)",
            published="2021-03-30",
            attribution=True,
        ),
        _row("zenodo_4646827", "Strand-specific twin, Zenodo record 4646827 (269 samples)", "UNVERIFIED", "D", "licence not shown on the page (section 3)"),
        _row(
            "recount3_monorail",
            "recount3 matrices and the Monorail pipeline",
            "UNVERIFIED",
            "D",
            "recount3 licence UNVERIFIED; GTEx and TCGA derived rows are D",
        ),
        _row(
            "gtex_individual",
            "GTEx individual-level data and raw sequence (dbGaP, controlled)",
            "CONTROLLED",
            "D",
            "never ingested, cached or used to fit a model (section 3)",
            ingest=False,
        ),
        _row(
            "gtex_summaries",
            "GTEx summary tables",
            "UNVERIFIED",
            "D",
            "A10 lists them as class D and the portal disallows automated fetching; nothing depends on them",
        ),
        _row("pride", "PRIDE Archive", "UNVERIFIED", "D", "base URL, rate and licence UNVERIFIED"),
        _row("metabolights", "MetaboLights", "UNVERIFIED", "D", "endpoints and licence UNVERIFIED"),
        _row("metabolomics_workbench", "Metabolomics Workbench", "UNVERIFIED", "D", "endpoints and licence UNVERIFIED"),
        _row("reactome", "Reactome ContentService", "SPEC_READ", "A", "CC0 (section 3)"),
        _row("rhea", "Rhea", "SPEC_READ", "B", "CC BY 4.0 (section 3)", attribution=True),
        _row("hmdb", "HMDB", "EXCLUDED", "D", "CC BY-NC 4.0, excluded (section 3)", ingest=False),
        _row("chebi", "ChEBI", "UNVERIFIED", "D", "licence UNVERIFIED (section 3)"),
        _row(
            "hpa",
            "Human Protein Atlas",
            "DISPUTED",
            "C",
            "CC BY 4.0 on its page, CC BY-SA 3.0 in the Open Targets table: class C until D1 is settled",
            attribution=True,
        ),
    )
}

TOOL_LICENCES: dict[str, tuple[str, str]] = {
    "OUTRIDER": ("MIT", "SPEC_READ"),
    "FRASER": ("MIT", "SPEC_READ"),
    "DROP": ("MIT", "SPEC_READ"),
    "Monorail": ("MIT", "SPEC_READ"),
    "PROTRIDER": ("UNVERIFIED", "UNVERIFIED"),
}
"""S07 section 3 software row: OUTRIDER 1.32.0, FRASER 2.10.0, DROP and Monorail are MIT; PROTRIDER's licence and its CPU or GPU need are UNVERIFIED."""

DECLARATIONS = ResourceDeclarations()


class ResourceRefused(PermissionError):
    """A reference was refused by the registry gate. `code` names the rule; no input value is repeated."""

    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code


@dataclass(frozen=True)
class RegistryClass:
    """The class a resource has for this run and why."""

    resource_id: str
    licence_class: str
    class_source: str
    blocked: Optional[str]
    ingest: bool
    labels: tuple[dict[str, str], ...]


def registry_class(resource_id: str, settings: AssumedDefaults = ASSUMED, human_class: Optional[str] = None) -> RegistryClass:
    """The effective class: a human-recorded class wins; an UNVERIFIED row follows OD-031 (class D, blocked or excluded); other rows keep section 3's class."""
    if resource_id not in REGISTRY:
        raise KeyError("unknown resource id")
    row = REGISTRY[resource_id]
    if human_class is not None:
        if not isinstance(human_class, str) or human_class not in ORDER:  # a refusal with a rule code; the value is not repeated (review VER21-023)
            raise ResourceRefused("HUMAN_CLASS_INVALID", "a class recorded by a person is one of the platform letters A, B, C or D")
        return RegistryClass(resource_id, human_class, "human_read", None, row.ingest, ())
    if row.status == "UNVERIFIED":
        blocked = {"class_d": None, "block": "terms unread: blocked until a human records the class (OD-031)", "exclude": "excluded while unread (OD-031)"}[
            settings.unread_policy
        ]
        source = f"{'DEFAULT_ASSUMED' if settings.option('OD-031') == 'A' else 'OWNER_CHOSEN'}:OD-031"
        return RegistryClass(resource_id, "D", source, blocked, row.ingest, tuple(settings.labels("OD-031")))
    labels = tuple(settings.labels("OD-017")) if row.status == "DISPUTED" else ()
    return RegistryClass(resource_id, row.spec_class, "spec_section_3", None, row.ingest, labels)


def check_reference(
    resource_id: str, reference: Reference, as_of: Optional[date] = None, settings: AssumedDefaults = ASSUMED, human_class: Optional[str] = None
) -> PersistenceDecision:
    """Run the gate for one reference against its registry row; raise `ResourceRefused` with a rule code, else return the persistence decision for content."""
    row = REGISTRY[resource_id]
    cls = registry_class(resource_id, settings, human_class)
    if row.status == "EXCLUDED":
        raise ResourceRefused("RESOURCE_EXCLUDED", "this source is excluded by its terms (section 3)")
    if not cls.ingest:
        raise ResourceRefused("CONTROLLED_NOT_INGESTED", "controlled-access data are never ingested, cached or used to fit shipped models")
    if cls.blocked is not None:
        raise ResourceRefused("TERMS_UNREAD", cls.blocked)
    if reference.kind == "public" and resource_id == "byo_rows":
        raise ResourceRefused("KIND_MISMATCH", "own rows are not a public reference")
    if ORDER[reference.licence_class] < ORDER[cls.licence_class] and reference.kind != "byo":
        raise ResourceRefused("CLASS_CLAIM_TOO_OPEN", f"the registry class is {cls.licence_class}; a reference cannot claim a more open class")
    if as_of is not None and reference.kind == "public":
        published = reference.published_at or row.published_at
        if published is None:
            raise ResourceRefused("NO_DATABLE_PIN", "a resource without a datable pin is denied in an as-of run (A10)")
        if published > as_of:
            raise ResourceRefused("PUBLISHED_AFTER_ASOF", "the reference was published after the as-of date")
    effective = Reference.model_validate({**reference.model_dump(), "licence_class": cls.licence_class if reference.kind != "byo" else reference.licence_class})
    return persistence_decision(effective, "content")


def reference_resource(*resource_ids: str) -> Callable[[F], F]:
    """Declare (through `genoarch_resources.resource`) and enforce the registry rows a function uses. The function must have a `reference` parameter (a
    `genoarch_omics.Reference`), else TypeError when it is decorated. Each call, with the reference given by keyword or by position, runs `check_reference`
    for the first id before the body, with `as_of` and `settings` if given; a call with no `Reference` is refused (REFERENCE_MISSING), never run unchecked
    (review VER21)."""
    unknown = [rid for rid in resource_ids if rid not in REGISTRY]
    if unknown:
        raise KeyError("unknown resource id")

    def decorate(func: F) -> F:
        signature = inspect.signature(func)
        if "reference" not in signature.parameters:
            raise TypeError("a function declared with reference_resource has a `reference` parameter")
        declared = resource(*resource_ids, declarations=DECLARATIONS)(func)

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            bound = signature.bind_partial(*args, **kwargs).arguments
            reference = bound.get("reference")
            if not isinstance(reference, Reference):
                raise ResourceRefused("REFERENCE_MISSING", "the registry gate needs the call's reference (a genoarch_omics.Reference), so the call was not run")
            check_reference(resource_ids[0], reference, bound.get("as_of"), bound.get("settings", ASSUMED))
            return declared(*args, **kwargs)

        setattr(wrapper, "__genoarch_resources__", tuple(sorted(resource_ids)))
        DECLARATIONS.add(wrapper, resource_ids)
        return wrapper  # type: ignore[return-value]

    return decorate


def denial_for(error: ResourceRefused) -> Denial:
    """A refusal as the platform denial `licence_forbids` (the rule code goes in the detail)."""
    return Denial(code="licence_forbids", detail=f"{error.code}: {error}"[:300])


def attribution_status(resource_ids: Iterable[str], strings: Mapping[str, str]) -> dict[str, object]:
    """Which used class B or C resources have an attribution text from a human (none is invented here), and which do not."""
    used = sorted(set(resource_ids))
    rendered = {rid: strings[rid] for rid in used if rid in strings}
    missing = [rid for rid in used if REGISTRY[rid].attribution_required and rid not in strings]
    return {"rendered": rendered, "missing": missing, "complete": not missing}
