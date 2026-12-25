"""genoarch_dag: stage registry, planner and in-process runner for the Undiagnosed Disease Platform (SF6 / A10).

Research use only. Standard library only. See the package README for the state table, the worked example and the list of what is not built.
"""
from __future__ import annotations

from ._version import VERSION as __version__
from .backoff import BackoffPolicy
from .clock import Clock, FakeClock, SystemClock, iso_utc, parse_iso_utc
from .enums import (
    ALLOWED_TRANSITIONS,
    STATUS_MEANING,
    TERMINAL_STATUSES,
    AbstentionReason,
    AsofMode,
    AttemptStatus,
    DeterminismClass,
    FailureClass,
    Placement,
    RunStatus,
    SkipCode,
    StageStatus,
    Verdict,
    transitions_markdown,
)
from .errors import (
    ArtifactConflictError,
    BlobCorrupt,
    BlobMissing,
    CycleError,
    DagError,
    DuplicateProducerError,
    DuplicateStageError,
    HoldClosed,
    IllegalTransition,
    InfrastructureError,
    InsufficientCredits,
    LedgerError,
    PlanError,
    PreemptedError,
    RegistryError,
    ReplayError,
    StageCancelled,
    StageFailure,
    StageTimeoutError,
    UnavailableInputsError,
    UnknownHold,
    UnknownStageError,
)
from .gate import GateDecision, GateRequest, GovernanceGate, allow_all_gate
from .hashing import (
    Hasher,
    KeyedHasher,
    PlainHasher,
    canonical_float,
    canonical_json,
    derive_seed,
    hmac_sha256_hex,
    idempotency_key,
    normalise,
    sha256_hex,
)
from .ledger import CreditLedger
from .planner import Edge, Plan, PlanSkip, plan
from .records import (
    Abstention,
    AttemptRecord,
    Denial,
    Failure,
    ResourcePin,
    RunRecord,
    RunRequest,
    Skip,
    StageContext,
    StageResult,
    StageRun,
)
from .registry import DEFAULT_REGISTRY, StageRegistry, StageSpec, stage
from .replay import ReplayReport, StageReplay, replay
from .runner import EMITTED_EVENT_KINDS, CancelToken, EventSink, Runner
from .store import BlobStore, CacheEntry, DirBlobStore, MemoryBlobStore, ResultCache, cache_key

__all__ = [
    "ALLOWED_TRANSITIONS", "DEFAULT_REGISTRY", "EMITTED_EVENT_KINDS", "STATUS_MEANING", "TERMINAL_STATUSES", "Abstention",
    "AbstentionReason", "ArtifactConflictError", "AsofMode", "AttemptRecord", "AttemptStatus", "BackoffPolicy", "BlobCorrupt",
    "BlobMissing", "BlobStore", "CacheEntry", "CancelToken", "Clock", "CreditLedger", "CycleError", "DagError", "Denial",
    "DeterminismClass", "DirBlobStore", "DuplicateProducerError", "DuplicateStageError", "Edge", "EventSink", "Failure",
    "FailureClass", "FakeClock", "GateDecision", "GateRequest", "GovernanceGate", "Hasher", "HoldClosed", "IllegalTransition",
    "InfrastructureError", "InsufficientCredits", "KeyedHasher", "LedgerError", "MemoryBlobStore", "Placement", "PlainHasher",
    "Plan", "PlanError", "PlanSkip", "PreemptedError", "RegistryError", "ReplayError", "ReplayReport", "ResourcePin", "ResultCache",
    "RunRecord", "RunRequest", "RunStatus", "Runner", "Skip", "SkipCode", "StageCancelled", "StageContext", "StageFailure",
    "StageRegistry", "StageReplay", "StageResult", "StageRun", "StageSpec", "StageStatus", "StageTimeoutError", "SystemClock",
    "UnavailableInputsError", "UnknownHold", "UnknownStageError", "Verdict", "allow_all_gate", "cache_key", "canonical_float",
    "canonical_json", "derive_seed", "hmac_sha256_hex", "idempotency_key", "iso_utc", "normalise", "parse_iso_utc", "plan", "replay",
    "sha256_hex", "stage", "transitions_markdown", "__version__",
]
