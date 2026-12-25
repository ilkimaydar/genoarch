"""genoarch_target_ext: the target and structure leftovers of round 12 (S09 B2, B7, B8, B11, B13; S10 tasks 2, 8, 12). Research use only.

This package composes `genoarch_target` (Step 9) and `genoarch_structure` (Step 10) by import. Every choice the specifications leave to the owner is a
DEFAULT_ASSUMED setting in `defaults.py`, labelled with its decision id; changing one is a caller action that changes the output and the label.
Nothing here sends a request: retrieval reads from a transport that the caller supplies, and the tests supply replay fixtures only.
"""

from ._version import __version__
from .admission import Admission, admit_user_structure
from .asof_mode import ParquetUnavailable, PinnedLoadError, claim_changes, knowledge_asof, load_pinned, read_table
from .defaults import DECISIONS, DEFAULT_SETTINGS, UNVERIFIED_READINGS, Settings, decision_table
from .labels import LabelFileError, LabelRecord, at2_eligible_classes, family_disjoint_folds, family_time_split, load_records, novel_gene_mask
from .licence_wiring import apply_panel_gate, conflicts, pharos_context_label, tag_sources, taint_scan
from .ligand_sites import ExclusionList, apply_exclusion, curated_from_uniprot, resolve_exclusion, site_preview
from .retrieval import RetrievalClient, RetrievalResult, VersionedCache, filter_pdb, structure_counts, with_model_coordinates
from .scopeguard import scan_lines, scan_package, scan_text, scan_tree
from .table_review import ReviewRecord, RuleTableData, differential_check, review_report, shipped_table, verify_review
from .ui_json import UiInputRefused, assert_ui_clean, build_ui

__all__ = [
    "DECISIONS",
    "DEFAULT_SETTINGS",
    "UNVERIFIED_READINGS",
    "Admission",
    "ExclusionList",
    "LabelFileError",
    "LabelRecord",
    "ParquetUnavailable",
    "PinnedLoadError",
    "RetrievalClient",
    "RetrievalResult",
    "ReviewRecord",
    "RuleTableData",
    "Settings",
    "UiInputRefused",
    "VersionedCache",
    "__version__",
    "admit_user_structure",
    "apply_exclusion",
    "apply_panel_gate",
    "assert_ui_clean",
    "at2_eligible_classes",
    "build_ui",
    "claim_changes",
    "conflicts",
    "curated_from_uniprot",
    "decision_table",
    "differential_check",
    "family_disjoint_folds",
    "family_time_split",
    "filter_pdb",
    "knowledge_asof",
    "load_pinned",
    "load_records",
    "novel_gene_mask",
    "pharos_context_label",
    "read_table",
    "resolve_exclusion",
    "review_report",
    "scan_lines",
    "scan_package",
    "scan_text",
    "scan_tree",
    "shipped_table",
    "site_preview",
    "structure_counts",
    "tag_sources",
    "taint_scan",
    "verify_review",
    "with_model_coordinates",
]
