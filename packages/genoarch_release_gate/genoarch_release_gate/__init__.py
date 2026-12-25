"""genoarch_release_gate: the leftovers of SL10's quality and release gate that `genoarch_qa` does not hold (tasks 1, 2, 3, 5, 6, 8, 10 and 13).

Research use only. Nothing here gives a diagnosis, a treatment, a dose or a clinical result; a green gate means the registered checks were met, not
that an output is right. The package composes `genoarch_qa` (registry, verdict engine, golden comparison, leakage record, lint), `genoarch_schema`,
`genoarch_dag` (the one digest function) and `genoarch_resources` (licence classes) by import and copies none of them. Owner decisions that SL10
leaves open are built as their recommended default and labelled DEFAULT_ASSUMED in `constants.GateSettings`. It opens no connection, reads no clock
and uses no random number.
"""

from ._version import __version__
from .approval import ApprovalOutcome, approve_update, changes_approved, distinct_approvers, judge_update
from .constants import DECISIONS, DEFAULT_ASSUMED, DEFAULT_SETTINGS, GateSettings
from .coverage import CoverageReport, coverage_report, registry_for_gate
from .hashing import digest, with_prefix
from .model_registry import (
    FIRST_ENTRY_NAME,
    GoldenAcceptance,
    LicenceRow,
    Lineage,
    ModelRegistry,
    ModelVersion,
    PromotionResult,
    RegistryError,
    seed_first_entry,
)
from .overlap import (
    CaseRow,
    IndexRow,
    QuoteDecision,
    build_leakage_record,
    declared_from,
    deletion_units,
    ece,
    mantel_haenszel_difference,
    overlap_flags,
    overlap_label,
    quote_decision,
    reference_date,
)
from .phase_b import PHASE_B_ROWS, UNSET, Corpus, EventRecord, LabelSource, PhaseBRow, Readiness, build_corpus, readiness, readiness_table
from .release_notes import EarlierRelease, NotesInput, lint_notes, render_release_notes
from .t3 import (
    ReplayUnavailable,
    T3Report,
    attribute_cases,
    delta_with_integrity,
    manifest_digest,
    r0_integrity,
    refusing_replay,
    replay_case,
    run_t3,
    synthetic_t3_case,
    t3_measurement,
)

__all__ = [
    "ApprovalOutcome",
    "CaseRow",
    "Corpus",
    "CoverageReport",
    "DECISIONS",
    "DEFAULT_ASSUMED",
    "DEFAULT_SETTINGS",
    "EarlierRelease",
    "EventRecord",
    "FIRST_ENTRY_NAME",
    "GateSettings",
    "GoldenAcceptance",
    "IndexRow",
    "LabelSource",
    "LicenceRow",
    "Lineage",
    "ModelRegistry",
    "ModelVersion",
    "NotesInput",
    "PHASE_B_ROWS",
    "PhaseBRow",
    "PromotionResult",
    "QuoteDecision",
    "Readiness",
    "RegistryError",
    "ReplayUnavailable",
    "T3Report",
    "UNSET",
    "__version__",
    "approve_update",
    "attribute_cases",
    "build_corpus",
    "build_leakage_record",
    "changes_approved",
    "coverage_report",
    "declared_from",
    "delta_with_integrity",
    "deletion_units",
    "digest",
    "distinct_approvers",
    "ece",
    "judge_update",
    "lint_notes",
    "manifest_digest",
    "mantel_haenszel_difference",
    "overlap_flags",
    "overlap_label",
    "quote_decision",
    "r0_integrity",
    "readiness",
    "readiness_table",
    "reference_date",
    "refusing_replay",
    "registry_for_gate",
    "render_release_notes",
    "replay_case",
    "run_t3",
    "seed_first_entry",
    "synthetic_t3_case",
    "t3_measurement",
    "with_prefix",
]
