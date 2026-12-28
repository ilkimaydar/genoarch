"""An append-only, hash-chained audit log of ids, hashes and codes (integration shim for F2's `gov.audit_append`; SL08 4.6).

F2 is not a package yet, so this is a small local model of what SL08 asks of it: rows that hold ids, hashes and codes only (never free text, never a
note body, a gene label or an address), linked by hash. The chain detects an edited, removed, inserted or reordered row; like every plain hash chain
it cannot detect a rewrite of the whole file or a cut tail unless an `anchor()` taken earlier is kept elsewhere (the same limit `genoarch_prov` states).
"""

from __future__ import annotations

import re
from typing import Any, Optional

from genoarch_prov import GENESIS_HASH, looks_sensitive, parse_utc_timestamp
from genoarch_schema import canonical_json, sha256_hex

from .vocab import ACTIONS_AUDIT

__all__ = ["AuditChain", "AuditRejected", "verify_rows"]

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
_KEY = re.compile(r"[a-z][a-z0-9_]{0,40}")
_FIELDS = ("seq", "at", "action", "actor", "case_id", "version_id", "detail", "prev_hash", "hash")


class AuditRejected(ValueError):
    """A row was refused before it was written. The message names the rule, never the value."""


def _row_hash(row: dict[str, Any]) -> str:
    return sha256_hex({key: value for key, value in row.items() if key != "hash"})


def _check_detail(detail: dict[str, Any]) -> None:
    for key, value in detail.items():
        if not isinstance(key, str) or _KEY.fullmatch(key) is None:
            raise AuditRejected("AU-03: a detail key is a lower-case token")
        if isinstance(value, bool) or (isinstance(value, int) and not isinstance(value, bool)):
            continue
        if not isinstance(value, str) or _ID.fullmatch(value) is None or looks_sensitive(value):
            raise AuditRejected("AU-04: a detail value is a boolean, an integer or an id, hash or code (no free text)")


class AuditChain:
    """In-memory chain. `append` validates first and writes nothing when a rule fails; `rows` are plain dicts in canonical field order."""

    def __init__(self) -> None:
        self._rows: list[dict[str, Any]] = []

    @property
    def rows(self) -> tuple[dict[str, Any], ...]:
        return tuple(dict(row) for row in self._rows)

    @property
    def head_hash(self) -> str:
        return self._rows[-1]["hash"] if self._rows else GENESIS_HASH

    def __len__(self) -> int:
        return len(self._rows)

    def append(
        self, action: str, *, actor: str, case_id: str, at: str, version_id: Optional[str] = None, detail: Optional[dict[str, Any]] = None
    ) -> dict[str, Any]:
        """Append one row and return a copy of it. The caller supplies `at` (no clock is read here)."""
        if action not in ACTIONS_AUDIT:
            raise AuditRejected("AU-01: the action is not one of the audit actions")
        if parse_utc_timestamp(at) is None:
            raise AuditRejected("AU-02: `at` is a real UTC time")
        for name, value in (("actor", actor), ("case_id", case_id), ("version_id", version_id)):
            if value is None and name == "version_id":
                continue
            if not isinstance(value, str) or _ID.fullmatch(value) is None or looks_sensitive(value):
                raise AuditRejected(f"AU-05: {name} is an id")
        detail = dict(detail or {})
        _check_detail(detail)
        row: dict[str, Any] = {
            "seq": len(self._rows) + 1,
            "at": at,
            "action": action,
            "actor": actor,
            "case_id": case_id,
            "version_id": version_id,
            "detail": detail,
            "prev_hash": self.head_hash,
        }
        row["hash"] = _row_hash(row)
        self._rows.append(row)
        return dict(row)

    def anchor(self) -> tuple[int, str]:
        """(row count, head hash): keep it where the writer cannot edit it and pass it to `verify_rows(..., anchor=...)`."""
        return len(self._rows), self.head_hash

    def to_jsonl(self) -> str:
        return "".join(canonical_json(row) + "\n" for row in self._rows)

    @classmethod
    def from_jsonl(cls, text: str) -> "AuditChain":
        """Rebuild a chain from text; a chain that does not verify is refused."""
        import json

        rows = [json.loads(line) for line in text.splitlines()]
        problems = verify_rows(rows)
        if problems:
            raise AuditRejected("AU-06: the chain does not verify (" + ",".join(sorted({code for _, code in problems})) + ")")
        chain = cls()
        chain._rows = [dict(row) for row in rows]
        return chain


def verify_rows(rows: list[dict[str, Any]], *, anchor: Optional[tuple[int, str]] = None) -> list[tuple[int, str]]:
    """Findings as (seq, code): `BAD_FIELDS`, `BAD_SEQ`, `PREV_HASH_MISMATCH`, `HASH_MISMATCH`, `ANCHOR_MISMATCH`. An empty list means the chain holds."""
    problems: list[tuple[int, str]] = []
    prev = GENESIS_HASH
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict) or tuple(sorted(row)) != tuple(sorted(_FIELDS)):
            problems.append((index, "BAD_FIELDS"))
            return problems
        if row["seq"] != index:
            problems.append((index, "BAD_SEQ"))
        if row["prev_hash"] != prev:
            problems.append((index, "PREV_HASH_MISMATCH"))
        if row["hash"] != _row_hash(row):
            problems.append((index, "HASH_MISMATCH"))
        prev = row["hash"]
    if anchor is not None and (len(rows), prev) != tuple(anchor):
        problems.append((len(rows), "ANCHOR_MISMATCH"))
    return problems
