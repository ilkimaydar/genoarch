"""Request rules the document states, as small pure functions: problem documents, idempotency keys and the credential rule.

* Problem documents follow RFC 9457 (`type`, `title`, `status`, optional `detail` and `instance`); a refusal carries the A10 abstention fields as the extension
  member `abstention` (SF4 section 2). An abstention of a stage is not an error: it is a 200 result (`abstention_result`).
* Idempotency (SF4 section 4.4, A10 section 2.4, provisionally the IETF draft): 400 when the key is missing, 409 when a request with the key is still running,
  422 when the payload changed under a used key; a finished request is replayed. The key shape and the 24 hour window (A10 section 5: identical spec
  within 24 h)
  are this package's reading; the draft text was not read (UNVERIFIED).
* Credentials: an operation that is session-only, or whose `x-udp-session-only-when` condition matches the request, answers 403 to an API key and 401 to no
  credential (SF4 section 4.4; the test is "a key must get 403").
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

from .common import digest

PROBLEM_TYPE_BASE = "https://api.example.invalid/problems/"  # placeholder: no live server exists
KEY_SHAPE = re.compile(r"[A-Za-z0-9._:-]{1,255}")
TTL_SECONDS = 86400
CREDENTIAL_KINDS = ("api_key", "session")


def problem(
    status: int, title: str, *, code: str, detail: Optional[str] = None, instance: Optional[str] = None, abstention: Optional[Mapping[str, Any]] = None
) -> dict[str, Any]:
    """An RFC 9457 problem document. `code` becomes the last segment of `type`; `abstention` (A10 fields) rides as an extension member."""
    doc: dict[str, Any] = {"type": PROBLEM_TYPE_BASE + code, "title": title, "status": status}
    if detail is not None:
        doc["detail"] = detail
    if instance is not None:
        doc["instance"] = instance
    if abstention is not None:
        doc["abstention"] = {k: abstention.get(k) for k in ("reason", "detail", "code", "statistic", "next_action")}
    return doc


def refusal_problem(abstention: Mapping[str, Any], *, instance: Optional[str] = None) -> dict[str, Any]:
    """A refused import: status 422 with the abstention inside the problem document."""
    return problem(422, "request refused", code=str(abstention.get("code") or "refused").lower().replace("_", "-"), instance=instance, abstention=abstention)


def abstention_result(abstention: Mapping[str, Any]) -> tuple[int, dict[str, Any]]:
    """An abstention of a stage is a result: status 200 and the abstention as the body (never a problem document)."""
    return 200, {k: abstention.get(k) for k in ("reason", "detail", "code", "statistic", "next_action")}


@dataclass(frozen=True)
class IdempotencyDecision:
    """`kind` is `proceed`, `replay`, `missing`, `invalid`, `in_flight` or `changed`; `status` is the HTTP status to answer with."""

    kind: str
    status: int
    problem: Optional[dict[str, Any]] = None
    response: Optional[dict[str, Any]] = None


class IdempotencyStore:
    """An in-memory idempotency table. The caller passes `now` (seconds); nothing reads a clock."""

    def __init__(self, ttl_seconds: int = TTL_SECONDS) -> None:
        self._ttl = ttl_seconds
        self._entries: dict[str, dict[str, Any]] = {}

    def begin(self, key: Optional[str], payload: Any, *, now: float) -> IdempotencyDecision:
        """Decide what a request with `key` and `payload` may do."""
        if key is None or key == "":
            return IdempotencyDecision("missing", 400, problem(400, "Idempotency-Key header is missing", code="idempotency-key-missing"))
        if not isinstance(key, str) or KEY_SHAPE.fullmatch(key) is None:
            return IdempotencyDecision("invalid", 400, problem(400, "Idempotency-Key header is not valid", code="idempotency-key-invalid"))
        payload_digest = digest(payload)
        entry = self._entries.get(key)
        if entry is not None and now - entry["started"] > self._ttl:
            entry = None
        if entry is None:
            self._entries[key] = {"started": now, "payload_digest": payload_digest, "state": "in_flight", "response": None}
            return IdempotencyDecision("proceed", 200)
        if entry["payload_digest"] != payload_digest:
            return IdempotencyDecision("changed", 422, problem(422, "payload changed under a used Idempotency-Key", code="idempotency-payload-changed"))
        if entry["state"] == "in_flight":
            return IdempotencyDecision("in_flight", 409, problem(409, "a request with this Idempotency-Key is still running", code="idempotency-in-flight"))
        return IdempotencyDecision("replay", 200, response=entry["response"])

    def finish(self, key: str, response: Mapping[str, Any]) -> None:
        """Store the finished response so a retry gets the same answer."""
        entry = self._entries[key]
        entry["state"], entry["response"] = "done", dict(response)


def requires_session(operation: Mapping[str, Any], params: Optional[Mapping[str, Any]] = None) -> bool:
    """True when an API key cannot satisfy the operation for these request parameters."""
    security = operation.get("security") or []
    if security and all("apiKeyAuth" not in requirement for requirement in security):
        return True
    for name, values in (operation.get("x-udp-session-only-when") or {}).items():
        if params is not None and params.get(name) in values:
            return True
    return False


def authorize(operation: Mapping[str, Any], credential_kind: Optional[str], params: Optional[Mapping[str, Any]] = None) -> tuple[int, Optional[dict[str, Any]]]:
    """`(200, None)` when the credential may do this, else `(401 or 403, problem)`. A value that is not a mapping, or an operation with no `security` list,
    declares no credential rule and is denied (403, `security-undeclared`): a missing entry never opens a route. `security: []` is the explicit public
    marker and stays allowed (VER19-014)."""
    if credential_kind not in CREDENTIAL_KINDS:
        return 401, problem(401, "no valid credential", code="unauthorized")
    if not isinstance(operation, Mapping) or not isinstance(operation.get("security"), list):
        return 403, problem(403, "this operation declares no credential rule, so no credential is accepted", code="security-undeclared")
    if credential_kind == "api_key" and requires_session(operation, params):
        return 403, problem(403, "an API key cannot do this; a signed-in session is needed", code="session-required")
    return 200, None


__all__ = [
    "CREDENTIAL_KINDS",
    "IdempotencyDecision",
    "IdempotencyStore",
    "KEY_SHAPE",
    "PROBLEM_TYPE_BASE",
    "TTL_SECONDS",
    "abstention_result",
    "authorize",
    "problem",
    "refusal_problem",
    "requires_session",
]
