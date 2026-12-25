"""The `governance_record` table as an in-process object: INSERT and SELECT only, hash-chained, beside the case records (SF1 backlog task 2).

The hash chain and the amendment rule are `genoarch_gov.GovernanceLog` (R12, imported, not copied). This module adds what a table has and a log does not: a
case-to-record lookup, a SELECT as of a date for replay, refusal of UPDATE, DELETE and TRUNCATE (the same effect as the SQL triggers of the draft:
they raise), and a tombstone note that makes a purged case report "replay impossible by design". It does not delete or change a governance row, ever.

The SQL form (Postgres) is a draft in docs/impl/IMP55/governance_record.draft.sql; it was NOT run here (no database; the Supabase part of SF2 is LIVE_SERVICE).
Whether chain rows that hold only ids, enumerations and hashes satisfy an erasure request is a legal question left to counsel (SF2 section 4.3: UNVERIFIED).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

import genoarch_gov as gov


class AppendOnlyError(RuntimeError):
    """UPDATE, DELETE and TRUNCATE are not available on this table."""


class GovernanceTable:
    """INSERT (`insert`) and SELECT (`select*`) only."""

    def __init__(self) -> None:
        self._log = gov.GovernanceLog()
        self._case_to_governance: dict[str, str] = {}
        self._tombstoned: dict[str, str] = {}

    def insert(self, record: Any, *, now: datetime) -> Any:
        """Append one record version. The log checks the link to the previous version and the amendment rule; a refusal raises `genoarch_gov.LogRefused`."""
        stored = self._log.append(record, now=now)
        self._case_to_governance.setdefault(stored.case_id, stored.governance_id)
        return stored

    def select_head(self, governance_id: str) -> Optional[Any]:
        return self._log.head(governance_id)

    def select_by_case(self, case_id: str) -> Optional[Any]:
        """The record version in force for a case."""
        governance_id = self._case_to_governance.get(case_id)
        return None if governance_id is None else self._log.head(governance_id)

    def select_history(self, governance_id: str) -> tuple[Any, ...]:
        return self._log.chain(governance_id)

    def select_as_of(self, governance_id: str, moment: datetime) -> Optional[Any]:
        """The version in force at `moment`, so an as-of replay reproduces what was permitted then (SF1 section 6)."""
        return self._log.in_force_at(governance_id, moment)

    def governance_ids(self) -> tuple[str, ...]:
        return self._log.governance_ids()

    def verify(self) -> dict[str, Any]:
        """Verify every chain (`genoarch_gov.verify_chain`); a clean table gives reports with no problems."""
        return self._log.verify()

    def note_tombstone(self, case_id: str, receipt_id: str) -> None:
        """Remember that a case was purged. It marks the case in this object only; no governance row changes."""
        if case_id not in self._case_to_governance:
            raise KeyError("no governance record for this case")
        self._tombstoned[case_id] = receipt_id

    def replay_status(self, case_id: str) -> tuple[str, str]:
        """`replayable` or `impossible_purged`, with a plain sentence (SF1 section 6: after withdrawal only a tombstone and hashes remain)."""
        if case_id in self._tombstoned:
            return "impossible_purged", "replay is impossible by design: only a tombstone and hashes remain"
        if case_id not in self._case_to_governance:
            return "no_record", "no governance record for this case"
        return "replayable", "the record version in force at a date can be loaded"

    def update(self, *args: Any, **kwargs: Any) -> None:
        raise AppendOnlyError("UPDATE is not allowed on the governance table")

    def delete(self, *args: Any, **kwargs: Any) -> None:
        raise AppendOnlyError("DELETE is not allowed on the governance table")

    def truncate(self, *args: Any, **kwargs: Any) -> None:
        raise AppendOnlyError("TRUNCATE is not allowed on the governance table")
