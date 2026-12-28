"""S08 task 14: the withdrawal guide and the data-sharing notice (S08 section 4.1 (3), (4), (6); risks in section 12). Built under DEFAULT_ASSUMED
OD-144 / OD-013.

Both texts are DRAFTS FOR LEGAL REVIEW: counsel has not read them (OD-013) and no wording here is final. Each line names the section of the specification it
restates, so a reviewer can compare. Nothing is sent: `apply_withdrawal` records a revocation in the local attestation store, marks the exports as withdrawn
by the user's word (OD-144 option A) and writes an in-application notice to the researcher. Option B (a draft withdrawal note for a person to send) adds a
placeholder and waits for counsel.

What a withdrawal cannot do is said in the texts: data that were already shared may be irretrievable (S08 section 4.1 (6)).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Mapping, Sequence

from genoarch_routing.common import RoutingError
from genoarch_routing.matches import EXPORT_STATES

from .attestation_store import AttestationStore, HumanSession
from .common_ext import ext_abstention, ext_output
from .settings import DEFAULT_WITHDRAWAL, WithdrawalPolicy

LEGAL_STATUS = "DRAFT. Legal review pending (OD-013). Not reviewed by counsel or an ethics body."
IRRETRIEVABLE = "Data that were already shared may be irretrievable."
DRAFT_NOTE_PLACEHOLDER = "[Withdrawal note: the wording is pending counsel review (OD-013). A person writes and sends it.]"

# (step id, text, owner, source section). Every step belongs to a person; the platform acts on none of them.
GUIDE_STEPS = (
    (
        "record",
        "Record the withdrawal here. The attestation gets a revoked_at time and every export, deposit draft and trigger for the case stops.",
        "person",
        "S08 4.1 (6); SB7 8h consent_withdrawn",
    ),
    (
        "nodes",
        "In each matchmaking node you used, suspend or delete your submission in the node's own page. GeneMatcher documents suspend and delete functions.",
        "person",
        "S08 3 and 4.1 (6)",
    ),
    ("limit", IRRETRIEVABLE + " This platform cannot recall a file that was sent.", "person", "S08 4.1 (6), MME consent guidance (page summary)"),
    ("matches", "Inbound matches are never answered automatically and no node is polled by this platform.", "person", "S08 4.1 (6)"),
    ("ease", "Withdrawing is meant to be as easy as consenting.", "person", "S08 4.1 (6), GDPR Art. 7(3) (page summary)"),
)

# (item id, text, source section).
NOTICE_ITEMS = (
    (
        "level1",
        "By default an export holds HPO terms and gene symbols only, with a random export id. "
        "It never holds variants, VCF files, dates, free text or the case id.",
        "S08 4.1 (1)",
    ),
    ("level2", "Detailed phenotype or variant content needs a live consent attestation that a signed-in person wrote in this session.", "S08 4.1 (2)"),
    (
        "identify",
        "Rare phenotype and gene combinations can identify people. "
        "The what-leaves view and the generalise options reduce this. No de-identification is claimed.",
        "S08 4.1 (3)",
    ),
    ("contact", "The contact in a file is the submitter, not the patient. A match tells the querier and the depositor who the other is.", "S08 4.1 (4)"),
    ("deposit", "A query to a matchmaking node implies a deposit at that node, and the node logs requests.", "S08 4.1 (4)"),
    ("forwarding", "GeneMatcher files omit forwarding to other servers, are marked test by default and list at most 10 genes.", "S08 4.1 (5)"),
    ("no_submit", "The platform never submits a case, answers a match or holds your matchmaking token. Every outward step is yours.", "S08 1 and 12"),
    ("validity", "Whether your consent is valid stays with you as the submitter, not with this platform.", "S08 4.1 (2), GeneMatcher EULA (page summary)"),
    ("scope", "Research use only.", "S08 1"),
)


def withdrawal_guide() -> Dict[str, Any]:
    """The withdrawal guide as data: status line, steps (id, text, owner, source). A draft for legal review."""
    return {"status": LEGAL_STATUS, "steps": [{"id": i, "text": t, "owner": o, "source": s} for i, t, o, s in GUIDE_STEPS]}


def data_sharing_notice() -> Dict[str, Any]:
    """The data-sharing notice as data: status line and items (id, text, source). A draft for legal review."""
    return {"status": LEGAL_STATUS, "items": [{"id": i, "text": t, "source": s} for i, t, s in NOTICE_ITEMS]}


def render_text(document: Mapping[str, Any]) -> str:
    """The guide or the notice as plain lines (status line first), LF line ends."""
    rows = document.get("steps") or document["items"]
    return "\n".join([document["status"]] + [str(n) + ". " + row["text"] for n, row in enumerate(rows, start=1)]) + "\n"


def apply_withdrawal(
    store: AttestationStore,
    session: HumanSession,
    attestation_id: str,
    *,
    case_id: str,
    revoked_at: datetime,
    exports: Sequence[Mapping[str, Any]] = (),
    policy: WithdrawalPolicy = DEFAULT_WITHDRAWAL,
) -> Dict[str, Any]:
    """Record a withdrawal. Returns a sealed output, or DENIED when the session is not an authenticated human or the attestation is unknown or already revoked.

    On success: the revocation is appended to the store; every export is listed with `withdrawn: by_users_word`, plus the irretrievable warning when its state
    is `user_says_sent`; the researcher gets an in-application notice; `consent_event` is the record `genoarch_routing.run_triggers` takes (kind `withdrawn`).
    Under option B (`mark_notify_and_draft_note`) an export that was sent also carries a placeholder note that waits for counsel.
    """
    result = store.revoke(session, attestation_id, revoked_at=revoked_at)
    notes = [policy.note(), store.policy.note("S08-14")]
    if not result["accepted"]:
        abstention = ext_abstention(
            "withdrawal_not_recorded",
            "The withdrawal was not recorded: a person must do this in a signed-in session, for an attestation that exists and is still in force.",
            "Sign in as a person and record the withdrawal again.",
            "human_session",
            {"refused": 1},
        )
        return ext_output(
            "DENIED", notes, cascade_status="ABSTAINED", abstention=abstention, attestation_id=attestation_id, exports=[], notice=None, consent_event=None
        )
    listed: List[Dict[str, Any]] = []
    for export in exports:
        if export.get("state") not in EXPORT_STATES:
            raise RoutingError("an export state is not prepared_not_sent or user_says_sent")
        row: Dict[str, Any] = {"export_id": export["export_id"], "kind": export["kind"], "state": export["state"], "withdrawn": "by_users_word"}
        if export["state"] == "user_says_sent":
            row["warning"] = IRRETRIEVABLE
            if policy.note_mode == "mark_notify_and_draft_note":
                row["draft_note"] = {"status": "COUNSEL_REVIEW_PENDING", "text": DRAFT_NOTE_PLACEHOLDER}
        listed.append(row)
    notice = {
        "kind": "withdrawal_recorded",
        "recipient": "researcher",
        "automated": True,
        "text": "Your withdrawal is recorded. Exports, deposit drafts and triggers for this case are stopped. " + IRRETRIEVABLE + " See the withdrawal guide.",
    }
    return ext_output(
        "ANSWERED",
        notes,
        attestation_id=attestation_id,
        exports=listed,
        notice=notice,
        consent_event={"case_id": case_id, "kind": "withdrawn", "on": revoked_at.date().isoformat()},
        guide=withdrawal_guide()["status"],
    )
