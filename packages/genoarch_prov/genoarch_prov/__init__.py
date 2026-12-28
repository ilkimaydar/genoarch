"""genoarch_prov: append-only hash-chained provenance log and a Provenance Run Crate exporter for the Undiagnosed Disease Platform (SF6 / SF4 / A10).

Research use only. Standard library only. See the package README for the event format, what the chain can and cannot detect, and the crate rules.
"""
from __future__ import annotations

from ._version import VERSION as __version__
from .canonical import MAX_DEPTH, canonical_float, canonical_json, exceeds_depth, hmac_sha256_hex, is_hex64, is_iso_date, parse_utc_timestamp, sha256_hex
from .chain import (
    A10_EVENT_KINDS,
    EVENT_FIELDS,
    EVENT_KINDS,
    GENESIS_HASH,
    SF6_EVENT_KINDS,
    Anchor,
    ChainCorruptError,
    ChainProblem,
    ChainReport,
    EventRejected,
    ProvenanceLog,
    event_hash,
    load_verified,
    read_events,
    sensitive_paths,
    verify_chain,
    verify_events,
)
from .crate import (
    CONTEXTS,
    NOTICE,
    SIDECAR_NAME,
    build_run_crate,
    build_sidecar,
    dump_json,
    execution_manifest,
    local_inputs_manifest,
    write_run_crate,
)
from .errors import WITHHELD, CrateError, ProvError, looks_sensitive, redact
from .validate import Issue, validate_crate_dir, validate_run_crate

__all__ = [
    "A10_EVENT_KINDS", "Anchor", "CONTEXTS", "ChainCorruptError", "ChainProblem", "ChainReport", "CrateError", "EVENT_FIELDS", "EVENT_KINDS",
    "EventRejected", "GENESIS_HASH", "Issue", "MAX_DEPTH", "NOTICE", "ProvError", "ProvenanceLog", "SF6_EVENT_KINDS", "SIDECAR_NAME", "WITHHELD",
    "__version__", "build_run_crate", "build_sidecar", "canonical_float", "canonical_json", "dump_json", "event_hash", "exceeds_depth",
    "execution_manifest", "hmac_sha256_hex", "is_hex64", "is_iso_date", "load_verified", "local_inputs_manifest", "looks_sensitive",
    "parse_utc_timestamp", "read_events", "redact", "sensitive_paths", "sha256_hex", "validate_crate_dir", "validate_run_crate", "verify_chain",
    "verify_events", "write_run_crate",
]
