"""Keys and hashes of SL08 2.2, built on the canonical JSON of `genoarch_schema` (imported, never copied).

* `item_key = sha256(stage|subject|predicate|object|source)`: no pin, value or label, so a re-run keeps its key. The fields are joined with a pipe, so a
  field that contains a pipe is refused (otherwise two different tuples could give one text).
* `item_hash = sha256(canonical item JSON)`.
* `bound_sha256 = sha256(content_sha256 | decisions_sha256 | review_policy)`, joined the same way.
All digests are lower-case hex, 64 characters. Nothing here reads a clock, a file or the network.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from typing import Any

from genoarch_schema import canonical_json, sha256_hex

__all__ = ["bound_sha256", "decisions_sha256", "item_hash", "item_key", "join_hash", "sha256_text", "statement_sha256"]


def sha256_text(text: str) -> str:
    """Lower-case hex SHA-256 of the UTF-8 bytes of `text`."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def join_hash(*parts: str) -> str:
    """SHA-256 of the parts joined with a pipe; a part that contains a pipe is refused so the join is unambiguous."""
    for part in parts:
        if not isinstance(part, str) or "|" in part:
            raise ValueError("a hash part must be a string without a pipe")
    return sha256_text("|".join(parts))


def item_key(stage: str, subject: str, predicate: str, object_: str, source: str) -> str:
    """The stable key of one evidence item (SL08 2.2)."""
    return join_hash(stage, subject, predicate, object_, source)


def item_hash(item: Any) -> str:
    """The hash of one evidence item: SHA-256 of its canonical JSON (a pydantic model or a JSON-like mapping)."""
    return sha256_hex(item)


def decisions_sha256(decisions: Iterable[Any]) -> str:
    """The hash of a set of current decisions, independent of their order.

    Each decision is a pydantic model or a mapping; the second-read block is left out because a second read happens after the hash is bound.
    """
    rows = []
    for decision in decisions:
        data = decision.model_dump(mode="json", by_alias=True) if hasattr(decision, "model_dump") else dict(decision)
        data = {key: value for key, value in data.items() if key != "second_read"}
        rows.append(data)
    rows.sort(key=lambda row: canonical_json(row))
    return sha256_hex(rows)


def bound_sha256(content_sha256: str, decisions_digest: str, review_policy: str) -> str:
    """The hash a sign-off is bound to: the evidence, the decisions and the review policy (SL08 2.2)."""
    return join_hash(content_sha256, decisions_digest, review_policy)


def statement_sha256(statement: Mapping[str, Any] | str) -> str:
    """The hash of the sign-off statement a reviewer was shown (text or a mapping); the wording itself is an owner decision (D-SL08-4)."""
    return sha256_text(statement) if isinstance(statement, str) else sha256_hex(statement)
