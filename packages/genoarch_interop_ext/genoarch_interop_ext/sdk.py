"""A thin client for the document of `api_contract` (SF4 task 10, section 4.4): requests built from the document, keys, polling, local import validation.

Not built here: generation with openapi-python-client (not installed in the shared environments; its output was never seen, UNVERIFIED), a CLI over a
generated client, and data frames (pandas is not installed). What is built instead is a small document-driven client with an injected transport, so the
same operation table that the diff gate guards drives the calls. `genoarch_connectors.wire.Request` allows only the Accept and Content-Type headers, which
suits public read APIs but not a client that sends a credential and an idempotency key, so this module keeps its own two small wire types.

The default transport refuses every call; there is no live transport (calling a real server is a later step). The credential is held in memory, never printed
in `repr` and never written to a log. The SDK refuses a server whose major version is higher than its own (SF4 section 7).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional, Protocol
from urllib.parse import quote

from genoarch_interop import import_phenopacket, read_ped, read_vcf

from .api_contract import API_VERSION, build_document, operations, resolve_parameters

Pairs = tuple[tuple[str, str], ...]


class SdkError(Exception):
    """A client-side refusal; `code` is stable and the message holds no input."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code


class ApiError(SdkError):
    """The server answered with a non-success status: `status` and the RFC 9457 `problem` document (or None)."""

    def __init__(self, status: int, problem: Optional[dict[str, Any]]):
        super().__init__("E_API_STATUS", str(status))
        self.status = status
        self.problem = problem


class NetworkRefused(SdkError):
    """The default transport: no call leaves the process."""

    def __init__(self) -> None:
        super().__init__("E_NO_TRANSPORT", "no live transport is built; inject one")


@dataclass(frozen=True)
class ApiRequest:
    """One request: method, a path with its parameters filled, query pairs, header pairs (lower-case names) and an optional body."""

    method: str
    path: str
    query: Pairs = ()
    headers: Pairs = ()
    body: Optional[bytes] = None


@dataclass(frozen=True)
class ApiResponse:
    """One response."""

    status: int
    headers: Pairs = ()
    body: bytes = b""


class Transport(Protocol):
    """Anything that turns an `ApiRequest` into an `ApiResponse`."""

    def send(self, request: ApiRequest) -> ApiResponse:  # pragma: no cover - protocol
        """Send one request."""
        ...


class RefusingTransport:
    """The default transport: refuses every call, with or without GENOARCH_ALLOW_NETWORK (no live transport exists in this package)."""

    def send(self, request: ApiRequest) -> ApiResponse:
        """Always raises `NetworkRefused`."""
        raise NetworkRefused()


@dataclass(frozen=True)
class Outcome:
    """A parsed success: `kind` is `result` or `abstention` for an import, `export` or `body` otherwise."""

    kind: str
    body: Any


def major(version: str) -> int:
    """The major number of `X.Y.Z`; raises `SdkError` when the text is not a version."""
    match = re.fullmatch(r"([0-9]+)\.[0-9]+(?:\.[0-9]+)?", version) if isinstance(version, str) else None
    if match is None:
        raise SdkError("E_VERSION_FORMAT")
    return int(match.group(1))


def check_server_version(server_version: str, client_version: str = API_VERSION) -> None:
    """Refuse a server with a higher major version than the client (SF4 section 7: SDK and server skew)."""
    if major(server_version) > major(client_version):
        raise SdkError("E_SERVER_MAJOR_NEWER", "upgrade the client")


class Client:
    """Document-driven client. `credential_kind` is `api_key` or `session`; the credential is a string the caller holds (never a default)."""

    def __init__(
        self,
        transport: Optional[Transport] = None,
        *,
        credential: Optional[str] = None,
        credential_kind: str = "api_key",
        document: Optional[dict[str, Any]] = None,
    ) -> None:
        if credential_kind not in ("api_key", "session"):
            raise SdkError("E_CREDENTIAL_KIND")
        self._transport = transport or RefusingTransport()
        self._credential = credential
        self._kind = credential_kind
        self._doc = document if document is not None else build_document()
        self._ops = operations(self._doc)

    def __repr__(self) -> str:
        return f"Client(credential_kind={self._kind!r}, has_credential={self._credential is not None})"

    def build_request(
        self,
        operation_id: str,
        *,
        path_params: Optional[Mapping[str, Any]] = None,
        query: Optional[Mapping[str, Any]] = None,
        body: Any = None,
        idempotency_key: Optional[str] = None,
    ) -> ApiRequest:
        """Build the request of one operation from the document: path parameters filled and percent-encoded, required parameters checked, headers set."""
        entry = self._ops.get(operation_id)
        if entry is None:
            raise SdkError("E_UNKNOWN_OPERATION")
        operation = entry["operation"]
        path, supplied, query_pairs = entry["path"], dict(path_params or {}), []
        headers: list[tuple[str, str]] = []
        for param in resolve_parameters(self._doc, operation.get("parameters") or []):
            name, where = param["name"], param["in"]
            if where == "path":
                if name not in supplied:
                    raise SdkError("E_MISSING_PARAMETER", name)
                path = path.replace("{" + name + "}", quote(str(supplied[name]), safe=""))
            elif where == "query":
                if name in (query or {}):
                    query_pairs.append((name, str(query[name])))
                elif param.get("required"):
                    raise SdkError("E_MISSING_PARAMETER", name)
            elif where == "header" and param.get("required"):
                if not idempotency_key:
                    raise SdkError("E_MISSING_PARAMETER", name)
                headers.append((name.lower(), idempotency_key))
        if self._credential:
            headers.append(("x-api-key", self._credential) if self._kind == "api_key" else ("authorization", "Bearer " + self._credential))
        data = None
        if operation.get("requestBody"):
            if body is None:
                raise SdkError("E_MISSING_BODY")
            data = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
            headers.append(("content-type", "application/json"))
        return ApiRequest(entry["method"], path, tuple(sorted(query_pairs)), tuple(sorted(headers)), data)

    def call(self, operation_id: str, **kwargs: Any) -> Any:
        """Send one operation and return the parsed JSON body of a 2xx answer (None for an empty body). A non-2xx answer raises `ApiError`."""
        response = self._transport.send(self.build_request(operation_id, **kwargs))
        try:
            parsed = json.loads(response.body.decode("utf-8")) if response.body else None
        except ValueError:
            parsed = None
        if not 200 <= response.status < 300:
            raise ApiError(response.status, parsed if isinstance(parsed, dict) else None)
        return parsed

    def list_profiles(self) -> list[dict[str, Any]]:
        """`GET /v1/profiles`."""
        return list(self.call("listProfiles")["profiles"])

    def import_profile(self, profile: str, payload: Any, *, requested_stages: Sequence[str], idempotency_key: str, mode: str = "strict") -> Outcome:
        """`POST /v1/imports/{profile}`: an abstention comes back as a result, not as an error."""
        body = {"profile": profile, "payload": payload, "requested_stages": sorted(requested_stages), "mode": mode}
        parsed = self.call("importProfile", path_params={"profile": profile}, body=body, idempotency_key=idempotency_key)
        return Outcome("result" if isinstance(parsed, dict) and "report" in parsed else "abstention", parsed)

    def get_export(self, run_id: str, target: str, *, level: int = 1, attestation_id: Optional[str] = None) -> Outcome:
        """`GET /v1/runs/{id}/exports/{target}`; level 2 and `mme` need an attestation id (checked here, and again by the server)."""
        if (level == 2 or target == "mme") and not attestation_id:
            raise SdkError("E_ATTESTATION_NEEDED")
        query: dict[str, Any] = {"level": level}
        if attestation_id:
            query["attestation_id"] = attestation_id
        return Outcome("export", self.call("getExport", path_params={"id": run_id, "target": target}, query=query))


def poll_until(fetch: Callable[[], Any], done: Callable[[Any], bool], *, attempts: int, delay_seconds: float, sleep: Callable[[float], None]) -> Any:
    """Call `fetch` until `done(result)`; `sleep` is injected. Raises `SdkError("E_POLL_EXHAUSTED")` after `attempts` calls."""
    for index in range(attempts):
        result = fetch()
        if done(result):
            return result
        if index + 1 < attempts:
            sleep(delay_seconds)
    raise SdkError("E_POLL_EXHAUSTED")


def validate_import_locally(profile: str, payload: Any, *, build: Optional[str] = None) -> dict[str, Any]:
    """Validate a file on the user's side with the same library the server uses (`genoarch_interop`), without sending it. Returns `{profile, ok, codes}`."""
    if profile == "phenopacket-v2":
        result = import_phenopacket(payload, case_id="case_localcheck", created_year=2026, mode="report")
        codes = sorted({str(f.code) for f in (result.findings or [])})
        refused = result.refusal is not None or any(f.severity == "refusal" for f in (result.findings or []))
        return {"profile": profile, "ok": not refused, "codes": codes}
    if profile == "vcf":
        vcf = read_vcf(payload, build=build)
        return {"profile": profile, "ok": vcf.ok, "codes": [] if vcf.code is None else [vcf.code]}
    if profile == "ped":
        ped = read_ped(payload)
        return {"profile": profile, "ok": ped.ok, "codes": [] if ped.code is None else [ped.code]}
    raise SdkError("E_PROFILE_NOT_LOCAL")


__all__ = [
    "ApiError",
    "ApiRequest",
    "ApiResponse",
    "Client",
    "NetworkRefused",
    "Outcome",
    "RefusingTransport",
    "SdkError",
    "Transport",
    "check_server_version",
    "major",
    "poll_until",
    "validate_import_locally",
]
