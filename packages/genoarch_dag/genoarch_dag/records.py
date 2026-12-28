"""Minimal local payload types for stage runs, results and run records.

IMP01 writes the canonical ``genoarch_schema`` in parallel. These dataclasses carry only what the runner needs, use the field names of
SF6 section 2 and of the SF6 synthetic run record, and are meant to be replaced by (or converted to) the schema types after integration:
the README and the IMP02 report list the mapping. Everything here serialises to plain JSON data through ``to_dict``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Mapping

from ._version import ENGINE_NAME, VERSION
from .clock import Clock
from .enums import (
    ALLOWED_TRANSITIONS,
    AbstentionReason,
    AsofMode,
    AttemptStatus,
    DeterminismClass,
    FailureClass,
    Placement,
    RunStatus,
    SkipCode,
    StageStatus,
)
from .errors import IllegalTransition


@dataclass(frozen=True)
class Abstention:
    """A stage ran and found nothing it can support (SF6 section 5). ``origin_*`` and ``via`` are set on propagated abstentions only."""

    reason: AbstentionReason
    detail: str = ""
    next_action: str = ""
    origin_stage: str | None = None
    origin_reason: AbstentionReason | None = None
    via: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "reason": self.reason.value, "detail": self.detail, "next_action": self.next_action,
            "origin_stage": self.origin_stage, "origin_reason": self.origin_reason.value if self.origin_reason else None, "via": list(self.via),
        }


@dataclass(frozen=True)
class Denial:
    """A policy, pin or credit refusal before any work (SF6 section 2: ``denial: { code, resolves_with }``)."""

    code: str
    resolves_with: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.detail, "resolves_with": self.resolves_with}


@dataclass(frozen=True)
class Failure:
    """SF6 section 2: ``failure: { class, retryable }``; ``code`` and ``attempts`` are additions that name the last cause and the tries made."""

    failure_class: FailureClass
    retryable: bool
    code: str | None = None
    attempts: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {"class": self.failure_class.value, "retryable": self.retryable, "code": self.code, "attempts": self.attempts}


@dataclass(frozen=True)
class Skip:
    """Why a stage is SKIPPED."""

    code: SkipCode
    reason: str
    origin_stage: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code.value, "reason": self.reason, "origin_stage": self.origin_stage}


@dataclass(frozen=True)
class ResourcePin:
    """One entry of ``resource_pins[]``. ``resource``, ``pin_kind``, ``asof_mode`` and ``artifact_retained`` are the SF6 synthetic record's
    fields; ``pin``, ``url``, ``retrieved``, ``sha256`` and ``licence_class`` are additions that the crate exporter needs (SF5 4.5)."""

    resource: str
    pin_kind: str
    asof_mode: AsofMode
    artifact_retained: bool
    pin: str | None = None
    url: str | None = None
    retrieved: str | None = None
    sha256: str | None = None
    licence_class: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "resource": self.resource, "pin_kind": self.pin_kind, "asof_mode": self.asof_mode.value, "artifact_retained": self.artifact_retained,
            "pin": self.pin, "url": self.url, "retrieved": self.retrieved, "sha256": self.sha256, "licence_class": self.licence_class,
        }

    @staticmethod
    def from_dict(data: Mapping[str, Any]) -> "ResourcePin":
        """Rebuild a pin from its ``to_dict`` form (a stored run record)."""
        return ResourcePin(
            resource=data["resource"], pin_kind=data["pin_kind"], asof_mode=AsofMode(data["asof_mode"]), artifact_retained=bool(data["artifact_retained"]),
            pin=data.get("pin"), url=data.get("url"), retrieved=data.get("retrieved"), sha256=data.get("sha256"), licence_class=data.get("licence_class"),
        )


_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


@dataclass
class AttemptRecord:
    """One execution try. ``attempt`` counts consumed attempts (a preempted try does not consume one), ``try_no`` counts every try."""

    attempt: int
    try_no: int
    attempt_group: str
    status: AttemptStatus
    seed: int | None = None
    failure_class: FailureClass | None = None
    code: str | None = None
    refunded: bool = False
    credits_held: int = 0
    credits_used: int = 0
    credits_overrun: int = 0
    backoff_s: float | None = None
    started_at: str | None = None
    finished_at: str | None = None
    lease_until: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "attempt": self.attempt, "try_no": self.try_no, "attempt_group": self.attempt_group, "status": self.status.value, "seed": self.seed,
            "failure_class": self.failure_class.value if self.failure_class else None, "code": self.code, "refunded": self.refunded,
            "credits_held": self.credits_held, "credits_used": self.credits_used, "credits_overrun": self.credits_overrun,
            "backoff_s": self.backoff_s, "started_at": self.started_at, "finished_at": self.finished_at, "lease_until": self.lease_until,
        }


@dataclass(frozen=True)
class StageResult:
    """What a stage function returns: outputs, or an abstention, never both. ``credits_used`` is the measured use (None: the hold)."""

    outputs: Mapping[str, Any] | None = None
    abstention: Abstention | None = None
    credits_used: int | None = None

    def __post_init__(self) -> None:
        if (self.outputs is None) == (self.abstention is None):
            raise ValueError("a StageResult holds either outputs or an abstention")
        used = self.credits_used
        if used is not None and (isinstance(used, bool) or not isinstance(used, int) or used < 0):
            raise ValueError("credits_used must be a non-negative integer")

    @staticmethod
    def ok(outputs: Mapping[str, Any], *, credits_used: int | None = None) -> "StageResult":
        """A normal result."""
        return StageResult(outputs=outputs, credits_used=credits_used)

    @staticmethod
    def abstain(reason: AbstentionReason | str, *, detail: str = "", next_action: str = "", credits_used: int | None = None) -> "StageResult":
        """An abstention; ``reason`` must be one of the closed ``AbstentionReason`` values (denial codes are not abstention reasons)."""
        return StageResult(abstention=Abstention(AbstentionReason(reason), detail, next_action), credits_used=credits_used)


@dataclass(frozen=True)
class StageContext:
    """Everything a stage function may use. It holds no case identifiers beyond the run id; ``inputs`` are private copies."""

    run_id: str
    stage: str
    version: str
    attempt: int
    attempt_group: str
    seed: int | None
    params: Mapping[str, Any]
    inputs: Mapping[str, Any]
    resources: Mapping[str, ResourcePin]
    idempotency_key: str
    knowledge_asof: str | None
    clock: Clock
    cancel_requested: Callable[[], bool]


@dataclass
class StageRun:
    """One stage in one run (SF6 section 2 ``StageRun``). Status changes go through ``transition`` so the table in ``enums`` is enforced."""

    stage: str
    version: str
    determinism_class: DeterminismClass
    placement: Placement | None = None
    unit: str | None = None
    resources: tuple[str, ...] = ()
    container: str | None = None
    tolerance: dict[str, float] | None = None
    replay_source: str | None = None
    status: StageStatus = StageStatus.PENDING
    attempt_group: str | None = None
    seed: int | None = None
    idempotency_key: str | None = None
    input_hash: str | None = None
    inputs: list[dict[str, Any]] = field(default_factory=list)
    output_hash: str | None = None
    credits_reserved: int = 0
    credits_settled: int = 0
    attempts: list[AttemptRecord] = field(default_factory=list)
    abstention: Abstention | None = None
    denial: Denial | None = None
    failure: Failure | None = None
    skip: Skip | None = None
    blocked_by: list[dict[str, Any]] = field(default_factory=list)
    cache_hit: bool = False
    started_at: str | None = None
    finished_at: str | None = None
    history: list[dict[str, str]] = field(default_factory=list)

    def transition(self, new: StageStatus, at: str) -> None:
        """Move to ``new`` or raise IllegalTransition; the move and its time are appended to ``history``."""
        if new not in ALLOWED_TRANSITIONS[self.status]:
            raise IllegalTransition(f"{self.stage}: {self.status.value} -> {new.value} is not allowed")
        self.status = new
        self.history.append({"status": new.value, "at": at})

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "stage": self.stage, "version": self.version, "status": self.status.value, "attempt_group": self.attempt_group,
            "determinism_class": self.determinism_class.value, "placement": self.placement.value if self.placement else None, "unit": self.unit,
            "resources": list(self.resources), "seed": self.seed, "container": self.container, "input_hash": self.input_hash,
            "inputs": [dict(i) for i in self.inputs], "output_hash": self.output_hash,
            "credits": {"reserved": self.credits_reserved, "settled": self.credits_settled},
            "attempts": [a.to_dict() for a in self.attempts], "cache_hit": self.cache_hit, "idempotency_key": self.idempotency_key,
            "started_at": self.started_at, "finished_at": self.finished_at, "history": [dict(h) for h in self.history],
        }
        if self.abstention is not None:
            out["abstention"] = self.abstention.to_dict()
        if self.denial is not None:
            out["denial"] = self.denial.to_dict()
        if self.failure is not None:
            out["failure"] = self.failure.to_dict()
        if self.skip is not None:
            out["skip"] = self.skip.to_dict()
        if self.blocked_by:
            out["blocked_by"] = [dict(b) for b in self.blocked_by]
        if self.tolerance is not None:
            out["tolerance"] = dict(self.tolerance)
        if self.replay_source is not None:
            out["replay_source"] = self.replay_source
        return out


@dataclass(frozen=True)
class RunRequest:
    """SF6 section 2 ``RunRequest`` reduced to what an in-process run needs. Case content is passed to ``Runner.run`` separately and is
    never part of the request, so the record holds digests only."""

    case_ref: str
    governance_id: str
    stages: tuple[str, ...]
    ceiling_credits: int
    knowledge_asof: str | None = None
    root_seed: int = 0
    profile_name: str = "default"
    profile_params: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name, value in (("case_ref", self.case_ref), ("governance_id", self.governance_id), ("profile_name", self.profile_name)):
            if not isinstance(value, str) or not _REF.fullmatch(value):
                raise ValueError(f"{name} must be an opaque reference matching {_REF.pattern}")
        object.__setattr__(self, "stages", tuple(self.stages))
        if not self.stages or not all(isinstance(s, str) for s in self.stages):
            raise ValueError("stages must be a non-empty list of stage names")
        if isinstance(self.ceiling_credits, bool) or not isinstance(self.ceiling_credits, int) or self.ceiling_credits < 0:
            raise ValueError("ceiling_credits must be a non-negative integer")
        if isinstance(self.root_seed, bool) or not isinstance(self.root_seed, int):
            raise ValueError("root_seed must be an integer")
        if self.knowledge_asof is not None:
            try:
                if not isinstance(self.knowledge_asof, str) or not _DATE.fullmatch(self.knowledge_asof):
                    raise ValueError
                date.fromisoformat(self.knowledge_asof)
            except ValueError:
                raise ValueError("knowledge_asof must be a calendar date written YYYY-MM-DD") from None

    def to_dict(self, case_input_hashes: Mapping[str, str] | None = None) -> dict[str, Any]:
        return {
            "case_ref": self.case_ref, "governance_id": self.governance_id, "stages": list(self.stages), "knowledge_asof": self.knowledge_asof,
            "ceiling_credits": self.ceiling_credits, "root_seed": self.root_seed,
            "profile": {"name": self.profile_name, "params": {k: dict(v) for k, v in self.profile_params.items()}},
            "case_input_hashes": dict(case_input_hashes or {}),
        }


@dataclass
class RunRecord:
    """Result of a run (SF6 section 2 ``RunRecord``). ``to_dict`` is the JSON document that replay and the crate exporter read."""

    run_id: str
    status: RunStatus
    request: dict[str, Any]
    stage_runs: list[StageRun]
    resource_pins: list[ResourcePin]
    environment: dict[str, Any]
    plan: dict[str, Any]
    ledger: dict[str, Any]
    hash_scheme: str
    profile_hash: str | None
    started_at: str
    finished_at: str | None
    cancel: dict[str, Any] | None = None

    def stage(self, name: str) -> StageRun:
        """The stage run called ``name``; KeyError if the run has none."""
        for sr in self.stage_runs:
            if sr.stage == name:
                return sr
        raise KeyError(name)

    def asof_mode_counts(self) -> dict[str, int]:
        """Number of pins per as-of mode (SF6 synthetic record field of the same name)."""
        counts: dict[str, int] = {}
        for pin in self.resource_pins:
            counts[pin.asof_mode.value] = counts.get(pin.asof_mode.value, 0) + 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "run_id": self.run_id, "status": self.status.value, "hash_scheme": self.hash_scheme, "profile_hash": self.profile_hash,
            "request": self.request, "plan": self.plan, "stage_runs": [s.to_dict() for s in self.stage_runs],
            "resource_pins": [p.to_dict() for p in self.resource_pins], "asof_mode_counts": self.asof_mode_counts(),
            "environment": self.environment, "ledger": self.ledger, "started_at": self.started_at, "finished_at": self.finished_at,
            "engine": {"name": ENGINE_NAME, "version": VERSION},
        }
        if self.cancel is not None:
            out["cancel"] = self.cancel
        return out
