"""As-of mode (task B11, spec section 6): which rows and counts a date D allows. Pure functions over injected rows; nothing here reads a clock.

Replay rules from the spec: Orphadata pins a release (row dates not seen, so approximate); the OOPD export is filtered by designation date (later
edits to old rows
are invisible, so approximate); ClinicalTrials.gov rows first posted after D are dropped, and status and enrolment at D cannot be recovered, so counts are
existence-only; Open Targets uses a pinned release; PubMed uses a publication-date window (approximate, indexing lag); the treatable seed is excluded
before 2021-02
(leakage guard). A row without the date a filter needs is dropped, never kept: it cannot be shown to exist at D. The field names of the dates are this package's
(UNVERIFIED against the real exports).
"""

from __future__ import annotations

from datetime import date
from typing import Any, Iterable, Optional

from .dated import parse_iso_date
from .vocab import SEED_EARLIEST_ASOF


def asof_mode(as_of: str, retrieved_date: str) -> str:
    """`live` when D is not earlier than the date the live answers were retrieved, otherwise `replay`."""
    return "live" if parse_iso_date(as_of) >= parse_iso_date(retrieved_date) else "replay"


def _on_or_before(value: Any, as_of: str) -> bool:
    return isinstance(value, str) and bool(value) and parse_iso_date(value) <= parse_iso_date(as_of)


def release_month_ok(released: Optional[str], as_of: str) -> bool:
    """True when a pin released in `YYYY-MM` (or a full date) is not later than D. A pin with no release date cannot be placed and is refused."""
    if not released:
        return False
    day = released if len(released) == 10 else released + "-01"
    return parse_iso_date(day) <= parse_iso_date(as_of)


def select_release(releases: Iterable[dict[str, Any]], as_of: str) -> Optional[dict[str, Any]]:
    """The newest Orphadata release not later than D, or None."""
    allowed = [r for r in releases if release_month_ok(r.get("released"), as_of)]
    return max(allowed, key=lambda r: r["released"]) if allowed else None


def filter_trials(rows: Iterable[dict[str, Any]], as_of: str) -> list[dict[str, Any]]:
    """Keep rows first posted on or before D."""
    return [r for r in rows if _on_or_before(r.get("first_posted"), as_of)]


def filter_designations(rows: Iterable[dict[str, Any]], as_of: str) -> list[dict[str, Any]]:
    """Keep designations dated on or before D; an approval after D is removed from the row (the designation stays), so it cannot count as approved at D."""
    kept = []
    for row in rows:
        if _on_or_before(row.get("designated"), as_of):
            kept.append(dict(row, approved=row.get("approved") if _on_or_before(row.get("approved"), as_of) else None))
    return kept


def literature_as_of(by_year: Optional[dict[str, int]], as_of: str) -> Optional[int]:
    """Hits published up to the year of D (year resolution, so approximate). None when the source holds no per-year counts."""
    if not by_year:
        return None
    limit = parse_iso_date(as_of).year
    return sum(int(n) for year, n in by_year.items() if int(year) <= limit)


def seed_allowed(as_of: str) -> bool:
    """The treatable seed is static to early 2021, so it may not answer for a date before 2021-02 (spec section 6, leakage guard)."""
    return parse_iso_date(as_of) >= SEED_EARLIEST_ASOF


def seed_cutoff() -> date:
    return SEED_EARLIEST_ASOF
