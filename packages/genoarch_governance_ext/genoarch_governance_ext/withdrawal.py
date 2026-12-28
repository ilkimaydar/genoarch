"""Revocation and withdrawal: stop new runs, schedule deletion inside the backup window, tell the researcher what cannot be undone (SF1 backlog task 12).

Plan and execute are separate. `plan_withdrawal` builds the next record version (status revoked, live attestations marked revoked); the gate then
refuses every action on it (GOV_NOT_ACTIVE). `execute_withdrawal` writes the consent-revocation rows and purges through `purge_case`. Notices are
drafts for human review, labelled automated, and this module has no way to send one (the scope guard: messages to third parties are drafts only).

DEFAULT_ASSUMED: the 7-day window is SF1 section 4 (A9). The legal review the backlog row asks for is a human step and is NOT BUILT.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Optional, Sequence

import genoarch_gov as gov

from .attestation import Session, amend_record, is_live
from .audit import AuditSink
from .constants import AUTOMATED_NOTICE_PREFIX, BACKUP_WINDOW_DAYS
from .purge import PURGE_STORE_NAMES, CaseStore, PurgeOutcome, PurgeState, purge_case

TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


@dataclass(frozen=True)
class Notice:
    """A draft text for the researcher. `automated` is always true and `status` says it was not sent: this module cannot send."""

    kind: str
    text: str
    automated: bool = True
    status: str = "DRAFT_NOT_SENT"


@dataclass(frozen=True)
class WithdrawalPlan:
    record: dict[str, Any]
    decision: gov.Decision
    deletion_due_by: str
    stores: tuple[str, ...]
    live_scopes: tuple[str, ...]
    notices: tuple[Notice, ...]


@dataclass(frozen=True)
class WithdrawalRefused:
    code: Optional[str]
    reason: str


def notices_for(deletion_due_by: str) -> tuple[Notice, ...]:
    """The two drafts: what happens next, and what cannot be undone."""
    return (
        Notice(
            "withdrawal_receipt",
            AUTOMATED_NOTICE_PREFIX
            + " Your withdrawal was recorded. New runs on this case are refused from now on. Stored content is scheduled for deletion by %s, "
            "which includes backups." % deletion_due_by,
        ),
        Notice(
            "shared_exports",
            AUTOMATED_NOTICE_PREFIX
            + " Copies that were already shared or exported may not be retrievable. If you shared this case, contact each recipient yourself.",
        ),
    )


def plan_withdrawal(old_record: Any, *, session: Session, now: datetime, attestation_id: str) -> "WithdrawalPlan | WithdrawalRefused":
    """Plan a withdrawal. It needs an interactive human session at the second sign-in factor (deletion is in SF2's human-session list)."""
    if session.kind != "interactive_human":
        return WithdrawalRefused("needs_human_session", "a withdrawal is made by a person in an interactive session, not by a key or a script")
    if session.aal < 2:
        return WithdrawalRefused("needs_mfa", "a withdrawal needs the second sign-in factor")
    moment = gov.aware_utc(now)

    def mutate(body: dict[str, Any]) -> None:
        body["status"] = "revoked"
        body["attestations"] = [{**item, "revoked_at": item["revoked_at"] or moment.strftime(TIME_FORMAT)} for item in body["attestations"]]

    outcome = amend_record(old_record, mutate, session=session, now=moment, attestation_id=attestation_id)
    if outcome.record is None or outcome.decision is None:
        return WithdrawalRefused(outcome.code, outcome.reason)
    old_data = gov.record_data(gov.load_or_raise(old_record))
    live = tuple(sorted({item["scope"] for item in old_data["attestations"] if is_live(item, moment)}))
    due = (moment + timedelta(days=BACKUP_WINDOW_DAYS)).strftime(TIME_FORMAT)
    return WithdrawalPlan(outcome.record, outcome.decision, due, PURGE_STORE_NAMES, live, notices_for(due))


def execute_withdrawal(
    plan: WithdrawalPlan,
    stores: Sequence[CaseStore],
    *,
    now: datetime,
    audit: AuditSink,
    request_ids: Callable[[], str],
    receipt_id: str,
    actor_id: Optional[str],
    state: Optional[PurgeState] = None,
) -> PurgeOutcome:
    """Write one `consent.revoke` row per live scope, then purge. If a row cannot be written nothing is deleted."""
    case_id = plan.record["case_id"]
    for scope in plan.live_scopes:
        try:
            audit.append(
                actor_type="user", actor_id=actor_id, action="consent.revoke", object_type="case", object_id=case_id, case_id=case_id,
                outcome="allowed", request_id=request_ids(), detail={"scope": scope},
            )  # fmt: skip
        except Exception:  # noqa: BLE001 - no audit row, no deletion
            return PurgeOutcome("refused", "audit_unavailable", None, None, state, "the record of the withdrawal could not be written, so nothing was deleted")
    return purge_case(
        case_id, stores, now=now, audit=audit, request_id=request_ids(), receipt_id=receipt_id, actor_type="user", actor_id=actor_id,
        reason_code="withdrawn", governance_hash=plan.record["audit"]["entry_hash"], state=state,
    )  # fmt: skip
