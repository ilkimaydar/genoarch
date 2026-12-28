"""Transports: the only code in this package that can reach a network.

`ReplayTransport` serves stored fixtures and never falls back to the network. `LiveTransport` is the one real transport:
it refuses to run unless GENOARCH_ALLOW_NETWORK=1, sends a generic User-Agent, paces each host, backs off on 429 and
5xx and honours Retry-After. `RecordingTransport` wraps a live transport and turns exchanges into fixture files; the
refresh script is its only caller. Clocks, sleeping, jitter, the environment and the URL opener are all injected, so every
rule is tested with a fake clock and no socket.
"""

from __future__ import annotations

import email.utils
import http.client
import math
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Collection, Iterable, Mapping, Protocol

from .errors import (
    EgressRefusedError,
    FixtureFormatError,
    FixtureMissingError,
    NetworkDisabledError,
    RequestBudgetExceededError,
    TransportError,
)
from .fixtures_io import RECORDED, Fixture, apply_redactions, load_directory, safe_headers, write_fixture
from .hosts import DEFAULT_INTERVAL_S, ENV_ALLOW_NETWORK, HOST_INTERVALS_S, USER_AGENT
from .wire import Request, Response, build_url, request_key

Clock = Callable[[], float]
Sleep = Callable[[float], None]
Opener = Callable[[urllib.request.Request, float], Any]

DEFAULT_MAX_BODY_BYTES = 20 * 1024 * 1024


class Transport(Protocol):
    """Anything that turns a Request into a Response. Adapters depend on this protocol only."""

    def send(self, request: Request) -> Response:  # pragma: no cover - protocol
        """Send one request and return the response (status, headers, body bytes)."""
        ...


# ----- replay ---------------------------------------------------------------------------------------------------


class ReplayTransport:
    """Serves stored fixtures by request key. A request with no fixture raises FixtureMissingError; there is no network fallback."""

    def __init__(self, fixtures: Iterable[Fixture]) -> None:
        self._by_key: dict[str, Fixture] = {}
        for fixture in fixtures:
            if fixture.key in self._by_key:
                raise FixtureFormatError(f"{fixture.fixture_id}: same request key as {self._by_key[fixture.key].fixture_id}")
            self._by_key[fixture.key] = fixture
        self.served: list[str] = []

    @classmethod
    def from_directory(cls, root: Path) -> ReplayTransport:
        """Load every fixture file under `root`."""
        return cls(load_directory(root))

    def __len__(self) -> int:
        return len(self._by_key)

    def send(self, request: Request) -> Response:
        """Return the stored response for this request, with `origin` marking it as a replay."""
        key = request_key(request)
        fixture = self._by_key.get(key)
        if fixture is None:
            raise FixtureMissingError(f"no fixture for {request.method} {request.url} ({key})")
        self.served.append(key)
        return fixture.replay_response()


# ----- live -----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class TransportEvent:
    """Allow-listed telemetry for one attempt (SF2 section 4.6): no parameters, no body, no exception text."""

    resource_id: str
    attempt: int
    duration_ms: int
    http_class: str
    error_class: str = ""


def http_class(status: int | None) -> str:
    """'2xx', '3xx', '4xx', '429', '5xx' or 'none'."""
    if status is None:
        return "none"
    if status == 429:
        return "429"
    return f"{status // 100}xx"


def parse_retry_after(value: str | None, *, wall_clock: Callable[[], float] = time.time) -> float | None:
    """Seconds to wait from a Retry-After value (delta-seconds, possibly fractional, or an HTTP date). None if absent or unusable."""
    if value is None or not value.strip():
        return None
    text = value.strip()
    try:
        seconds = float(text)
    except ValueError:
        try:
            when = email.utils.parsedate_to_datetime(text)
        except (TypeError, ValueError, IndexError):
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        seconds = when.timestamp() - wall_clock()
    if not math.isfinite(seconds):
        return None
    return max(0.0, seconds)


def backoff_delay(attempt: int, *, base_s: float = 2.0, factor: float = 2.0, cap_s: float = 60.0, jitter: Callable[[], float] | None = None) -> float:
    """Exponential delay for retry number `attempt` (0 first): 2, 4, 8, 16, 32 s by default, capped, optionally scaled by a jitter factor."""
    delay = min(base_s * (factor**attempt), cap_s)
    return delay * jitter() if jitter is not None else delay


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: a redirect could leave the host allow-list. The 3xx response goes to the caller."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        return None


def _default_opener() -> Opener:
    opener = urllib.request.build_opener(_NoRedirect)

    def open_url(req: urllib.request.Request, timeout: float) -> Any:
        return opener.open(req, timeout=timeout)

    return open_url


class LiveTransport:
    """The one transport that opens connections. Single-threaded: use one instance per worker."""

    def __init__(
        self,
        *,
        user_agent: str = USER_AGENT,
        timeout_s: float = 30.0,
        max_retries: int = 5,
        backoff_base_s: float = 2.0,
        backoff_factor: float = 2.0,
        backoff_cap_s: float = 60.0,
        max_wait_s: float = 120.0,
        jitter: Callable[[], float] | None = None,
        host_intervals_s: Mapping[str, float] | None = None,
        default_interval_s: float = DEFAULT_INTERVAL_S,
        allowed_hosts: Collection[str] | None = None,
        max_requests: int | None = None,
        max_body_bytes: int = DEFAULT_MAX_BODY_BYTES,
        before_send: Callable[[str], None] | None = None,
        on_event: Callable[[TransportEvent], None] | None = None,
        clock: Clock = time.monotonic,
        sleep: Sleep = time.sleep,
        wall_clock: Callable[[], float] = time.time,
        environ: Mapping[str, str] | None = None,
        opener: Opener | None = None,
    ) -> None:
        self._ua = user_agent
        self._timeout = timeout_s
        self._max_retries = max_retries
        self._backoff = (backoff_base_s, backoff_factor, backoff_cap_s)
        self._max_wait = max_wait_s
        self._jitter = jitter
        self._intervals = dict(HOST_INTERVALS_S if host_intervals_s is None else host_intervals_s)
        self._default_interval = default_interval_s
        self._allowed = frozenset(h.lower() for h in (HOST_INTERVALS_S if allowed_hosts is None else allowed_hosts))
        self._max_requests = max_requests
        self._max_body = max_body_bytes
        self._before_send = before_send
        self._on_event = on_event
        self._clock = clock
        self._sleep = sleep
        self._wall_clock = wall_clock
        self._environ = os.environ if environ is None else environ
        self._opener = opener if opener is not None else _default_opener()
        self._next_ok: dict[str, float] = {}
        self.requests_sent = 0

    # -- gate -----------------------------------------------------------------------------------------------------

    def _require_network(self) -> None:
        if self._environ.get(ENV_ALLOW_NETWORK) != "1":
            raise NetworkDisabledError(f"network access is off: set {ENV_ALLOW_NETWORK}=1 to allow live requests")

    def _check(self, request: Request) -> str:
        host = request.host
        if host not in self._allowed:
            raise EgressRefusedError("host is not on this transport's allow-list")
        return host

    # -- pacing ---------------------------------------------------------------------------------------------------

    def _interval(self, host: str) -> float:
        return float(self._intervals.get(host, self._default_interval))

    def _pace(self, host: str) -> None:
        now = self._clock()
        ready = self._next_ok.get(host)
        if ready is not None and now < ready:
            self._sleep(ready - now)
            now = self._clock()
        self._next_ok[host] = now + self._interval(host)

    def _note_rate_headers(self, host: str, response: Response) -> None:
        """If the service says the budget is spent (remaining 0) and gives a reset delay in seconds, wait it out before the next request."""
        remaining = response.header("x-ratelimit-remaining")
        reset = response.header("x-ratelimit-reset")
        if remaining is None or reset is None:
            return
        try:
            left, wait = float(remaining), float(reset)
        except ValueError:
            return
        if left <= 0 and 0 < wait <= self._max_wait:
            self._next_ok[host] = max(self._next_ok.get(host, 0.0), self._clock() + wait)

    # -- one attempt ----------------------------------------------------------------------------------------------

    def _read(self, handle: Any) -> bytes:
        data = handle.read(self._max_body + 1)
        if len(data) > self._max_body:
            raise TransportError("response body exceeds the size limit")
        return data

    def _send_once(self, request: Request) -> Response:
        http_request = urllib.request.Request(build_url(request), data=request.body, method=request.method)
        http_request.add_header("User-Agent", self._ua)
        for name, value in request.headers:
            http_request.add_header(name, value)
        try:
            with self._opener(http_request, self._timeout) as handle:
                status = int(getattr(handle, "status", None) or handle.getcode())
                headers = tuple((k, v) for k, v in handle.headers.items())
                body = self._read(handle)
        except urllib.error.HTTPError as exc:
            status = int(exc.code)
            headers = tuple((k, v) for k, v in exc.headers.items()) if exc.headers is not None else ()
            body = self._read(exc)
            exc.close()
        return Response(status, headers, body, "live")

    def _emit(self, host: str, attempt: int, started: float, status: int | None, error: str = "") -> None:
        if self._on_event is not None:
            self._on_event(TransportEvent(host, attempt, int(round((self._clock() - started) * 1000)), http_class(status), error))

    # -- public ---------------------------------------------------------------------------------------------------

    def send(self, request: Request) -> Response:
        """Send with pacing and retries. Returns the final response, which may still be a 429 or 5xx once retries are spent."""
        self._require_network()
        host = self._check(request)
        attempt = 0
        while True:
            if self._max_requests is not None and self.requests_sent >= self._max_requests:
                raise RequestBudgetExceededError("the request budget for this transport is spent")
            if self._before_send is not None:
                self._before_send(host)
            self._pace(host)
            started = self._clock()
            self.requests_sent += 1
            try:
                response = self._send_once(request)
            except TransportError:
                self._emit(host, attempt, started, None, "TransportError")
                raise
            except (OSError, http.client.HTTPException) as exc:
                self._emit(host, attempt, started, None, type(exc).__name__)
                if attempt >= self._max_retries:
                    raise TransportError(f"{host}: request failed after {attempt + 1} attempt(s): {type(exc).__name__}") from None
                self._sleep(backoff_delay(attempt, base_s=self._backoff[0], factor=self._backoff[1], cap_s=self._backoff[2], jitter=self._jitter))
                attempt += 1
                continue
            self._emit(host, attempt, started, response.status)
            self._note_rate_headers(host, response)
            if response.status != 429 and response.status < 500:
                return response
            if attempt >= self._max_retries:
                return response
            wait = parse_retry_after(response.header("retry-after"), wall_clock=self._wall_clock)
            if wait is None:
                wait = backoff_delay(attempt, base_s=self._backoff[0], factor=self._backoff[1], cap_s=self._backoff[2], jitter=self._jitter)
            if wait > self._max_wait:
                return response
            self._sleep(wait)
            attempt += 1


# ----- recording ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RecordingPlan:
    """What to store for one planned request: ids, a note and the named redactions applied before storing."""

    fixture_id: str
    adapter: str
    file_name: str
    note: str
    redactions: tuple[str, ...] = ()
    plan_sections: tuple[str, ...] = ()


class RecordingTransport:
    """Wraps another transport (normally LiveTransport) and keeps each planned exchange as a RECORDED fixture.

    Only requests named in `plans` (by request key) can be sent. Files are written only when `out_dir` is given, and an
    existing file is replaced only when `overwrite` is true; with `out_dir=None` the fixtures stay in memory.
    """

    def __init__(
        self,
        inner: Transport,
        plans: Mapping[str, RecordingPlan],
        *,
        clock: Callable[[], datetime],
        out_dir: Path | None = None,
        overwrite: bool = False,
    ) -> None:
        self._inner = inner
        self._plans = dict(plans)
        self._clock = clock
        self._out_dir = out_dir
        self._overwrite = overwrite
        self.fixtures: list[Fixture] = []

    def send(self, request: Request) -> Response:
        """Send through the wrapped transport, store the exchange, and return the live response unchanged."""
        plan = self._plans.get(request_key(request))
        if plan is None:
            raise FixtureMissingError("request is not in the recording plan")
        response = self._inner.send(request)
        body = apply_redactions(plan.redactions, response.body) if response.status == 200 else response.body
        stored = Response(response.status, safe_headers(response.headers), body, "live")
        public_request = Request(request.method, request.url, request.params, request.headers, request.body)
        header = {
            "recorded_on": self._clock().astimezone(timezone.utc).date().isoformat(),
            "note": plan.note,
            "redactions": list(plan.redactions),
            "plan_sections": list(plan.plan_sections),
        }
        fixture = Fixture(RECORDED, plan.fixture_id, plan.adapter, public_request, stored, header)
        self.fixtures.append(fixture)
        if self._out_dir is not None:
            write_fixture(self._out_dir / plan.file_name, fixture, overwrite=self._overwrite)
        return response
