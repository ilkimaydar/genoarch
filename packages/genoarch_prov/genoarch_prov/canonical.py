"""Canonical JSON and SHA-256 helpers for provenance events and run crates.

This is a small local copy of the rule that ``genoarch_dag.hashing`` keeps (a test compares the two) and that ``genoarch_schema.canonical``
(IMP01) documents (a test compares those too when ``genoarch_schema`` can be imported). After integration, replace these helpers with the
schema package's.

Rule: UTF-8 text with no whitespace; object keys must be strings and are sorted by UTF-16 code units; strings use the JSON escapes and write
everything else raw (a lone surrogate is refused); ``int`` is written exactly; a ``float`` is written with the ECMAScript Number-to-String rule
applied to its shortest round-trip digits, so an integral float and the ``int`` of the same value give the same bytes; NaN and the infinities
are refused; tuples are arrays; nothing else is accepted; nesting deeper than 64 levels is refused.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any

HEX64 = re.compile(r"[0-9a-f]{64}")
_UTC_TIME = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,6}))?Z")
_DATE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
MAX_DEPTH = 64
_ES_FIXED_MAX = 21
_ES_FIXED_MIN = -6


def canonical_float(value: float) -> str:
    """Render a finite float by the ECMAScript Number-to-String rule (fixed notation for 1e-6 <= |x| < 1e21, else ``1e-7`` or ``1.5e+21``)."""
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("NaN and infinity cannot be canonicalised")
    if number == 0.0:
        return "0"
    _, digit_tuple, exponent = Decimal(repr(abs(number))).as_tuple()
    raw = "".join(str(d) for d in digit_tuple)
    digits = raw.rstrip("0")
    k = len(digits)
    n = k + int(exponent) + (len(raw) - k)  # the decimal point sits after n digits of the shortest representation
    if k <= n <= _ES_FIXED_MAX:
        body = digits + "0" * (n - k)
    elif 0 < n <= _ES_FIXED_MAX:
        body = digits[:n] + "." + digits[n:]
    elif _ES_FIXED_MIN < n <= 0:
        body = "0." + "0" * (-n) + digits
    else:
        power = n - 1
        body = (digits if k == 1 else digits[0] + "." + digits[1:]) + ("e+" if power >= 0 else "e-") + str(abs(power))
    return ("-" if number < 0 else "") + body


def _string(text: str) -> str:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError("a string contains a lone surrogate and cannot be written as UTF-8") from exc
    return json.dumps(text, ensure_ascii=False)


def _render(obj: Any, depth: int, path: str) -> str:
    if depth > MAX_DEPTH:
        raise ValueError(f"nesting is deeper than {MAX_DEPTH} levels at {path}")
    if obj is None:
        return "null"
    if obj is True:
        return "true"
    if obj is False:
        return "false"
    if isinstance(obj, str):
        return _string(obj)
    if isinstance(obj, int):
        return str(int(obj))
    if isinstance(obj, float):
        return canonical_float(obj)
    if isinstance(obj, dict):
        for key in obj:
            if not isinstance(key, str):
                raise TypeError(f"non-string key {key!r} at {path}")
        return "{" + ",".join(_string(k) + ":" + _render(obj[k], depth + 1, f"{path}.{k}") for k in sorted(obj, key=lambda t: t.encode("utf-16-be"))) + "}"
    if isinstance(obj, (list, tuple)):
        return "[" + ",".join(_render(item, depth + 1, f"{path}[{i}]") for i, item in enumerate(obj)) + "]"
    raise TypeError(f"{type(obj).__name__} at {path} is not canonical-JSON serialisable")


def canonical_json(obj: Any) -> str:
    """Return the canonical JSON text of obj (see the module rule)."""
    return _render(obj, 0, "$")


def sha256_hex(obj: Any) -> str:
    """Return the SHA-256 hex digest of the canonical JSON bytes of obj."""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def hmac_sha256_hex(obj: Any, key: bytes) -> str:
    """Return the HMAC-SHA-256 hex digest of the canonical JSON bytes of obj (the key is passed in and never kept)."""
    return hmac.new(key, canonical_json(obj).encode("utf-8"), hashlib.sha256).hexdigest()


def is_hex64(value: Any) -> bool:
    """True when value is a lower-case 64-character hexadecimal string."""
    return isinstance(value, str) and HEX64.fullmatch(value) is not None


def parse_utc_timestamp(text: Any) -> tuple[int, ...] | None:
    """Parse ``YYYY-MM-DDTHH:MM:SS[.f]Z`` (ASCII digits, 1 to 6 fraction digits, a real calendar time) into a comparable tuple of
    (year, month, day, hour, minute, second, microsecond); return None for anything else, including month 13 and second 60."""
    match = _UTC_TIME.fullmatch(text) if isinstance(text, str) else None
    if match is None:
        return None
    year, month, day, hour, minute, second = (int(g) for g in match.groups()[:6])
    try:
        datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None
    return (year, month, day, hour, minute, second, int((match.group(7) or "0").ljust(6, "0")))


def is_iso_date(value: Any) -> bool:
    """True for a real calendar date written ``YYYY-MM-DD`` with ASCII digits."""
    match = _DATE.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        return False
    try:
        date(*(int(g) for g in match.groups()))
    except ValueError:
        return False
    return True


def exceeds_depth(value: Any, limit: int = MAX_DEPTH) -> bool:
    """True when some value sits more than ``limit`` levels below the top-level value, the boundary at which ``canonical_json`` refuses.

    Iterative, so it is safe on any input, even one that contains itself.
    """
    stack: list[tuple[Any, int]] = [(value, 0)]
    while stack:
        item, depth = stack.pop()
        if depth > limit:
            return True
        if isinstance(item, dict):
            stack.extend((child, depth + 1) for child in item.values())
        elif isinstance(item, (list, tuple)):
            stack.extend((child, depth + 1) for child in item)
    return False
