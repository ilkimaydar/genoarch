"""genoarch_entry: the SX1 additions F1b (question-first entry, no patient case) and F1c (consent lifecycle events and propagation).

    from genoarch_entry import AllowList, ReplayStepClient, check_question, run_question

Research use only. Nothing here gives a diagnosis, a recommendation, a dose or a legal opinion, and every example is SYNTHETIC. The package reads no
network, no clock and no environment variable: times and clients are injected. It composes `genoarch_schema` (canonical JSON, the governance record,
denial codes), `genoarch_gov` (the gate, the amendment rule and the record chain) and `genoarch_prov` (the provenance log) by import and copies none of
them. Its tests also import `genoarch_connectors` to cross-check the variant-like screen; the library does not, because that package loads a live
transport.
"""

from __future__ import annotations

from ._version import __version__
from .allowlist import GATE_IDS, AllowEntry, AllowList, AllowListError, allowlist_ci, gates_pass
from .audit import (
    AuditBatch,
    AuditLog,
    AuditRowRefused,
    AuditUnavailable,
    MemorySink,
    UnavailableSink,
    registry,
    verify_rows,
)
from .consent import (
    Actor,
    ConsentCase,
    ConsentEvent,
    ConsentRecordError,
    ConsentResult,
    Receipt,
    asof_replay,
    build_notice,
    expiry_event,
    human_gate,
    parse_event,
)
from .dossier import ENVELOPE_STAGES, AttestationMissing, QuestionRun, run_question
from .egress import EgressCapture, EgressRefused, ReplayStepClient, StepClient, check_outbound, guarded_call
from .ids import variant_like
from .matrix import ARTEFACT_KINDS, EVENT_KINDS, MATRIX, Artefact, matrix_for, matrix_gaps
from .qrecord import QuestionRecord, check_question_invariants, question_record
from .question import QuestionCheck, QuestionSpec, check_question

__all__ = [
    "ARTEFACT_KINDS",
    "ENVELOPE_STAGES",
    "EVENT_KINDS",
    "GATE_IDS",
    "MATRIX",
    "Actor",
    "AllowEntry",
    "AllowList",
    "AllowListError",
    "Artefact",
    "AttestationMissing",
    "AuditBatch",
    "AuditLog",
    "AuditRowRefused",
    "AuditUnavailable",
    "ConsentCase",
    "ConsentEvent",
    "ConsentRecordError",
    "ConsentResult",
    "EgressCapture",
    "EgressRefused",
    "MemorySink",
    "QuestionCheck",
    "QuestionRecord",
    "QuestionRun",
    "QuestionSpec",
    "Receipt",
    "ReplayStepClient",
    "StepClient",
    "UnavailableSink",
    "__version__",
    "allowlist_ci",
    "asof_replay",
    "build_notice",
    "check_outbound",
    "check_question",
    "check_question_invariants",
    "expiry_event",
    "gates_pass",
    "guarded_call",
    "human_gate",
    "matrix_for",
    "matrix_gaps",
    "parse_event",
    "question_record",
    "registry",
    "run_question",
    "variant_like",
    "verify_rows",
]
