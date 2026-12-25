"""A person's record that a source's terms were read (SB12 4.3 step 3, 4.5, 4.1 item 7; tasks SB12-07, 11, 18).

Nothing in this package reads terms. A record is data a person enters; this module only checks that it is complete and that the state words match
the ones ``genoarch_translation`` uses (``read`` or ``not_read``). No name is stored, only the date.
"""

from __future__ import annotations

from datetime import date
from typing import Dict, List, Literal, Optional

from pydantic import model_validator

from .base import Ext


class TermsRecord(Ext):
    resource_id: str
    terms_state: Literal["read", "not_read"]
    terms_read_on: Optional[date] = None
    url: Optional[str] = None

    @model_validator(mode="after")
    def _read_needs_a_date(self) -> "TermsRecord":
        if self.terms_state == "read" and self.terms_read_on is None:
            raise ValueError("terms recorded as read need the date they were read")
        if self.terms_state == "not_read" and self.terms_read_on is not None:
            raise ValueError("terms not read carry no reading date")
        return self


class TermsLedger(Ext):
    records: List[TermsRecord]

    @model_validator(mode="after")
    def _one_record_per_resource(self) -> "TermsLedger":
        ids = [r.resource_id for r in self.records]
        if len(ids) != len(set(ids)):
            raise ValueError("one terms record per resource")
        return self

    def state(self, resource_id: str, run_date: Optional[date] = None) -> str:
        """``read`` only when a record says so and (given a run date) was read on or before it; anything else is ``not_read``."""
        for record in self.records:
            if record.resource_id == resource_id and record.terms_state == "read":
                return "read" if run_date is None or (record.terms_read_on is not None and record.terms_read_on <= run_date) else "not_read"
        return "not_read"

    def as_map(self, run_date: Optional[date] = None) -> Dict[str, str]:
        return {r.resource_id: self.state(r.resource_id, run_date) for r in self.records}
