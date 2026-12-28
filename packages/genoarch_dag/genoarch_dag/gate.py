"""Governance gate contract. F1's ``gov.check`` decides every egress, persistence and model call (SF6 section 2); a deny becomes DENIED.

The gate here is a plain callable so that the real F1 check can be plugged in. The request carries no case content, only identifiers
and declarations. A gate that raises, or that denies without a ``GOV_*`` code, is treated as a denial (fail closed).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from .enums import Placement

GOV_CODE = re.compile(r"GOV_[A-Z0-9_]{1,60}")
GATE_ERROR_CODE = "GOV_GATE_ERROR"


@dataclass(frozen=True)
class GateRequest:
    """What the gate may look at before a stage is dispatched."""

    run_id: str
    stage: str
    version: str
    governance_id: str
    placement: Placement
    resources: tuple[str, ...]
    knowledge_asof: str | None
    attempt_group: str


@dataclass(frozen=True)
class GateDecision:
    """Allow, or deny with a ``GOV_*`` code and what would let the stage proceed."""

    allowed: bool
    code: str | None = None
    resolves_with: str = ""
    detail: str = ""

    @staticmethod
    def allow() -> "GateDecision":
        return GateDecision(True)

    @staticmethod
    def deny(code: str, resolves_with: str = "", detail: str = "") -> "GateDecision":
        return GateDecision(False, code, resolves_with, detail)


GovernanceGate = Callable[[GateRequest], GateDecision]


def allow_all_gate(request: GateRequest) -> GateDecision:
    """A gate that allows everything. For tests and the worked example only; production wiring must pass F1's check."""
    return GateDecision.allow()


def normalise_decision(raw: object) -> GateDecision:
    """Return ``raw`` if it is a well-formed decision, else a GOV_GATE_ERROR denial."""
    if not isinstance(raw, GateDecision):
        return GateDecision.deny(GATE_ERROR_CODE, "fix the governance gate; it returned something that is not a GateDecision")
    if raw.allowed:
        return raw
    if raw.code is None or not GOV_CODE.fullmatch(raw.code):
        return GateDecision.deny(GATE_ERROR_CODE, "the governance gate denied without a GOV_* code", detail="gate denied without a valid code")
    return raw
