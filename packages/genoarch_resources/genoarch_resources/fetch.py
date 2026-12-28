"""Fetchers: the only code in this package that can touch the network, and it refuses by default.

A fetcher is any callable ``fetcher(url, offset=0) -> FetchResponse``. The cache client takes one as an argument, so tests
and offline use inject their own and never reach a network. ``HttpFetcher`` is the stock implementation on ``httpx``:

* it raises ``NetworkRefusedError`` unless the environment variable ``GENOARCH_ALLOW_NETWORK`` is exactly ``1`` (a test
  transport passed to the constructor is exempt, because it cannot leave the process);
* it sends GET only, with a generic User-Agent, no credentials, no cookie jar kept between calls and ``Accept-Encoding:
  identity`` so that the bytes received are the bytes of the file;
* it asks for a byte range to resume a partial file and accepts a plain 200 if the server ignores the range.

The HTTP behaviour of ``HttpFetcher`` is implemented from the HTTP standard and exercised only against ``httpx.MockTransport``;
it has not been run against a live server (UNVERIFIED).
"""

import os
import re
from contextlib import ExitStack
from dataclasses import dataclass
from typing import Callable, Iterable, Iterator, Mapping, Optional, Protocol, Tuple
from urllib.parse import urlsplit

from .errors import FetchError, NetworkRefusedError, RangeNotSatisfiableError, TransientFetchError
from .models import check_url

ENV_ALLOW_NETWORK = "GENOARCH_ALLOW_NETWORK"
USER_AGENT = "genoarch-resources/0.1.0"
_CONTENT_RANGE = re.compile(r"^bytes (\d+)-(\d+)/(\d+|\*)$")


@dataclass(frozen=True)
class FetchResponse:
    """The body of a fetch: ``chunks`` begin at byte ``start`` of the file; ``total_size`` is the full size when the server said so."""

    chunks: Iterable[bytes]
    start: int = 0
    total_size: Optional[int] = None
    close: Optional[Callable[[], None]] = None


class Fetcher(Protocol):
    """Anything callable as ``fetcher(url, offset)`` that returns a ``FetchResponse``."""

    def __call__(self, url: str, offset: int = 0) -> FetchResponse:  # pragma: no cover - protocol
        ...


def network_allowed(environ: Optional[Mapping[str, str]] = None) -> bool:
    """True only when ``GENOARCH_ALLOW_NETWORK`` is exactly ``1``."""
    env = os.environ if environ is None else environ
    return env.get(ENV_ALLOW_NETWORK) == "1"


def require_network_allowed(environ: Optional[Mapping[str, str]] = None) -> None:
    """Raise ``NetworkRefusedError`` unless network use has been switched on."""
    if not network_allowed(environ):
        raise NetworkRefusedError(f"network access is off; set {ENV_ALLOW_NETWORK}=1 to allow downloads (no request was made)")


def safe_url(url: str) -> str:
    """The URL without query string or fragment, for messages: signed links keep their secrets there."""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.hostname or ''}{parts.path}"


def interpret(status: int, headers: Mapping[str, str], offset: int, url: str) -> Tuple[int, Optional[int]]:
    """Turn an HTTP status and headers into ``(start, total_size)`` or raise the right error. ``headers`` keys are lower-case."""
    where = safe_url(url)
    if status in (429,) or 500 <= status <= 599:
        raise TransientFetchError(f"HTTP {status} from {where}; try again later")
    if status == 416:
        raise RangeNotSatisfiableError(f"HTTP 416 from {where} for offset {offset}")
    if status not in (200, 206):
        raise FetchError(f"HTTP {status} from {where}")
    encoding = headers.get("content-encoding", "identity").strip().lower()
    if encoding not in ("", "identity"):
        raise FetchError(f"{where} sent Content-Encoding {encoding}; the bytes would not be those of the file")
    if status == 206:
        match = _CONTENT_RANGE.match(headers.get("content-range", "").strip())
        if match is None:
            raise FetchError(f"HTTP 206 from {where} without a usable Content-Range header")
        total = None if match.group(3) == "*" else int(match.group(3))
        return int(match.group(1)), total
    length = headers.get("content-length", "").strip()
    return 0, int(length) if length.isdigit() else None


class HttpFetcher:
    """Fetch over HTTP(S) with ``httpx``. Refuses unless ``GENOARCH_ALLOW_NETWORK=1`` or a test transport is injected."""

    def __init__(
        self,
        *,
        transport: object = None,
        timeout: float = 30.0,
        user_agent: str = USER_AGENT,
        environ: Optional[Mapping[str, str]] = None,
    ) -> None:
        self._transport = transport
        self._timeout = timeout
        self._user_agent = user_agent
        self._environ = environ

    def __call__(self, url: str, offset: int = 0) -> FetchResponse:
        check_url(url)
        if offset < 0:
            raise ValueError("offset must not be negative")
        if self._transport is None:
            require_network_allowed(self._environ)
        import httpx  # imported late: the package imports without httpx until a download is attempted

        headers = {"User-Agent": self._user_agent, "Accept-Encoding": "identity"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        stack = ExitStack()
        try:
            client = stack.enter_context(httpx.Client(transport=self._transport, timeout=self._timeout, follow_redirects=True, trust_env=True))  # type: ignore[arg-type]
            response = stack.enter_context(client.stream("GET", url, headers=headers))
            start, total = interpret(response.status_code, {k.lower(): v for k, v in response.headers.items()}, offset, url)
        except httpx.TransportError as exc:
            stack.close()
            raise TransientFetchError(f"transport error while contacting {safe_url(url)}: {type(exc).__name__}") from None
        except BaseException:
            stack.close()
            raise

        def chunks() -> Iterator[bytes]:
            try:
                try:
                    for piece in response.iter_raw():
                        if piece:
                            yield piece
                except httpx.StreamConsumed:  # a body that the transport had already read in full (test transports)
                    if response.content:
                        yield response.content
                except httpx.TransportError as exc:
                    raise TransientFetchError(f"transfer from {safe_url(url)} broke off: {type(exc).__name__}") from None
            finally:
                stack.close()

        return FetchResponse(chunks=chunks(), start=start, total_size=total, close=stack.close)
