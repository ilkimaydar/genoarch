"""genoarch_curation: SB4 sub-steps 4b, 4e, 4f and 4g of the Genoarch platform (research use only).

4b routes non-coding and splice variants and applies the published splice cut-offs through a licence-lane gate; 4e names a dated source for each gene's
inheritance pattern and mechanism set; 4f drafts the case-evidence items that S04 leaves to a person; 4g is the curation workspace in which a person
accepts, changes or rejects each item, with an append-only, replayable history. Every output is research triage and carries the research-use-only
notice. See README.md for the worked example and the limits.
"""

from ._version import __version__
from .bridge import PLACEHOLDER_TABLES, BridgeInput, PointTables, bridge, explain, vus_feed
from .evaluate import evaluate_splice, wilson_interval
from .lanes import DEFAULT_SOURCES, SourceSpec, admitted_sources, check_against_register, lane_table, refusal_reason
from .lint import has_sequence_field, needs_lint_ok, note_ok, screen_note
from .mechanism import SYNTHETIC_TABLES, MappingTables, SourceRecord, check_source_header, combine_gene, combine_genes, diff_tables
from .provenance import STAGES, is_abstained, record_stage
from .s04_shim import p_bayes, points_tier, points_to, strength_label, summarise
from .shims import ContractError, D4Count, Person, S02Gate, S03Model, S03Variant, S16Evidence, S16Segregation, S20Evidence
from .snapshots import snapshot_for
from .splice import ByoImport, PinnedScoreFile, ScoreRow, code_of, import_byo_scores, score_variant, score_variants
from .vocab import (
    DEFAULT_REASON_CODES,
    DEFAULT_ROUTES,
    PICKS,
    REFUSAL_CODES,
    RULE_DATES,
    RUO_NOTICE,
    DecisionRefused,
    make_abstention,
    render,
)
from .workspace import (
    Decision,
    DecisionLog,
    IngestResult,
    Item,
    LogCorrupt,
    MemoryAuditSink,
    Workspace,
    audit_event,
    cohort_overlaps,
    entry_hash,
    make_item,
    replay_log,
    verify_entries,
)

__all__ = [
    "__version__",
    "PLACEHOLDER_TABLES",
    "BridgeInput",
    "PointTables",
    "bridge",
    "explain",
    "vus_feed",
    "evaluate_splice",
    "wilson_interval",
    "DEFAULT_SOURCES",
    "SourceSpec",
    "admitted_sources",
    "check_against_register",
    "lane_table",
    "refusal_reason",
    "has_sequence_field",
    "needs_lint_ok",
    "note_ok",
    "screen_note",
    "SYNTHETIC_TABLES",
    "MappingTables",
    "SourceRecord",
    "check_source_header",
    "combine_gene",
    "combine_genes",
    "diff_tables",
    "STAGES",
    "is_abstained",
    "record_stage",
    "p_bayes",
    "points_tier",
    "points_to",
    "strength_label",
    "summarise",
    "ContractError",
    "D4Count",
    "Person",
    "S02Gate",
    "S03Model",
    "S03Variant",
    "S16Evidence",
    "S16Segregation",
    "S20Evidence",
    "snapshot_for",
    "ByoImport",
    "PinnedScoreFile",
    "ScoreRow",
    "code_of",
    "import_byo_scores",
    "score_variant",
    "score_variants",
    "DEFAULT_REASON_CODES",
    "DEFAULT_ROUTES",
    "PICKS",
    "REFUSAL_CODES",
    "RULE_DATES",
    "RUO_NOTICE",
    "DecisionRefused",
    "make_abstention",
    "render",
    "Decision",
    "DecisionLog",
    "IngestResult",
    "Item",
    "LogCorrupt",
    "MemoryAuditSink",
    "Workspace",
    "audit_event",
    "cohort_overlaps",
    "entry_hash",
    "make_item",
    "replay_log",
    "verify_entries",
]
