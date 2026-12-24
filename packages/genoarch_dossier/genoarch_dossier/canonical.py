"""Canonical JSON, hashing and number formatting. Independent of the other Genoarch packages (the integration agent may unify them)."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from typing import Any, Union

Number = Union[int, float]


def canonical_json(value: Any) -> str:
    """Return the compact canonical form used for hashing: sorted keys, no spaces, UTF-8 characters kept, no NaN or infinity."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def pretty_json(value: Any) -> str:
    """Return the byte-stable file form: sorted keys, two-space indent, LF line ends and one final newline."""
    return json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def sha256_hex(value: Any) -> str:
    """Return the sha256 hex digest of a string (as UTF-8) or of the compact canonical form of any JSON value."""
    text = value if isinstance(value, str) else canonical_json(value)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def format_number(value: Number) -> str:
    """Render a number exactly as stored: integers as digits, floats by their shortest round-trip form without an exponent. Never rounds."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("format_number takes an int or a float")
    if isinstance(value, int):
        return str(value)
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError("format_number takes a finite number")
    return format(Decimal(repr(value)), "f")


def decimal_of(value: Number) -> Decimal:
    """Return a normalised Decimal so that 0.17 and 0.170 compare equal."""
    return Decimal(repr(value)).normalize() if isinstance(value, float) else Decimal(value).normalize()
