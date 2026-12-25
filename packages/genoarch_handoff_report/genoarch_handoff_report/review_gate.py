"""SL08 to S17 and the SL08 gate (IFC02 adapters AD21 and AD22; theme TH26; rows IF02-117 to IF02-119, IF02-121, IF02-124, IF02-125).

SL08 binds one combined digest (`bound_sha256`) for a review; the S17 sign-off needs the evidence hash and the wording hash apart. The adapter takes both
as separate
arguments, in the `sha256:` form the report recomputes, and refuses to build a record when either is missing, when they are equal (one value cannot be
both), when
the session is not an interactive human one, when the decision word or the reason has no entry in the tables, or when the subject has no variant key. It never
decides anything: it restates a decision that a person recorded and nothing is preselected.

The SL08 gate calls a per-case flag check that `genoarch_gov` does not have (`gov.check` takes a record and an action). `can` is the fail-closed stand-in:
a flag that
is not in the registry of known flags is refused, whatever the check says. The registry is empty today. Destinations map to a sharing level through
`Picks.destination_level`.
"""

from __future__ import annotations

from typing import Any, Callable, Collection, Mapping, Optional, Sequence

from genoarch_report.constants import FIXED
from genoarch_report.hashing import sha_text
from genoarch_report.model import HgvsCheck, Reviewer, S04Variant, SignOff, Subject
from genoarch_report.signoff import evidence_hash
from genoarch_review.models import DecisionRevision, Session
from pydantic import ValidationError

from .codes import HandoffRefusal
from .hashes import check_hex, prefixed
from .picks import DEFAULT_PICKS, Picks, default_assumed

KNOWN_FLAGS: frozenset[str] = frozenset()  # flags that genoarch_gov implements for SL08 (none today)


def wording_digest() -> str:
    """The `sha256:` hash of the fixed sign-off wording that the installed report accepts."""
    return sha_text(FIXED["signoff_note"])


def evidence_digest(variant: S04Variant, s04_pins: Sequence[int], coverage_row: Optional[Mapping[str, Any]] = None, checks: Sequence[HgvsCheck] = ()) -> str:
    """The `sha256:` hash of what a reviewer saw about one variant, computed by the report's own function so that a later change makes the record stale."""
    return evidence_hash(variant, list(s04_pins), coverage_row, list(checks))


def _hash(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise HandoffRefusal("HR-SIGNOFF-HASH")
    try:
        return prefixed(check_hex(value))
    except HandoffRefusal:
        raise HandoffRefusal("HR-SIGNOFF-HASH") from None


@default_assumed("TH26")
def signoff_from_decision(
    revision: DecisionRevision,
    session: Session,
    *,
    case_id: str,
    signoff_id: str,
    evidence: Any,
    wording: Any,
    reviewer_display: Optional[str] = None,
    acmg_class: str = "not_provided",
    withdrawn: bool = False,
    supersedes: Optional[str] = None,
    picks: Picks = DEFAULT_PICKS,
) -> list[SignOff]:
    """The S17 sign-off records for one SL08 decision: the decision itself and, where the second read gives one, the second reader's. DEFAULT_ASSUMED TH26.

    The decision word, the reason and the second-read effect come from the tables in `picks`. The second reader's record repeats the decision, the reason
    and both
    hashes under the id `<signoff_id>-2`. `evidence` and `wording` must be two different 64-hex digests (bare or prefixed).
    """
    decision = revision.decision
    if not session.interactive:
        raise HandoffRefusal("HR-SIGNOFF-HUMAN")
    evidence_sha, wording_sha = _hash(evidence), _hash(wording)
    if evidence_sha == wording_sha:
        raise HandoffRefusal("HR-SIGNOFF-HASH")
    word = picks.review_decision.get(decision.decision)
    if word is None:
        raise HandoffRefusal("HR-SIGNOFF-DECISION")
    reason = picks.signoff_reason.get(decision.reason_code or "")
    if reason is None:
        raise HandoffRefusal("HR-SIGNOFF-REASON")
    if decision.subject.variant is None:
        raise HandoffRefusal("HR-SIGNOFF-SUBJECT")

    def build(sid: str, who: str, display: Optional[str], at: str, ref: Optional[str]) -> SignOff:
        try:
            return SignOff(
                signoff_id=sid,
                case_id=case_id,
                subject=Subject(kind="variant", id=decision.subject.variant),
                decision=word,
                acmg_class=acmg_class,
                reason_code=reason,
                reviewer=Reviewer(account_id=who, display_name=display, kind="person"),
                actor_type="human_session",
                decided_at=at,
                evidence_sha256=evidence_sha,
                wording_sha256=wording_sha,
                status="withdrawn" if withdrawn else "active",
                supersedes=ref,
            )
        except ValidationError:
            raise HandoffRefusal("HR-SIGNOFF-DECISION") from None

    records = [build(signoff_id, decision.decided_by, reviewer_display, revision.at, supersedes)]
    read = decision.second_read
    if read is not None and picks.second_read.get(read.verdict) == "live":
        records.append(build(f"{signoff_id}-2", read.by, None, read.at, None))
    return records


def can(case_id: str, flag: str, check: Optional[Callable[[str, str], Any]] = None, known: Collection[str] = KNOWN_FLAGS) -> bool:
    """Fail-closed per-case flag check: True only when a check is given, the flag is in the registry and the check says yes. An unknown flag is False."""
    return bool(check) and flag in known and bool(check(case_id, flag))  # type: ignore[misc]


def require(case_id: str, flag: str, check: Optional[Callable[[str, str], Any]] = None, known: Collection[str] = KNOWN_FLAGS) -> None:
    """`can`, raising `HR-GATE-FLAG` instead of returning False."""
    if not can(case_id, flag, check, known):
        raise HandoffRefusal("HR-GATE-FLAG")


@default_assumed("TH26")
def sharing_level(destination: str, picks: Picks = DEFAULT_PICKS) -> int:
    """The sharing level of an export destination (self 0, collaborator 1, third-party node 2). DEFAULT_ASSUMED TH26. An unknown destination raises
    `HR-GATE-DEST`."""
    level = picks.destination_level.get(destination)
    if level is None:
        raise HandoffRefusal("HR-GATE-DEST")
    return level


def destination_for(level: int, picks: Picks = DEFAULT_PICKS) -> str:
    """The destination name of a sharing level (the reverse of `sharing_level`); an unknown or duplicated level raises `HR-GATE-DEST`."""
    names = [name for name, value in picks.destination_level.items() if value == level]
    if len(names) != 1:
        raise HandoffRefusal("HR-GATE-DEST")
    return names[0]


__all__ = ["KNOWN_FLAGS", "can", "destination_for", "evidence_digest", "require", "sharing_level", "signoff_from_decision", "wording_digest"]
