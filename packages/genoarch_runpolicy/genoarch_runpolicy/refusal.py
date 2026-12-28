"""F2b refusal accounting (SX1 section 4, task SX1-18): one event per refusal, `review_required`, and human-only reinstatement.

Each refusal writes one audit event, `lint.refuse` or `scope_guard.deny`, with the four detail keys `stage`, `rule`, `target`, `library`, all short
tokens. The event never holds the refused text. Three `scope_guard.deny` rows in 24 hours, or five `lint.refuse` rows in seven days (V04's picks, SX1-D7
option a) set `review_required`; the flag stays set until an operator in a human session at assurance level 2 reinstates, which writes one
`scope_guard.reinstate` row and restarts the count. The `scope_guard.deny` rows are written by SG-2's admission guard (not in this package); this module
counts them. SL06 task 9 reads the flag (its hook is not in this package: `review_state` is the pure function it would call).

A failed audit write is not swallowed: `guarded_release` lets the error out, so a caller never releases an output whose refusal could not be recorded
(SX1 section 7, "audit chain unavailable: fail closed").
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, Mapping, Optional, Sequence, Tuple

from .audit import AuditLog, parse_utc
from .guard import LIBRARY_ID, GuardResult, check_output
from .texts import render

SCOPE_DENY_LIMIT = 3  # V04 SG-3 pick named in SX1 section 4
SCOPE_DENY_WINDOW = timedelta(hours=24)
LINT_REFUSE_LIMIT = 5
LINT_REFUSE_WINDOW = timedelta(days=7)
REINSTATE_ROLE = "operator"


@dataclass(frozen=True)
class Actor:
    """Who is acting. `kind` is `human_session`, `service` or `system`; `aal` is the authentication assurance level; `role` and `caps` are as granted."""

    kind: str
    aal: int = 0
    role: Optional[str] = None
    caps: Tuple[str, ...] = ()


def human_gate(actor: Actor, *, role: str) -> Optional[str]:
    """None when `actor` may act, else a refusal code: `needs_human_session`, `needs_mfa` or `not_permitted` (SX1 section 4 F1c and F2b)."""
    if actor.kind != "human_session":
        return "needs_human_session"
    if actor.aal < 2:
        return "needs_mfa"
    if actor.role != role:
        return "not_permitted"
    return None


def refuse(
    log: AuditLog, *, stage: str, rule: str, target: str, at: str, action: str = "lint.refuse", actor_type: str = "user", library: str = LIBRARY_ID
) -> int:
    """Write one refusal event (`lint.refuse` or `scope_guard.deny`) and return its `seq`. Nothing but four tokens is stored."""
    if action not in ("lint.refuse", "scope_guard.deny"):
        raise ValueError("a refusal event is lint.refuse or scope_guard.deny")
    return log.append(action, at=at, actor_type=actor_type, outcome="denied", stage=stage, rule=rule, target=target, library=library)


def guarded_release(log: AuditLog, *, stage: str, target: str, output: Any, at: str) -> Tuple[bool, Any]:
    """Run the guard over an output. A pass returns `(True, output)` unchanged and writes nothing. Any hit writes exactly one `lint.refuse` event (the
    first hit's rule) and returns `(False, refusal)` where the refusal is the fixed text with no part of the original."""
    result: GuardResult = check_output(output)
    if result.passed:
        return True, output
    rule = result.hits[0].rule_id
    refuse(log, stage=stage, rule=rule, target=target, at=at)
    return False, {"refused": True, "message": render("GUARD_REFUSED", rule=rule), "rule": rule}


def _rows_after_last_reinstatement(rows: Sequence[Mapping[str, Any]], last_reinstate: Optional[str]) -> Iterable[Mapping[str, Any]]:
    start = 0
    for index, row in enumerate(rows):
        if row.get("action") == "scope_guard.reinstate":
            start = index + 1
    floor: Optional[datetime] = parse_utc(last_reinstate) if last_reinstate else None
    return [r for r in rows[start:] if floor is None or parse_utc(r["at"]) > floor]


def review_state(rows: Sequence[Mapping[str, Any]], now: str, last_reinstate: Optional[str] = None) -> Dict[str, Any]:
    """`{review_required, basis}` from audit rows: 3 `scope_guard.deny` within 24 hours or 5 `lint.refuse` within 7 days, counted after the last
    `scope_guard.reinstate` row (and after `last_reinstate`, a time, when one is given). `now` is passed in: the function never reads a clock."""
    current = parse_utc(now)
    live = _rows_after_last_reinstatement(list(rows), last_reinstate)
    denies = [r for r in live if r["action"] == "scope_guard.deny" and current - parse_utc(r["at"]) <= SCOPE_DENY_WINDOW]
    refusals = [r for r in live if r["action"] == "lint.refuse" and current - parse_utc(r["at"]) <= LINT_REFUSE_WINDOW]
    if len(denies) >= SCOPE_DENY_LIMIT:
        return {"review_required": True, "basis": "sg3_24h"}
    if len(refusals) >= LINT_REFUSE_LIMIT:
        return {"review_required": True, "basis": "lint_7d"}
    return {"review_required": False, "basis": None}


def review_message(state: Mapping[str, Any]) -> Optional[str]:
    """The fixed REVIEW_REQUIRED text when the flag is set, else None."""
    return render("REVIEW_REQUIRED") if state.get("review_required") else None


def reinstate(log: AuditLog, actor: Actor, at: str) -> Tuple[bool, Optional[str]]:
    """Clear `review_required`: only an operator in a human session at aal 2 may. Writes one `scope_guard.reinstate` row on success, nothing on refusal."""
    code = human_gate(actor, role=REINSTATE_ROLE)
    if code:
        return False, code
    log.append("scope_guard.reinstate", at=at, actor_type="operator")
    return True, None
