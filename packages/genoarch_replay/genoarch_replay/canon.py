"""Canonical JSON, digests and keyed case references (SX2 sections 2 and 4).

The canonical-JSON rule is the one ``genoarch_schema.canonical`` documents; this package imports it and keeps no copy. SX2 section 2 names the
rule ``sorted-keys-compact-v1`` (``RunSeal.canon``) without defining it; this package binds that label to ``genoarch_schema.canonical.canonical_json``
(keys sorted by UTF-16 code units, no whitespace, ECMAScript number text). The SX2 reference model (``sx2_checks.py``) used Python's
``json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=True)``; the two give the same bytes for ASCII text and for integers, and differ for
non-ASCII text (UNVERIFIED which one the owner wants for the label; the label is carried in every seal so a later change is visible).
"""
from __future__ import annotations

import re
from typing import Any

from genoarch_schema.canonical import MIN_HMAC_KEY_BYTES, canonical_json, hmac_sha256_hex, sha256_hex

CANON_LABEL = "sorted-keys-compact-v1"  # SX2 section 2, RunSeal.canon
ALG = "sha256"  # SX2 section 2, RunSeal.alg
HEX64 = re.compile(r"[0-9a-f]{64}")
SHA256_REF = re.compile(r"sha256:[0-9a-f]{64}")
CASE_REF = re.compile(r"case_[0-9a-f]{12}")
CASE_REF_HEX_CHARS = 12  # SX2 section 2: "case_" + keyed HMAC[:12] (F3-11)

__all__ = [
    "ALG", "CANON_LABEL", "CASE_REF", "HEX64", "MIN_HMAC_KEY_BYTES", "SHA256_REF", "canonical_json", "digest", "is_case_ref", "keyed_case_ref",
]


def digest(obj: Any) -> str:
    """SHA-256 hex digest of the canonical JSON of ``obj``."""
    return sha256_hex(obj)


def keyed_case_ref(case_id: str, key: bytes) -> str:
    """``case_`` plus the first 12 hex characters of HMAC-SHA-256 over the canonical JSON of ``case_id`` (SX2 section 2, F3-11, D-SF3-6).

    The key is the caller's (at least 16 bytes) and is never stored or shown here. The reference is one way: it cannot be turned back into the id.
    The SX2 reference model hashed the raw string; this function hashes its canonical JSON through ``genoarch_schema``, so the 12 characters differ
    from the SX2 fixture values while the form is the same.
    """
    if not isinstance(case_id, str) or not case_id:
        raise ValueError("a case id is a non-empty string")
    return "case_" + hmac_sha256_hex(case_id, key)[:CASE_REF_HEX_CHARS]


def is_case_ref(value: Any) -> bool:
    """True when ``value`` has the keyed case reference form."""
    return isinstance(value, str) and CASE_REF.fullmatch(value) is not None
