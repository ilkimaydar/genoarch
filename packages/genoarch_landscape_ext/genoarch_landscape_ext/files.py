"""Small helpers shared by the ingest modules: the SYNTHETIC header guard for example files, hashing, and the one fall-back rule.

The ingest functions of this package take bytes. Only the example runner reads files, and it refuses a file that does not start with the SYNTHETIC header
line, because this build reads fixtures only (no download, no network)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date
from typing import Callable, Generic, Optional, Sequence, TypeVar

SYNTHETIC_HEADER = "SYNTHETIC, not a real person"
T = TypeVar("T")


class ExampleFileError(ValueError):
    """An example file lacks the SYNTHETIC header line."""


def strip_synthetic_header(data: bytes) -> bytes:
    """The bytes after the first line, which must be exactly the SYNTHETIC header. The body is what a real export would hold, so the digest is taken over it."""
    first, sep, rest = data.partition(b"\n")
    if not sep or first.rstrip(b"\r").decode("utf-8", "replace") != SYNTHETIC_HEADER:
        raise ExampleFileError("an example file must start with the line 'SYNTHETIC, not a real person'")
    return rest


def with_synthetic_header(body: bytes) -> bytes:
    """The example file for a body: the header line, then the body."""
    return SYNTHETIC_HEADER.encode("utf-8") + b"\n" + body


def sha256_hex(data: bytes) -> str:
    """Hex SHA-256 of the exact bytes (the snapshot hash)."""
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Choice(Generic[T]):
    """The candidate that was used. `fell_back` is true when a newer candidate failed its check; `age_days` is shown to the reader (spec section 7)."""

    item: T
    position: int
    fell_back: bool
    age_days: int


def newest_valid(candidates: Sequence[T], is_valid: Callable[[T], bool], date_of: Callable[[T], date], today: date) -> Optional[Choice[T]]:
    """The newest candidate that passes `is_valid`, with its age in days on `today`; None when none passes (the caller then reports NOT_ASSESSED_ERROR).

    Spec section 7: a source whose format drifted falls back to the last good snapshot or release, with its age shown; otherwise the component is not assessed.
    """
    ordered = sorted(candidates, key=date_of, reverse=True)
    for position, candidate in enumerate(ordered):
        if is_valid(candidate):
            return Choice(candidate, position, position > 0, (today - date_of(candidate)).days)
    return None
