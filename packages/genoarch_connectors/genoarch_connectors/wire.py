"""Request and response value types ("wire" types), request keys and canonical serialisation.

A request keeps its query parameters apart from the URL so that the request key (used to find a fixture) is the same
whatever order the parameters came in, and so that secret parameters (an NCBI API key) can be sent without ever being
part of a key, a fixture, a log line or a provenance string.
"""

from __future__ import annotations

import hashlib
import json
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

ALLOWED_REQUEST_HEADERS = frozenset({"accept", "content-type"})
"""Only representation headers may be set by an adapter. The transport owns User-Agent; nothing may carry an identifier."""

_METHODS = frozenset({"GET", "POST"})
KEY_PREFIX = "rk1:"

Pairs = tuple[tuple[str, str], ...]


def sha256_hex(data: bytes) -> str:
    """Hex SHA-256 of bytes."""
    return hashlib.sha256(data).hexdigest()


def canonical_json_bytes(obj: Any) -> bytes:
    """Sorted-key, compact UTF-8 JSON. Used for request bodies so equal inputs give equal bytes."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def compact_json_bytes(obj: Any) -> bytes:
    """Compact UTF-8 JSON that keeps key order. Used to turn a fixture's JSON body back into bytes."""
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _pairs(items: Mapping[str, Any] | Iterable[tuple[str, Any]] | None) -> Pairs:
    if items is None:
        return ()
    source = items.items() if isinstance(items, Mapping) else items
    return tuple((str(k), str(v)) for k, v in source)


@dataclass(frozen=True)
class Request:
    """One HTTP request, without a query string in `url` and without secrets in anything that is compared or printed."""

    method: str
    url: str
    params: Pairs = ()
    headers: Pairs = ()
    body: bytes | None = None
    secret_params: Pairs = field(default=(), repr=False, compare=False)

    def __post_init__(self) -> None:
        method = self.method.upper()
        if method not in _METHODS:
            raise ValueError("method must be GET or POST")
        object.__setattr__(self, "method", method)
        parts = urllib.parse.urlsplit(self.url)
        if parts.scheme != "https" or not parts.netloc:
            raise ValueError("url must be an absolute https URL")
        if parts.query or parts.fragment or "?" in self.url or "#" in self.url:
            raise ValueError("url must not hold a query or fragment; pass parameters in `params`")
        names = tuple((str(k).lower(), str(v)) for k, v in self.headers)
        for name, _ in names:
            if name not in ALLOWED_REQUEST_HEADERS:
                raise ValueError("header not allowed: adapters may set only Accept and Content-Type")
        object.__setattr__(self, "headers", names)
        object.__setattr__(self, "params", tuple((str(k), str(v)) for k, v in self.params))
        object.__setattr__(self, "secret_params", tuple((str(k), str(v)) for k, v in self.secret_params))
        if method == "GET" and self.body is not None:
            raise ValueError("a GET request has no body")

    @property
    def host(self) -> str:
        """Lower-case host name of the URL."""
        return (urllib.parse.urlsplit(self.url).hostname or "").lower()

    def header(self, name: str) -> str | None:
        """Case-insensitive header lookup."""
        wanted = name.lower()
        for key, value in self.headers:
            if key == wanted:
                return value
        return None


def make_request(
    method: str,
    url: str,
    *,
    params: Mapping[str, Any] | Iterable[tuple[str, Any]] | None = None,
    headers: Mapping[str, str] | Iterable[tuple[str, str]] | None = None,
    body: bytes | None = None,
    secret_params: Mapping[str, Any] | Iterable[tuple[str, Any]] | None = None,
) -> Request:
    """Build a Request from mappings or pair lists; values are converted with str()."""
    return Request(method, url, _pairs(params), _pairs(headers), body, _pairs(secret_params))


@dataclass(frozen=True)
class Response:
    """One HTTP response. `origin` says where it came from: 'live', 'replay:RECORDED:<date>' or 'replay:SYNTHETIC'."""

    status: int
    headers: Pairs = ()
    body: bytes = b""
    origin: str = "live"

    def __post_init__(self) -> None:
        object.__setattr__(self, "headers", tuple((str(k).lower(), str(v)) for k, v in self.headers))

    def header(self, name: str) -> str | None:
        """Case-insensitive header lookup (first match)."""
        wanted = name.lower()
        for key, value in self.headers:
            if key == wanted:
                return value
        return None


def encode_params(pairs: Iterable[tuple[str, str]]) -> str:
    """Percent-encode pairs in the given order (no sorting)."""
    return urllib.parse.urlencode(list(pairs), quote_via=urllib.parse.quote)


def public_url(request: Request) -> str:
    """The URL with public parameters only. It never reads `secret_params`, so it is the one to print, log or store."""
    pairs = list(request.params)
    return request.url + ("?" + encode_params(pairs) if pairs else "")


def build_url(request: Request, *, include_secrets: bool = True) -> str:
    """The URL to send. Secrets are appended last and only when asked for."""
    if not include_secrets:
        return public_url(request)
    pairs = list(request.params) + list(request.secret_params)
    return request.url + ("?" + encode_params(pairs) if pairs else "")


def normalise_url(url: str) -> str:
    """Lower-case scheme and host, drop a default port, keep the path."""
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    port = f":{parts.port}" if parts.port and parts.port != 443 else ""
    return f"{parts.scheme.lower()}://{host}{port}{parts.path}"


def request_key(request: Request) -> str:
    """Stable key for fixture lookup: method, URL, sorted public params, body hash, Accept and Content-Type.

    Secret parameters and every other header are left out, so a keyed and an unkeyed run share one fixture.
    """
    material = {
        "method": request.method,
        "url": normalise_url(request.url),
        "params": sorted([k, v] for k, v in request.params),
        "body_sha256": sha256_hex(request.body) if request.body else "",
        "accept": request.header("accept") or "",
        "content_type": request.header("content-type") or "",
    }
    return KEY_PREFIX + sha256_hex(canonical_json_bytes(material))


def query_descriptor(request: Request) -> str:
    """Deterministic, secret-free description of what was asked, stored in results as `query`.

    GET: the sorted public parameters. POST: the parameters plus the body's hash, so variant lists are not copied into provenance text.
    """
    text = encode_params(sorted(request.params))
    if request.body:
        suffix = f"body_sha256={sha256_hex(request.body)}"
        return f"{text}&{suffix}" if text else suffix
    return text
