"""The seal-lookup route and the operator entry of the advisory table (task SX2-08, the part R12 left out; OWNER SX2-D1).

DEFAULT_ASSUMED SX2-D1(b). SX2 section 3 lists one interface: ``GET /v1/seals/{record_hash}``, hash only, a signed-in account, 60 lookups an hour (the
specification's pick). ``genoarch_replay.SealRegister`` is the table and the limiter. What was missing is the route as a function and the operator entry. The
route here is a pure function (no HTTP server, no clock: the caller passes ``now_s``). Its answers are pick-ups of this package (UNVERIFIED, the specification
gives no status codes): 200 with the issue day and any advisory, 404 ``NOT_ISSUED`` (the platform never registered the hash: with every hash recomputed by an
author this is what separates ``consistent_not_issued``), 429 ``LOOKUP_LIMIT`` with the retry delay, 503 ``ISSUER_NOT_CHECKED`` when the register cannot be
reached (SX2 section 7: the verdict says the issuer was not checked), 401 ``SIGN_IN_REQUIRED`` and 400 ``BAD_HASH``. A refused lookup is not counted.

The response holds a date and an advisory token only (SX2 section 12: "the register returns a date and advisory token only"); no case, run or account id.

Who may publish an advisory is not stated in the specification beyond "operator-written, dated". The default here is a human session at assurance level 2 or
higher that holds the capability ``operator`` (UNVERIFIED pick). Every publication writes one ``advisory.publish`` audit row whose only detail is the token.
"""

from __future__ import annotations

import re
from typing import Any, Dict

from genoarch_entry.consent import Actor
from genoarch_replay import SealRegister
from genoarch_replay.register import LookupLimitReached, RegisterError, RegisterUnreachable

from .decisions import label
from .registry import UnifiedAuditLog

ROUTE = "GET /v1/seals/{record_hash}"
OPERATOR_CAP = "operator"
_HEX64 = re.compile(r"[0-9a-f]{64}")


def _answer(http: int, body: Dict[str, Any]) -> Dict[str, Any]:
    return {"http": http, "body": body, "labels": [label("SX2-D1")]}


def seal_lookup_route(register: SealRegister, record_hash: str, account: str, now_s: int) -> Dict[str, Any]:
    """Answer one lookup. Nothing but the date and the advisory token leaves; a bad hash or a missing account is refused before the limiter is touched."""
    if not isinstance(record_hash, str) or not _HEX64.fullmatch(record_hash):
        return _answer(400, {"code": "BAD_HASH"})
    if not isinstance(account, str) or not account:
        return _answer(401, {"code": "SIGN_IN_REQUIRED"})
    try:
        entry = register.lookup(record_hash, account, now_s)
    except LookupLimitReached as err:
        return _answer(429, {"code": "LOOKUP_LIMIT", "limit": err.limit, "retry_after_s": err.retry_after_s})
    except RegisterUnreachable:
        return _answer(503, {"code": "ISSUER_NOT_CHECKED"})
    except RegisterError:
        return _answer(401, {"code": "SIGN_IN_REQUIRED"})
    if entry is None:
        return _answer(404, {"code": "NOT_ISSUED"})
    body = entry.to_dict()
    body.pop("record_hash")  # the caller already holds it
    return _answer(200, body)


def publish_advisory(
    register: SealRegister, log: UnifiedAuditLog, actor: Actor, record_hash: str, status: str, text_token: str, dated: str, *, at: str
) -> Dict[str, Any]:
    """The operator entry. A service, a viewer or a session below assurance level 2 is refused; so is an unissued record. One audit row on success."""
    if actor.type != "human_session":
        return {"ok": False, "code": "needs_human_session", "labels": [label("SX2-D1")]}
    if actor.aal < 2 or OPERATOR_CAP not in actor.caps:
        return {"ok": False, "code": "needs_operator", "labels": [label("SX2-D1")]}
    try:
        event = register.publish_advisory(record_hash, status, text_token, dated)
    except RegisterError as err:
        return {"ok": False, "code": "ADVISORY_REFUSED", "reason": str(err)[:80], "labels": [label("SX2-D1")]}
    seq = log.append_event(event, at=at, actor_type="user")
    return {"ok": True, "audit_seq": seq, "labels": [label("SX2-D1")]}
