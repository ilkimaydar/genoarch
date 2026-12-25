"""Hashes. Objects use the platform's canonical JSON (`genoarch_schema.canonical_json`); a fixed text is hashed as its UTF-8 bytes, as the S17
reference does."""

from __future__ import annotations

import hashlib
from typing import Any

from genoarch_schema import sha256_hex


def sha_obj(obj: Any) -> str:
    """`sha256:` plus the digest of the canonical JSON of `obj`."""
    return "sha256:" + sha256_hex(obj)


def sha_text(text: str) -> str:
    """`sha256:` plus the digest of the UTF-8 bytes of `text` (the form of a sign-off's `wording_sha256`)."""
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()
