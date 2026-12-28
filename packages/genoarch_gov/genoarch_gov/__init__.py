"""genoarch_gov: the case-governance gate library of Step 0 (SF1 backlog tasks 2 (pure part), 3, 7, 8 and 15).

    import genoarch_gov as gov

    decision = gov.check(record, "egress", {"level": "E2", "processor": "demo_vendor"}, gov.PUBLIC_PROFILE, now=moment)
    if not decision.allowed:
        ...  # decision.code, decision.message, decision.resolves_with say why and what would change it

The record model, invariants and denial codes live in `genoarch_schema` (IMP01) and are imported, not copied. This package adds the decision logic,
the stage-facing projection, the DUO resolver, the operator profile and its signature, the append-only governance log and the call guard.
It reads no network, no database and no environment, and it never signs, attests or consents for a person.
"""
from __future__ import annotations

from ._version import __version__
from .amendment import check_amendment, widened
from .chain import (
    PROBLEM_KINDS,
    Anchor,
    ChainBroken,
    ChainProblem,
    ChainReport,
    GovernanceLog,
    JsonlError,
    LogRefused,
    anchor_of,
    append_record,
    dumps_jsonl,
    loads_jsonl,
    read_log,
    seal,
    verify_chain,
    write_log,
)
from .clock import aware_utc, system_clock
from .contracts import (
    CLASS_LEVELS,
    CONTEXT_FIELDS,
    EGRESS_LEVELS,
    INSTITUTION_PROFILE,
    LICENCE_CLASSES,
    MODEL_KINDS,
    MODEL_USE_LEVELS,
    PUBLIC_PROFILE,
    PURPOSES,
    STAGE_ACTIONS,
    VERDICT_RANK,
    Action,
    Context,
    ContextError,
    Decision,
    DeploymentProfile,
    ProfileError,
    Verdict,
)
from .decisions import ALL_DECISIONS, D_SF1_1, D_SF1_2, D_SF1_3, D_SF1_4, D_SF1_5, D_SF1_6, D_SF1_7, D_SF1_8, OwnerDecision, decision_table
from .duo import GATE_TABLE, PINNED_RELEASE, DuoTerm, attribution_notice, display_label, resolve, terms_limiting
from .gate import check
from .loader import RecordRejected, Rejection, load_or_raise, load_record, record_data
from .operator_profile import (
    OperatorProfile,
    OperatorProfileError,
    SignedOperatorProfile,
    default_operator_profile,
    load_verified_operator,
    operator_matches_record,
    sign_operator_profile,
    verify_operator_profile,
)
from .projection import PROJECTION_FIELDS, StageView, project

__all__ = [
    "ALL_DECISIONS", "CLASS_LEVELS", "CONTEXT_FIELDS", "D_SF1_1", "D_SF1_2", "D_SF1_3", "D_SF1_4", "D_SF1_5", "D_SF1_6", "D_SF1_7", "D_SF1_8",
    "EGRESS_LEVELS", "GATE_TABLE", "INSTITUTION_PROFILE", "LICENCE_CLASSES", "MODEL_KINDS", "MODEL_USE_LEVELS", "PINNED_RELEASE", "PROBLEM_KINDS",
    "PROJECTION_FIELDS", "PUBLIC_PROFILE", "PURPOSES", "STAGE_ACTIONS", "VERDICT_RANK",
    "Action", "Anchor", "ChainBroken", "ChainProblem", "ChainReport", "Context", "ContextError", "Decision", "DeploymentProfile", "DuoTerm",
    "GovernanceLog", "JsonlError", "LogRefused", "OperatorProfile", "OperatorProfileError", "OwnerDecision", "ProfileError", "RecordRejected",
    "Rejection", "SignedOperatorProfile", "StageView", "Verdict",
    "__version__", "anchor_of", "append_record", "attribution_notice", "aware_utc", "check", "check_amendment", "decision_table",
    "default_operator_profile", "display_label", "dumps_jsonl", "load_or_raise", "load_record", "load_verified_operator", "loads_jsonl",
    "operator_matches_record", "project", "read_log", "record_data", "resolve", "seal", "sign_operator_profile", "system_clock",
    "terms_limiting", "verify_chain", "verify_operator_profile", "widened", "write_log",
]
