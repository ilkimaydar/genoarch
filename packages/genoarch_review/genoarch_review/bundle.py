"""Mode L second read as two files (SL08 4.1, backlog task 8 in part): a request file out, a response file back, each carrying the bound hash.

The platform holds no case content in Mode L, so a reviewer who works outside it receives a request file (the version record, the evidence the
version lists, the decisions, the policy and the bound hash) and returns a response file (verdicts, the hash of the statement they were shown, their
typed identity). The files are labelled file-based: the reviewer's identity is typed, not verified, and four-eyes is a recorded claim. A file that was
altered fails on import because the bound hash is recomputed from what the file carries. Nothing is sent: the owner moves the files by their own means.
The static viewer that SL08 also lists for the review bundle is browser work and is not built.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from genoarch_schema import sha256_hex

from .hashing import bound_sha256, decisions_sha256
from .licensing import export_view
from .models import Decision, S15Item, Session
from .review import Outcome, VersionReview
from .vocab import RUO_NOTICE

__all__ = ["FILE_LABEL", "import_response", "make_second_read_request", "make_second_read_response", "verify_request", "verify_response"]

FILE_LABEL = "file-based: the reviewer identity is typed and not verified; four-eyes is a recorded claim"
_FORMAT = 1


def _seal(body: dict[str, Any], field: str) -> dict[str, Any]:
    sealed = dict(body)
    sealed[field] = sha256_hex(body)
    return sealed


def make_second_read_request(review: VersionReview, items: Sequence[S15Item]) -> dict[str, Any]:
    """The request file of a submitted review. It carries evidence in its exportable form (class D is id and link only) and no notes."""
    if review.state != "SUBMITTED" or review.bound_hash is None or review.reviewer is None:
        raise ValueError("RQ-01: a request file is made from a submitted review with a named reviewer")
    body = {
        "kind": "second_read_request",
        "format": _FORMAT,
        "label": FILE_LABEL,
        "notice": RUO_NOTICE,
        "version": review.version.model_dump(mode="json"),
        "policy": review.policy.model_dump(mode="json"),
        "decisions": [d.model_dump(mode="json") for d in review.decisions],
        "reviewer": review.reviewer,
        "bound_sha256": review.bound_hash,
        "items": [export_view(item) for item in sorted(items, key=lambda i: i.key())],
    }
    return _seal(body, "request_sha256")


def verify_request(request: Mapping[str, Any]) -> list[str]:
    """Problems with a request file: a changed file (its own hash), or decisions, version or policy that no longer give the bound hash."""
    problems = []
    body = {k: v for k, v in request.items() if k != "request_sha256"}
    if request.get("request_sha256") != sha256_hex(body):
        problems.append("REQUEST_HASH_MISMATCH")
    try:
        policy_digest = sha256_hex(request["policy"])
        decisions = [Decision.model_validate(d) for d in request["decisions"]]
        recomputed = bound_sha256(request["version"]["content_sha256"], decisions_sha256(decisions), policy_digest)
    except (KeyError, TypeError, ValueError):
        return problems + ["REQUEST_MALFORMED"]
    if recomputed != request.get("bound_sha256"):
        problems.append("BOUND_HASH_MISMATCH")
    return problems


def make_second_read_response(
    request: Mapping[str, Any], *, reviewer: str, outcome: str, verdicts: Mapping[str, str], statement_sha256: str, at: str, reason: str | None = None
) -> dict[str, Any]:
    """The response file: the reviewer's typed identity, an outcome (`endorse` or `changes`), one verdict per decision and the statement hash."""
    if outcome not in ("endorse", "changes"):
        raise ValueError("RS-01: the outcome is endorse or changes")
    body = {
        "kind": "second_read_response",
        "format": _FORMAT,
        "label": FILE_LABEL,
        "request_sha256": request["request_sha256"],
        "bound_sha256": request["bound_sha256"],
        "reviewer": reviewer,
        "outcome": outcome,
        "verdicts": dict(verdicts),
        "statement_sha256": statement_sha256,
        "reason": reason,
        "at": at,
    }
    return _seal(body, "response_sha256")


def verify_response(response: Mapping[str, Any]) -> list[str]:
    body = {k: v for k, v in response.items() if k != "response_sha256"}
    return [] if response.get("response_sha256") == sha256_hex(body) else ["RESPONSE_HASH_MISMATCH"]


def import_response(review: VersionReview, response: Mapping[str, Any], *, session: Session, request_id: str) -> Outcome:
    """Apply a response file to the review it answers. An altered file, or a bound hash that is not the review's current one, is refused."""
    if verify_response(response):
        return Outcome(False, "BOUND_HASH_MISMATCH", "The response file was altered; its hash does not match.")
    if response.get("bound_sha256") != review.current_bound_hash():
        return Outcome(False, "BOUND_HASH_MISMATCH", "The response answers a different version of the evidence or decisions; ask for a new second read.")
    actor, at = str(response["reviewer"]), str(response["at"])
    if review.state == "SUBMITTED":
        opened = review.open_second_read(actor=actor, role="reviewer", session=session, at=at, request_id=request_id + "-open")
        if not opened.ok:
            return opened
    if response["outcome"] == "endorse":
        return review.endorse(
            actor=actor,
            role="reviewer",
            session=session,
            at=at,
            request_id=request_id,
            verdicts=response["verdicts"],
            statement_sha256=response["statement_sha256"],
        )
    return review.request_changes(
        actor=actor, role="reviewer", session=session, at=at, request_id=request_id, verdicts=response["verdicts"], reason=response.get("reason")
    )
