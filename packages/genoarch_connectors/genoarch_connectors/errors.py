"""Typed errors for the connectors package.

Messages never contain a query value, a URL query string or a response body: telemetry and logs may carry
them (SF2 section 4.6 allows only ids, status classes and durations), and a query can hold a gene or variant.
"""

from __future__ import annotations


class ConnectorError(Exception):
    """Base class for every error this package raises on purpose."""


class NetworkDisabledError(ConnectorError):
    """The live transport was asked to send while GENOARCH_ALLOW_NETWORK is not 1."""


class EgressRefusedError(ConnectorError, ValueError):
    """An input was refused before a request was built (shape, size or content rule). The message names the rule, not the value."""


class InvalidArgumentError(ConnectorError, ValueError):
    """An argument is not one of the allowed choices or ranges (database, result type, page size, cursor, key shape). The message names the rule."""


class FixtureMissingError(ConnectorError, LookupError):
    """The replay transport holds no fixture for the request key. It never falls back to the network."""


class FixtureFormatError(ConnectorError, ValueError):
    """A fixture file is malformed, mislabelled or ambiguous."""


class TransportError(ConnectorError):
    """The live transport gave up after its retries (network failure, timeout, oversize body)."""


class RequestBudgetExceededError(ConnectorError):
    """The per-transport request budget is spent; no further request is sent."""


class UpstreamError(ConnectorError):
    """The service answered with a status that is not a success. Carries the status and the source id only."""

    def __init__(self, source: str, status: int, message: str = "") -> None:
        self.source = source
        self.status = status
        super().__init__(f"{source}: HTTP {status}" + (f": {message}" if message else ""))


class NotFoundError(UpstreamError):
    """HTTP 404, or a success status whose body says the entity does not exist."""


class UpstreamUnavailableError(UpstreamError):
    """HTTP 429 or 5xx after the transport's retries, or an in-body rate-limit or service error.

    This is a typed 'upstream unavailable' outcome (A13 section D, item 5), never an empty result.
    """

    def __init__(self, source: str, status: int, retry_after_s: float | None = None, message: str = "") -> None:
        self.retry_after_s = retry_after_s
        super().__init__(source, status, message)


class ParseError(ConnectorError, ValueError):
    """A success response whose body does not have the expected shape."""


class HumanStepRequiredError(ConnectorError):
    """The operation is a human step (for example submitting to AlphaFold Server) and this package never performs it."""


class HandoffRefusedError(ConnectorError):
    """A hand-off record was refused (missing or negative non-commercial attestation, oversize input, bad variant)."""
