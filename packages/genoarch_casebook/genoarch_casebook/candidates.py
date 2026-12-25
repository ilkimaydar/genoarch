"""Registry suggestions for the hypothesis ledger (8i, SX3-19, partly built): suggestions only, never scored, counted only through a person.

Spec section 4.8: "A worker may look up public status by NCT id or application number; results are `candidate` entries, never scored, and reach
the counts only through a person-confirmed outcome." Spec section 6: a suggestion without a source date cannot enter the counts until a person enters
one, so the confirmed outcome takes its event date from the person and never from the candidate.

Built: the lookup contract (`StatusSource` receives one public identifier and nothing from the case), an offline replay source over SYNTHETIC
fixtures, and the suggest, accept or dismiss, and confirm steps on the ledger. NOT built: reading real openFDA or ClinicalTrials.gov responses.
The response shapes were not read (spec section 3: ClinicalTrials.gov parameters and limits UNVERIFIED; no connector exists), so no parser is written
and no field name is invented. A live source has to be added to `genoarch_connectors` and checked first (see docs/impl/IMP34/PATCH_NOTES.md).
"""

from __future__ import annotations

from typing import Any, Callable, Mapping, Optional, Protocol

from pydantic import field_validator

from .common import StrictModel, check_date
from .entries import SourceRef
from .errors import CasebookError, RuleViolation
from .ledger import Ledger
from .vocab import CANDIDATE_STATUSES

LOOKUP_SOURCE_TYPES = ("NCT", "FDA_APPL")  # spec section 4.8: by NCT id or application number


class SourceUnavailable(CasebookError):
    """The registry could not be reached or answered with nothing usable (spec section 7: the ledger is unaffected)."""


class ObservedStatus(StrictModel):
    """What a registry showed on one day: a status word from the closed list and the day it was observed."""

    observed_status: str
    observed_on: str

    @field_validator("observed_status")
    @classmethod
    def _status(cls, value: str) -> str:
        if value not in CANDIDATE_STATUSES:
            raise RuleViolation("CD-02", "observed_status is not in the closed list", "observed_status")
        return value

    @field_validator("observed_on")
    @classmethod
    def _date(cls, value: str) -> str:
        return check_date(value, "observed_on")


class StatusSource(Protocol):
    """A registry lookup. It receives one public identifier and nothing else, so no case field can leave through it."""

    def __call__(self, source: SourceRef) -> Optional[ObservedStatus]:
        """Return the observed status, None when the registry has no record, or raise `SourceUnavailable`."""


class ReplayStatusSource:
    """Serves SYNTHETIC fixtures by (type, id); counts its calls. There is no network fallback: an id with no fixture is `SourceUnavailable`."""

    def __init__(self, fixtures: Mapping[tuple[str, str], Optional[Mapping[str, str]]]) -> None:
        self._fixtures = dict(fixtures)
        self.calls: list[tuple[str, str]] = []

    def __call__(self, source: SourceRef) -> Optional[ObservedStatus]:
        key = (source.type, source.id)
        self.calls.append(key)
        if key not in self._fixtures:
            raise SourceUnavailable("no fixture for this identifier")
        value = self._fixtures[key]
        return None if value is None else ObservedStatus.model_validate(dict(value))


def suggest_candidate(
    ledger: Ledger,
    status_source: Callable[[SourceRef], Optional[ObservedStatus]],
    *,
    hypothesis_hash: str,
    source: Mapping[str, str],
    entry_id: str,
    candidate_id: str,
    recorded_at: str,
) -> Optional[dict[str, Any]]:
    """Look up one public identifier and record what it shows as a suggestion. Returns the entry, or None when the registry gave nothing."""
    ref = SourceRef.model_validate(dict(source))
    if ref.type not in LOOKUP_SOURCE_TYPES:
        raise RuleViolation("CD-01", "only an NCT id or an application number is looked up", "source.type")
    try:
        observed = status_source(ref)
    except SourceUnavailable:
        return None
    if observed is None:
        return None
    return ledger.record_candidate(
        entry_id=entry_id,
        candidate_id=candidate_id,
        hypothesis_hash=hypothesis_hash,
        source=ref.model_dump(),
        observed_status=observed.observed_status,
        observed_on=observed.observed_on,
        state="suggested",
        recorded_at=recorded_at,
    )


def resolve_candidate(ledger: Ledger, *, candidate_id: str, state: str, entry_id: str, recorded_at: str) -> dict[str, Any]:
    """A person accepts or dismisses a suggestion: a new entry that supersedes it. The suggestion itself is never changed."""
    if state not in ("accepted", "dismissed"):
        raise RuleViolation("CD-03", "a suggestion is accepted or dismissed", "state")
    current = ledger.candidate(candidate_id)
    if current is None:
        raise RuleViolation("CD-04", "no candidate has this id", "candidate_id")
    return ledger.record_candidate(
        entry_id=entry_id,
        candidate_id=candidate_id,
        hypothesis_hash=current["hypothesis_hash"],
        source=current["source"],
        observed_status=current["observed_status"],
        observed_on=current["observed_on"],
        state=state,
        recorded_at=recorded_at,
        supersedes=current["entry_id"],
    )


def confirm_outcome(
    ledger: Ledger, *, candidate_id: str, entry_id: str, outcome_kind: str, result: Optional[str], event_date: str, recorded_at: str, note_code: str = "none"
) -> dict[str, Any]:
    """A person turns an accepted suggestion into an outcome. The person supplies the event date; the candidate's observation date is not used."""
    current = ledger.candidate(candidate_id)
    if current is None:
        raise RuleViolation("CD-04", "no candidate has this id", "candidate_id")
    return ledger.record_outcome(
        entry_id=entry_id,
        hypothesis_hash=current["hypothesis_hash"],
        outcome_kind=outcome_kind,
        result=result,
        source=current["source"],
        event_date=event_date,
        recorded_at=recorded_at,
        entered_by="person_confirmed",
        note_code=note_code,
        candidate_id=candidate_id,
    )
