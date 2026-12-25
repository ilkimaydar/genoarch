"""Wording review status (OD-055): clinician-facing text stays `UNREVIEWED_DRAFT` until a human review record covers it (research use only).

A review record names a role and a date, never a person. Option A of OD-055 (one clinical geneticist for all stages) needs one record that covers every
stage asked about; option B (one reviewer per stage) needs a distinct record for each stage; option C is the interim label alone and accepts no record.
This module does not review anything: it only says whether a record that a person made is present.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from .defaults import ASSUMED, AssumedDefaults

UNREVIEWED_DRAFT = "UNREVIEWED_DRAFT"
REVIEWED = "REVIEWED"


class ReviewRecord(BaseModel):
    """A recorded wording review: reviewer role, date and the stages it covers (for example `S06`)."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    reviewer_role: Literal["clinical_geneticist"]
    reviewed_on: date
    scope: tuple[Annotated[str, StringConstraints(pattern=r"^(S[0-9]{2}|SB[0-9]{1,2})$")], ...]
    evidence_ref: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]


def wording_status(records: Iterable[ReviewRecord], stages: Iterable[str], settings: AssumedDefaults = ASSUMED) -> str:
    """`REVIEWED` when the records satisfy the OD-055 option in force for every stage in `stages`, else `UNREVIEWED_DRAFT`."""
    wanted = set(stages)
    records = tuple(records)
    option = settings.option("OD-055")
    if option == "C" or not wanted or not records:
        return UNREVIEWED_DRAFT
    if option == "A":
        return REVIEWED if any(wanted <= set(record.scope) for record in records) else UNREVIEWED_DRAFT
    per_stage = {stage: {r.evidence_ref for r in records if stage in r.scope} for stage in wanted}  # option B
    return REVIEWED if all(per_stage.values()) and len(set().union(*per_stage.values())) >= len(wanted) else UNREVIEWED_DRAFT
