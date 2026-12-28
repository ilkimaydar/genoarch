"""The SL06 hook of the refusal accounting (task SX1-18, the part R12 left out: the review_required hook).

DEFAULT_ASSUMED SX1-D7(a): the V04 picks, 3 ``scope_guard.deny`` rows in 24 hours or 5 ``lint.refuse`` rows in 7 days set ``review_required``. Option (b),
stricter, is a ``Thresholds`` value: with the default values the count is delegated to ``genoarch_runpolicy.review_state`` unchanged, and a test pins that
a hand count with the same values agrees with it. Option (c), a weekly human review, is a process and is not built.

What the hook does. F2b computes the flag; SL06 owns the DENY reason ``scope_guard`` (SX1 section 'Conflicts', audit registry row). ``sl06_decision`` is the
question SL06 asks before it admits a stage: is this stage one of the compound and screening steps (steps 11 to 13, SX1 section 10 row SX1-18) and is the
flag set? Then it answers DENY, reason ``scope_guard``, with the fixed REVIEW_REQUIRED text ("Other steps are not affected"). Every other stage is allowed
here. An unknown stage spelling is not a compound step: the stage tables (VER15-04) decide the spelling, not this hook. Only a person clears the flag
(``genoarch_runpolicy.reinstate``); this module never reinstates.

``review_gate`` is the same question as a ``genoarch_dag`` governance gate. Its code ``GOV_REVIEW_REQUIRED`` is this package's pick (UNVERIFIED: F1 owns the
``GOV_`` namespace).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Callable, Dict, Iterable, Mapping, Optional, Sequence, Tuple

from genoarch_dag import GateDecision, GateRequest, GovernanceGate
from genoarch_runpolicy import refusal as runpolicy_refusal
from genoarch_runpolicy import review_state
from genoarch_runpolicy.audit import parse_utc
from genoarch_runpolicy.refusal import review_message

from .budget_adapters import DEFAULT_ALIASES, StageAliases
from .decisions import label

PAUSED_STEPS: Tuple[str, ...] = ("S11", "S12", "S13")  # SX1 section 10, row SX1-18: "before steps 11 to 13 reach outside users"
DENY_REASON = "scope_guard"
GATE_CODE = "GOV_REVIEW_REQUIRED"


@dataclass(frozen=True)
class Thresholds:
    """Review thresholds. The default is SX1-D7 option a (the V04 picks)."""

    scope_deny_limit: int = runpolicy_refusal.SCOPE_DENY_LIMIT
    scope_deny_window: timedelta = runpolicy_refusal.SCOPE_DENY_WINDOW
    lint_refuse_limit: int = runpolicy_refusal.LINT_REFUSE_LIMIT
    lint_refuse_window: timedelta = runpolicy_refusal.LINT_REFUSE_WINDOW


DEFAULT_THRESHOLDS = Thresholds()


def review_state_for(
    rows: Sequence[Mapping[str, Any]], now: str, thresholds: Thresholds = DEFAULT_THRESHOLDS, last_reinstate: Optional[str] = None
) -> Dict[str, Any]:
    """``{review_required, basis}``. The default thresholds go to ``review_state`` itself; other values are counted here, after the last reinstatement.

    A log row that is not a mapping with a text ``action`` is a ValueError with a fixed text that does not repeat the row (VER23-023)."""
    if any(not isinstance(row, Mapping) or not isinstance(row.get("action"), str) for row in rows):
        raise ValueError("an audit row must be a mapping with an action")
    if thresholds == DEFAULT_THRESHOLDS:
        return review_state(rows, now, last_reinstate)
    current = parse_utc(now)
    start = 0
    for index, row in enumerate(rows):
        if row.get("action") == "scope_guard.reinstate":
            start = index + 1
    floor = parse_utc(last_reinstate) if last_reinstate else None
    live = [r for r in rows[start:] if floor is None or parse_utc(r["at"]) > floor]
    denies = [r for r in live if r["action"] == "scope_guard.deny" and current - parse_utc(r["at"]) <= thresholds.scope_deny_window]
    refusals = [r for r in live if r["action"] == "lint.refuse" and current - parse_utc(r["at"]) <= thresholds.lint_refuse_window]
    if len(denies) >= thresholds.scope_deny_limit:
        return {"review_required": True, "basis": "sg3_24h"}
    if len(refusals) >= thresholds.lint_refuse_limit:
        return {"review_required": True, "basis": "lint_7d"}
    return {"review_required": False, "basis": None}


@dataclass(frozen=True)
class Sl06Decision:
    """The answer SL06 reads: allow, or deny with reason ``scope_guard``, the fixed text and the basis of the flag."""

    allow: bool
    reason: Optional[str]
    text: Optional[str]
    basis: Optional[str]
    labels: Tuple[str, ...]


def is_paused_step(stage: str, aliases: StageAliases = DEFAULT_ALIASES, paused: Iterable[str] = PAUSED_STEPS) -> bool:
    """True when the stage, in either spelling, is one of the paused steps. An unknown spelling is not."""
    s_id = aliases.sid_of(stage) or stage
    return s_id in set(paused)


def sl06_decision(
    stage: str,
    rows: Sequence[Mapping[str, Any]],
    now: str,
    *,
    aliases: StageAliases = DEFAULT_ALIASES,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    last_reinstate: Optional[str] = None,
) -> Sl06Decision:
    """Allow a stage, or deny it with the SL06 reason ``scope_guard`` when it is a paused step and the review flag is set."""
    marks = (label("SX1-D7"),)
    if not is_paused_step(stage, aliases):
        return Sl06Decision(True, None, None, None, marks)
    state = review_state_for(rows, now, thresholds, last_reinstate)
    if not state["review_required"]:
        return Sl06Decision(True, None, None, None, marks)
    return Sl06Decision(False, DENY_REASON, review_message(state), state["basis"], marks)


def review_gate(
    rows_of: Callable[[], Sequence[Mapping[str, Any]]],
    now_of: Callable[[], str],
    *,
    aliases: StageAliases = DEFAULT_ALIASES,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> GovernanceGate:
    """The same question as a ``genoarch_dag`` gate. ``rows_of`` and ``now_of`` are injected, so the gate reads no clock."""

    def gate(request: GateRequest) -> GateDecision:
        decision = sl06_decision(request.stage, rows_of(), now_of(), aliases=aliases, thresholds=thresholds)
        if decision.allow:
            return GateDecision.allow()
        return GateDecision.deny(GATE_CODE, "reinstate", decision.text or "")

    return gate
