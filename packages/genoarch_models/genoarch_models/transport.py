"""Transports: how a prepared request would leave this package, and the guard that stops it.

This package contains no network code (no socket, HTTP client or URL), and no endpoint is recorded because no plan file gives one that the platform may
call (UNVERIFIED). A request is therefore a provider-neutral `TransportRequest` with a symbolic route name, and what carries it is injected:

* `GuardedTransport` is the default. It refuses with `NetworkDisabledError` unless the environment variable `GENOARCH_ALLOW_NETWORK` is exactly `1`
  (the same switch as IMP03's fetcher and the IMP04 connectors), and even then it only forwards to an inner transport that someone injected. With none,
  it raises `NoLiveTransportError`. Nothing in this repository injects a live one.
* `ReplayTransport` serves recorded SYNTHETIC fixtures from memory. It cannot leave the process, so it needs no switch. It records each call without the
  payload and without any credential (only the payload's hash, the credential kind and whether the credential agreed to authorise).

A credential is applied by the transport at send time through `CredentialSource.authorise`; it is never part of a `TransportRequest`'s data.
"""
from __future__ import annotations

import copy
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Protocol, Tuple, runtime_checkable

from genoarch_schema.canonical import sha256_hex

from .credentials import CredentialSource
from .errors import NetworkDisabledError, NoLiveTransportError, ReplayMissError, TransportError
from .vocab import CredentialKind

ENV_ALLOW_NETWORK = "GENOARCH_ALLOW_NETWORK"
FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"
_FIXTURE_NAME = re.compile(r"^[a-z][a-z0-9_]{1,47}\.synthetic\.json$")


def network_allowed(environ: Optional[Mapping[str, str]] = None) -> bool:
    """True only when `GENOARCH_ALLOW_NETWORK` is exactly `1`."""
    env = os.environ if environ is None else environ
    return env.get(ENV_ALLOW_NETWORK) == "1"


def require_network_allowed(environ: Optional[Mapping[str, str]] = None) -> None:
    """Raise `NetworkDisabledError` unless network use has been switched on."""
    if not network_allowed(environ):
        raise NetworkDisabledError(f"network access is off; set {ENV_ALLOW_NETWORK}=1 to allow it (no request was made)")


@dataclass(frozen=True)
class TransportRequest:
    """What a transport is asked to send. The credential is a source object that writes itself into headers at send time, never a value."""

    model_id: str
    route: str
    payload: Mapping[str, Any]
    credential: CredentialSource
    model_revision: str

    def __repr__(self) -> str:
        return f"TransportRequest(model_id={self.model_id!r}, route={self.route!r}, model_revision={self.model_revision!r}, credential=<source>)"


@dataclass(frozen=True)
class TransportResponse:
    status: int
    body: Mapping[str, Any]

    def __repr__(self) -> str:
        return f"TransportResponse(status={self.status!r}, body=<{len(self.body)} keys>)"


@runtime_checkable
class Transport(Protocol):
    """Anything that can send a `TransportRequest`. `in_process` is true only for transports that cannot leave the process; `synthetic` marks fixtures."""

    in_process: bool
    synthetic: bool

    def send(self, request: TransportRequest) -> TransportResponse: ...


class GuardedTransport:
    """Refuses unless network use is switched on, then forwards to an injected inner transport; with none injected it raises `NoLiveTransportError`."""

    in_process = False
    synthetic = False

    def __init__(self, inner: Optional[Transport] = None, *, environ: Optional[Mapping[str, str]] = None) -> None:
        self._inner = inner
        self._environ = environ

    def send(self, request: TransportRequest) -> TransportResponse:
        require_network_allowed(self._environ)
        if self._inner is None:
            raise NoLiveTransportError("network use is allowed, but no transport was injected; this package contains no network code")
        return self._inner.send(request)

    def __repr__(self) -> str:
        return f"GuardedTransport(inner={'set' if self._inner is not None else 'none'})"


@dataclass(frozen=True)
class RecordedCall:
    """One call seen by a replay transport: no payload, no credential, only what a log line may hold."""

    model_id: str
    route: str
    payload_sha256: str
    credential_kind: str
    provider: Optional[str]
    authorised: bool


def load_fixture(file_name: str) -> Dict[str, Any]:
    """Read a packaged SYNTHETIC fixture. The name must be of the form `<name>.synthetic.json` and the file must say `"synthetic": true`."""
    if not _FIXTURE_NAME.match(file_name):
        raise TransportError("a fixture file name must look like <name>.synthetic.json")
    path = FIXTURE_DIR / file_name
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        raise TransportError("the fixture file could not be read") from None
    except json.JSONDecodeError:
        raise TransportError("the fixture file is not valid JSON") from None
    if not isinstance(data, dict) or data.get("synthetic") is not True:
        raise TransportError("a fixture must carry the flag synthetic: true")
    return data


class ReplayTransport:
    """Serves recorded responses by route name. It never contacts anything, and it keeps no payload and no credential."""

    in_process = True
    synthetic = True

    def __init__(self, routes: Mapping[str, Mapping[str, Any]]) -> None:
        self._routes: Dict[str, Tuple[int, Dict[str, Any]]] = {}
        for route, item in routes.items():
            status = int(item.get("status", 200))
            body = item.get("body")
            if not isinstance(body, dict):
                raise TransportError("a recorded response needs a body object")
            self._routes[route] = (status, copy.deepcopy(body))
        self._calls: List[RecordedCall] = []

    @classmethod
    def from_fixture(cls, file_name: str) -> "ReplayTransport":
        data = load_fixture(file_name)
        routes = data.get("routes")
        if not isinstance(routes, dict):
            raise TransportError("a fixture needs a routes object")
        return cls(routes)

    @property
    def calls(self) -> Tuple[RecordedCall, ...]:
        return tuple(self._calls)

    def send(self, request: TransportRequest) -> TransportResponse:
        recorded = self._routes.get(request.route)
        if recorded is None:
            raise ReplayMissError("no recorded response for this route")
        kind = request.credential.kind
        authorised = False
        if kind != CredentialKind.NONE:
            request.credential.authorise({})  # exercises the credential (a revoked key raises CredentialError); the header is thrown away
            authorised = True
        self._calls.append(
            RecordedCall(
                model_id=request.model_id,
                route=request.route,
                payload_sha256="sha256:" + sha256_hex(dict(request.payload)),
                credential_kind=kind.value,
                provider=request.credential.provider,
                authorised=authorised,
            )
        )
        status, body = recorded
        return TransportResponse(status=status, body=copy.deepcopy(body))

    def __repr__(self) -> str:
        return f"ReplayTransport(routes={sorted(self._routes)!r}, calls={len(self._calls)})"
