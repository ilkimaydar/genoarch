"""genoarch_refdata_runtime_ext: reference-data versioning and run-runtime leftovers (SF5 and SF6 pool tasks of IMP58).

Composes `genoarch_resources`, `genoarch_dag`, `genoarch_prov`, `genoarch_schema` and `genoarch_interop` by import and copies none of them. Research use only.
Importing this
package opens no connection, reads no clock and uses no random number.
"""

from ._common import DEFAULT_ASSUMED, RUO_NOTICE, SYNTHETIC_NOTICE, Issue
from ._version import __version__
from .adapters import (
    ASOF_FIELD_BY_STAGE,
    AdaptedFlag,
    UnknownFlag,
    adapt_flag,
    replay_mode_for,
    stage_asof_field,
    stage_flags_to_mode,
    to_dag_resource_pin,
    to_pin_ref,
)
from .asof import AsOfDateRequired, AsOfNoResources, calibration_gap_days, resolve, resolve_one, stage_snapshot_gap
from .builds import (
    BuildRow,
    build_row_from_fasta,
    build_row_without_sequence,
    compare_collections,
    prefer_native_build,
    seqcol_digest,
    sequence_digest,
    sha512t24u,
)
from .cache import KeyRuleViolation, NeverFetched, SingleFlightCache, UpstreamError, entry_id, partition_for
from .claims import ClaimTable, LeaseLost
from .decisions import Settings, default_labels
from .determinism import DeterminismSpec, compare_outputs, derive_seeds, probe
from .edges import classify_upstream, plan_retry, resolve_edge
from .identity import EgressLog, caid_lookup_allowed, compare_lookups, local_key, lookup_caid, vrs_allele_id
from .licence import DecisionIncomplete, LicenceRefused, Reading, check_resources, evaluate, licence_gated, reconcile, record_decision
from .liftover import ChainLifter, LiftReport, build_report, choose_route, lift_all, parse_chain, round_trip
from .limiter import DEFAULT_LIMITS, Alert, ServerCallRefused, SharedLimiter
from .manifest import CHECKLIST, apply_completeness_gate, build_manifest, check_manifest, completeness_gate, export_view, manifest_digest, privacy_issues
from .meter import MeterEvent, balance_issues, charge_for, events_from_record
from .models import AsOfRequest, AsOfResolution, Registry, RegistryInvalid, validate_lift_report, validate_registry, validate_request, validate_resolution
from .pins import MemoryHoldings, compare_output_hashes, coverage_classes, pin_diff, replay_readiness
from .preview import KillSwitch, dispatch_check, estimate_case, preview
from .profiles import AnalysisProfile, ProfileStore
from .replay_exec import execute_replay, replay_policy

__all__ = [
    "ASOF_FIELD_BY_STAGE",
    "CHECKLIST",
    "DEFAULT_ASSUMED",
    "DEFAULT_LIMITS",
    "RUO_NOTICE",
    "SYNTHETIC_NOTICE",
    "AdaptedFlag",
    "Alert",
    "AnalysisProfile",
    "AsOfDateRequired",
    "AsOfNoResources",
    "AsOfRequest",
    "AsOfResolution",
    "BuildRow",
    "ChainLifter",
    "ClaimTable",
    "DecisionIncomplete",
    "DeterminismSpec",
    "EgressLog",
    "Issue",
    "KeyRuleViolation",
    "KillSwitch",
    "LeaseLost",
    "LicenceRefused",
    "LiftReport",
    "MemoryHoldings",
    "MeterEvent",
    "NeverFetched",
    "ProfileStore",
    "ServerCallRefused",
    "Reading",
    "Registry",
    "RegistryInvalid",
    "Settings",
    "SharedLimiter",
    "SingleFlightCache",
    "UnknownFlag",
    "UpstreamError",
    "adapt_flag",
    "apply_completeness_gate",
    "balance_issues",
    "build_manifest",
    "build_report",
    "build_row_from_fasta",
    "build_row_without_sequence",
    "caid_lookup_allowed",
    "calibration_gap_days",
    "charge_for",
    "check_manifest",
    "check_resources",
    "choose_route",
    "classify_upstream",
    "compare_collections",
    "compare_lookups",
    "compare_output_hashes",
    "compare_outputs",
    "completeness_gate",
    "coverage_classes",
    "default_labels",
    "derive_seeds",
    "dispatch_check",
    "entry_id",
    "estimate_case",
    "evaluate",
    "events_from_record",
    "execute_replay",
    "export_view",
    "licence_gated",
    "lift_all",
    "local_key",
    "lookup_caid",
    "manifest_digest",
    "parse_chain",
    "partition_for",
    "pin_diff",
    "plan_retry",
    "prefer_native_build",
    "preview",
    "privacy_issues",
    "probe",
    "reconcile",
    "record_decision",
    "replay_mode_for",
    "replay_policy",
    "replay_readiness",
    "resolve",
    "resolve_edge",
    "resolve_one",
    "round_trip",
    "seqcol_digest",
    "sequence_digest",
    "sha512t24u",
    "stage_asof_field",
    "stage_flags_to_mode",
    "stage_snapshot_gap",
    "to_dag_resource_pin",
    "to_pin_ref",
    "validate_lift_report",
    "validate_registry",
    "validate_request",
    "validate_resolution",
    "vrs_allele_id",
    "__version__",
]
