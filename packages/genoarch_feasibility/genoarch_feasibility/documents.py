"""Pointers to regulatory documents (S18 M6, backlog task S18-09).

A pointer holds the document id, the table version and the two review flags, and nothing else: no summary, no step order (S18 test A13, V04-34). A
pointer is hidden when the table row was recorded after the as-of date, or when the id is not in the closed list or not in the table; each hidden
pointer adds the standing line `UNVERIFIED:documents:id_not_in_table_at_asof`. No agency page is read here.

INTEGRATION SHIM: `RegulatoryTable` holds only the four columns this step needs from S15's regulatory table (`id`, `recorded_at`, `verified`,
`review.signed_off`) and the table version (`table_version`). The real table, its summaries and its source URLs stay with Step 15.
Research use only.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Optional

from pydantic import BaseModel, ConfigDict

from .models import IsoDate, Pointer, Token
from .vocab import DOCUMENT_POINTER_IDS, DOCUMENT_UNVERIFIED


class RegulatoryRow(BaseModel):
    """One table row as this step reads it."""

    model_config = ConfigDict(hide_input_in_errors=True, frozen=True, extra="forbid")

    id: Token
    recorded_at: IsoDate
    verified: bool
    signed_off: bool


class RegulatoryTable(BaseModel):
    """The dated regulatory table: a version, an optional pin id, and its rows."""

    model_config = ConfigDict(hide_input_in_errors=True, frozen=True, extra="forbid")

    table_version: Token
    pin: Optional[int] = None
    rows: list[RegulatoryRow]

    def by_id(self) -> dict[str, RegulatoryRow]:
        """Rows by id."""
        return {row.id: row for row in self.rows}


def document_pointers(ids: Optional[Sequence[str]], asof: str, table: Optional[RegulatoryTable]) -> tuple[list[Pointer], list[RegulatoryRow], list[str]]:
    """Pointers for the requested ids that the table holds and that were recorded on or before `asof`.

    Returns the pointers, the table rows behind them (for the evidence register), and the unverified lines for every id that was hidden.
    The order of the requested ids is kept; a repeated id is shown once.
    """
    pointers: list[Pointer] = []
    rows: list[RegulatoryRow] = []
    unverified: set[str] = set()
    known = table.by_id() if table is not None else {}
    version = table.table_version if table is not None else ""
    shown: set[str] = set()
    for reg_id in ids or []:
        row = known.get(reg_id)
        if reg_id not in DOCUMENT_POINTER_IDS or row is None or row.recorded_at > asof:
            unverified.add(DOCUMENT_UNVERIFIED)
            continue
        if reg_id in shown:
            continue
        shown.add(reg_id)
        pointers.append(Pointer(reg_id=reg_id, table_version=version, verified=row.verified, signed_off=row.signed_off))
        rows.append(row)
    return pointers, rows, sorted(unverified)
