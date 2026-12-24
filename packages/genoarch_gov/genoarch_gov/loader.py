"""Fail-closed record loader (SF1 section 7: "Gate library, schema or record unavailable or invalid: deny everything").

A record reaches the gate as None, a JSON-like mapping, or a `GovernanceRecord`. Nothing is trusted: an instance is dumped and loaded again
from scratch, so an object built with `model_construct` or altered after construction is judged like any other input. The stored
`audit.entry_hash` is checked before the schema, so an edited record is reported as altered (GOV_HASH_MISMATCH, as the reference gate does) and
not as a schema failure.

Codes: SF1 section 5 has no code for "the record does not load or breaks an invariant". The group stem "No valid governance record. Nothing was
run." fits, so this loader returns GOV_NO_RECORD with the broken invariant ids (INV-xx) or the field paths (never the values) as details. If the
owner wants a separate code, it belongs in genoarch_schema's code list (decision for the integration agent).
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_schema.canonical import sha256_hex
from genoarch_schema.governance import GovCode, GovernanceRecord
from pydantic import ValidationError

_SAFE_PATH_PART = re.compile(r"^[A-Za-z0-9_\[\]-]{1,40}\Z")


class RecordRejected(ValueError):
    """Raised by `load_or_raise` and by `project` when a record cannot be used. Carries the code, a reason and safe details."""

    def __init__(self, rejection: "Rejection") -> None:
        super().__init__(f"{rejection.code.value}: {rejection.reason}")
        self.rejection = rejection

    @property
    def code(self) -> GovCode:
        return self.rejection.code


@dataclass(frozen=True)
class Rejection:
    """Why a record was refused: a `GovCode`, a short reason, and details that are invariant ids or field paths, never values."""

    code: GovCode
    reason: str
    details: tuple[str, ...] = ()


def _paths(exc: ValidationError, limit: int = 20) -> tuple[str, ...]:
    """Invariant ids and field paths of a pydantic error. A path part that is not a short identifier-like token is shown as <invalid_key>."""
    found: set[str] = set()
    for item in exc.errors(include_input=False, include_url=False):
        if item.get("type") == "cgr_invariant":
            rules = (item.get("ctx") or {}).get("rules", "")
            found.update(rule for rule in str(rules).split(",") if re.fullmatch(r"INV-[0-9]{2}[a-z]?", rule))
            continue
        parts = list(item.get("loc", ()))
        if not parts:
            found.add("<record>")
            continue
        found.add(".".join(str(part) if _SAFE_PATH_PART.match(str(part)) else "<invalid_key>" for part in parts))
    return tuple(sorted(found))[:limit]


def _stored_hash_problem(raw: Mapping[str, Any]) -> Optional[Rejection]:
    """A GOV_HASH_MISMATCH rejection when the mapping carries a stored hash that its own content does not reproduce; None otherwise."""
    try:
        audit = raw["audit"]
        stored = audit["entry_hash"]
        body = {key: value for key, value in raw.items()}
        body["audit"] = {key: value for key, value in audit.items() if key != "entry_hash"}
        expected = sha256_hex(body)
    except Exception:  # noqa: BLE001 - a structure that cannot be hashed is reported by the schema step as an invalid record
        return None
    if stored != expected:
        return Rejection(GovCode.GOV_HASH_MISMATCH, "the record does not match its stored hash")
    return None


def _from_mapping(raw: Mapping[str, Any]) -> tuple[Optional[GovernanceRecord], Optional[Rejection]]:
    problem = _stored_hash_problem(raw)
    if problem:
        return None, problem
    try:
        record = GovernanceRecord.model_validate(raw)
    except ValidationError as exc:
        return None, Rejection(GovCode.GOV_NO_RECORD, "the record does not load: it breaks the schema or an invariant", _paths(exc))
    except Exception as exc:  # noqa: BLE001 - fail closed on anything else a hostile structure can provoke
        return None, Rejection(GovCode.GOV_NO_RECORD, "the record could not be read (" + type(exc).__name__ + ")")
    if not record.verify_entry_hash():
        return None, Rejection(GovCode.GOV_HASH_MISMATCH, "the record does not match its stored hash")
    return record, None


def record_data(record: GovernanceRecord) -> dict[str, Any]:
    """The record as JSON-like data, the form that is stored and hashed: an unset `example_marker` is left out (as `hash_body` does)."""
    data = record.model_dump(mode="json", by_alias=True)
    if data.get("example_marker") is None:
        data.pop("example_marker", None)
    return data


def load_record(raw: Any) -> tuple[Optional[GovernanceRecord], Optional[Rejection]]:
    """Load one record: `(record, None)` when it is valid and its hash matches, else `(None, Rejection)`. Never raises for a bad record."""
    if raw is None:
        return None, Rejection(GovCode.GOV_NO_RECORD, "no governance record for this case")
    if isinstance(raw, GovernanceRecord):
        try:
            raw = record_data(raw)
        except Exception as exc:  # noqa: BLE001 - an instance built with model_construct may not even dump
            return None, Rejection(GovCode.GOV_NO_RECORD, "the record could not be read (" + type(exc).__name__ + ")")
    if isinstance(raw, Mapping):
        return _from_mapping(raw)
    return None, Rejection(GovCode.GOV_NO_RECORD, "the governance record is not a record or a JSON object")


def load_or_raise(raw: Any) -> GovernanceRecord:
    """Like `load_record` but raises `RecordRejected` instead of returning the rejection."""
    record, rejection = load_record(raw)
    if record is None:
        raise RecordRejected(rejection if rejection else Rejection(GovCode.GOV_NO_RECORD, "no governance record for this case"))
    return record
