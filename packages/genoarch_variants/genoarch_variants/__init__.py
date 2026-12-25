"""genoarch_variants: Step 2 of the platform, variant ingestion and QC (S02) and its sub-steps 2a to 2c (SB1), offline and deterministic. Research use only."""

from ._version import __version__
from .abstain import A10_REASON, TEMPLATES, make_abstention, to_stage_abstention
from .build_check import binom_cdf, binom_sf, decide_build, n_min_table, round_sig, test_builds
from .coverage import CoverageRunResult, ExonTable, coverage_for_run
from .egress import EgressViolation, assert_egress_safe, lint_report, screen_report
from .family import kinship_king, mendel_error_rate
from .fingerprint import HeaderClassifier, PipelineDeclared, PipelineFingerprint, build_fingerprint
from .models import (
    NOTICE,
    SYNTHETIC_MARKER,
    AbstentionRecord,
    Declared,
    LabQc,
    PedMember,
    QcRow,
    QcThresholds,
    S02Report,
    S02Variant,
    VariantSet,
)
from .normalise import RECORD_REASONS, normalise_records
from .pipeline import S02Run, run_s02, thresholds_hash
from .qc import conformal_p, holm_reject, min_reference_size
from .reference import BuildPanel, PinError, ReferenceSlices, ResourceBundle, load_bundle, load_pinned_asset
from .vcf import ParsedVcf, VcfFormatError, parse_vcf

__all__ = [
    "A10_REASON",
    "NOTICE",
    "RECORD_REASONS",
    "SYNTHETIC_MARKER",
    "TEMPLATES",
    "AbstentionRecord",
    "BuildPanel",
    "Declared",
    "EgressViolation",
    "HeaderClassifier",
    "LabQc",
    "CoverageRunResult",
    "ExonTable",
    "ParsedVcf",
    "PedMember",
    "PinError",
    "PipelineDeclared",
    "PipelineFingerprint",
    "QcRow",
    "QcThresholds",
    "ReferenceSlices",
    "ResourceBundle",
    "S02Report",
    "S02Run",
    "S02Variant",
    "VariantSet",
    "VcfFormatError",
    "__version__",
    "assert_egress_safe",
    "binom_cdf",
    "binom_sf",
    "build_fingerprint",
    "conformal_p",
    "coverage_for_run",
    "decide_build",
    "holm_reject",
    "kinship_king",
    "lint_report",
    "load_bundle",
    "load_pinned_asset",
    "make_abstention",
    "mendel_error_rate",
    "min_reference_size",
    "n_min_table",
    "normalise_records",
    "parse_vcf",
    "round_sig",
    "run_s02",
    "screen_report",
    "test_builds",
    "thresholds_hash",
    "to_stage_abstention",
]
