"""LiveTransport: the network gate, the host allow-list, pacing, back-off, Retry-After, the request budget and redirects.

Every test uses a fake clock and a scripted opener. No socket is opened (the package conftest fails any test that tries).
"""

from __future__ import annotations

import email.utils
import http.client
import re
import urllib.error
import urllib.request

import pytest
from conn_helpers import ALLOW_NETWORK, FakeTime, ScriptedOpener, header_message, make_live, ok, probe_request
from genoarch_connectors import LiveTransport, default_live_transport
from genoarch_connectors.errors import EgressRefusedError, NetworkDisabledError, RequestBudgetExceededError, TransportError
from genoarch_connectors.hosts import HOST_INTERVALS_S, USER_AGENT
from genoarch_connectors.transports import TransportEvent, _NoRedirect, backoff_delay, http_class, parse_retry_after
from genoarch_connectors.wire import make_request

BUSY = (503, (), b"busy")


# ----- the network gate --------------------------------------------------------------------------------------------


def test_live_transport_refuses_without_the_environment_variable() -> None:
    live, opener, _ = make_live(ok(), environ={})
    with pytest.raises(NetworkDisabledError, match=ALLOW_NETWORK):
        live.send(probe_request())
    assert opener.calls == []
    assert live.requests_sent == 0


@pytest.mark.parametrize("value", ["0", "true", "yes", "", "2", " 1", "1 "])
def test_only_the_exact_value_1_opens_the_gate(value: str) -> None:
    live, opener, _ = make_live(ok(), environ={ALLOW_NETWORK: value})
    with pytest.raises(NetworkDisabledError):
        live.send(probe_request())
    assert opener.calls == []


def test_the_gate_reads_the_process_environment_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    opener = ScriptedOpener(ok())
    live = LiveTransport(opener=opener, clock=FakeTime().clock, sleep=FakeTime().sleep)
    monkeypatch.delenv(ALLOW_NETWORK, raising=False)
    with pytest.raises(NetworkDisabledError):
        live.send(probe_request())
    monkeypatch.setenv(ALLOW_NETWORK, "1")
    assert live.send(probe_request()).status == 200
    assert len(opener.calls) == 1


def test_the_default_live_transport_is_gated_too(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ALLOW_NETWORK, raising=False)
    with pytest.raises(NetworkDisabledError):
        default_live_transport().send(probe_request())


def test_default_live_transport_uses_the_package_gaps_and_allow_list() -> None:
    live = default_live_transport(environ={ALLOW_NETWORK: "1"}, opener=ScriptedOpener())
    assert live._intervals == HOST_INTERVALS_S
    assert live._allowed == frozenset(HOST_INTERVALS_S)


# ----- what is sent --------------------------------------------------------------------------------------------------


def test_live_requests_carry_the_generic_user_agent_and_nothing_that_identifies_anyone() -> None:
    live, opener, _ = make_live(ok())
    live.send(probe_request())
    sent = opener.calls[0]
    headers = {name.lower(): value for name, value in sent.header_items()}
    assert headers["user-agent"] == USER_AGENT == "genoarch-research/0.1"
    assert set(headers) <= {"user-agent", "accept"}
    assert not any("@" in value for value in headers.values())
    assert "@" not in sent.full_url


def test_a_post_sends_its_body_and_content_type() -> None:
    live, opener, _ = make_live(ok())
    request = make_request(
        "POST", "https://rest.ensembl.org/vep/human/region", headers={"content-type": "application/json"}, body=b'{"variants":["1 1 . A G . . ."]}'
    )
    live.send(request)
    sent = opener.calls[0]
    assert sent.get_method() == "POST"
    assert sent.data == b'{"variants":["1 1 . A G . . ."]}'
    assert sent.get_header("Content-type") == "application/json"


def test_the_timeout_is_passed_to_the_opener() -> None:
    live, opener, _ = make_live(ok(), ok(), timeout_s=7.5)
    live.send(probe_request())
    assert opener.timeouts == [7.5]


def test_a_secret_parameter_is_sent_but_never_reported_in_events() -> None:
    events: list[TransportEvent] = []
    live, opener, _ = make_live(ok(), on_event=events.append)
    request = make_request(
        "GET", "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi", params={"db": "pubmed"}, secret_params={"api_key": "SECRETVALUE123"}
    )
    live.send(request)
    assert "api_key=SECRETVALUE123" in opener.urls[0]
    assert "SECRETVALUE123" not in repr(events)


def test_a_host_outside_the_allow_list_is_refused_before_anything_is_sent() -> None:
    live, opener, _ = make_live(ok())
    with pytest.raises(EgressRefusedError, match="allow-list"):
        live.send(make_request("GET", "https://not-listed.example.test/x"))
    assert opener.calls == []
    assert live.requests_sent == 0


# ----- pacing --------------------------------------------------------------------------------------------------------


def test_a_second_request_to_the_same_host_waits_for_the_gap() -> None:
    live, _, fake = make_live(ok(), ok())
    live.send(probe_request())
    live.send(probe_request())
    assert fake.sleeps == [HOST_INTERVALS_S["www.ebi.ac.uk"]]


def test_no_wait_when_the_gap_has_already_passed() -> None:
    live, _, fake = make_live(ok(), ok())
    live.send(probe_request())
    fake.now += 5.0
    live.send(probe_request())
    assert fake.sleeps == []


def test_pacing_is_kept_per_host() -> None:
    live, _, fake = make_live(ok(), ok())
    live.send(probe_request())
    live.send(make_request("GET", "https://rest.uniprot.org/uniprotkb/search"))
    assert fake.sleeps == []


def test_each_host_uses_its_own_gap() -> None:
    live, _, fake = make_live(ok(), ok(), ok())
    other = make_request("GET", "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi")
    live.send(other)
    live.send(other)
    live.send(other)
    assert fake.sleeps == [0.5, 0.5]


def test_before_send_hook_runs_before_every_attempt_with_the_host_only() -> None:
    seen: list[str] = []
    live, _, _ = make_live(BUSY, ok(), before_send=seen.append)
    live.send(probe_request())
    assert seen == ["www.ebi.ac.uk", "www.ebi.ac.uk"]


# ----- back-off and Retry-After --------------------------------------------------------------------------------------


def test_backoff_grows_2_4_8_16_32_between_retries() -> None:
    live, opener, fake = make_live(BUSY, BUSY, BUSY, BUSY, BUSY, ok())
    assert live.send(probe_request()).status == 200
    assert fake.sleeps == [2.0, 4.0, 8.0, 16.0, 32.0]
    assert len(opener.calls) == 6


def test_backoff_is_capped() -> None:
    live, _, fake = make_live(BUSY, BUSY, BUSY, BUSY, BUSY, ok(), backoff_cap_s=10.0)
    live.send(probe_request())
    assert fake.sleeps == [2.0, 4.0, 8.0, 10.0, 10.0]


def test_jitter_scales_the_wait() -> None:
    live, _, fake = make_live(BUSY, BUSY, ok(), jitter=lambda: 0.5)
    live.send(probe_request())
    assert fake.sleeps == [1.0, 2.0]


def test_a_429_with_retry_after_seconds_waits_exactly_that_long() -> None:
    live, _, fake = make_live((429, (("Retry-After", "7"),), b"slow down"), ok())
    assert live.send(probe_request()).status == 200
    assert fake.sleeps == [7.0]


def test_retry_after_may_be_an_http_date() -> None:
    when = email.utils.formatdate(1_700_000_000 + 12, usegmt=True)
    live, _, fake = make_live((503, (("Retry-After", when),), b""), ok())
    live.send(probe_request())
    assert fake.sleeps == [12.0]


def test_a_retry_after_longer_than_the_wait_ceiling_returns_the_response_without_sleeping() -> None:
    live, opener, fake = make_live((429, (("Retry-After", "600"),), b"later"))
    response = live.send(probe_request())
    assert response.status == 429
    assert fake.sleeps == []
    assert len(opener.calls) == 1


def test_when_retries_run_out_the_last_5xx_response_is_returned() -> None:
    live, opener, fake = make_live(BUSY, BUSY, BUSY, max_retries=2)
    response = live.send(probe_request())
    assert (response.status, response.body) == (503, b"busy")
    assert len(opener.calls) == 3
    assert fake.sleeps == [2.0, 4.0]


def test_a_client_error_is_returned_at_once_and_not_retried() -> None:
    live, opener, fake = make_live((400, (), b"bad"))
    assert live.send(probe_request()).status == 400
    assert len(opener.calls) == 1
    assert fake.sleeps == []


def test_a_network_error_is_retried_and_then_succeeds() -> None:
    live, opener, fake = make_live(urllib.error.URLError("reset"), ok())
    assert live.send(probe_request()).status == 200
    assert fake.sleeps == [2.0]
    assert len(opener.calls) == 2


def test_an_http_protocol_error_is_retried_too() -> None:
    live, _, fake = make_live(http.client.IncompleteRead(b""), ok())
    assert live.send(probe_request()).status == 200
    assert fake.sleeps == [2.0]


def test_when_the_network_keeps_failing_a_transport_error_names_the_host_and_class_only() -> None:
    live, opener, _ = make_live(*[ConnectionResetError("secret detail")] * 3, max_retries=2)
    with pytest.raises(TransportError) as raised:
        live.send(probe_request(query="a-query-value"))
    assert len(opener.calls) == 3
    message = str(raised.value)
    assert re.search(r"\bwww\.ebi\.ac\.uk\b", message) and "ConnectionResetError" in message
    assert "secret detail" not in message and "a-query-value" not in message and "https" not in message


# ----- the request budget --------------------------------------------------------------------------------------------


def test_the_request_budget_counts_every_attempt_including_retries() -> None:
    live, opener, _ = make_live(BUSY, BUSY, ok(), max_requests=2)
    with pytest.raises(RequestBudgetExceededError):
        live.send(probe_request())
    assert len(opener.calls) == 2
    assert live.requests_sent == 2


def test_a_budget_of_zero_sends_nothing() -> None:
    live, opener, _ = make_live(ok(), max_requests=0)
    with pytest.raises(RequestBudgetExceededError):
        live.send(probe_request())
    assert opener.calls == []


def test_the_budget_is_shared_by_later_calls() -> None:
    live, opener, _ = make_live(ok(), ok(), ok(), max_requests=2)
    live.send(probe_request())
    live.send(probe_request())
    with pytest.raises(RequestBudgetExceededError):
        live.send(probe_request())
    assert len(opener.calls) == 2


# ----- redirects and size --------------------------------------------------------------------------------------------


def test_a_redirect_is_returned_to_the_caller_and_never_followed() -> None:
    live, opener, _ = make_live((302, (("Location", "https://elsewhere.example.test/"),), b""))
    response = live.send(probe_request())
    assert response.status == 302
    assert response.header("location") == "https://elsewhere.example.test/"
    assert len(opener.calls) == 1


def test_the_redirect_handler_declines_every_redirect() -> None:
    request = urllib.request.Request("https://www.ebi.ac.uk/x")
    assert _NoRedirect().redirect_request(request, None, 302, "Found", header_message([]), "https://elsewhere.example.test/") is None


def test_the_default_opener_does_not_follow_a_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    """Build the real opener chain with a stand-in HTTPS handler that answers 302, and check the 302 comes back as an HTTPError."""
    import io
    import urllib.response

    opened: list[str] = []

    class RedirectingHandler(urllib.request.HTTPSHandler):
        def https_open(self, req):  # noqa: D102
            opened.append(req.full_url)
            reply = urllib.response.addinfourl(io.BytesIO(b""), header_message([("Location", "https://elsewhere.example.test/")]), req.full_url, code=302)
            reply.msg = "Found"
            return reply

    real_build = urllib.request.build_opener
    monkeypatch.setattr(urllib.request, "build_opener", lambda *handlers: real_build(*handlers, RedirectingHandler()))
    fake = FakeTime()
    live = LiveTransport(environ={ALLOW_NETWORK: "1"}, clock=fake.clock, sleep=fake.sleep)
    response = live.send(probe_request())
    assert response.status == 302
    assert response.header("location") == "https://elsewhere.example.test/"
    assert len(opened) == 1, "a followed redirect would have opened the second URL"


def test_a_body_over_the_size_limit_is_a_transport_error_and_is_not_retried() -> None:
    live, opener, _ = make_live(ok(b"x" * 11), max_body_bytes=10)
    with pytest.raises(TransportError, match="size limit"):
        live.send(probe_request())
    assert len(opener.calls) == 1


# ----- rate-limit headers --------------------------------------------------------------------------------------------


def test_remaining_zero_with_a_reset_delay_postpones_the_next_request() -> None:
    drained = ok(headers=(("X-RateLimit-Remaining", "0"), ("X-RateLimit-Reset", "5")))
    live, _, fake = make_live(drained, ok())
    live.send(probe_request())
    live.send(probe_request())
    assert fake.sleeps == [5.0]


def test_a_reset_delay_beyond_the_wait_ceiling_is_ignored() -> None:
    drained = ok(headers=(("X-RateLimit-Remaining", "0"), ("X-RateLimit-Reset", "500")))
    live, _, fake = make_live(drained, ok())
    live.send(probe_request())
    live.send(probe_request())
    assert fake.sleeps == [1.0]


@pytest.mark.parametrize(
    "headers",
    [
        (("X-RateLimit-Remaining", "3"), ("X-RateLimit-Reset", "5")),
        (("X-RateLimit-Remaining", "0"),),
        (("X-RateLimit-Remaining", "zero"), ("X-RateLimit-Reset", "5")),
        (("X-RateLimit-Remaining", "0"), ("X-RateLimit-Reset", "soon")),
    ],
    ids=["tokens-left", "no-reset", "remaining-not-a-number", "reset-not-a-number"],
)
def test_other_rate_limit_headers_change_nothing(headers: tuple[tuple[str, str], ...]) -> None:
    live, _, fake = make_live(ok(headers=headers), ok())
    live.send(probe_request())
    live.send(probe_request())
    assert fake.sleeps == [1.0]


# ----- telemetry -----------------------------------------------------------------------------------------------------


def test_events_hold_only_the_host_attempt_duration_and_status_class() -> None:
    events: list[TransportEvent] = []
    live, _, _ = make_live(BUSY, ok(), on_event=events.append)
    live.send(probe_request(query="a-query-value"))
    assert [(e.resource_id, e.attempt, e.http_class, e.error_class) for e in events] == [("www.ebi.ac.uk", 0, "5xx", ""), ("www.ebi.ac.uk", 1, "2xx", "")]
    assert "a-query-value" not in repr(events)


def test_a_failed_attempt_reports_the_exception_class_not_its_text() -> None:
    events: list[TransportEvent] = []
    live, _, _ = make_live(ConnectionResetError("secret detail"), ok(), on_event=events.append)
    live.send(probe_request())
    assert events[0].error_class == "ConnectionResetError" and events[0].http_class == "none"
    assert "secret detail" not in repr(events)


# ----- pure helpers --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("attempt", "expected"), [(0, 2.0), (1, 4.0), (2, 8.0), (3, 16.0), (4, 32.0), (5, 60.0), (9, 60.0)], ids=lambda v: str(v))
def test_backoff_delay_schedule(attempt: int, expected: float) -> None:
    assert backoff_delay(attempt) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, None), ("", None), ("  ", None), ("abc", None), ("5", 5.0), (" 5.5 ", 5.5), ("-3", 0.0), ("nan", None), ("inf", None)],
)
def test_parse_retry_after_seconds_and_junk(value: str | None, expected: float | None) -> None:
    assert parse_retry_after(value) == expected


def test_parse_retry_after_dates() -> None:
    now = 1_700_000_000.0
    assert parse_retry_after(email.utils.formatdate(now + 30, usegmt=True), wall_clock=lambda: now) == 30.0
    assert parse_retry_after(email.utils.formatdate(now - 30, usegmt=True), wall_clock=lambda: now) == 0.0
    assert parse_retry_after("Not a date at all", wall_clock=lambda: now) is None


@pytest.mark.parametrize(("status", "expected"), [(None, "none"), (200, "2xx"), (301, "3xx"), (404, "4xx"), (429, "429"), (503, "5xx")])
def test_http_class(status: int | None, expected: str) -> None:
    assert http_class(status) == expected
