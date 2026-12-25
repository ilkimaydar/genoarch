"""Canonical JSON and hashing helpers.

The rule (one rule, stated once, so another language can reproduce the bytes):

* Output is UTF-8 text with no whitespace between tokens.
* Object keys are strings, sorted by UTF-16 code units (the order a JavaScript `Array.prototype.sort()` gives). For keys that
  contain only Basic Multilingual Plane characters this equals Python's sort by code point.
* Strings use the JSON escapes `\\" \\\\ \\b \\f \\n \\r \\t` and `\\u00xx` (lower-case hex) for the other control characters
  below U+0020. Everything else is written as raw UTF-8. No Unicode normalisation is applied. A lone surrogate is rejected.
* `true`, `false` and `null` are lower-case.
* Python `int` is written exactly in decimal, however large (a 64-bit seed stays exact, unlike a JavaScript number).
* A `float` is written with the ECMAScript Number-to-String rule applied to the shortest round-trip digits: fixed notation
  when 1e-6 <= |x| < 1e21, otherwise exponent form such as `1e-7` or `1.5e+21`. Zero and negative zero are `0`.
  An integral float and the `int` of the same value therefore give the same bytes (`1.0` and `1` hash alike).
  NaN and the infinities are rejected.
* Tuples are arrays. Sets, bytes, dates and every other type are rejected (convert them first); a pydantic model is
  dumped with `model_dump(mode="json", by_alias=True)`. Nesting deeper than 64 levels is rejected.

This is not claimed to be RFC 8785 (JCS) conformant: the RFC text was not available when this was written (UNVERIFIED).
The float rule was checked against Node's `Number.prototype.toString` in the test suite when Node is installed.

`sha256_hex(obj)` is the plain digest. `hmac_sha256_hex(obj, key)` is the keyed digest for case-derived content (SF3 D-SF3-6);
the key is an argument, it is never stored, logged or defaulted.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Mapping
from enum import Enum
from typing import Any

from pydantic import BaseModel

MAX_DEPTH = 64
# My pick (UNVERIFIED against any spec): a key shorter than 128 bits is refused so that an empty or toy key cannot be used by mistake.
MIN_HMAC_KEY_BYTES = 16

_ES_FIXED_MAX = 21
_ES_FIXED_MIN = -6


def canonical_float(value: float) -> str:
    """Render a finite float by the ECMAScript Number-to-String rule (see the module docstring)."""
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError("NaN and infinity cannot be canonicalised")
    if number == 0.0:
        return "0"
    sign = "-" if number < 0 else ""
    text = float.__repr__(abs(number))
    mantissa, _, exponent = text.partition("e")
    int_part, _, frac_part = mantissa.partition(".")
    all_digits = (int_part + frac_part).lstrip("0")
    digits = all_digits.rstrip("0")
    k = len(digits)
    # value = int(digits) * 10 ** (exp10 - len(frac_part) + trailing zeros removed); n is the ECMAScript decimal point position.
    n = (int(exponent) if exponent else 0) - len(frac_part) + (len(all_digits) - k) + k
    if k <= n <= _ES_FIXED_MAX:
        body = digits + "0" * (n - k)
    elif 0 < n <= _ES_FIXED_MAX:
        body = digits[:n] + "." + digits[n:]
    elif _ES_FIXED_MIN < n <= 0:
        body = "0." + "0" * (-n) + digits
    else:
        power = n - 1
        mant = digits if k == 1 else digits[0] + "." + digits[1:]
        body = f"{mant}e{'+' if power >= 0 else '-'}{abs(power)}"
    return sign + body


def _utf16_key(text: str) -> bytes:
    return text.encode("utf-16-be")


def _string(text: str) -> str:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError("a string contains a lone surrogate and cannot be written as UTF-8") from exc
    return json.dumps(text, ensure_ascii=False)


def _render(obj: Any, depth: int) -> str:
    if depth > MAX_DEPTH:
        raise ValueError(f"nesting is deeper than {MAX_DEPTH} levels")
    if isinstance(obj, Enum):
        obj = obj.value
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
    if isinstance(obj, Mapping):
        for key in obj:
            if not isinstance(key, str):
                raise TypeError("object keys must be strings")
        return "{" + ",".join(_string(key) + ":" + _render(obj[key], depth + 1) for key in sorted(obj, key=_utf16_key)) + "}"
    if isinstance(obj, (list, tuple)):
        return "[" + ",".join(_render(item, depth + 1) for item in obj) + "]"
    raise TypeError(f"cannot canonicalise a value of type {type(obj).__name__}")


def canonical_json(obj: Any) -> str:
    """Canonical JSON text of `obj` (a JSON-like value or a pydantic model)."""
    if isinstance(obj, BaseModel):
        obj = obj.model_dump(mode="json", by_alias=True)
    return _render(obj, 0)


def canonical_bytes(obj: Any) -> bytes:
    """UTF-8 bytes of `canonical_json(obj)`; this is what is hashed."""
    return canonical_json(obj).encode("utf-8")


def sha256_hex(obj: Any) -> str:
    """Lower-case hex SHA-256 of the canonical bytes (64 characters, no prefix)."""
    return hashlib.sha256(canonical_bytes(obj)).hexdigest()


def hmac_sha256_hex(obj: Any, key: bytes) -> str:
    """Lower-case hex HMAC-SHA-256 of the canonical bytes under `key` (at least 16 bytes). The key is never kept."""
    if not isinstance(key, (bytes, bytearray)):
        raise TypeError("key must be bytes")
    if len(key) < MIN_HMAC_KEY_BYTES:
        raise ValueError(f"key must be at least {MIN_HMAC_KEY_BYTES} bytes")
    return hmac.new(bytes(key), canonical_bytes(obj), hashlib.sha256).hexdigest()
