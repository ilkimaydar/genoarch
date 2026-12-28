"""genoarch_runpolicy: the run policy (F6a), the shared output-class guard with refusal accounting (F2b) and the local derived-only profile (F6d).

Research use only. Nothing here gives clinical advice or designs a compound; the guard is a phrase filter and a backstop, not a safety proof. Every example
and test is SYNTHETIC. The package reads no network, no clock and no environment variable.

* `policy`, `budget`, `dispatch`, `header`: F6a. A hashed `RunPolicy`, the error-budget floor and binding registry, the checks that run before any stage,
  the run header and the settings-tried counter.
* `guard`, `refusal`, `harness`, `canary`: F2b. The eleven-rule guard, `Quoted` values, blocked keys, SG-7 invariants, refusal events with
  `review_required` and human-only reinstatement, and the CI harness.
* `local`, `chain`, `bundle`, `export`, `importcheck`: F6d. The start guard, the egress guard, the local hash-chained audit log, the reference-bundle manifest,
  the derived-only export with its loss manifest and canary scan, and the import re-check.
* `audit`: INTEGRATION SHIM for SF2's audit registry (no package yet).
"""
from ._version import __version__
from .audit import SF2_ACTIONS, AuditLog, registry
from .budget import Binding, BudgetResult, alpha_floor, check_alpha, floor_text, parse_bindings
from .bundle import BundleCheck, BundleFile, BundleManifest, build_manifest, check_bundle, check_policy_against_bundle, mirror_violations
from .canary import canary_forms, canary_hits
from .chain import Anchor, ChainResult, LocalAuditChain, verify_chain
from .dispatch import (
    DispatchContext,
    DispatchResult,
    Refusal,
    check_request,
    class_letters,
    dispatch,
    excluded_resource_ids,
    excluded_stages,
    register_holdings,
    release_dates,
    resolve_asof,
)
from .export import (
    EXPORT_ALLOW,
    ExportBlocked,
    ExportFinding,
    LocalCase,
    build_level1_export,
    case_ref,
    check_export,
    derive_canaries,
    write_export,
)
from .guard import (
    BLOCKED_KEYS,
    LIBRARY_ID,
    RESOLVES_WITH_KINDS,
    RULES,
    GuardResult,
    check_invariants,
    check_output,
    check_text,
    normalise,
)
from .harness import CorpusReport, mutation_trial, scan_pages, scan_templates, scan_texts, score_corpus
from .header import budget_lines, header_lines, record_addendum, release_header, run_start_detail, settings_tried, stamp_request
from .importcheck import ImportReport, recheck_import
from .local import EgressGuard, LocalProfile, NetworkProbe, StartDecision, start_guard
from .policy import ALPHA_PRESETS, AsOf, AsOfResource, Exclude, RunPolicy, parse_policy
from .refusal import Actor, guarded_release, human_gate, refuse, reinstate, review_state
from .texts import TEXTS, render

__all__ = [
    "ALPHA_PRESETS", "BLOCKED_KEYS", "EXPORT_ALLOW", "LIBRARY_ID", "RESOLVES_WITH_KINDS", "RULES", "SF2_ACTIONS", "TEXTS",
    "Actor", "Anchor", "AsOf", "AsOfResource", "AuditLog", "Binding", "BudgetResult", "BundleCheck", "BundleFile", "BundleManifest", "ChainResult",
    "CorpusReport", "DispatchContext", "DispatchResult", "EgressGuard", "Exclude", "ExportBlocked", "ExportFinding", "GuardResult", "ImportReport",
    "LocalAuditChain", "LocalCase", "LocalProfile", "NetworkProbe", "Refusal", "RunPolicy", "StartDecision",
    "__version__", "alpha_floor", "budget_lines", "build_level1_export", "build_manifest", "canary_forms", "canary_hits", "case_ref", "check_alpha",
    "check_bundle", "check_export", "check_invariants", "check_output", "check_policy_against_bundle", "check_request", "check_text", "class_letters",
    "derive_canaries", "dispatch", "excluded_resource_ids", "excluded_stages", "floor_text", "guarded_release", "header_lines", "human_gate",
    "mirror_violations", "mutation_trial", "normalise", "parse_bindings", "parse_policy", "recheck_import", "record_addendum", "refuse",
    "register_holdings", "registry", "reinstate", "release_dates", "release_header", "render", "resolve_asof", "review_state", "run_start_detail",
    "scan_pages", "scan_templates", "scan_texts", "score_corpus", "settings_tried", "stamp_request", "start_guard", "verify_chain", "write_export",
]
