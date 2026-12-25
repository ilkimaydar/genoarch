"""The review state machine of SL08 section 2.4 (backlog task 3), as one object per dossier version.

States: DRAFT, SUBMITTED, SECOND_READ, CHANGES_REQUESTED, ENDORSED, LOCKED, WITHDRAWN. Each method is one transition (or one decision edit) and returns an
`Outcome` with a code instead of raising on a rule failure ("one SQL function per transition returns a code"). A refusal writes nothing. Every accepted
transition appends one `ReviewEvent`; histories are append-only (decision edits append a `DecisionRevision`, they never overwrite one).

What a sign-off means (SL08 section 5): ENDORSED says a second person agreed with the decisions. It carries no probability and no error guarantee, it is
research triage, and it is never clinical sign-out. The review object has no way to write into a version or its evidence: the version is a frozen record
and the review holds decisions beside it, bound to it by `bound_sha256`.

The outcome codes are this implementation's picks (UNVERIFIED): the spec says each transition returns "a code" without listing them.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from pydantic import ValidationError

from .audit import AuditChain
from .hashing import bound_sha256, decisions_sha256
from .models import Decision, DecisionRevision, DossierVersion, ReviewEvent, ReviewPolicy, SecondRead, Session, Subject
from .permissions import allowed
from .vocab import DECISIONS, MESSAGES, REASON_CODE_PATTERN

__all__ = ["OUTCOME_CODES", "Outcome", "VersionReview", "subject_key"]

_REASON = re.compile(REASON_CODE_PATTERN)
OUTCOME_CODES = (
    "OK",
    "ILLEGAL_TRANSITION",
    "ROLE_NOT_ALLOWED",
    "SESSION_NOT_INTERACTIVE",
    "NO_REVIEWER_NAMED",
    "REVIEWER_NOT_ASSIGNED",
    "REVIEWER_RECORDED_DECISIONS",
    "UNDECIDED_CANDIDATES",
    "STALE_DECISIONS",
    "BOUND_HASH_MISMATCH",
    "REASON_REQUIRED",
    "BAD_REASON_CODE",
    "UNKNOWN_REASON_CODE",
    "POST_SUBMIT_EDIT",
    "UNKNOWN_CANDIDATE",
    "STATEMENT_HASH_REQUIRED",
    "VERDICTS_INCOMPLETE",
    "VERDICTS_NOT_ALL_AGREE",
    "NO_DISAGREEMENT",
    "NOT_SUBMITTER",
    "ROW_VERSION_CONFLICT",
    "BAD_CHILD_VERSION",
    "BAD_DECISION",
    "UNKNOWN_ITEM",
    "NOTE_SCREEN_MISSING",
    "NOTE_SCREEN_ABSTAINED",
    "NOTE_NOT_FOUND",
)


def subject_key(subject: Subject) -> str:
    """A stable text for a candidate (`GENE` or `GENE@variant-key`), used to key decisions."""
    return subject.gene if subject.variant is None else f"{subject.gene}@{subject.variant}"


@dataclass(frozen=True)
class Outcome:
    """The result of one transition: `ok`, a code, a plain message, the event written (None for a refusal or a decision edit) and, after a reopen, the child."""

    ok: bool
    code: str
    message: str
    event: Optional[ReviewEvent] = None
    replayed: bool = False
    child: Optional["VersionReview"] = None
    record: Optional[Any] = None


def _refuse(code: str, message: str) -> Outcome:
    return Outcome(False, code, message)


class VersionReview:
    """Decisions, second read and sign-off for one `DossierVersion`. Build it with `open` (or `restore` for stored records)."""

    def __init__(
        self,
        version: DossierVersion,
        policy: ReviewPolicy,
        candidates: Sequence[Subject],
        *,
        audit: Optional[AuditChain] = None,
        allowed_reason_codes: Optional[Iterable[str]] = None,
    ) -> None:
        self._version = version
        self._policy = policy
        self._candidates = tuple(candidates)
        self._audit = audit
        self._reasons = frozenset(allowed_reason_codes) if allowed_reason_codes is not None else None
        self._state = "DRAFT"
        self._events: list[ReviewEvent] = []
        self._revisions: list[DecisionRevision] = []
        self._second_reads: dict[str, SecondRead] = {}
        self._stale: set[str] = set()
        self._reviewer: Optional[str] = None
        self._submitter: Optional[str] = None
        self._bound: Optional[str] = None
        self._single_reader = False
        self._row_version = 0
        self._requests: dict[str, Outcome] = {}
        self._superseded_by: Optional[str] = None
        keys = [subject_key(c) for c in self._candidates]
        if len(set(keys)) != len(keys):
            raise ValueError("RV-01: a candidate is listed once")

    # ---------------------------------------------------------------------------------------------------------------- construction

    @classmethod
    def open(
        cls,
        version: DossierVersion,
        policy: ReviewPolicy,
        candidates: Sequence[Subject],
        *,
        actor: str,
        session: Session,
        at: str,
        request_id: str,
        audit: Optional[AuditChain] = None,
        allowed_reason_codes: Optional[Iterable[str]] = None,
    ) -> "VersionReview":
        """The `new to DRAFT` transition (SL08 2.4): the review starts in DRAFT with one event that records the origin and the parent."""
        review = cls(version, policy, candidates, audit=audit, allowed_reason_codes=allowed_reason_codes)
        review._record(None, "DRAFT", actor=actor, session=session, at=at, request_id=request_id, reason=None, bound=None, audit_action=None)
        return review

    @classmethod
    def restore(
        cls,
        version: DossierVersion,
        policy: ReviewPolicy,
        candidates: Sequence[Subject],
        *,
        events: Sequence[ReviewEvent],
        revisions: Sequence[DecisionRevision],
        reviewer: Optional[str] = None,
        second_reads: Optional[Mapping[str, SecondRead]] = None,
        single_reader: bool = False,
        submitter: Optional[str] = None,
    ) -> "VersionReview":
        """Rebuild a review from stored records (the Mode L import path, SL08 4.1).

        Only the shape is checked here (the events chain from None to DRAFT and each `to` is the next `from`). The bound hash is checked at the next
        transition that binds it (second read, endorse, lock), so a stored file whose decisions or version were altered after submission fails there.
        """
        review = cls(version, policy, candidates)
        last: Optional[str] = None
        for event in events:
            if event.from_state != last:
                raise ValueError("RV-02: the stored events do not chain")
            last = event.to_state
        if last is None:
            raise ValueError("RV-03: a review has at least its opening event")
        review._events = list(events)
        review._state = last
        review._revisions = list(revisions)
        review._reviewer = reviewer
        review._submitter = submitter
        review._second_reads = dict(second_reads or {})
        review._single_reader = single_reader
        submitted = [e for e in events if e.to_state == "SUBMITTED"]
        review._bound = submitted[-1].bound_sha256 if submitted and last not in ("DRAFT", "CHANGES_REQUESTED") else None
        return review

    # --------------------------------------------------------------------------------------------------------------------- reading

    @property
    def version(self) -> DossierVersion:
        return self._version

    @property
    def policy(self) -> ReviewPolicy:
        return self._policy

    @property
    def state(self) -> str:
        return self._state

    @property
    def events(self) -> tuple[ReviewEvent, ...]:
        return tuple(self._events)

    @property
    def decision_history(self) -> tuple[DecisionRevision, ...]:
        return tuple(self._revisions)

    @property
    def reviewer(self) -> Optional[str]:
        return self._reviewer

    @property
    def row_version(self) -> int:
        return self._row_version

    @property
    def single_reader(self) -> bool:
        return self._single_reader

    @property
    def bound_hash(self) -> Optional[str]:
        return self._bound

    @property
    def superseded_by(self) -> Optional[str]:
        return self._superseded_by

    @property
    def candidates(self) -> tuple[Subject, ...]:
        return self._candidates

    @property
    def stale_subjects(self) -> tuple[str, ...]:
        return tuple(sorted(self._stale))

    @property
    def decisions(self) -> tuple[Decision, ...]:
        """The current decision of each candidate (the latest revision), with the second read attached where one was recorded."""
        latest: dict[str, Decision] = {}
        for revision in self._revisions:
            latest[subject_key(revision.decision.subject)] = revision.decision
        out = []
        for key in sorted(latest):
            decision = latest[key]
            if key in self._second_reads:
                decision = decision.model_copy(update={"second_read": self._second_reads[key]})
            out.append(decision)
        return tuple(out)

    def current_bound_hash(self) -> str:
        """The bound hash of the evidence and decisions as they stand now (the second read is not part of it)."""
        return bound_sha256(self._version.content_sha256, decisions_sha256(self.decisions), self._policy.digest())

    # -------------------------------------------------------------------------------------------------------------------- internals

    def _record(
        self,
        from_state: Optional[str],
        to_state: str,
        *,
        actor: str,
        session: Session,
        at: str,
        request_id: str,
        reason: Optional[str],
        bound: Optional[str],
        audit_action: Optional[str],
        statement: Optional[str] = None,
    ) -> ReviewEvent:
        event = ReviewEvent(
            version_id=self._version.version_id,
            **{"from": from_state, "to": to_state},
            actor=actor,
            session_id=session.session_id,
            at=at,
            reason=reason,
            bound_sha256=bound,
            statement_sha256=statement,
            single_reader=self._single_reader,
            request_id=request_id,
        )
        self._events.append(event)
        self._state = to_state
        self._row_version += 1
        if self._audit is not None and audit_action is not None:
            detail: dict[str, Any] = {"from_state": from_state or "NONE", "to_state": to_state, "single_reader": self._single_reader}
            if bound is not None:
                detail["bound_sha256"] = bound
            if reason is not None:
                detail["reason"] = reason
            self._audit.append(audit_action, actor=actor, case_id=self._version.case_id, at=at, version_id=self._version.version_id, detail=detail)
        return event

    def _gate(
        self, *, action: str, role: str, session: Session, request_id: str, expected_row_version: Optional[int], footnote_ok: bool = False
    ) -> Optional[Outcome]:
        """The checks every mutation shares: replay, interactive session, role cell, row version. None means go on."""
        if request_id in self._requests:
            stored = self._requests[request_id]
            return Outcome(stored.ok, stored.code, stored.message, stored.event, replayed=True, child=stored.child, record=stored.record)
        if not session.interactive:
            return _refuse("SESSION_NOT_INTERACTIVE", "This step needs a person in an interactive session; an API key or automation cannot do it.")
        if not allowed(action, role, footnote_ok=footnote_ok):
            return _refuse("ROLE_NOT_ALLOWED", "This role may not do this step on this case.")
        if expected_row_version is not None and expected_row_version != self._row_version:
            return _refuse("ROW_VERSION_CONFLICT", "The record changed since you read it; nothing was overwritten. Reload and try again.")
        return None

    def _accept(self, request_id: str, event: Optional[ReviewEvent], message: str, child: Optional["VersionReview"] = None) -> Outcome:
        outcome = Outcome(True, "OK", message, event, child=child)
        self._requests[request_id] = outcome
        return outcome

    def _author_conflict(self, actor: str) -> bool:
        return any(revision.decision.decided_by == actor for revision in self._revisions)

    def _bound_matches(self, refusal_key: str) -> Optional[Outcome]:
        now = self.current_bound_hash()
        if self._bound is None or now != self._bound:
            return _refuse("BOUND_HASH_MISMATCH", MESSAGES[refusal_key].format(a=(self._bound or "none")[:8], b=now[:8]))
        return None

    # --------------------------------------------------------------------------------------------------------------------- decisions

    def record_decision(
        self,
        *,
        actor: str,
        role: str,
        session: Session,
        at: str,
        request_id: str,
        subject: Subject,
        decision: str,
        reason_code: Optional[str] = None,
        expected_row_version: Optional[int] = None,
    ) -> Outcome:
        """Record or revise one decision. Allowed only in DRAFT; the revision is appended, the earlier row stays (SL08 2.2, histories are append-only)."""
        refusal = self._gate(
            action="decisions_edit_submit_recall", role=role, session=session, request_id=request_id, expected_row_version=expected_row_version
        )
        if refusal is not None:
            return refusal
        if self._state != "DRAFT":
            return _refuse("POST_SUBMIT_EDIT", "Decisions can be edited only while the version is a draft.")
        if subject_key(subject) not in {subject_key(c) for c in self._candidates}:
            return _refuse("UNKNOWN_CANDIDATE", "This candidate is not on the version.")
        if reason_code is not None:
            if _REASON.fullmatch(reason_code) is None:
                return _refuse("BAD_REASON_CODE", "A reason is a code, not free text.")
            if self._reasons is not None and reason_code not in self._reasons:
                return _refuse("UNKNOWN_REASON_CODE", "This reason code is not in the registry.")
        if decision not in DECISIONS:
            return _refuse("BAD_DECISION", "A decision is retain, reject or unresolved.")
        if decision == "reject" and reason_code is None and self._policy.reject_needs_reason:
            return _refuse("REASON_REQUIRED", "A rejection carries a reason code.")
        try:
            row = Decision(version_id=self._version.version_id, subject=subject, decision=decision, reason_code=reason_code, decided_by=actor)
            revision = DecisionRevision(seq=len(self._revisions) + 1, at=at, decision=row)
        except ValidationError:
            return _refuse("BAD_REASON_CODE", "The decision record is not valid.")
        self._revisions.append(revision)
        self._stale.discard(subject_key(subject))
        self._row_version += 1
        if self._audit is not None:
            self._audit.append(
                "decision.record",
                actor=actor,
                case_id=self._version.case_id,
                at=at,
                version_id=self._version.version_id,
                detail={"decision": decision, "seq": revision.seq},
            )
        return self._accept(request_id, None, "Decision recorded.")

    def carry_in(self, carried: Iterable[Any], *, actor: str, role: str, session: Session, at: str, request_id: str) -> Outcome:
        """Adopt decisions carried from an earlier version (`carry_decisions`). A stale one stays flagged until it is recorded again."""
        refusal = self._gate(action="decisions_edit_submit_recall", role=role, session=session, request_id=request_id, expected_row_version=None)
        if refusal is not None:
            return refusal
        if self._state != "DRAFT":
            return _refuse("POST_SUBMIT_EDIT", "Decisions can be edited only while the version is a draft.")
        rows = list(carried)
        known = {subject_key(c) for c in self._candidates}
        if any(subject_key(item.decision.subject) not in known or item.decision.version_id != self._version.version_id for item in rows):
            return _refuse("UNKNOWN_CANDIDATE", "A carried decision does not belong to this version.")
        for item in rows:
            self._revisions.append(DecisionRevision(seq=len(self._revisions) + 1, at=at, decision=item.decision))
            if item.stale:
                self._stale.add(subject_key(item.decision.subject))
            else:
                self._stale.discard(subject_key(item.decision.subject))
        self._row_version += 1
        return self._accept(request_id, None, "Carried decisions adopted.")

    # --------------------------------------------------------------------------------------------------------------------- transitions

    def submit(
        self, *, actor: str, role: str, session: Session, at: str, request_id: str, reviewer: Optional[str], expected_row_version: Optional[int] = None
    ) -> Outcome:
        """DRAFT to SUBMITTED: binds the evidence and the decisions with a hash and names the reviewer; every candidate must be decided."""
        refusal = self._gate(
            action="decisions_edit_submit_recall", role=role, session=session, request_id=request_id, expected_row_version=expected_row_version
        )
        if refusal is not None:
            return refusal
        if self._state != "DRAFT":
            return _refuse("ILLEGAL_TRANSITION", f"A version in {self._state} cannot be submitted.")
        if not reviewer:
            return _refuse("NO_REVIEWER_NAMED", "Name a reviewer before you submit.")
        decided = {subject_key(r.decision.subject) for r in self._revisions}
        if any(subject_key(c) not in decided for c in self._candidates):
            return _refuse("UNDECIDED_CANDIDATES", "Every candidate needs a decision before the version is submitted.")
        if self._stale:
            return _refuse("STALE_DECISIONS", "A carried decision is flagged stale: record it again after reading the changed evidence.")
        self._reviewer, self._submitter = reviewer, actor
        bound = self.current_bound_hash()
        self._bound = bound
        event = self._record(
            "DRAFT", "SUBMITTED", actor=actor, session=session, at=at, request_id=request_id, reason=None, bound=bound, audit_action="review.submit"
        )
        return self._accept(request_id, event, "Submitted for second read.")

    def recall(
        self, *, actor: str, role: str, session: Session, at: str, request_id: str, reason: Optional[str], expected_row_version: Optional[int] = None
    ) -> Outcome:
        """SUBMITTED to DRAFT by the submitter or the owner, with a reason; the bound hash is cleared."""
        refusal = self._gate(
            action="decisions_edit_submit_recall", role=role, session=session, request_id=request_id, expected_row_version=expected_row_version
        )
        if refusal is not None:
            return refusal
        if self._state != "SUBMITTED":
            return _refuse("ILLEGAL_TRANSITION", f"A version in {self._state} cannot be recalled.")
        if role != "owner" and actor != self._submitter:
            return _refuse("NOT_SUBMITTER", "Only the submitter or the owner can recall a submission.")
        if reason is None or _REASON.fullmatch(reason) is None:
            return _refuse("REASON_REQUIRED", "A recall carries a reason code.")
        self._bound = None
        event = self._record(
            "SUBMITTED", "DRAFT", actor=actor, session=session, at=at, request_id=request_id, reason=reason, bound=None, audit_action="review.recall"
        )
        return self._accept(request_id, event, "Returned to draft.")

    def _reader_checks(
        self, actor: str, role: str, session: Session, request_id: str, expected_row_version: Optional[int], refusal_key: str
    ) -> tuple[Optional[Outcome], bool]:
        """Checks of the three second-read transitions: assigned reviewer, role, four-eyes (footnote 1) and the bound hash. Returns (refusal, single_reader)."""
        authored = self._author_conflict(actor)
        footnote_ok = (not authored) or self._policy.single_reader_ok
        refusal = self._gate(
            action="second_read_endorse", role=role, session=session, request_id=request_id, expected_row_version=expected_row_version, footnote_ok=True
        )
        if refusal is not None:
            return refusal, False
        if actor != self._reviewer:
            return _refuse("REVIEWER_NOT_ASSIGNED", "Only the assigned reviewer can do this step."), False
        if not footnote_ok:
            return _refuse("REVIEWER_RECORDED_DECISIONS", MESSAGES["SECOND_READ_REFUSED_AUTHOR"]), False
        mismatch = self._bound_matches(refusal_key)
        if mismatch is not None:
            return mismatch, False
        return None, authored

    def open_second_read(self, *, actor: str, role: str, session: Session, at: str, request_id: str, expected_row_version: Optional[int] = None) -> Outcome:
        """SUBMITTED to SECOND_READ by the assigned reviewer, who must not have recorded a decision here unless the policy allows a single reader."""
        if self._state != "SUBMITTED" and request_id not in self._requests:
            return _refuse("ILLEGAL_TRANSITION", f"A version in {self._state} cannot be opened for second read.")
        refusal, single = self._reader_checks(actor, role, session, request_id, expected_row_version, "ENDORSE_REFUSED_HASH")
        if refusal is not None:
            return refusal
        self._single_reader = single
        event = self._record(
            "SUBMITTED",
            "SECOND_READ",
            actor=actor,
            session=session,
            at=at,
            request_id=request_id,
            reason=None,
            bound=self._bound,
            audit_action="review.second_read",
        )
        return self._accept(request_id, event, "Second read opened.")

    def _verdicts(self, verdicts: Mapping[str, str]) -> Optional[Outcome]:
        current = {subject_key(d.subject) for d in self.decisions}
        if set(verdicts) != current or any(v not in ("agree", "disagree", "not_assessed") for v in verdicts.values()):
            return _refuse("VERDICTS_INCOMPLETE", "Give one verdict (agree, disagree or not assessed) for every decision.")
        return None

    def _store_verdicts(self, verdicts: Mapping[str, str], actor: str, at: str) -> None:
        for key, verdict in verdicts.items():
            self._second_reads[key] = SecondRead(by=actor, verdict=verdict, at=at)

    def request_changes(
        self,
        *,
        actor: str,
        role: str,
        session: Session,
        at: str,
        request_id: str,
        verdicts: Mapping[str, str],
        reason: Optional[str],
        expected_row_version: Optional[int] = None,
    ) -> Outcome:
        """SECOND_READ to CHANGES_REQUESTED: one verdict per decision, at least one disagreement, and a reason code."""
        if self._state != "SECOND_READ" and request_id not in self._requests:
            return _refuse("ILLEGAL_TRANSITION", f"A version in {self._state} cannot have changes requested.")
        refusal, _ = self._reader_checks(actor, role, session, request_id, expected_row_version, "ENDORSE_REFUSED_HASH")
        if refusal is not None:
            return refusal
        bad = self._verdicts(verdicts)
        if bad is not None:
            return bad
        if "disagree" not in verdicts.values():
            return _refuse("NO_DISAGREEMENT", "Changes are requested only where a verdict is disagree; otherwise endorse.")
        if reason is None or _REASON.fullmatch(reason) is None:
            return _refuse("REASON_REQUIRED", "Requesting changes carries a reason code.")
        self._store_verdicts(verdicts, actor, at)
        event = self._record(
            "SECOND_READ",
            "CHANGES_REQUESTED",
            actor=actor,
            session=session,
            at=at,
            request_id=request_id,
            reason=reason,
            bound=self._bound,
            audit_action="review.request_changes",
        )
        return self._accept(request_id, event, "Changes requested.")

    def endorse(
        self,
        *,
        actor: str,
        role: str,
        session: Session,
        at: str,
        request_id: str,
        verdicts: Mapping[str, str],
        statement_sha256: Optional[str],
        expected_row_version: Optional[int] = None,
    ) -> Outcome:
        """SECOND_READ to ENDORSED: every verdict is agree, the statement hash is given and the bound hash still equals the one at submission."""
        if self._state != "SECOND_READ" and request_id not in self._requests:
            return _refuse("ILLEGAL_TRANSITION", f"A version in {self._state} cannot be endorsed.")
        refusal, _ = self._reader_checks(actor, role, session, request_id, expected_row_version, "ENDORSE_REFUSED_HASH")
        if refusal is not None:
            return refusal
        bad = self._verdicts(verdicts)
        if bad is not None:
            return bad
        if any(v != "agree" for v in verdicts.values()):
            return _refuse("VERDICTS_NOT_ALL_AGREE", "Endorsement means a second person agreed with every decision.")
        if statement_sha256 is None or len(statement_sha256) != 64:
            return _refuse("STATEMENT_HASH_REQUIRED", "Endorsement records the hash of the statement the reviewer was shown.")
        self._store_verdicts(verdicts, actor, at)
        event = self._record(
            "SECOND_READ",
            "ENDORSED",
            actor=actor,
            session=session,
            at=at,
            request_id=request_id,
            reason=None,
            bound=self._bound,
            audit_action="review.endorse",
            statement=statement_sha256,
        )
        return self._accept(request_id, event, "Endorsed: a second reader agreed with the decisions. Research use only.")

    def return_to_draft(self, *, actor: str, role: str, session: Session, at: str, request_id: str, expected_row_version: Optional[int] = None) -> Outcome:
        """CHANGES_REQUESTED to DRAFT by the analyst or the owner; second reads are cleared because sign-offs do not carry."""
        refusal = self._gate(
            action="decisions_edit_submit_recall", role=role, session=session, request_id=request_id, expected_row_version=expected_row_version
        )
        if refusal is not None:
            return refusal
        if self._state != "CHANGES_REQUESTED":
            return _refuse("ILLEGAL_TRANSITION", f"A version in {self._state} cannot be returned to draft this way.")
        self._bound = None
        self._second_reads = {}
        self._single_reader = False
        event = self._record(
            "CHANGES_REQUESTED",
            "DRAFT",
            actor=actor,
            session=session,
            at=at,
            request_id=request_id,
            reason=None,
            bound=None,
            audit_action="review.return_to_draft",
        )
        return self._accept(request_id, event, "Returned to draft.")

    def lock(self, *, actor: str, role: str, session: Session, at: str, request_id: str, expected_row_version: Optional[int] = None) -> Outcome:
        """ENDORSED to LOCKED by the owner, if the bound hash still equals the one at submission; the single-reader flag is recorded."""
        refusal = self._gate(action="lock_reopen_withdraw", role=role, session=session, request_id=request_id, expected_row_version=expected_row_version)
        if refusal is not None:
            return refusal
        if self._state != "ENDORSED":
            return _refuse("ILLEGAL_TRANSITION", f"A version in {self._state} cannot be locked.")
        mismatch = self._bound_matches("LOCK_REFUSED_HASH")
        if mismatch is not None:
            return mismatch
        event = self._record(
            "ENDORSED", "LOCKED", actor=actor, session=session, at=at, request_id=request_id, reason=None, bound=self._bound, audit_action="review.lock"
        )
        return self._accept(request_id, event, "Locked. Research use only.")

    def reopen(
        self,
        *,
        actor: str,
        role: str,
        session: Session,
        at: str,
        request_id: str,
        reason: Optional[str],
        child_version: DossierVersion,
        expected_row_version: Optional[int] = None,
    ) -> Outcome:
        """LOCKED to a new DRAFT child by the owner: the child is a new version (origin `reopen`) and the parent is marked superseded. No sign-off carries."""
        refusal = self._gate(action="lock_reopen_withdraw", role=role, session=session, request_id=request_id, expected_row_version=expected_row_version)
        if refusal is not None:
            return refusal
        if self._state != "LOCKED":
            return _refuse("ILLEGAL_TRANSITION", f"A version in {self._state} cannot be reopened.")
        if reason is None or _REASON.fullmatch(reason) is None:
            return _refuse("REASON_REQUIRED", "Reopening carries a reason code.")
        if child_version.parent_id != self._version.version_id or child_version.origin != "reopen" or child_version.case_id != self._version.case_id:
            return _refuse("BAD_CHILD_VERSION", "The child is a new version of this case with this version as parent and origin reopen.")
        child = VersionReview(child_version, self._policy, self._candidates, audit=self._audit)
        child._record("LOCKED", "DRAFT", actor=actor, session=session, at=at, request_id=request_id, reason=reason, bound=None, audit_action="review.reopen")
        self._superseded_by = child_version.version_id
        self._row_version += 1
        return self._accept(request_id, child._events[-1], "Reopened as a new draft; this version is superseded.", child=child)

    def withdraw(
        self,
        *,
        actor: str,
        role: str,
        session: Session,
        at: str,
        request_id: str,
        reason: Optional[str],
        shares: Optional[Any] = None,
        expected_row_version: Optional[int] = None,
    ) -> Outcome:
        """Any unlocked state to WITHDRAWN by the owner, with a reason; link shares on the version are revoked when a share registry is passed."""
        refusal = self._gate(action="lock_reopen_withdraw", role=role, session=session, request_id=request_id, expected_row_version=expected_row_version)
        if refusal is not None:
            return refusal
        if self._state in ("LOCKED", "WITHDRAWN"):
            return _refuse("ILLEGAL_TRANSITION", f"A version in {self._state} cannot be withdrawn.")
        if reason is None or _REASON.fullmatch(reason) is None:
            return _refuse("REASON_REQUIRED", "Withdrawing carries a reason code.")
        previous = self._state
        if shares is not None:
            shares.revoke_link_grants(self._version.version_id, actor=actor, at=at)
        event = self._record(
            previous, "WITHDRAWN", actor=actor, session=session, at=at, request_id=request_id, reason=reason, bound=self._bound, audit_action="review.withdraw"
        )
        return self._accept(request_id, event, "Withdrawn.")
