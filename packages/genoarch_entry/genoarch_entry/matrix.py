"""F1c: the artefact registry and the event-by-artefact matrix (SX1 section 2 `Matrix`, section 4 F1c; task SX1-08).

Five event kinds meet eight artefact kinds; every cell holds one action, and an empty cell is a build failure (`matrix_gaps`) and, at run time, a blocked
artefact with an alert (the engine in `consent.py`). The actions are purged (queued for deletion within seven days), blocked, marked, stopped, ended,
suspended, or none. The cells follow the reference file `sx1_ref.py` (the specification gives the prose, not the table); where the prose and the table
could differ the table was checked against the prose: withdrawal queues runs, caches, sign-offs and relative links for deletion, ends grants, stops
watches and invalidates prepared exports; a sent export cannot be recalled, so it is marked `consent_void` and a notice to the recipient falls due.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

EVENT_KINDS: Tuple[str, ...] = ("withdrawn", "scope_changed", "recontact_changed", "expired", "relative_withdrawn")
ARTEFACT_KINDS: Tuple[str, ...] = ("case_run", "derived_cache", "export_prepared", "export_sent", "watch", "grant", "signoff", "relative_linked")
ACTIONS: Tuple[str, ...] = ("purged", "blocked", "marked", "stopped", "ended", "suspended", "none")
SCOPE_NAMES: Tuple[str, ...] = ("reanalysis_watch", "sharing", "ancestry_stratification", "drug_development_research", "method_development")
PURGE_DAYS = 7  # SX1 section 4 F1c: "within 7 days including backups (SF1)"
FORBIDDEN_STATES = frozenset({"user_says_withdrawn"})  # the researcher's own statement (SL08, OD-144 a); the platform never writes it

_NONE_ROW = {kind: "none" for kind in ARTEFACT_KINDS}

MATRIX: Mapping[str, Mapping[str, str]] = {
    "withdrawn": {
        "case_run": "purged",
        "derived_cache": "purged",
        "export_prepared": "blocked",
        "export_sent": "marked",
        "watch": "stopped",
        "grant": "ended",
        "signoff": "purged",
        "relative_linked": "purged",
    },
    "expired": {
        "case_run": "none",
        "derived_cache": "none",
        "export_prepared": "blocked",
        "export_sent": "none",
        "watch": "stopped",
        "grant": "suspended",
        "signoff": "none",
        "relative_linked": "none",
    },
    "recontact_changed": dict(_NONE_ROW),
    "relative_withdrawn": dict(_NONE_ROW, relative_linked="purged"),
    "scope_changed": dict(_NONE_ROW),  # the cell for a scope change depends on the scope removed: SCOPE_RULES overlays it
}
SCOPE_RULES: Mapping[str, Mapping[str, str]] = {
    "reanalysis_watch": {"watch": "stopped"},
    "sharing": {"export_prepared": "blocked", "export_sent": "marked"},
    "ancestry_stratification": {},
    "drug_development_research": {},
    "method_development": {},
}
NEW_STATE: Mapping[str, str] = {
    "purged": "purge_queued",
    "blocked": "invalidated",
    "marked": "consent_void",
    "stopped": "stopped",
    "ended": "ended",
    "suspended": "suspended",
}
_TOKEN = re.compile(r"[A-Za-z0-9_.:\-]{1,64}")


class Artefact:
    """One derived thing the platform holds for a case: a run, a cache, an export, a watch, a grant, a sign-off or a relative link.

    `state` is the platform's own word for it; for a sent export the researcher's word (`user_says_sent`) stays, and the platform adds `consent_void` and
    `recipient_notice_due` beside it.
    """

    __slots__ = ("id", "kind", "state", "flags", "relative_ref", "consent_void", "recipient_notice_due", "purge_due", "purge_event_id")

    def __init__(self, raw: Mapping[str, Any]) -> None:
        for key in ("id", "kind", "state"):
            if not isinstance(raw.get(key), str) or _TOKEN.fullmatch(raw[key]) is None:
                raise ValueError("artefact field %r must be a short token" % key)
        flags = raw.get("flags", [])
        if not isinstance(flags, list) or any(not isinstance(f, str) or _TOKEN.fullmatch(f) is None for f in flags):
            raise ValueError("artefact flags must be a list of short tokens")
        ref = raw.get("relative_ref")
        if ref is not None and (not isinstance(ref, str) or _TOKEN.fullmatch(ref) is None):
            raise ValueError("relative_ref must be a short token")
        self.id: str = raw["id"]
        self.kind: str = raw["kind"]
        self.state: str = raw["state"]
        self.flags: List[str] = list(flags)
        self.relative_ref: Optional[str] = ref
        self.consent_void: bool = bool(raw.get("consent_void", False))
        self.recipient_notice_due: bool = bool(raw.get("recipient_notice_due", False))
        self.purge_due: Optional[str] = raw.get("purge_due")
        self.purge_event_id: Optional[str] = raw.get("purge_event_id")

    def copy(self) -> "Artefact":
        return Artefact(self.to_dict())

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"id": self.id, "kind": self.kind, "state": self.state}
        if self.flags:
            out["flags"] = list(self.flags)
        if self.relative_ref is not None:
            out["relative_ref"] = self.relative_ref
        if self.consent_void:
            out["consent_void"] = True
        if self.recipient_notice_due:
            out["recipient_notice_due"] = True
        if self.purge_due is not None:
            out["purge_due"] = self.purge_due
        if self.purge_event_id is not None:
            out["purge_event_id"] = self.purge_event_id
        return out


def matrix_for(kind: str, scope_removed: Sequence[str] = (), matrix: Mapping[str, Mapping[str, str]] = MATRIX) -> Dict[str, str]:
    """The action row for one event: artefact kind to action. A kind that the matrix does not know gives an empty row, so every cell reads as a gap."""
    row = dict(matrix.get(kind, {}))
    if kind == "scope_changed":
        for scope in scope_removed:
            row.update(SCOPE_RULES.get(scope, {}))
    return row


def matrix_gaps(matrix: Mapping[str, Mapping[str, str]] = MATRIX) -> List[Tuple[str, str]]:
    """The (event kind, artefact kind) cells with no action, in table order. CI fails on a non-empty list (F1C-5.06, F1C-5.07).

    Cells that name an action outside the closed list also count as gaps, as does a scope rule that names an unknown artefact kind or action.
    """
    gaps: List[Tuple[str, str]] = []
    for event_kind in EVENT_KINDS:
        row = matrix.get(event_kind, {})
        for artefact_kind in ARTEFACT_KINDS:
            if row.get(artefact_kind) not in ACTIONS:
                gaps.append((event_kind, artefact_kind))
    for scope in SCOPE_NAMES:
        for artefact_kind, action in SCOPE_RULES.get(scope, {}).items():
            if artefact_kind not in ARTEFACT_KINDS or action not in ACTIONS:
                gaps.append(("scope_changed", artefact_kind))
    return gaps
