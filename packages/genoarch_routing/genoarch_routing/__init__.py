"""genoarch_routing: Step 8 unsolved-case routing (S08) and its sub-steps 8d to 8h (SB7). Research use only; every output is a draft for a person.

Nothing in this package submits, deposits, sends or fetches anything. It reads no clock and makes no network call: dates, timestamps and replay
functions are arguments.
"""

from .attribution import EXHAUSTIVE_LIMIT, attribute_release_delta, greedy_minimal_set, minimal_sufficient_sets
from .cohort import bh_adjust, bonferroni_adjust, neutral_ratio_ok, poisson_sf, run_cohort, suppress
from .common import (
    ALL_REASONS,
    DOSSIER_LABEL,
    NOTICE,
    RESOLVES_WITH,
    TEMPLATES,
    RoutingError,
    envelope,
    hash_of,
    make_abstention,
    scope_lint,
    seal,
    strip_label,
    verify_hash,
)
from .consent import attestation_is_live, gate_allows, gov_export_decision
from .contract import ConsentAttestation, PinRecord, S08Input, S08Output, to_schema_pinref
from .deposit import (
    PLACEHOLDER_TEMPLATE,
    build_deposit_package,
    check_hgvsg,
    package_state,
    parse_day,
    refuses_genotype_files,
    render_table,
    scan_canaries,
)
from .dossier import build_dossier, is_retired
from .evaluation import ar1_false_alert_rate, normal_isf
from .exports import (
    build_genematcher_submission,
    build_mme_patient,
    build_payload,
    export_gate,
    generalise_terms,
    run_export,
    what_leaves,
)
from .matches import beyond_export, percentile_rank, render_draft, tier, triage_matches
from .provenance import log_refusal, refusal_event
from .routing import RoutingState, route_case
from .triggers import (
    detect_reclassifications,
    event_id,
    ingest,
    make_event,
    rank_proposals,
    request_log_clean,
    run_triggers,
    weekly_digest,
)
from .watch import (
    LookBudget,
    alert_decision,
    asof_output,
    diff_pins,
    dirty_stages,
    independent_looks_false_alert,
    match_watch,
    per_look_alpha,
    pins_as_of,
    transition_of,
)
from .yield_tracking import Ledger, run_yield, tally

__version__ = "0.1.0"

__all__ = [
    "ALL_REASONS",
    "DOSSIER_LABEL",
    "EXHAUSTIVE_LIMIT",
    "NOTICE",
    "PLACEHOLDER_TEMPLATE",
    "RESOLVES_WITH",
    "TEMPLATES",
    "ConsentAttestation",
    "Ledger",
    "LookBudget",
    "PinRecord",
    "RoutingError",
    "RoutingState",
    "S08Input",
    "S08Output",
    "alert_decision",
    "ar1_false_alert_rate",
    "asof_output",
    "attestation_is_live",
    "attribute_release_delta",
    "beyond_export",
    "bh_adjust",
    "bonferroni_adjust",
    "build_deposit_package",
    "build_dossier",
    "build_genematcher_submission",
    "build_mme_patient",
    "build_payload",
    "check_hgvsg",
    "detect_reclassifications",
    "diff_pins",
    "dirty_stages",
    "envelope",
    "event_id",
    "export_gate",
    "gate_allows",
    "generalise_terms",
    "gov_export_decision",
    "greedy_minimal_set",
    "hash_of",
    "independent_looks_false_alert",
    "ingest",
    "is_retired",
    "log_refusal",
    "make_abstention",
    "make_event",
    "match_watch",
    "minimal_sufficient_sets",
    "neutral_ratio_ok",
    "normal_isf",
    "package_state",
    "parse_day",
    "per_look_alpha",
    "percentile_rank",
    "pins_as_of",
    "poisson_sf",
    "rank_proposals",
    "refusal_event",
    "refuses_genotype_files",
    "render_draft",
    "render_table",
    "request_log_clean",
    "route_case",
    "run_cohort",
    "run_export",
    "run_triggers",
    "run_yield",
    "scan_canaries",
    "scope_lint",
    "seal",
    "strip_label",
    "suppress",
    "tally",
    "tier",
    "to_schema_pinref",
    "transition_of",
    "triage_matches",
    "verify_hash",
    "weekly_digest",
    "what_leaves",
    "__version__",
]
