"""One call that runs an adapter against a transport: build the request, send it, parse the response with an injected clock."""

from __future__ import annotations

from typing import Any

from .adapters.base import Adapter
from .results import Clock, format_timestamp
from .transports import Transport


def fetch(adapter: Adapter, transport: Transport, *, clock: Clock, **params: Any) -> Any:
    """Build the request from `params`, send it through `transport` and return the parsed result.

    The clock is required and has no default, so a result's `retrieved_at` always comes from the caller's clock. A transport that is
    not a replay needs GENOARCH_ALLOW_NETWORK=1; the adapter's own guards run first, so a refused input never reaches the transport.
    """
    request = adapter.build_request(**params)
    response = transport.send(request)
    return adapter.parse_response(request, response, retrieved_at=format_timestamp(clock()))
