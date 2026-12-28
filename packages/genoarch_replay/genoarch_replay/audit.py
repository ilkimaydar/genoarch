"""Audit events of SX2 (section 4, F6b step 1; acceptance tests G01 and G02).

SX2's "Conflicts" table proposes eight new actions for SF2's closed registry; ``local.export`` belongs to F6d (IMP32), so seven are registered here.
An event holds an action, an outcome and tokens: every detail value is a token of at most 64 characters from ``[A-Za-z0-9_.:-]`` (G01) and no case
reference, member id or free text (G02). The 12 registered detail keys are not listed in the spec text; the keys below are those of the SX2 fixture
``audit_events.synthetic.jsonl`` and are UNVERIFIED as the owner's list.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Mapping

ACTIONS = ("cohort.create", "cohort.resume", "cohort.cancel", "record.verify", "replay.start", "usage.export", "advisory.publish")
OUTCOMES = ("allowed", "denied", "error")
DETAIL_KEYS = ("code", "stage", "n", "tier", "why", "n_stage", "result", "period", "rows", "token", "level", "files")  # 12 keys seen in the SX2 fixture
TOKEN = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
_IDENTIFIER_SHAPE = re.compile(r"case_[0-9a-f]{12}|run_[A-Za-z0-9]{4,}|\s")


class AuditRejected(ValueError):
    """An event that breaks the token rules; nothing is built."""


@dataclass(frozen=True)
class AuditEvent:
    """One audit event: counted once per refused manifest (SX2 section 4, F6b step 1), so SG-3's counter moves once."""

    action: str
    outcome: str
    detail: Mapping[str, str]

    def to_dict(self) -> Dict[str, Any]:
        return {"action": self.action, "detail": dict(self.detail), "outcome": self.outcome}


def make_event(action: str, outcome: str, **detail: Any) -> AuditEvent:
    """Build an event; detail values are turned into text and must then be tokens. Raises AuditRejected for anything else. The error text names the registry
    and never prints the value that was given (VER15-28)."""
    if not isinstance(action, str) or action not in ACTIONS:
        raise AuditRejected("unregistered action")
    if not isinstance(outcome, str) or outcome not in OUTCOMES:
        raise AuditRejected(f"outcome must be one of {OUTCOMES}")
    clean: Dict[str, str] = {}
    for key, value in detail.items():
        if key not in DETAIL_KEYS:
            raise AuditRejected("a detail key is not registered")
        text = str(value)
        if not TOKEN.fullmatch(text) or _IDENTIFIER_SHAPE.search(text):
            raise AuditRejected(f"detail value for {key!r} is not a plain token")
        clean[key] = text
    return AuditEvent(action, outcome, clean)


def check_event(event: Mapping[str, Any]) -> list[str]:
    """Problems found in a stored event dict (G01, G02); empty when clean."""
    problems = []
    if event.get("action") not in ACTIONS:
        problems.append("action_not_registered")
    if event.get("outcome") not in OUTCOMES:
        problems.append("outcome_not_allowed")
    detail = event.get("detail", {})
    for key, value in detail.items():
        if not isinstance(value, str) or not TOKEN.fullmatch(value):
            problems.append(f"detail_not_token:{key}")
        elif _IDENTIFIER_SHAPE.search(value):
            problems.append(f"detail_identifier_shape:{key}")
    return problems
