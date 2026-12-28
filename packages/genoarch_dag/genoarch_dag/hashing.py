"""Canonical JSON, digests, seeds and idempotency keys.

The canonical-JSON rule is the one that ``genoarch_schema.canonical`` (IMP01) documents, written out again here so that this package stays
standard-library only (a test compares the two when ``genoarch_schema`` can be imported; ``genoarch_prov.canonical`` keeps an identical copy and
a test compares those too). After integration, replace this module by the schema package's helpers.

Rule: UTF-8 text with no whitespace; object keys must be strings and are sorted by UTF-16 code units; strings use the JSON escapes and write
everything else raw (a lone surrogate is refused); ``int`` is written exactly; a ``float`` is written with the ECMAScript Number-to-String
rule applied to its shortest round-trip digits, so an integral float and the ``int`` of the same value give the same bytes (``1.0`` and ``1``
hash alike) and NaN and the infinities are refused; tuples are arrays; nothing else is accepted; nesting deeper than 64 levels is refused.

A ``Hasher`` turns an object into a digest. ``PlainHasher`` is SHA-256. ``KeyedHasher`` is HMAC-SHA-256 with a key that the caller
passes in and the package never stores or prints: SF6 section 4.5 makes digests of case content keyed HMACs.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import re
from decimal import Decimal
from typing import Any, Protocol

MAX_DEPTH = 64
_ES_FIXED_MAX = 21
_ES_FIXED_MIN = -6
_SEED_PART = re.compile(r"[A-Za-z0-9_.:-]+")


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


def normalise(obj: Any) -> Any:
    """Round-trip obj through canonical JSON, so tuples become lists and everything a stage sees is what a replay reads back.

    An integral float comes back as an ``int``: the canonical rule cannot tell ``2.0`` from ``2``.
    """
    return json.loads(canonical_json(obj))


def sha256_hex(obj: Any) -> str:
    """SHA-256 hex digest of the canonical JSON bytes of obj."""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def hmac_sha256_hex(obj: Any, key: bytes) -> str:
    """HMAC-SHA-256 hex digest of the canonical JSON bytes of obj; the key is an argument and is never kept."""
    return hmac.new(key, canonical_json(obj).encode("utf-8"), hashlib.sha256).hexdigest()


class Hasher(Protocol):
    """Digest function used for stage inputs, outputs and artifacts of one run."""

    scheme: str

    def digest(self, obj: Any) -> str:
        """Return a 64-character lower-case hex digest of obj."""


class PlainHasher:
    """Unkeyed SHA-256 over canonical JSON."""

    scheme = "sha256"

    def digest(self, obj: Any) -> str:
        return sha256_hex(obj)


class KeyedHasher:
    """HMAC-SHA-256 over canonical JSON; the key is held only in memory and never shown by ``repr``."""

    scheme = "hmac-sha256"

    def __init__(self, key: bytes) -> None:
        if not isinstance(key, (bytes, bytearray)) or len(key) < 16:
            raise ValueError("the HMAC key must be at least 16 bytes")
        self._key = bytes(key)

    def digest(self, obj: Any) -> str:
        return hmac_sha256_hex(obj, self._key)

    def __repr__(self) -> str:
        return "KeyedHasher(key=<hidden>)"


def derive_seed(root_seed: int, run_id: str, stage: str, attempt_group: str) -> int:
    """64-bit seed = first 8 bytes of SHA-256(root | run | stage | attempt group), big-endian (SF6 section 4.5; a retry reuses the group)."""
    if isinstance(root_seed, bool) or not isinstance(root_seed, int):
        raise ValueError("root_seed must be an integer")
    for name, part in (("run_id", run_id), ("stage", stage), ("attempt_group", attempt_group)):
        if not isinstance(part, str) or not _SEED_PART.fullmatch(part):
            raise ValueError(f"{name} must be a non-empty string without the separator '|'")
    digest = hashlib.sha256(f"{root_seed}|{run_id}|{stage}|{attempt_group}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def idempotency_key(stage_run_id: str, attempt_group: str) -> str:
    """SHA-256 hex of ``stage_run_id|attempt_group`` (A10 section 2.4): the same for every attempt of one group, so a duplicate dispatch can be refused."""
    for name, part in (("stage_run_id", stage_run_id), ("attempt_group", attempt_group)):
        if not isinstance(part, str) or not part or "|" in part:
            raise ValueError(f"{name} must be a non-empty string without the separator '|'")
    return hashlib.sha256(f"{stage_run_id}|{attempt_group}".encode("utf-8")).hexdigest()
