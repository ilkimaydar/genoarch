"""Treatability triage 21a (task B7, spec 4.5): four routes, match levels, typed statuses, scope and the fixed statements.

The triage needs no direction, so it runs before S09: an S09 abstention skips S11 and S12 and must not hide a known therapy. A therapy row is a sourced record,
never advice: no eligibility, no dose, no compound ranking. Manifestation-directed therapy is always `NOT_ASSESSED` in v1 (spec 4.5). A "none found"
answer is scoped
to the routes that were searched and dated; it never says that no therapy exists.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional, Sequence

from .vocab import THERAPY_MATCH_LEVELS, THERAPY_SOURCE_NAMES

ROUTE_ORDER = ("oopd_approved", "open_targets_drugs", "openfda_label", "treatable_seed", "drugcentral")  # also the order of scope sources and rows
ROUTE_PRIORITY = {"NOT_ASSESSED_ERROR": 3, "NOT_ASSESSED_LICENCE": 2, "NOT_ASSESSABLE": 1}  # the worst unavailable route names the status of an empty result


@dataclass(frozen=True)
class RouteResult:
    """What one route returned: its status and its therapy rows (already matched to the candidate at M1 or M2)."""

    route: str
    status: str  # ASSESSED, NOT_ASSESSABLE, NOT_ASSESSED_LICENCE, NOT_ASSESSED_ERROR or NOT_APPLICABLE (the route was not requested)
    rows: tuple[dict[str, Any], ...] = field(default_factory=tuple)


def therapy_row(
    route: str, match_level: str, pointer: str, *, source_level: Optional[str] = None, scope_text: Optional[str] = None, source_date: Optional[str] = None
) -> dict[str, Any]:
    """One row of a therapy record. `source_level` is stored verbatim and never remapped to another stage's scale (spec 4.5)."""
    if match_level not in THERAPY_MATCH_LEVELS:
        raise ValueError("therapy rows are retrieved at M1 or M2 only; a manifestation-only match (M3) is not a therapy row in v1")
    scope_name, _resource, kind = THERAPY_SOURCE_NAMES[route]
    row: dict[str, Any] = {"match_level": match_level, "kind": kind, "source": scope_name, "pointer": pointer}
    for name, value in (("source_level", source_level), ("scope_text", scope_text), ("source_date", source_date)):
        if value is not None:
            row[name] = value
    return row


def triage(routes: Sequence[RouteResult], searched_on: str) -> dict[str, Any]:
    """The `therapy_triage` block.

    * any row from an assessed route: THERAPY_FOUND (the unavailable routes are named in `coverage`, and cannot take a found record back);
    * no row, every requested route assessed (at least one): NO_THERAPY_FOUND_IN_SCOPE, scoped to those routes and dated;
    * no row and a requested route unavailable: the typed status of the worst unavailable route (error, then licence, then not assessable), so an
      incomplete search is never worded as "none found". The spec gives no aggregation rule; this is the conservative reading (UNVERIFIED, D-S21-3 and D-S21-6);
    * no route requested at all: NOT_ASSESSABLE.
    CONFLICT is part of the vocabulary but no S21 rule says when it arises, so it is never produced here (UNVERIFIED).
    """
    ordered = sorted(routes, key=lambda r: ROUTE_ORDER.index(r.route))
    requested = [r for r in ordered if r.status != "NOT_APPLICABLE"]
    assessed = [r for r in requested if r.status == "ASSESSED"]
    rows = [row for r in assessed for row in r.rows]
    scope = {"sources": [THERAPY_SOURCE_NAMES[r.route][0] for r in assessed], "searched_on": searched_on}
    if rows:
        status = "THERAPY_FOUND"
    elif not requested:
        status = "NOT_ASSESSABLE"
    elif len(assessed) == len(requested):
        status = "NO_THERAPY_FOUND_IN_SCOPE"
    else:
        status = max((r.status for r in requested if r.status != "ASSESSED"), key=lambda s: ROUTE_PRIORITY.get(s, 0))
    return {"status": status, "rows": rows, "scope": scope, "manifestation_directed": "NOT_ASSESSED"}
