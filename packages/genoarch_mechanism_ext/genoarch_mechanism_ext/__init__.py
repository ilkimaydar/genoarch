"""genoarch_mechanism_ext: the R13 extension of Step 6 (S06) and Step 7 (S07), built under the register's recommended defaults.

Research use only. Nothing here gives clinical advice. Every output that depends on an open owner decision carries the label DEFAULT_ASSUMED with the
decision id (see `defaults`), every source whose terms are UNVERIFIED is read from a SYNTHETIC fixture only, and every example is synthetic and says so.
It extends `genoarch_mechanism` (IMP28) and `genoarch_omics` (IMP37) by import; it copies none of their code.
"""

from ._version import __version__
from .defaults import ASSUMED, DECISIONS, DEFAULT_ASSUMED, OWNER_CHOSEN, SYNTHETIC_NOTICE, AssumedDefaults, Decision, theme_label
from .handoff import MECHANISMS, Handoff, s07_candidates
from .review import REVIEWED, UNREVIEWED_DRAFT, ReviewRecord, wording_status
from .s06_abstain import Envelope, UnmappedResolver, envelopes, fit_detail, resolver_token, to_envelope
from .s06_affected import ExtAffected, MappingTables, OrganRow, coverage_map, map_phenotype, resolve_term
from .s06_expression import (
    CellGuideMarkers,
    GtexRequestScope,
    VersionedIdMap,
    cellguide_pin,
    marker_membership,
    tissue_specificity_tau,
)
from .s06_registry import (
    GtexDateRecord,
    LicenceRead,
    attribution_for,
    effective_licence,
    effective_profile,
    gate_module,
    resolve_pin_ext,
    resource_rows,
    taint_decision,
)
from .s06_splicing import ManeTranscript, PrecomputedSplice, SpliceVaultTable, junction_distance, mane_check, run_splicing
from .s07_metabolite import ExpectationTable, Feature, build_metabolite_lane, non_rna_reference
from .s07_prep import PrepRefused, PrepResult, prepare, verify_preregistration
from .s07_privacy import counsel_questions, privacy_report, purge_due, retention_plan, scan_bundle
from .s07_protein import ProteinCall, ProteinInput, build_protein_lane
from .s07_registry import REGISTRY, ResourceRefused, check_reference, reference_resource, registry_class

__all__ = [
    "ASSUMED",
    "MECHANISMS",
    "DECISIONS",
    "DEFAULT_ASSUMED",
    "OWNER_CHOSEN",
    "REGISTRY",
    "REVIEWED",
    "SYNTHETIC_NOTICE",
    "UNREVIEWED_DRAFT",
    "AssumedDefaults",
    "CellGuideMarkers",
    "Decision",
    "Handoff",
    "Envelope",
    "ExpectationTable",
    "ExtAffected",
    "Feature",
    "GtexDateRecord",
    "GtexRequestScope",
    "LicenceRead",
    "ManeTranscript",
    "MappingTables",
    "OrganRow",
    "PrecomputedSplice",
    "PrepRefused",
    "PrepResult",
    "ProteinCall",
    "ProteinInput",
    "ResourceRefused",
    "ReviewRecord",
    "SpliceVaultTable",
    "UnmappedResolver",
    "VersionedIdMap",
    "__version__",
    "attribution_for",
    "build_metabolite_lane",
    "build_protein_lane",
    "cellguide_pin",
    "check_reference",
    "counsel_questions",
    "coverage_map",
    "effective_licence",
    "effective_profile",
    "envelopes",
    "fit_detail",
    "gate_module",
    "junction_distance",
    "mane_check",
    "map_phenotype",
    "marker_membership",
    "non_rna_reference",
    "prepare",
    "privacy_report",
    "purge_due",
    "reference_resource",
    "registry_class",
    "resolve_pin_ext",
    "resolve_term",
    "resolver_token",
    "resource_rows",
    "retention_plan",
    "run_splicing",
    "s07_candidates",
    "scan_bundle",
    "taint_decision",
    "theme_label",
    "tissue_specificity_tau",
    "to_envelope",
    "verify_preregistration",
    "wording_status",
]
