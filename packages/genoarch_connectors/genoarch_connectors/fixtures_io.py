"""Fixture files: a request, a response and a header that says whether the exchange was RECORDED or is SYNTHETIC.

RECORDED files live in `fixtures/recorded/` and are named `RECORDED_*.json`; they hold a response read from the service
on the date in `recorded_on`, after the named redactions (abstracts, affiliations and author identifiers are never kept).
SYNTHETIC files live in `fixtures/synthetic/`, are named `SYNTHETIC_*.json`, carry `"synthetic": true` and name the plan
section the shape came from. A field nobody could source is left out; a field known only from model knowledge is listed
under `unverified_fields`.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

from .errors import FixtureFormatError
from .wire import Pairs, Request, Response, canonical_json_bytes, compact_json_bytes, request_key

FIXTURE_FORMAT = 1
RECORDED = "RECORDED"
SYNTHETIC = "SYNTHETIC"

SAFE_RESPONSE_HEADERS = ("content-type", "retry-after", "x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset", "x-ratelimit-period")
"""Response headers a fixture may keep. Everything else (cookies, session and hit ids, dates, server names) is dropped."""

_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


@dataclass(frozen=True)
class Fixture:
    """One stored exchange plus its header."""

    kind: str
    fixture_id: str
    adapter: str
    request: Request
    response: Response
    header: Mapping[str, Any] = field(default_factory=dict)
    path: Path | None = None

    @property
    def key(self) -> str:
        """Request key of the stored request."""
        return request_key(self.request)

    def replay_response(self) -> Response:
        """The stored response with `origin` set to say it is a replay."""
        if self.kind == RECORDED:
            origin = f"replay:RECORDED:{self.header.get('recorded_on', '')}"
        else:
            origin = "replay:SYNTHETIC"
        return Response(self.response.status, self.response.headers, self.response.body, origin)


# ----- redaction -------------------------------------------------------------------------------------------------

_EPMC_STRIP_KEYS = frozenset({"abstractText", "authorAffiliationDetailsList", "affiliation", "authorId", "authorIdList", "authorAffiliation"})

_PUBMED_STRIP = (
    (re.compile(r"<Abstract>.*?</Abstract>", re.S), '<Abstract redacted="true"/>'),
    (re.compile(r"<OtherAbstract\b.*?</OtherAbstract>", re.S), ""),
    (re.compile(r"<AffiliationInfo>.*?</AffiliationInfo>", re.S), ""),
    (re.compile(r"<Affiliation>.*?</Affiliation>", re.S), ""),
    (re.compile(r"<Identifier\b[^>]*>.*?</Identifier>", re.S), ""),
    (re.compile(r"<CoiStatement>.*?</CoiStatement>", re.S), ""),
)


def _strip_keys(node: Any, keys: frozenset[str]) -> Any:
    if isinstance(node, dict):
        return {k: _strip_keys(v, keys) for k, v in node.items() if k not in keys}
    if isinstance(node, list):
        return [_strip_keys(v, keys) for v in node]
    return node


def redact_europepmc_json(body: bytes) -> bytes:
    """Remove abstracts, affiliations and author identifiers from a Europe PMC JSON response."""
    return compact_json_bytes(_strip_keys(json.loads(body.decode("utf-8")), _EPMC_STRIP_KEYS))


def redact_pubmed_xml(body: bytes) -> bytes:
    """Remove abstracts, affiliations, author identifiers and conflict statements from PubMed XML."""
    text = body.decode("utf-8")
    for pattern, replacement in _PUBMED_STRIP:
        text = pattern.sub(replacement, text)
    return text.encode("utf-8")


REDACTORS = {"europepmc_json": redact_europepmc_json, "pubmed_xml": redact_pubmed_xml}


def apply_redactions(names: Iterable[str], body: bytes) -> bytes:
    """Apply named redactors in order. An unknown name is an error, never a silent skip."""
    for name in names:
        if name not in REDACTORS:
            raise FixtureFormatError(f"unknown redaction: {name}")
        body = REDACTORS[name](body)
    return body


def safe_headers(headers: Pairs) -> Pairs:
    """Keep only the response headers on the allow-list."""
    return tuple((k, v) for k, v in headers if k in SAFE_RESPONSE_HEADERS)


# ----- encode and decode ------------------------------------------------------------------------------------------


def _encode_body(body: bytes | None, *, canonical: bool) -> dict[str, Any] | None:
    """Store a body as parsed JSON when that round-trips exactly, else as text."""
    if body is None:
        return None
    text = body.decode("utf-8")
    try:
        value = json.loads(text)
    except ValueError:
        return {"encoding": "text", "value": text}
    again = canonical_json_bytes(value) if canonical else compact_json_bytes(value)
    if canonical and again != body:
        return {"encoding": "text", "value": text}
    return {"encoding": "json", "value": value}


def _decode_body(node: Mapping[str, Any] | None, *, canonical: bool) -> bytes | None:
    if node is None:
        return None
    if node.get("encoding") == "json":
        return canonical_json_bytes(node["value"]) if canonical else compact_json_bytes(node["value"])
    if node.get("encoding") == "text":
        return str(node["value"]).encode("utf-8")
    raise FixtureFormatError("body encoding must be json or text")


def fixture_to_dict(fixture: Fixture) -> dict[str, Any]:
    """Serialisable form of a fixture, header fields first. Responses are normalised to compact JSON when they are JSON."""
    if fixture.request.secret_params:
        raise FixtureFormatError("a fixture never stores secret parameters")
    out: dict[str, Any] = {"fixture_format": FIXTURE_FORMAT, "kind": fixture.kind, "synthetic": fixture.kind == SYNTHETIC}
    out["fixture_id"] = fixture.fixture_id
    out["adapter"] = fixture.adapter
    for name, value in fixture.header.items():
        if name not in out:
            out[name] = value
    out["request_key"] = fixture.key
    out["request"] = {
        "method": fixture.request.method,
        "url": fixture.request.url,
        "params": [list(p) for p in fixture.request.params],
        "headers": [list(h) for h in fixture.request.headers],
        "body": _encode_body(fixture.request.body, canonical=True),
    }
    out["response"] = {
        "status": fixture.response.status,
        "headers": [list(h) for h in safe_headers(fixture.response.headers)],
        "body": _encode_body(fixture.response.body, canonical=False),
    }
    return out


def dumps_fixture(fixture: Fixture) -> str:
    """Stable text for a fixture file (two-space indent, trailing newline)."""
    return json.dumps(fixture_to_dict(fixture), indent=2, ensure_ascii=False) + "\n"


def _require(cond: bool, message: str, path: Path | None) -> None:
    if not cond:
        raise FixtureFormatError(f"{path.name if path else 'fixture'}: {message}")


def fixture_from_dict(data: Mapping[str, Any], path: Path | None = None) -> Fixture:
    """Validate and decode a fixture dict. Raises FixtureFormatError on any rule break."""
    _require(data.get("fixture_format") == FIXTURE_FORMAT, "fixture_format must be 1", path)
    kind = data.get("kind")
    _require(kind in (RECORDED, SYNTHETIC), "kind must be RECORDED or SYNTHETIC", path)
    _require(data.get("synthetic") is (kind == SYNTHETIC), "synthetic must be true exactly for SYNTHETIC files", path)
    _require(bool(data.get("fixture_id")) and bool(data.get("adapter")), "fixture_id and adapter are required", path)
    if kind == SYNTHETIC:
        _require(bool(data.get("plan_sections")), "SYNTHETIC files must name the plan sections the shape came from", path)
        _require(isinstance(data.get("unverified_fields", []), list), "unverified_fields must be a list", path)
    else:
        _require(bool(_DATE.match(str(data.get("recorded_on", "")))), "RECORDED files need recorded_on as YYYY-MM-DD", path)
    if path is not None:
        prefix = "RECORDED_" if kind == RECORDED else "SYNTHETIC_"
        folder = "recorded" if kind == RECORDED else "synthetic"
        _require(path.name.startswith(prefix), f"file name must start with {prefix}", path)
        _require(path.parent.name == folder, f"file must sit in a folder named {folder}", path)
    req = data.get("request")
    resp = data.get("response")
    _require(isinstance(req, dict) and isinstance(resp, dict), "request and response objects are required", path)
    _require("secret_params" not in req, "a fixture never stores secret parameters", path)
    try:
        request = Request(
            req["method"],
            req["url"],
            tuple((str(k), str(v)) for k, v in req.get("params", [])),
            tuple((str(k), str(v)) for k, v in req.get("headers", [])),
            _decode_body(req.get("body"), canonical=True),
        )
        body = _decode_body(resp.get("body"), canonical=False)
        response = Response(
            int(resp["status"]),
            tuple((str(k), str(v)) for k, v in resp.get("headers", [])),
            body if body is not None else b"",
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise FixtureFormatError(f"{path.name if path else 'fixture'}: request or response is malformed") from exc
    _require(data.get("request_key") == request_key(request), "request_key does not match the stored request", path)
    for name, _ in response.headers:
        _require(name in SAFE_RESPONSE_HEADERS, "response header not on the allow-list", path)
    header = {k: v for k, v in data.items() if k not in ("fixture_format", "kind", "synthetic", "fixture_id", "adapter", "request_key", "request", "response")}
    return Fixture(str(kind), str(data["fixture_id"]), str(data["adapter"]), request, response, header, path)


def load_fixture(path: Path) -> Fixture:
    """Read one fixture file."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise FixtureFormatError(f"{path.name}: not valid JSON") from exc
    return fixture_from_dict(data, path)


def load_directory(root: Path) -> list[Fixture]:
    """Load every `*.json` fixture under `root` (not the manifest), sorted by path.

    Two fixtures with one request key are an error, except that a RECORDED fixture supersedes a SYNTHETIC one: after the owner records a real
    response the synthetic stand-in is dropped from the result (its file stays until someone deletes it).
    """
    fixtures = [load_fixture(p) for p in sorted(root.rglob("*.json")) if p.name != "manifest.json"]
    chosen: dict[str, Fixture] = {}
    for fx in fixtures:
        other = chosen.get(fx.key)
        if other is None:
            chosen[fx.key] = fx
        elif other.kind != fx.kind:
            chosen[fx.key] = fx if fx.kind == RECORDED else other
        else:
            raise FixtureFormatError(f"{fx.fixture_id}: same request key as {other.fixture_id}")
    return list(chosen.values())


def write_fixture(path: Path, fixture: Fixture, *, overwrite: bool = False) -> None:
    """Write a fixture file. Refuses to replace an existing file unless `overwrite` is true."""
    if path.exists() and not overwrite:
        raise FixtureFormatError(f"{path.name}: exists; pass overwrite to replace it")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps_fixture(fixture), encoding="utf-8")
