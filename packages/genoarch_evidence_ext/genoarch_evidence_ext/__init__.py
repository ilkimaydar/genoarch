"""genoarch_evidence_ext: leftovers of S04 and SB4 that the first variant-assessment build left out, built under the specifications' recommended defaults.

Research use only. The package is research triage of evidence items. It gives no advice about any person, and every choice that the owner has not made is
built under the specification's recommended default and carries the label DEFAULT_ASSUMED with its decision id (see `settings`). Nothing here reads a
network, a key or a model: connectors run on a replay transport that holds recorded, invented responses, and a source whose licence has not been read by
a person stays UNVERIFIED and is read from a fixture only. See README.md for the worked example and the limits.
"""

from ._version import __version__
from .context import GNOMAD_RELEASES, ConstraintRow, HaploRow, ReleaseInfo, choose_release, gene_context
from .cspec import CSPEC_POLICY, CspecResult, CspecSpec, CspecSpecifications, detect_specification, params_with_spec, synthetic_response_body
from .forms import EvidenceForm, FormField, abstention_record, all_forms, find_conflicts, form_for, submit, submit_many, to_abstention_object, wording_status
from .g2p import G2P_HEADER, OPEN_TARGETS_FIELDS, G2pRead, combine_from_reads, read_g2p_snapshot, read_open_targets_rows
from .licence_gate import DATA_ROWS, PREDICTOR_ROWS, RunContext, UseDecision, declared_use, gate_run, gate_use, seed_register
from .review import SL08_ACTION_OF, AuditChainSink, ExtWorkspace, ReviewRefused, resolve_policy, review_output, s04_items
from .scores import SPLICE_POLICY, SplicePrediction, SpliceResult, VepSpliceScores, lane_refusal, region_lines, retrieve_splice_scores, rows_from_result
from .settings import CALLER_SET, DECISIONS, DEFAULT_ASSUMED, DEFAULT_SETTINGS, ExtSettings, SettingRefused, stamp_output
from .settings import Decision as OwnerDecision
from .sidecar import SHAPE, TARGETS, build_sidecar, export_all, export_stub
from .svi import Transcription, band_level, confirm_tables, diff_transcriptions, draft_case_evidence
from .wording import RUO_NOTICE, TEMPLATES, WordingError, abstention, emittable_strings, ensure_clean, ensure_tree_clean, find_forbidden, render, walk_strings

__all__ = [
    "__version__",
    "GNOMAD_RELEASES",
    "ConstraintRow",
    "HaploRow",
    "ReleaseInfo",
    "choose_release",
    "gene_context",
    "CSPEC_POLICY",
    "CspecResult",
    "CspecSpec",
    "CspecSpecifications",
    "detect_specification",
    "params_with_spec",
    "synthetic_response_body",
    "EvidenceForm",
    "FormField",
    "abstention_record",
    "all_forms",
    "find_conflicts",
    "form_for",
    "submit",
    "submit_many",
    "to_abstention_object",
    "wording_status",
    "G2P_HEADER",
    "OPEN_TARGETS_FIELDS",
    "G2pRead",
    "combine_from_reads",
    "read_g2p_snapshot",
    "read_open_targets_rows",
    "DATA_ROWS",
    "PREDICTOR_ROWS",
    "RunContext",
    "UseDecision",
    "declared_use",
    "gate_run",
    "gate_use",
    "seed_register",
    "SL08_ACTION_OF",
    "AuditChainSink",
    "ExtWorkspace",
    "ReviewRefused",
    "resolve_policy",
    "review_output",
    "s04_items",
    "SPLICE_POLICY",
    "SplicePrediction",
    "SpliceResult",
    "VepSpliceScores",
    "lane_refusal",
    "region_lines",
    "retrieve_splice_scores",
    "rows_from_result",
    "CALLER_SET",
    "DECISIONS",
    "DEFAULT_ASSUMED",
    "DEFAULT_SETTINGS",
    "ExtSettings",
    "OwnerDecision",
    "SettingRefused",
    "stamp_output",
    "SHAPE",
    "TARGETS",
    "build_sidecar",
    "export_all",
    "export_stub",
    "Transcription",
    "band_level",
    "confirm_tables",
    "diff_transcriptions",
    "draft_case_evidence",
    "RUO_NOTICE",
    "TEMPLATES",
    "WordingError",
    "abstention",
    "emittable_strings",
    "ensure_clean",
    "ensure_tree_clean",
    "find_forbidden",
    "render",
    "walk_strings",
]
