"""The envelope every adapter result carries, ready to be mapped to the canonical schema.

Every field below is public provenance: where the data came from, when (an injected clock, never the wall clock), what was
asked (secret-free), what the terms and licence say, and a hash of the exact response bytes. The count fields follow the
retrieval envelope of A13 section D item 7 (returned, total where the source gives one, truncated, release, request hash).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from .wire import sha256_hex

Clock = Callable[[], datetime]
"""An injected clock returning a timezone-aware datetime."""


def format_timestamp(moment: datetime) -> str:
    """UTC ISO-8601 with a Z suffix and whole seconds, so outputs are byte-stable. Naive datetimes are refused."""
    if moment.tzinfo is None:
        raise ValueError("clock must return a timezone-aware datetime")
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def content_hash(body: bytes) -> str:
    """'sha256:' plus the hex digest of the exact response body bytes."""
    return "sha256:" + sha256_hex(body)


@dataclass(frozen=True, kw_only=True)
class ConnectorResult:
    """Provenance and envelope shared by every adapter result."""

    source: str
    endpoint: str
    retrieved_at: str
    query: str
    terms_note: str
    licence_note: str
    licence_class: str
    content_hash: str
    request_key: str
    origin: str
    returned_count: int
    total_count: int | None = None
    truncated: bool = False
    release: str | None = None
    licence_taint: str | None = None


def licence_class_for_text(licence: str | None) -> str:
    """PROPOSED mapping from an article's licence string to an A10 section 4.1 class (owner to confirm; fails closed to D).

    A is public domain or CC0; B is attribution only; C is share-alike; D is everything else, including no licence at all,
    non-commercial and no-derivatives terms (A10: restricted or unverified).
    """
    text = (licence or "").lower().replace("_", " ").replace("-", " ").strip()
    if not text:
        return "D"
    if text.startswith("cc0") or "public domain" in text:
        return "A"
    if "cc by" not in text:
        return "D"
    if " nc" in text or " nd" in text:
        return "D"
    if " sa" in text:
        return "C"
    return "B"
