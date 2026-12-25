"""Orphan-designation lookups from labelled fixtures (S15 task 10; flag LICENCE; label DEFAULT_ASSUMED, decision S15-T10).

S15 section 3 names two registers: the FDA orphan drug designation database (an address is given; its format and terms were not read) and an EU
orphan register (no address in the plan files). Section 6 says neither can be replayed as of an earlier date, and section 3 says the first release does
not query them. This module is the part that can be built without reading them: a reader for a fixture that a person recorded, with the mandatory
jurisdiction and date stamps, a licence class that fails closed, and an honest answer when the as-of date forbids a lookup.

Nothing here sends a request. The row model keeps only what any register row needs to be found again (an opaque record id, the jurisdiction, the
source, a link where one is known, the digest of the row as read). Under class D, the default for an unread source (``orphan_licence_class``), nothing
else is kept: no title and no status text. The fixture shape is SYNTHETIC and every field name in it is UNVERIFIED against the live registers.
Absence of a row is not evidence that no designation exists (S15 section 12).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from genoarch_translation.keys import digest, norm_text
from genoarch_translation.models import Quoted
from pydantic import BaseModel, ConfigDict, Field

from .assumptions import DEFAULTS, Assumptions
from .flags import format_flag

# Source ids and jurisdictions from S15 sections 3 and 6. The FDA address is the one named in section 3; no EU address is named, so none is written.
SOURCES: Dict[str, Dict[str, Optional[str]]] = {
    "fda_orphan_database": {"jurisdiction": "US", "address": "https://www.accessdata.fda.gov/scripts/opdlisting/oopd/"},
    "eu_orphan_register": {"jurisdiction": "EU", "address": None},
}
DIVERGENCE_NOTE = "Orphan outcomes of the US and EU registers can differ for the same product; read each jurisdiction on its own (S15 section 4.7)."
ABSENCE_NOTE = "A missing row is not evidence that no designation exists: register content depends on what sponsors report (S15 section 12)."


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class OrphanRow(_Strict):
    """One register row as kept. ``title`` and ``status_text`` are empty under class D (identifier, link and digest only)."""

    record_id: str = Field(min_length=1, max_length=64)
    source: str
    jurisdiction: str
    link: Optional[str] = None
    row_digest: str
    title: Optional[Quoted] = None
    status_text: Optional[Quoted] = None


class OrphanLookup(_Strict):
    """The orphan section built from one fixture, or the statement that nothing was queried and why."""

    status: str  # "queried" or "not_queried"
    source: str
    jurisdiction: str
    reason: Optional[str] = None
    licence_class: str
    licence_verified: bool = False
    read_on: Optional[date] = None
    retrieved_at: Optional[datetime] = None
    query_terms: Tuple[str, ...] = ()
    rows: Tuple[OrphanRow, ...] = ()
    notes: Tuple[str, ...]
    unverified: Tuple[str, ...]
    assumed: Dict[str, Any]


def _flags(source: str) -> Tuple[str, ...]:
    return (
        format_flag("orphan_register", f"{source} format and terms not read"),
        format_flag("orphan_fixture", "synthetic fixture shape, live field names not read"),
        format_flag("orphan_asof", "register cannot be replayed as of an earlier date"),
    )


def _not_queried(source: str, reason: str, assumptions: Assumptions) -> OrphanLookup:
    meta = SOURCES[source]
    return OrphanLookup(
        status="not_queried",
        source=source,
        jurisdiction=str(meta["jurisdiction"]),
        reason=reason,
        licence_class=assumptions.orphan_licence_class,
        notes=(ABSENCE_NOTE, DIVERGENCE_NOTE),
        unverified=_flags(source),
        assumed=assumptions.stamp("orphan_licence_class"),
    )


def read_orphan_fixture(
    fixture: Mapping[str, Any],
    *,
    asof: date,
    run_date: date,
    assumptions: Assumptions = DEFAULTS,
) -> OrphanLookup:
    """The orphan section from a recorded fixture: ``{"source", "read_on", "retrieved_at", "query_terms", "rows": [...]}`` (SYNTHETIC shape).

    The section says ``not_queried`` when the source is unknown, when the fixture lacks its date stamps (jurisdiction and date are mandatory, S15 section
    4.7) or when the as-of date is before the run date (neither register can be replayed, S15 section 6). The two failures to date a row are never
    repaired by a guess.
    """
    source = fixture.get("source")
    if source not in SOURCES:
        raise ValueError("unknown orphan source")  # a caller error, not a data state
    meta = SOURCES[str(source)]
    read_on = _to_date(fixture.get("read_on"))
    retrieved = _to_datetime(fixture.get("retrieved_at"))
    if read_on is None or retrieved is None:
        return _not_queried(str(source), "missing_date_stamp", assumptions)
    if asof < run_date:
        return _not_queried(str(source), "register_not_replayable_as_of_date", assumptions)
    letter = assumptions.orphan_licence_class
    rows: List[OrphanRow] = []
    for item in fixture.get("rows") or []:
        record_id = str(item.get("record_id", "")).strip()
        if not record_id:
            continue
        keep_text = letter in ("A", "B", "C")
        rows.append(
            OrphanRow(
                record_id=record_id,
                source=str(source),
                jurisdiction=str(meta["jurisdiction"]),
                link=item.get("link") or meta["address"],
                row_digest=digest(item),
                title=_quote(item.get("title"), f"{source}:{record_id}#title", retrieved) if keep_text else None,
                status_text=_quote(item.get("status_text"), f"{source}:{record_id}#status", retrieved) if keep_text else None,
            )
        )
    rows.sort(key=lambda r: r.record_id)
    return OrphanLookup(
        status="queried",
        source=str(source),
        jurisdiction=str(meta["jurisdiction"]),
        licence_class=letter,
        read_on=read_on,
        retrieved_at=retrieved,
        query_terms=tuple(sorted(str(t) for t in fixture.get("query_terms") or [])),
        rows=tuple(rows),
        notes=(ABSENCE_NOTE, DIVERGENCE_NOTE),
        unverified=_flags(str(source)),
        assumed=assumptions.stamp("orphan_licence_class"),
    )


def combine(lookups: Sequence[OrphanLookup]) -> Dict[str, Any]:
    """The orphan block of a dossier: one entry per source in a fixed order, the shared notes once, and the status of the whole block.

    The block is ``queried`` only when every source was; one ``not_queried`` source keeps the whole block honest about what was left out.
    """
    order = list(SOURCES)
    by_source = {x.source: x for x in lookups}
    entries = [by_source[s] for s in order if s in by_source]
    missing = [s for s in order if s not in by_source]
    status = "queried" if entries and not missing and all(e.status == "queried" for e in entries) else "not_queried"
    return {
        "status": status,
        "sources": [e.model_dump(mode="json") for e in entries],
        "not_read": missing,
        "notes": [ABSENCE_NOTE, DIVERGENCE_NOTE],
    }


def _to_date(value: Any) -> Optional[date]:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _to_datetime(value: Any) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")) if value else None
    except ValueError:
        return None


def _quote(text: Any, source: str, retrieved: datetime) -> Optional[Quoted]:
    if not isinstance(text, str) or not text.strip():
        return None
    clean = norm_text(text)
    truncated = len(clean) > 500
    return Quoted(text=clean[:500].rstrip(), source=source, retrieved_at=retrieved, truncated=truncated)
