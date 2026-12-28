"""Webhooks (SF4 task 11, section 4.4): signing, verification with a replay window, an endpoint registry, a delivery log and retries.

The spec names the scheme (Standard Webhooks: headers `webhook-id`, `webhook-timestamp`, `webhook-signature`; HMAC-SHA256), a replay window, retries and
"410 disables", and says the payload `{type, timestamp, data}` holds ids and a link only (S08). The Standard Webhooks text itself was not read in this
session. UNVERIFIED and written from memory of that scheme, with no test vector from its site: the signed content `id.timestamp.body`, the base64 form, the
`v1,` prefix and space-separated lists of signatures. This package's own picks, also UNVERIFIED: the replay window (300 s), the attempt cap (5), the closed
event list, the allowed `data` keys and the rule that other 4xx answers end the delivery. Back-off is the formula of A10 section 2.4, `min(2**attempt * 5 s,
300 s)`, with the jitter passed in. Nothing here opens a connection: the caller injects `post(url, headers, body) -> status`, and the clock and the sleep.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urlsplit

from .api_contract import WEBHOOK_EVENT_TYPES

HEADER_ID, HEADER_TIMESTAMP, HEADER_SIGNATURE = "webhook-id", "webhook-timestamp", "webhook-signature"
SIGNATURE_VERSION = "v1"
REPLAY_WINDOW_SECONDS = 300
MAX_ATTEMPTS = 5
BACKOFF_BASE_SECONDS, BACKOFF_CAP_SECONDS = 5, 300
EVENT_TYPES = WEBHOOK_EVENT_TYPES
ALLOWED_DATA_KEYS = ("attestation_id", "endpoint_id", "export_id", "link", "run_id")
_ID = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
_STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
Post = Callable[[str, Mapping[str, str], bytes], int]


class WebhookRefused(ValueError):
    """A payload or an endpoint that is refused; `code` is stable and the message holds no input."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def build_event(event_id: str, event_type: str, timestamp: str, data: Mapping[str, str]) -> dict[str, Any]:
    """`{id, type, timestamp, data}` with `data` limited to ids and one https link without a query (S08: ids and a link only)."""
    if (
        not (isinstance(event_id, str) and _ID.fullmatch(event_id))
        or event_type not in EVENT_TYPES
        or not (isinstance(timestamp, str) and _STAMP.fullmatch(timestamp))
    ):
        raise WebhookRefused("E_WEBHOOK_EVENT")
    if not isinstance(data, Mapping) or set(data) - set(ALLOWED_DATA_KEYS):
        raise WebhookRefused("E_PAYLOAD_NOT_IDS_ONLY")
    for key, value in data.items():
        if not isinstance(value, str):
            raise WebhookRefused("E_PAYLOAD_NOT_IDS_ONLY")
        if key == "link":
            parts = urlsplit(value)
            if parts.scheme != "https" or not parts.netloc or parts.query or parts.fragment or parts.username or parts.password:
                raise WebhookRefused("E_PAYLOAD_NOT_IDS_ONLY")
        elif _ID.fullmatch(value) is None:
            raise WebhookRefused("E_PAYLOAD_NOT_IDS_ONLY")
    return {"id": event_id, "type": event_type, "timestamp": timestamp, "data": dict(sorted(data.items()))}


def body_bytes(event: Mapping[str, Any]) -> bytes:
    """The exact bytes that are signed and sent: compact JSON with sorted keys."""
    return json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sign(secret: bytes, msg_id: str, timestamp: int, body: bytes) -> str:
    """`v1,` and the base64 HMAC-SHA256 of `id.timestamp.body` (UNVERIFIED against the Standard Webhooks text)."""
    mac = hmac.new(secret, f"{msg_id}.{timestamp}.".encode("ascii") + body, hashlib.sha256).digest()
    return f"{SIGNATURE_VERSION},{base64.b64encode(mac).decode('ascii')}"


def signature_headers(secret: bytes, msg_id: str, timestamp: int, body: bytes) -> dict[str, str]:
    """The three request headers."""
    return {HEADER_ID: msg_id, HEADER_TIMESTAMP: str(timestamp), HEADER_SIGNATURE: sign(secret, msg_id, timestamp, body)}


@dataclass(frozen=True)
class VerifyResult:
    """`ok`, or the failing `code`: `E_HEADERS`, `E_TIMESTAMP`, `E_WINDOW`, `E_SIGNATURE` or `E_REPLAY`."""

    ok: bool
    code: Optional[str] = None


def verify(
    secret: bytes, headers: Mapping[str, str], body: bytes, *, now: int, tolerance: int = REPLAY_WINDOW_SECONDS, seen: Optional[set[str]] = None
) -> VerifyResult:
    """Check a received message: headers present, timestamp inside the window (past and future), a matching signature, and (with `seen`) a new id."""
    lowered = {str(k).lower(): v for k, v in headers.items()}
    msg_id, stamp, sigs = lowered.get(HEADER_ID), lowered.get(HEADER_TIMESTAMP), lowered.get(HEADER_SIGNATURE)
    if not (msg_id and stamp and sigs):
        return VerifyResult(False, "E_HEADERS")
    try:
        timestamp = int(stamp)
    except ValueError:
        return VerifyResult(False, "E_TIMESTAMP")
    if abs(now - timestamp) > tolerance:
        return VerifyResult(False, "E_WINDOW")
    expected = sign(secret, msg_id, timestamp, body)
    if not any(hmac.compare_digest(candidate.encode("utf-8"), expected.encode("utf-8")) for candidate in sigs.split(" ")):
        return VerifyResult(False, "E_SIGNATURE")
    if seen is not None:
        if msg_id in seen:
            return VerifyResult(False, "E_REPLAY")
        seen.add(msg_id)
    return VerifyResult(True)


def retry_delay(attempt: int, jitter: float = 1.0) -> float:
    """Seconds to wait after failed attempt number `attempt` (1 first): `min(2**attempt * 5, 300) * jitter` (A10 section 2.4)."""
    return min(2**attempt * BACKOFF_BASE_SECONDS, BACKOFF_CAP_SECONDS) * jitter


def check_endpoint_url(url: Any) -> Optional[str]:
    """None when the URL may be an endpoint, else a code: https only, no credentials, query or fragment, no local or private address (this package's rule)."""
    if not isinstance(url, str) or len(url) > 2048:
        return "E_URL_TYPE"
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return "E_URL_SCHEME"
    if parts.username or parts.password or parts.query or parts.fragment:
        return "E_URL_PARTS"
    host = parts.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith((".local", ".localhost", ".internal")):
        return "E_URL_LOCAL"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return None if "." in host else "E_URL_LOCAL"
    return "E_URL_LOCAL" if not address.is_global else None


class EndpointRegistry:
    """Webhook endpoints held in memory. `token_source(n)` returns `n` bytes (the caller supplies randomness; tests pass a fixed source)."""

    def __init__(self, token_source: Callable[[int], bytes]) -> None:
        self._token = token_source
        self._rows: dict[str, dict[str, Any]] = {}
        self._count = 0

    def create(self, url: str, event_types: Sequence[str]) -> dict[str, Any]:
        """Add an endpoint and return it with its signing secret, shown this once. Raises `WebhookRefused`."""
        problem = check_endpoint_url(url)
        if problem is not None:
            raise WebhookRefused(problem)
        types = sorted(set(event_types))
        if not types or any(t not in EVENT_TYPES for t in types):
            raise WebhookRefused("E_EVENT_TYPES")
        self._count += 1
        endpoint_id = f"ep_{self._count:04d}"
        secret = self._token(32)
        self._rows[endpoint_id] = {"id": endpoint_id, "url": url, "event_types": types, "status": "active", "secret": secret}
        return {**self._public(endpoint_id), "secret": "whsec_" + base64.b64encode(secret).decode("ascii")}

    def _public(self, endpoint_id: str) -> dict[str, Any]:
        row = self._rows[endpoint_id]
        return {k: row[k] for k in ("id", "url", "event_types", "status")}

    def list(self) -> list[dict[str, Any]]:
        """Every endpoint without its secret, in id order."""
        return [self._public(i) for i in sorted(self._rows)]

    def delete(self, endpoint_id: str) -> bool:
        """Remove an endpoint; False when it does not exist."""
        return self._rows.pop(endpoint_id, None) is not None

    def disable(self, endpoint_id: str) -> None:
        """Mark an endpoint disabled (a 410 answer does this)."""
        self._rows[endpoint_id]["status"] = "disabled"

    def targets(self, event_type: str) -> list[tuple[str, str, bytes]]:
        """`(id, url, secret)` of every active endpoint subscribed to the event type, in id order (for the dispatcher only)."""
        return [(i, r["url"], r["secret"]) for i, r in sorted(self._rows.items()) if r["status"] == "active" and event_type in r["event_types"]]


class Dispatcher:
    """Sends an event to every subscribed endpoint with signing, retries and a log. The log holds ids, statuses and outcomes, never a body, URL or secret."""

    def __init__(
        self,
        registry: EndpointRegistry,
        post: Post,
        *,
        clock: Callable[[], float],
        sleep: Callable[[float], None],
        jitter: Callable[[int], float] = lambda attempt: 1.0,
        max_attempts: int = MAX_ATTEMPTS,
    ) -> None:
        self._registry, self._post, self._clock, self._sleep, self._jitter, self._max = registry, post, clock, sleep, jitter, max_attempts
        self.log: list[dict[str, Any]] = []

    def deliver(self, event: Mapping[str, Any]) -> list[str]:
        """Deliver one event; returns the outcome per endpoint (`delivered`, `disabled`, `failed_permanent` or `exhausted`), in endpoint order."""
        body = body_bytes(event)
        outcomes: list[str] = []
        for endpoint_id, url, secret in self._registry.targets(str(event["type"])):
            msg_id = f"msg_{event['id']}_{endpoint_id}"
            outcome = "exhausted"
            for attempt in range(1, self._max + 1):
                stamp = int(self._clock())
                try:
                    status = self._post(url, signature_headers(secret, msg_id, stamp, body), body)
                except OSError:
                    status = 0
                result = (
                    "delivered"
                    if 200 <= status < 300
                    else "disabled"
                    if status == 410
                    else "retry"
                    if status in (0, 429) or status >= 500
                    else "failed_permanent"
                )
                self.log.append(
                    {
                        "delivery_id": f"{msg_id}#{attempt}",
                        "endpoint_id": endpoint_id,
                        "event_id": event["id"],
                        "event_type": event["type"],
                        "attempt": attempt,
                        "status": status,
                        "outcome": result,
                        "timestamp": stamp,
                    }
                )
                if result == "disabled":
                    self._registry.disable(endpoint_id)
                if result != "retry":
                    outcome = result
                    break
                if attempt < self._max:
                    self._sleep(retry_delay(attempt, self._jitter(attempt)))
            outcomes.append(outcome)
        return outcomes


__all__ = [
    "ALLOWED_DATA_KEYS",
    "Dispatcher",
    "EVENT_TYPES",
    "EndpointRegistry",
    "MAX_ATTEMPTS",
    "REPLAY_WINDOW_SECONDS",
    "VerifyResult",
    "WebhookRefused",
    "body_bytes",
    "build_event",
    "check_endpoint_url",
    "retry_delay",
    "sign",
    "signature_headers",
    "verify",
]
