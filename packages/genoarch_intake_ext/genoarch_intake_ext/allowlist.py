"""The gene-token allow-list guard (S19 task 2, second half).

The intake's gene field only checks the shape of a token, so a person's name written as a symbol would pass (S19 section 7: patterns admit any token of
the right shape, and an HGNC allow-list from F5 is the real guard). `GeneAllowList` holds the symbols of one F5 snapshot; `screen_genes` returns the field
paths of tokens that are not on it, and `guarded_triage` turns any such path into the S19 abstention HOLD_SCHEMA with the paths only, never a value.

The list is supplied by the caller. The tests use an invented one; the HGNC list itself was not read in this session (UNVERIFIED). A symbol is matched
exactly as written: whether a form should fold case before matching is not in the spec.
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Annotated, Optional

from genoarch_intake import triage
from genoarch_schema import CaseIntake, CaseSpec, TriageConfig, TriageResult
from genoarch_schema.intake import DEFAULT_CONFIG, MESSAGES, Feeds, TriageAbstention
from pydantic import StringConstraints

from ._models import StrictModel

SnapshotId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._:-]{3,64}$")]
MAX_PATHS = 20  # the shipped HOLD_SCHEMA lists at most twenty paths


class GeneAllowList(StrictModel):
    """The gene symbols of one reference snapshot. `symbols` is sorted and distinct."""

    snapshot_id: SnapshotId
    symbols: tuple[str, ...]

    @classmethod
    def from_symbols(cls, snapshot_id: str, symbols: Iterable[str]) -> "GeneAllowList":
        return cls(snapshot_id=snapshot_id, symbols=tuple(sorted(set(symbols))))

    def allows(self, token: str) -> bool:
        return token in self.symbols


def screen_genes(intake: Optional[CaseIntake], allow: GeneAllowList) -> list[str]:
    """Field paths of prior-variant gene tokens that are not on the list (empty when there is no intake or every token is listed)."""
    if intake is None:
        return []
    return [f"intake.prior_variants.{i}.gene" for i, v in enumerate(intake.prior_variants) if v.gene is not None and not allow.allows(v.gene)]


def guarded_triage(case: CaseSpec, intake: Optional[CaseIntake], allow: GeneAllowList, *, config: TriageConfig = DEFAULT_CONFIG) -> TriageResult:
    """The S19 triage, unless a gene token is not on the list: then HOLD with HOLD_SCHEMA, the paths, no hashes, no case id and no value."""
    paths = screen_genes(intake, allow)
    if not paths:
        return triage(case, intake, config=config)
    empty: dict = {}
    return TriageResult(
        case_id=None, f1_case_ref=None, spec_hash=None, intake_hash=None, intake_supplied=intake is not None, verdict="HOLD",
        abstention=TriageAbstention(code="HOLD_SCHEMA", message=MESSAGES["HOLD_SCHEMA"], fields=sorted(paths)[:MAX_PATHS]),
        checklist=[], ledger=[], prior_variants=[], requests=[], feeds=Feeds(s01=empty, s02=empty, s03=empty, s04=empty, s05=empty, s08=empty),
    )
