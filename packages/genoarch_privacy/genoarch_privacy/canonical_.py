"""Hashing of static content, built on the sibling package's canonical JSON rule (one rule for every hash in the platform)."""
from __future__ import annotations

from typing import Any

from genoarch_schema.canonical import sha256_hex


def sha256_of(obj: Any) -> str:
    """Lower-case hex SHA-256 of the canonical JSON of `obj`."""
    return sha256_hex(obj)
