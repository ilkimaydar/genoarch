"""The test-suite guard itself: any test that opens an internet socket or resolves a name fails, even through the real default opener."""

from __future__ import annotations

import socket
import urllib.request

import pytest
from conn_helpers import ALLOW_NETWORK, FakeTime
from genoarch_connectors import LiveTransport
from genoarch_connectors.wire import make_request

GUARD_MESSAGE = "tried to use the network"


def test_creating_an_internet_socket_fails_the_test() -> None:
    with pytest.raises(AssertionError, match=GUARD_MESSAGE):
        socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    with pytest.raises(AssertionError, match=GUARD_MESSAGE):
        socket.socket(socket.AF_INET6, socket.SOCK_STREAM)


def test_connecting_and_resolving_names_fail_the_test() -> None:
    with pytest.raises(AssertionError, match=GUARD_MESSAGE):
        socket.create_connection(("example.invalid", 443))
    with pytest.raises(AssertionError, match=GUARD_MESSAGE):
        socket.getaddrinfo("example.invalid", 443)
    with pytest.raises(AssertionError, match=GUARD_MESSAGE):
        socket.gethostbyname("example.invalid")


def test_unix_domain_sockets_stay_available_for_the_test_runner() -> None:
    pair = socket.socketpair()
    for end in pair:
        end.close()


def test_urllib_without_a_fake_opener_cannot_reach_a_socket() -> None:
    with pytest.raises(AssertionError, match=GUARD_MESSAGE):
        urllib.request.urlopen("https://example.invalid/", timeout=1)


def test_the_real_live_transport_with_the_gate_open_still_cannot_reach_a_socket_in_a_test() -> None:
    fake = FakeTime()
    live = LiveTransport(environ={ALLOW_NETWORK: "1"}, allowed_hosts=["example.invalid"], clock=fake.clock, sleep=fake.sleep, max_requests=1)
    with pytest.raises(AssertionError, match=GUARD_MESSAGE):
        live.send(make_request("GET", "https://example.invalid/x"))
    assert live.requests_sent == 1
