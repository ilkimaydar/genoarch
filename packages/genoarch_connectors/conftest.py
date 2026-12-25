"""Test configuration: put this package on sys.path and fail any test that opens a network socket.

The guard replaces the socket class and the connect helpers, so the live transport, urllib and http.client all fail loudly if a test
reaches them without a fake opener. Unix-domain sockets stay available for the test runner itself.
"""

from __future__ import annotations

import socket
import sys
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parent
if str(PACKAGE_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGE_DIR))

_NETWORK_FAMILIES = {socket.AF_INET, socket.AF_INET6}


def _refuse(*_args: object, **_kwargs: object) -> None:
    raise AssertionError("a test tried to use the network (socket guard)")


class _GuardedSocket(socket.socket):
    """A socket that refuses to be created for an internet address family."""

    def __init__(self, family: int = socket.AF_INET, *args: object, **kwargs: object) -> None:
        if family in _NETWORK_FAMILIES:
            _refuse()
        super().__init__(family, *args, **kwargs)  # type: ignore[arg-type]


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Block internet sockets and name lookups for every test."""
    monkeypatch.setattr(socket, "socket", _GuardedSocket)
    monkeypatch.setattr(socket, "create_connection", _refuse)
    monkeypatch.setattr(socket, "getaddrinfo", _refuse)
    monkeypatch.setattr(socket, "gethostbyname", _refuse)
    monkeypatch.setattr(socket.socket, "connect", _refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", _refuse)
