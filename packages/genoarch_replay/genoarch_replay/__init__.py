"""genoarch_replay: cohort batch runs (F6b), third-party run verification, replay and diff (F6c) and group usage rollup (F2a), the SX2 specification.

Research use only. Offline and deterministic: no network, no wall clock, no random numbers; every example is SYNTHETIC. Built on ``genoarch_schema``
(canonical JSON), ``genoarch_dag`` (run records, replay checker, seeds, idempotency keys), ``genoarch_gov`` (per-case gate) and, for the examples,
``genoarch_connectors`` (injected transports and replay fixtures). F6d (local profile) belongs to another build.
"""
from __future__ import annotations

from ._version import __version__
from .admission import Admission, AdmissionContext, CohortPreview, PreviewModel, SubmissionStore, admit, cohort_id_of, gov_case_gate
from .audit import ACTIONS as AUDIT_ACTIONS
from .audit import AuditEvent, AuditRejected, check_event, make_event
from .canon import ALG, CANON_LABEL, canonical_json, digest, is_case_ref, keyed_case_ref
from .catalogue import EIGHT_STAGES, SYNTHETIC_CATALOGUE, StageCatalogue, StageInfo, UnknownStage
from .cohort_view import Cohort, CohortTableRefused, SB13CohortRow, check_cohort_invariants, cohort_of, cohort_rows_csv, ledger_view, lint_columns, progress
from .decisions import ALL_DECISIONS, STATUS, OwnerDecision, decision_table
from .diff import DiffReport, ItemInvalid, build_diff, diff_inputs, diff_items, inputs_of, item_hash, item_key, pins_of
from .ledger import CohortLedger, InsufficientCredits, SL06LedgerRow
from .manifest import CohortManifest, ManifestInvalid, make_manifest, parse_manifest
from .messages import FOOTER, lint_message, render
from .queue import Claim, CohortQueue, QueueError, StageOutcome, StaleClaim, drive
from .register import Advisory, LookupLimitReached, RegisterEntry, RegisterUnreachable, SealRegister
from .replay import PolicyResolution, ReplayGate, ReplayQuota, ReplayRequest, ReplayRequestError, ReplayResult
from .seal import RunSeal, SealError, compute_record_hash, compute_stage_hash, read_seal, seal_record
from .usage import (
    Caller,
    CsvWithheld,
    LabelList,
    LabPlanPreview,
    UsageEvent,
    UsageReport,
    UsageRollup,
    basic_name_check,
    plan_preview,
    privacy_name_check,
    recharge_csv,
    usage_report,
)
from .verify import PinStatus, VerificationReport, record_pin_resolver, verify_record

__all__ = [
    "ALG", "ALL_DECISIONS", "AUDIT_ACTIONS", "CANON_LABEL", "EIGHT_STAGES", "FOOTER", "STATUS", "SYNTHETIC_CATALOGUE", "Admission", "AdmissionContext",
    "Advisory", "AuditEvent", "AuditRejected", "Caller", "Claim", "Cohort", "CohortLedger", "CohortManifest", "CohortPreview", "CohortQueue",
    "CohortTableRefused", "CsvWithheld",
    "DiffReport", "InsufficientCredits", "ItemInvalid", "LabPlanPreview", "LabelList", "LookupLimitReached", "ManifestInvalid", "OwnerDecision",
    "PinStatus", "PolicyResolution", "PreviewModel", "QueueError", "RegisterEntry", "RegisterUnreachable", "ReplayGate", "ReplayQuota", "ReplayRequest",
    "ReplayRequestError", "ReplayResult", "RunSeal", "SB13CohortRow", "SL06LedgerRow", "SealError", "SealRegister", "StageCatalogue", "StageInfo",
    "StageOutcome", "StaleClaim", "SubmissionStore", "UnknownStage", "UsageEvent", "UsageReport", "UsageRollup", "VerificationReport", "__version__",
    "admit", "basic_name_check", "build_diff", "canonical_json", "check_cohort_invariants", "check_event", "cohort_id_of", "cohort_of", "cohort_rows_csv",
    "compute_record_hash", "compute_stage_hash", "decision_table", "diff_inputs", "diff_items", "digest", "drive", "gov_case_gate", "inputs_of",
    "is_case_ref", "item_hash", "item_key", "keyed_case_ref", "ledger_view", "lint_columns", "lint_message", "make_event", "make_manifest",
    "parse_manifest", "pins_of", "plan_preview", "privacy_name_check", "progress", "read_seal", "recharge_csv", "record_pin_resolver", "render",
    "seal_record", "usage_report", "verify_record",
]
