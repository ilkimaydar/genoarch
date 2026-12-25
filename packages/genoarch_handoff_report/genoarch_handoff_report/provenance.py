"""Provenance references and the audit sink (IFC02 adapters AD04 and AD30; theme TH11 and TH25; rows IF02-011, IF02-012, IF02-037, IF02-045, IF02-101,
IF02-110, IF02-126).

`genoarch_prov` identifies an event by `(run_id, seq)` with `seq` an integer. The specifications write `prov_event:3001`, a plain integer or `_prov: 41`. A
reference
becomes the integer and the run id travels beside it. S05 says `evidence_ids` where S08 says `evidence_edge_ids`; the rename is one function.

Audit lines (consent events, refusals, review actions) stay outside the provenance chain: `EVENT_KINDS` is closed and the audit-action registry SF2 is not
built.
A line holds an action, a case reference, a time, a code and a row id, nothing else.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

from genoarch_entry.audit import SF2_ACTIONS as ENTRY_ACTIONS
from genoarch_prov import EVENT_KINDS
from genoarch_replay.audit import ACTIONS as REPLAY_ACTIONS
from genoarch_review.vocab import ACTIONS_AUDIT as REVIEW_ACTIONS
from genoarch_runpolicy.audit import SF2_ACTIONS as RUNPOLICY_ACTIONS
from genoarch_schema import canonical_json

from .codes import HandoffRefusal
from .picks import default_assumed

_PROV = re.compile(r"^(?:prov_event:)?([0-9]+)$")
_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")
_UTC = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")
ALLOWED_FIELDS = ("action", "case_ref", "at", "code", "row_id")
# SX1 section 2 and SL08 section 2 name these audit actions (IF02-101, IF02-126). The registry that should own them (SF2) is not built, so each producer
# package carries
# its own list (VER15-17 to VER15-20); the sink accepts the union of the specification names and those four lists, and none of them is a provenance event kind.
SPEC_ACTIONS = (
    "consent.event",
    "consent.propagate",
    "lint.refuse",
    "scope_guard.deny",
    "scope_guard.reinstate",
    "note.create",
    "note.delete",
    "review.submit",
    "review.second_read",
    "review.endorse",
    "review.lock",
    "review.reopen",
    "review.withdraw",
)
KNOWN_ACTIONS = tuple(sorted(set(SPEC_ACTIONS) | set(ENTRY_ACTIONS) | set(RUNPOLICY_ACTIONS) | set(REPLAY_ACTIONS) | set(REVIEW_ACTIONS)))


@default_assumed("TH11")
def prov_seq(ref: Any) -> int:
    """The integer sequence of a provenance reference: an integer (not a bool), `3001` or `prov_event:3001`. Anything else raises `HR-PROV-REF`.
    DEFAULT_ASSUMED TH11."""
    if isinstance(ref, bool):
        raise HandoffRefusal("HR-PROV-REF")
    if isinstance(ref, int):
        if ref < 0:
            raise HandoffRefusal("HR-PROV-REF")
        return ref
    match = _PROV.match(ref.strip()) if isinstance(ref, str) else None
    if match is None:
        raise HandoffRefusal("HR-PROV-REF")
    return int(match.group(1))


def prov_seqs(refs: Any) -> list[int]:
    """The sequences of a list of references, in order and without repeats."""
    if not isinstance(refs, (list, tuple)):
        raise HandoffRefusal("HR-PROV-REF")
    seen: dict[int, None] = {}
    for ref in refs:
        seen[prov_seq(ref)] = None
    return list(seen)


def rename_evidence_ids(record: Mapping[str, Any], *, to: str = "evidence_ids") -> dict[str, Any]:
    """S08's `evidence_edge_ids` as S05's `evidence_ids` (or the reverse with `to="evidence_edge_ids"`). A record that already has the target name is
    refused."""
    source, target = ("evidence_edge_ids", "evidence_ids") if to == "evidence_ids" else ("evidence_ids", "evidence_edge_ids")
    if source in record and target in record:
        raise HandoffRefusal("HR-PROV-REF")
    return {(target if key == source else key): value for key, value in record.items()}


def audit_line(event: Mapping[str, Any]) -> dict[str, str]:
    """One audit line from an event, or a refusal. Only the five allowed fields may be present, each a plain token; `action` must be a named audit action.

    Nothing is dropped silently: an extra field (a name, a sentence, a hash of a person) is a refusal. `at` is supplied by the caller and must be UTC text.
    """
    if set(event) - set(ALLOWED_FIELDS):
        raise HandoffRefusal("HR-AUDIT-FIELD")
    line: dict[str, str] = {}
    for name in ALLOWED_FIELDS:
        if name not in event:
            continue
        value = event[name]
        ok = isinstance(value, str) and (_UTC.match(value) if name == "at" else _TOKEN.match(value))
        if not ok:
            raise HandoffRefusal("HR-AUDIT-VALUE")
        line[name] = value
    if "action" not in line or line["action"] not in KNOWN_ACTIONS:
        raise HandoffRefusal("HR-AUDIT-ACTION")
    return line


class AuditSink:
    """An in-memory audit log kept outside the provenance chain. `append` returns the canonical JSON line; the caller decides where lines are written."""

    def __init__(self) -> None:
        self._lines: list[str] = []

    def append(self, event: Mapping[str, Any]) -> str:
        """Validate and store one line; returns it as canonical JSON text."""
        text = canonical_json(audit_line(event))
        self._lines.append(text)
        return text

    @property
    def lines(self) -> tuple[str, ...]:
        """The stored lines in order."""
        return tuple(self._lines)


def audit_actions_in_chain() -> list[str]:
    """The audit actions that are also provenance event kinds. It must be empty: audit lines never enter the chain, so a replay stays byte-stable."""
    return [action for action in KNOWN_ACTIONS if action in EVENT_KINDS]


__all__ = [
    "ALLOWED_FIELDS",
    "KNOWN_ACTIONS",
    "SPEC_ACTIONS",
    "AuditSink",
    "audit_actions_in_chain",
    "audit_line",
    "prov_seq",
    "prov_seqs",
    "rename_evidence_ids",
]
