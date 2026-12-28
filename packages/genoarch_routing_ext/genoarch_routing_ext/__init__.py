"""Genoarch Step 8 routing extensions (research use only, drafts only).

Adds to `genoarch_routing` (S08 and SB7 8d to 8h): the attestation store (S08 task 2), alert notices and the look state (S08 task 10), the curator worksheet
(S08 task 11), the withdrawal guide and data-sharing notice (S08 task 14), the deposit gates (SB7-04), the ClinVar-table writer (SB7-03), the archive checklists
(SB7-06), the cohort intake (SB7-07), the tool-table importers (SB7-09), the match worksheet (SB7-13) and the reclassification monitor (SB7-17).

Every task that depends on an owner decision or a licence reading is built under the specification's recommended default, and its output carries a
`default_assumed` entry labelled DEFAULT_ASSUMED with the decision id. Nothing here submits, sends, fetches or schedules anything, and no function
reads a clock.
"""

from .alerts import digest_notices, make_notice, run_look
from .archive_checklists import build_checklists, check_files
from .attestation_store import AttestationStore, HumanSession, audit_flags, share_consent, wording_hash
from .clinvar_table import load_template, template_hash, write_clinvar_table
from .cohort_intake import intake, qualifying_hits, related_pairs, run_intake_and_test
from .common_ext import scan_words, wording_findings
from .curator import build_worksheet, progress, record_reviews
from .deposit_gates import NoEgress, from_s17_signoff, gated_deposit, package_validity, sf3_check
from .match_worksheet import best_match_average, make_synthetic_null, worksheet
from .reclass_monitor import monitor, signed_from_s17
from .settings import (
    DEFAULT_ASSUMED,
    AlertPolicy,
    AttestationPolicy,
    ClassSourcePolicy,
    CohortPolicy,
    CuratorPolicy,
    ImporterPolicy,
    ReclassPolicy,
    ScopePolicy,
    TargetPolicy,
    WithdrawalPolicy,
    WorksheetPolicy,
    default_note,
)
from .shims import S01SimilarityTables, S03Hit, S16KinshipPair, S19ReportedVariants, SL08MatchRecord
from .tool_importers import import_table, summarise
from .withdrawal import apply_withdrawal, data_sharing_notice, render_text, withdrawal_guide

__version__ = "0.1.0"

__all__ = [
    "DEFAULT_ASSUMED",
    "AlertPolicy",
    "AttestationPolicy",
    "AttestationStore",
    "ClassSourcePolicy",
    "CohortPolicy",
    "CuratorPolicy",
    "ImporterPolicy",
    "ReclassPolicy",
    "S01SimilarityTables",
    "S03Hit",
    "S16KinshipPair",
    "S19ReportedVariants",
    "SL08MatchRecord",
    "ScopePolicy",
    "TargetPolicy",
    "WithdrawalPolicy",
    "WorksheetPolicy",
    "HumanSession",
    "NoEgress",
    "__version__",
    "apply_withdrawal",
    "audit_flags",
    "best_match_average",
    "build_checklists",
    "build_worksheet",
    "check_files",
    "data_sharing_notice",
    "default_note",
    "digest_notices",
    "from_s17_signoff",
    "gated_deposit",
    "import_table",
    "intake",
    "load_template",
    "make_notice",
    "make_synthetic_null",
    "monitor",
    "package_validity",
    "progress",
    "qualifying_hits",
    "record_reviews",
    "related_pairs",
    "render_text",
    "run_intake_and_test",
    "run_look",
    "scan_words",
    "sf3_check",
    "share_consent",
    "signed_from_s17",
    "summarise",
    "template_hash",
    "withdrawal_guide",
    "wording_findings",
    "wording_hash",
    "worksheet",
    "write_clinvar_table",
]
