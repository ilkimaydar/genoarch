"""Shared base class and helpers for adapters.

An adapter is a small, stateless object with four public parts: `build_request` (validated inputs to a Request),
`parse_response` (a Response to a frozen result), `policy` (rate limit, terms, licence, egress, what is unverified) and
`fixture_kind` (RECORDED when the parser was written against responses read from the service, SYNTHETIC otherwise).
Adapters never send anything: a Transport does.
"""

from __future__ import annotations

import json
from typing import Any, ClassVar

from ..errors import NotFoundError, ParseError, UpstreamError, UpstreamUnavailableError
from ..policy import AdapterPolicy
from ..results import content_hash
from ..transports import parse_retry_after
from ..wire import Request, Response, query_descriptor, request_key


class Adapter:
    """Base class. Subclasses set `name`, `policy` and `fixture_kind` and implement the two methods."""

    name: ClassVar[str] = ""
    policy: ClassVar[AdapterPolicy]
    fixture_kind: ClassVar[str] = ""

    def build_request(self, **params: Any) -> Request:  # pragma: no cover - interface
        """Validate the inputs and return the Request. Never sends."""
        raise NotImplementedError

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> Any:  # pragma: no cover - interface
        """Turn a Response into a frozen result. Raises a typed error for non-success statuses and malformed bodies."""
        raise NotImplementedError

    # -- helpers shared by subclasses --------------------------------------------------------------------------------

    def policy_for(self, request: Request) -> AdapterPolicy:
        """The policy that governs this request. Adapters that serve several databases override it."""
        return self.policy

    def _check_status(self, response: Response, request: Request | None = None) -> None:
        """Raise a typed error unless the status is 2xx: 404 is NotFoundError, 429 and 5xx are UpstreamUnavailableError."""
        status = response.status
        if 200 <= status < 300:
            return
        source = (self.policy_for(request) if request is not None else self.policy).source
        if status == 404:
            raise NotFoundError(source, status)
        if status == 429 or status >= 500:
            raise UpstreamUnavailableError(source, status, parse_retry_after(response.header("retry-after")))
        raise UpstreamError(source, status)

    def _json(self, response: Response, request: Request | None = None) -> Any:
        """Status check, then decode the body as JSON."""
        self._check_status(response, request)
        try:
            return json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ParseError("response body is not valid JSON") from None

    def _envelope(
        self,
        request: Request,
        response: Response,
        retrieved_at: str,
        *,
        returned_count: int,
        total_count: int | None = None,
        truncated: bool = False,
        release: str | None = None,
        licence_class: str | None = None,
    ) -> dict[str, Any]:
        """Keyword arguments for the ConnectorResult fields, built from the policy, the request and the response."""
        policy = self.policy_for(request)
        return {
            "source": policy.source,
            "endpoint": self.name,
            "retrieved_at": retrieved_at,
            "query": query_descriptor(request),
            "terms_note": policy.terms_note,
            "licence_note": policy.licence_note,
            "licence_class": licence_class or policy.licence_class,
            "content_hash": content_hash(response.body),
            "request_key": request_key(request),
            "origin": response.origin,
            "returned_count": returned_count,
            "total_count": total_count,
            "truncated": truncated,
            "release": release,
            "licence_taint": policy.licence_taint,
        }


def as_int(value: Any) -> int | None:
    """int(value) for ints and for strings of up to 18 ASCII digits with an optional leading minus; None for anything else (bool included)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        digits = text[1:] if text.startswith("-") else text
        if digits.isascii() and digits.isdigit() and len(digits) <= 18:
            return int(text)
    return None


def as_year(text: str) -> int | None:
    """int(text) when the text is one to four ASCII digits (a publication year); None otherwise."""
    return int(text) if text.isascii() and text.isdigit() and len(text) <= 4 else None


def as_str(value: Any) -> str:
    """str(value) for strings and numbers; '' for None and containers."""
    if isinstance(value, bool) or value is None:
        return ""
    if isinstance(value, (str, int, float)):
        return str(value)
    return ""


def require_mapping(value: Any, what: str) -> dict[str, Any]:
    """The value itself if it is a dict, else a ParseError that names what was expected."""
    if not isinstance(value, dict):
        raise ParseError(f"expected an object for {what}")
    return value


def require_list(value: Any, what: str) -> list[Any]:
    """The value itself if it is a list, else a ParseError that names what was expected."""
    if not isinstance(value, list):
        raise ParseError(f"expected a list for {what}")
    return value
