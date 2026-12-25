"""Licence-class rules for reference cohorts (S07 sections 3 and 7, AT8; research use only).

S07 section 3: the researcher's own cohort is class D (request-scoped, deleted at job end, never re-served); open-licence public matrices that the
licence lets us cache are class B with attribution; controlled data are never ingested, cached or used to fit shipped models. Section 7: an attempt
to persist class D content, or to upload controlled data, is DENIED with `licence_forbids`; only the id, label, URL, SHA-256 and pin are stored.

This module decides; it stores nothing and accepts no terms. The platform letters come from `genoarch_resources.LicenceClass` (A10 section 4.1).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional, Union

from genoarch_resources import LicenceClass
from genoarch_schema.runs import Denial

from .models import Reference

STORED_DESCRIPTOR_FIELDS = ("id", "label", "url", "sha256", "pin")  # S07 section 7: the only things stored for a class D reference
Persist = Literal["descriptor", "content", "controlled_upload"]


@dataclass(frozen=True)
class PersistenceDecision:
    allowed: bool
    effective_class: str
    stored: tuple[str, ...]
    attribution_required: bool = False
    taint: Optional[str] = None
    denial: Optional[Denial] = None


def class_letter(value: Union[str, LicenceClass]) -> str:
    """The platform letter (A, B, C, D, U) for a register licence class or for a letter that is already one."""
    if isinstance(value, LicenceClass):
        return value.platform_class
    if value in ("A", "B", "C", "D", "U"):
        return value
    return LicenceClass(value).platform_class


def effective_class(reference: Reference) -> str:
    """The class that applies: the researcher's own cohort is class D whatever the row says (S07 section 3, point 1)."""
    return "D" if reference.kind == "byo" else reference.licence_class


def persistence_decision(reference: Reference, what: Persist) -> PersistenceDecision:
    """Whether the platform may store `what` of this reference. Descriptor: always (id, label, URL, SHA-256, pin). Content: not for class D.

    Class B content may be stored with its attribution. Class C content may be stored but carries a share-alike taint (A10 section 4.1 as the resources
    package reports it; the platform's handling of the taint is not built here). A controlled-data upload is always denied.
    """
    letter = effective_class(reference)
    if what == "descriptor":
        return PersistenceDecision(True, letter, STORED_DESCRIPTOR_FIELDS)
    if what == "controlled_upload":
        denial = Denial(code="licence_forbids", detail="controlled-access data are never ingested, cached or used to fit shipped models")
        return PersistenceDecision(False, letter, (), denial=denial)
    if letter == "D":
        denial = Denial(code="licence_forbids", detail="class D reference content is request-scoped and is never persisted")
        return PersistenceDecision(False, letter, STORED_DESCRIPTOR_FIELDS, denial=denial)
    return PersistenceDecision(True, letter, STORED_DESCRIPTOR_FIELDS + ("content",), attribution_required=letter == "B", taint="C" if letter == "C" else None)
