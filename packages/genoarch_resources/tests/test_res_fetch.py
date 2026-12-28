"""Tests for the fetch layer: the network switch, status handling and ``HttpFetcher`` against ``httpx.MockTransport`` (no network)."""

from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional

import httpx
import pytest
from genoarch_resources import (
    FetchResponse,
    HttpFetcher,
    NetworkRefusedError,
    RangeNotSatisfiableError,
    TransientFetchError,
    network_allowed,
    require_network_allowed,
)
from genoarch_resources.errors import FetchError, ResourcesError
from genoarch_resources.fetch import ENV_ALLOW_NETWORK, USER_AGENT, interpret, safe_url
from hypothesis import given, settings
from hypothesis import strategies as st

URL = "https://example.org/files/data.bin"
CREDENTIAL_URL = "https://" + "user:pw" + "@" + "example.org"  # a URL with embedded credentials, built from fragments
DATA = b"0123456789"


def served(handler: Callable[[httpx.Request], httpx.Response]) -> HttpFetcher:
    """An ``HttpFetcher`` whose requests go to ``handler`` and never leave the process."""
    return HttpFetcher(transport=httpx.MockTransport(handler))


def body_of(response: FetchResponse) -> bytes:
    return b"".join(response.chunks)


def range_aware(request: httpx.Request) -> httpx.Response:
    """A server that serves DATA and honours ``Range: bytes=N-``."""
    wanted = request.headers.get("range")
    if wanted:
        start = int(wanted.split("=")[1].rstrip("-"))
        if start >= len(DATA):
            return httpx.Response(416)
        piece = DATA[start:]
        headers = {"Content-Range": f"bytes {start}-{len(DATA) - 1}/{len(DATA)}", "Content-Length": str(len(piece))}
        return httpx.Response(206, headers=headers, stream=httpx.ByteStream(piece))
    return httpx.Response(200, headers={"Content-Length": str(len(DATA))}, stream=httpx.ByteStream(DATA))


# the network switch


@pytest.mark.parametrize("value", ["0", "true", "True", "yes", "on", " 1", "1 ", "01", "", "2", "-1", "1.0"])
def test_network_is_off_for_every_value_but_exactly_one(value: str) -> None:
    assert network_allowed({ENV_ALLOW_NETWORK: value}) is False


def test_network_is_on_only_for_exactly_one() -> None:
    assert network_allowed({ENV_ALLOW_NETWORK: "1"}) is True


def test_network_is_off_when_the_variable_is_missing() -> None:
    assert network_allowed({}) is False


def test_network_switch_reads_the_process_environment_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    assert network_allowed() is False
    monkeypatch.setenv(ENV_ALLOW_NETWORK, "1")
    assert network_allowed() is True
    monkeypatch.setenv(ENV_ALLOW_NETWORK, "yes")
    assert network_allowed() is False


def test_require_network_allowed_refuses_and_says_how_to_switch_it_on() -> None:
    with pytest.raises(NetworkRefusedError, match="GENOARCH_ALLOW_NETWORK=1") as info:
        require_network_allowed({})
    assert "no request was made" in str(info.value)


def test_require_network_allowed_passes_when_on() -> None:
    require_network_allowed({ENV_ALLOW_NETWORK: "1"})


@given(st.text(max_size=12).filter(lambda value: value != "1"))
@settings(max_examples=60, deadline=None)
def test_property_no_value_but_one_switches_the_network_on(value: str) -> None:
    assert network_allowed({ENV_ALLOW_NETWORK: value}) is False


# safe_url


def test_safe_url_drops_query_fragment_and_credentials() -> None:
    assert safe_url(CREDENTIAL_URL + "/a/b.bin?token=SYNTHETIC_SECRET#frag") == "https://example.org/a/b.bin"


def test_safe_url_keeps_scheme_host_and_path() -> None:
    assert safe_url("http://example.org/a/b") == "http://example.org/a/b"


# interpret: status codes and headers


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504, 599])
def test_interpret_treats_throttling_and_server_errors_as_transient(status: int) -> None:
    with pytest.raises(TransientFetchError, match=str(status)):
        interpret(status, {}, 0, URL)


def test_interpret_maps_416_to_range_not_satisfiable() -> None:
    with pytest.raises(RangeNotSatisfiableError, match="416"):
        interpret(416, {}, 7, URL)


@pytest.mark.parametrize("status", [301, 304, 400, 401, 403, 404, 410, 451])
def test_interpret_other_failures_are_not_transient(status: int) -> None:
    with pytest.raises(FetchError) as info:
        interpret(status, {}, 0, URL)
    assert not isinstance(info.value, TransientFetchError)
    assert str(status) in str(info.value)


def test_interpret_200_reads_content_length() -> None:
    assert interpret(200, {"content-length": "10"}, 0, URL) == (0, 10)


def test_interpret_200_without_a_usable_length_has_no_total() -> None:
    assert interpret(200, {}, 0, URL) == (0, None)
    assert interpret(200, {"content-length": "abc"}, 0, URL) == (0, None)
    assert interpret(200, {"content-length": "-4"}, 0, URL) == (0, None)


def test_interpret_200_to_a_range_request_starts_at_zero() -> None:
    assert interpret(200, {"content-length": "10"}, 6, URL) == (0, 10)


def test_interpret_206_reads_start_and_total() -> None:
    assert interpret(206, {"content-range": "bytes 6-9/10"}, 6, URL) == (6, 10)


def test_interpret_206_with_unknown_total() -> None:
    assert interpret(206, {"content-range": "bytes 6-9/*"}, 6, URL) == (6, None)


@pytest.mark.parametrize("header", ["", "bytes */10", "bytes 6-/10", "items 6-9/10", "bytes 6-9", "garbage"])
def test_interpret_206_needs_a_usable_content_range(header: str) -> None:
    with pytest.raises(FetchError, match="Content-Range"):
        interpret(206, {"content-range": header}, 6, URL)


@pytest.mark.parametrize("encoding", ["gzip", "br", "deflate", "GZIP", " gzip "])
def test_interpret_refuses_encoded_bodies(encoding: str) -> None:
    with pytest.raises(FetchError, match="Content-Encoding"):
        interpret(200, {"content-encoding": encoding}, 0, URL)


@pytest.mark.parametrize("encoding", ["identity", "Identity", "", " identity "])
def test_interpret_accepts_identity_encoding(encoding: str) -> None:
    assert interpret(200, {"content-encoding": encoding}, 0, URL) == (0, None)


def test_interpret_messages_leave_out_the_query_string() -> None:
    with pytest.raises(FetchError) as info:
        interpret(404, {}, 0, URL + "?sig=SYNTHETIC_SECRET")
    assert "SYNTHETIC_SECRET" not in str(info.value)
    assert "example.org/files/data.bin" in str(info.value)


@given(
    st.integers(min_value=100, max_value=599),
    st.dictionaries(st.sampled_from(["content-length", "content-range", "content-encoding"]), st.text(max_size=20), max_size=3),
    st.integers(min_value=0, max_value=50),
)
@settings(max_examples=150, deadline=None)
def test_property_interpret_returns_a_start_or_raises_a_package_error(status: int, headers: Dict[str, str], offset: int) -> None:
    try:
        start, total = interpret(status, headers, offset, URL)
    except ResourcesError:
        return
    assert start >= 0
    assert total is None or total >= 0


# HttpFetcher: refusal


def test_default_fetcher_refuses_without_the_switch() -> None:
    with pytest.raises(NetworkRefusedError):
        HttpFetcher()(URL)


@pytest.mark.parametrize("value", ["0", "true", "yes", ""])
def test_fetcher_with_a_wrong_switch_value_refuses(value: str) -> None:
    with pytest.raises(NetworkRefusedError):
        HttpFetcher(environ={ENV_ALLOW_NETWORK: value})(URL)


def test_fetcher_reads_the_switch_from_the_process_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_ALLOW_NETWORK, "no")
    with pytest.raises(NetworkRefusedError):
        HttpFetcher()(URL)


def test_switch_on_without_a_transport_reaches_the_socket_layer_where_the_test_guard_stops_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """Proof that the switch is the only gate: with it on, the attempt goes as far as opening a socket, and the guard refuses."""
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(AssertionError, match="network connection"):
        HttpFetcher(environ={ENV_ALLOW_NETWORK: "1"})(URL)


def test_a_test_transport_needs_no_switch() -> None:
    assert body_of(served(range_aware)(URL)) == DATA


# HttpFetcher: input checks


@pytest.mark.parametrize(
    "url",
    ["ftp://example.org/x", "file:///etc/hosts", "example.org/x", "https:///x", "", CREDENTIAL_URL, "https://example.org/a b"],
)
def test_fetcher_refuses_urls_that_are_not_plain_http(url: str) -> None:
    with pytest.raises(ValueError):
        served(range_aware)(url)


def test_fetcher_refuses_a_negative_offset() -> None:
    with pytest.raises(ValueError, match="negative"):
        served(range_aware)(URL, -1)


# HttpFetcher: what is sent


def capture(requests: List[httpx.Request]) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return range_aware(request)

    return handler


def test_request_is_a_plain_get_with_a_generic_user_agent() -> None:
    seen: List[httpx.Request] = []
    body_of(served(capture(seen))(URL))
    (request,) = seen
    assert request.method == "GET"
    assert request.headers["user-agent"] == USER_AGENT == "genoarch-resources/0.1.0"
    assert request.headers["accept-encoding"] == "identity"


def test_request_carries_no_credentials_or_cookies() -> None:
    seen: List[httpx.Request] = []
    body_of(served(capture(seen))(URL))
    names = {name.lower() for name in seen[0].headers.keys()}
    assert not names & {"authorization", "cookie", "proxy-authorization", "x-api-key", "from", "referer"}


def test_a_custom_user_agent_is_sent_as_given() -> None:
    seen: List[httpx.Request] = []
    fetcher = HttpFetcher(transport=httpx.MockTransport(capture(seen)), user_agent="genoarch-test/9")
    body_of(fetcher(URL))
    assert seen[0].headers["user-agent"] == "genoarch-test/9"


def test_no_range_header_at_offset_zero_and_a_range_header_when_resuming() -> None:
    seen: List[httpx.Request] = []
    fetcher = served(capture(seen))
    body_of(fetcher(URL))
    body_of(fetcher(URL, 4))
    assert "range" not in seen[0].headers
    assert seen[1].headers["range"] == "bytes=4-"


def test_the_query_string_is_sent_to_the_server_unchanged() -> None:
    seen: List[httpx.Request] = []
    body_of(served(capture(seen))(URL + "?v=2"))
    assert seen[0].url.query == b"v=2"


def test_cookies_set_by_one_response_are_not_sent_on_the_next_call() -> None:
    seen: List[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        response = range_aware(request)
        response.headers["Set-Cookie"] = "session=SYNTHETIC_VALUE; Path=/"
        return response

    fetcher = served(handler)
    body_of(fetcher(URL))
    body_of(fetcher(URL))
    assert all("cookie" not in request.headers for request in seen)


# HttpFetcher: what is understood


def test_full_response_gives_start_zero_total_and_bytes() -> None:
    response = served(range_aware)(URL)
    assert (response.start, response.total_size) == (0, len(DATA))
    assert body_of(response) == DATA


def test_partial_response_gives_the_offset_and_the_rest_of_the_bytes() -> None:
    response = served(range_aware)(URL, 6)
    assert (response.start, response.total_size) == (6, len(DATA))
    assert body_of(response) == DATA[6:]


def test_a_server_that_ignores_the_range_gives_start_zero() -> None:
    def ignoring(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Length": str(len(DATA))}, stream=httpx.ByteStream(DATA))

    response = served(ignoring)(URL, 6)
    assert response.start == 0
    assert body_of(response) == DATA


def test_416_raises_range_not_satisfiable() -> None:
    with pytest.raises(RangeNotSatisfiableError):
        served(range_aware)(URL, 99)


@pytest.mark.parametrize("status", [429, 500, 503])
def test_server_trouble_raises_a_transient_error(status: int) -> None:
    with pytest.raises(TransientFetchError):
        served(lambda request: httpx.Response(status))(URL)


@pytest.mark.parametrize("status", [401, 403, 404])
def test_refusals_raise_a_plain_fetch_error_that_leaves_out_the_query(status: int) -> None:
    with pytest.raises(FetchError) as info:
        served(lambda request: httpx.Response(status))(URL + "?sig=SYNTHETIC_SECRET")
    assert not isinstance(info.value, TransientFetchError)
    assert "SYNTHETIC_SECRET" not in str(info.value)


def test_an_encoded_body_is_refused() -> None:
    with pytest.raises(FetchError, match="Content-Encoding"):
        served(lambda request: httpx.Response(200, headers={"Content-Encoding": "gzip"}, stream=httpx.ByteStream(b"x")))(URL)


def test_redirects_are_followed_and_the_final_body_is_returned() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(302, headers={"Location": "https://example.org/new"})
        return range_aware(request)

    assert body_of(served(handler)("https://example.org/old")) == DATA


def test_a_body_given_as_plain_content_is_still_delivered() -> None:
    """MockTransport responses built with ``content=`` are already consumed; the fetcher must still hand over their bytes."""
    response = served(lambda request: httpx.Response(200, content=DATA))(URL)
    assert body_of(response) == DATA


def test_an_empty_body_gives_no_chunks() -> None:
    response = served(lambda request: httpx.Response(200, headers={"Content-Length": "0"}, stream=httpx.ByteStream(b"")))(URL)
    assert response.total_size == 0
    assert body_of(response) == b""


# HttpFetcher: transport failures


def test_a_connection_error_becomes_a_transient_error_without_the_url_query() -> None:
    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("simulated", request=request)

    with pytest.raises(TransientFetchError, match="ConnectError") as info:
        served(broken)(URL + "?sig=SYNTHETIC_SECRET")
    assert "SYNTHETIC_SECRET" not in str(info.value)


def test_a_timeout_becomes_a_transient_error() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("simulated", request=request)

    with pytest.raises(TransientFetchError, match="ReadTimeout"):
        served(slow)(URL)


class BreakingStream(httpx.SyncByteStream):
    """A SYNTHETIC response body that delivers some bytes, then fails like a dropped connection."""

    def __init__(self, first: bytes) -> None:
        self.first = first
        self.closed = False

    def __iter__(self) -> Iterator[bytes]:
        yield self.first
        raise httpx.ReadError("simulated drop")

    def close(self) -> None:
        self.closed = True


def test_a_break_in_the_body_surfaces_as_a_transient_error_after_the_first_bytes() -> None:
    stream = BreakingStream(DATA[:4])
    response = served(lambda request: httpx.Response(200, headers={"Content-Length": str(len(DATA))}, stream=stream))(URL)
    iterator = iter(response.chunks)
    assert next(iterator) == DATA[:4]
    with pytest.raises(TransientFetchError, match="ReadError"):
        next(iterator)
    assert stream.closed


def test_the_response_is_closed_when_the_body_is_read_to_the_end() -> None:
    class Watched(httpx.SyncByteStream):
        closed = False

        def __iter__(self) -> Iterator[bytes]:
            yield DATA

        def close(self) -> None:
            Watched.closed = True

    body_of(served(lambda request: httpx.Response(200, stream=Watched()))(URL))
    assert Watched.closed


def test_the_close_callback_releases_an_unread_response_and_can_be_called_twice() -> None:
    stream = BreakingStream(DATA)
    response = served(lambda request: httpx.Response(200, stream=stream))(URL)
    assert response.close is not None
    response.close()
    response.close()
    assert stream.closed


# FetchResponse


def test_fetch_response_defaults_and_is_frozen() -> None:
    response = FetchResponse(chunks=[b"a"])
    assert (response.start, response.total_size, response.close) == (0, None, None)
    with pytest.raises(AttributeError):
        response.start = 3  # type: ignore[misc]


def test_a_netrc_entry_does_not_become_an_authorization_header(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """With ``trust_env`` on, a login stored in a netrc file for the host must still not be sent (SYNTHETIC entry)."""
    netrc = tmp_path / "netrc"
    netrc.write_text("machine example.org login SYNTHETIC_USER password SYNTHETIC_PASS\n", encoding="utf-8")
    monkeypatch.setenv("NETRC", str(netrc))
    seen: List[httpx.Request] = []
    body_of(served(capture(seen))(URL))
    assert "authorization" not in seen[0].headers


def fixed(status: int, headers: Optional[Dict[str, str]] = None) -> Callable[[httpx.Request], httpx.Response]:
    return lambda request: httpx.Response(status, headers=headers or {})


def test_a_206_without_content_range_is_refused() -> None:
    with pytest.raises(FetchError, match="Content-Range"):
        served(fixed(206))(URL, 3)
