"""Item diff between two runs, a pure function (SX2-10; SX2 section 2 ``DiffReport``, section 4 F6c step 4).

SL08 section 4 defines the identity of an evidence item: ``item_key = sha256(stage|subject|predicate|object|source)`` (no pin, value or label, so a
re-run keeps its key) and ``item_hash = sha256(canonical item JSON)``. A diff lists ``{item_key, change, from_hash, to_hash}`` for added, removed and
changed items and an unchanged count; changes are sorted by key and the whole report is hashed, with the inputs that differ listed first (each pin,
then the case hash, then the policy hash, as the reference check C15 reads). Two runs given in a different order produce the same report. SL08's
engine is not a package yet, so the two functions are written here from SL08's description (integration shim: an item is a plain mapping with the
five key fields). Over the reference model's own planted items the changes list is byte-equal to the reference's.

The reference model hashed ``{changes, unchanged_n}`` only; this package hashes the inputs too, so two diffs with the same item changes but different
pins differ in their hash (decision for the owner; listed in the README).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .canon import digest

KEY_FIELDS = ("stage", "subject", "predicate", "object", "source")
CHANGES = ("added", "removed", "changed")
INPUT_KINDS = ("case_hash", "policy_hash", "pin")


class ItemInvalid(ValueError):
    """An item that lacks a key field or whose key field cannot be joined unambiguously."""


def item_key(item: Mapping[str, Any]) -> str:
    """SHA-256 of ``stage|subject|predicate|object|source`` (SL08 section 4). Each field must be a string without the separator."""
    parts = []
    for name in KEY_FIELDS:
        value = item.get(name)
        if not isinstance(value, str) or "|" in value:
            raise ItemInvalid(f"item field {name!r} must be a string without '|'")
        parts.append(value)
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def item_hash(item: Mapping[str, Any]) -> str:
    """SHA-256 of the canonical JSON of the whole item (SL08 section 4)."""
    return digest(dict(item))


def diff_items(old: Iterable[Mapping[str, Any]], new: Iterable[Mapping[str, Any]]) -> Dict[str, Any]:
    """Added, removed and changed items by key, sorted, with the count of unchanged ones. A repeated key inside one list raises ItemInvalid."""
    a, b = _index(old), _index(new)
    changes: List[Dict[str, Optional[str]]] = []
    for key in sorted(set(a) | set(b)):
        if key in a and key not in b:
            changes.append({"item_key": key, "change": "removed", "from_hash": item_hash(a[key]), "to_hash": None})
        elif key in b and key not in a:
            changes.append({"item_key": key, "change": "added", "from_hash": None, "to_hash": item_hash(b[key])})
        elif item_hash(a[key]) != item_hash(b[key]):
            changes.append({"item_key": key, "change": "changed", "from_hash": item_hash(a[key]), "to_hash": item_hash(b[key])})
    unchanged = len(set(a) & set(b)) - sum(1 for c in changes if c["change"] == "changed")
    return {"changes": changes, "unchanged_n": unchanged}


def _index(items: Iterable[Mapping[str, Any]]) -> Dict[str, Mapping[str, Any]]:
    out: Dict[str, Mapping[str, Any]] = {}
    for it in items:
        key = item_key(it)
        if key in out:
            raise ItemInvalid("two items share one item_key")
        out[key] = it
    return out


def diff_inputs(old: Mapping[str, Any], new: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """The inputs that differ between two runs, in a fixed order: pins by resource, then the case hash, then the policy hash.

    SX2 section 2 lists the kinds as ``case_hash|policy_hash|pin``; the reference check C15 says "pins, case hash, policy hash" and this follows the
    reference (both satisfy "inputs first"; the order only has to be fixed so the report hashes the same every time).
    ``old`` and ``new`` hold optional ``case_hash`` and ``policy_hash`` strings and ``pins``: a mapping from resource name to its pinned release text.
    An input present on one side only is a difference (the other side reads None).
    """
    out: List[Dict[str, Any]] = []
    old_pins, new_pins = dict(old.get("pins", {})), dict(new.get("pins", {}))
    for resource in sorted(set(old_pins) | set(new_pins)):
        if old_pins.get(resource) != new_pins.get(resource):
            out.append({"kind": "pin", "resource": resource, "from": old_pins.get(resource), "to": new_pins.get(resource)})
    for kind in ("case_hash", "policy_hash"):
        if old.get(kind) != new.get(kind):
            out.append({"kind": kind, "from": old.get(kind), "to": new.get(kind)})
    return out


@dataclass(frozen=True)
class DiffReport:
    """SX2 section 2 ``DiffReport``: inputs first, then changed items, the unchanged count and the hash over all of it."""

    inputs: Tuple[Dict[str, Any], ...]
    changes: Tuple[Dict[str, Optional[str]], ...]
    unchanged_n: int
    diff_hash: str

    def to_dict(self) -> Dict[str, Any]:
        return {"inputs": [dict(i) for i in self.inputs], "changes": [dict(c) for c in self.changes], "unchanged_n": self.unchanged_n,
                "diff_hash": self.diff_hash}


def build_diff(old_items: Iterable[Mapping[str, Any]], new_items: Iterable[Mapping[str, Any]], old_inputs: Optional[Mapping[str, Any]] = None,
               new_inputs: Optional[Mapping[str, Any]] = None) -> DiffReport:
    """The full report. Order-independent: any order of either item list, and any order of the pins mapping, gives the same hash."""
    inputs = diff_inputs(old_inputs or {}, new_inputs or {})
    body = diff_items(old_items, new_items)
    return DiffReport(tuple(inputs), tuple(body["changes"]), body["unchanged_n"], digest({"inputs": inputs, **body}))


def counts(report: DiffReport) -> Dict[str, int]:
    """Number of added, removed and changed items, and the unchanged count."""
    out = {name: sum(1 for c in report.changes if c["change"] == name) for name in CHANGES}
    out["unchanged"] = report.unchanged_n
    return out


def pins_of(record: Mapping[str, Any]) -> Dict[str, str]:
    """The pinned release text per resource of a run record (``pin`` field, else the pin kind), for ``diff_inputs``."""
    out: Dict[str, str] = {}
    for pin in record.get("resource_pins", []):
        out[str(pin.get("resource"))] = str(pin.get("pin") if pin.get("pin") is not None else pin.get("pin_kind"))
    return out


def inputs_of(record: Mapping[str, Any], policy_hash: Optional[str] = None) -> Dict[str, Any]:
    """The comparable inputs of a record: the recorded profile hash as the policy hash, its case input hashes joined into one digest, and its pins."""
    request = record.get("request", {})
    case_hashes: Sequence[Any] = sorted((request.get("case_input_hashes") or {}).items())
    return {"case_hash": digest(case_hashes) if case_hashes else None, "policy_hash": policy_hash if policy_hash is not None else record.get("profile_hash"),
            "pins": pins_of(record)}
