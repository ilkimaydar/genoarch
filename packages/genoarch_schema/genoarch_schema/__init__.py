"""Genoarch shared typed contracts (research use only).

One import path for the contracts the platform stages share: the case (`CaseSpec`, `CaseIntake`), the governance record, the S19 completeness
triage, the stage result and abstention envelopes, the SF6 run records, canonical JSON with hashing, the Phenopacket v2 converter for the
Step 1 subset and the JSON Schema exporter. Nothing here reads the network, the clock or the environment.
"""
from ._version import __version__
from .canonical import canonical_bytes, canonical_json, hmac_sha256_hex, sha256_hex
from .case import CASE_SPEC_RULES, CaseSpec, Member, PhenotypeTerm, PriorTest, VariantEntry, identifier_shape
from .export import export_json_schemas, json_schema
from .governance import INVARIANTS, GovCode, GovernanceRecord, check_invariants, gov_code_info
from .intake import INTAKE_RULES, CaseIntake, TriageConfig, TriageResult, completeness_triage, triage_raw
from .phenopacket import ImportResult, from_phenopacket, to_phenopacket
from .runs import RunRecord, RunRequest, RunStatus, StageRun, StageStatus, WesState, map_wes_state
from .stage import Abstention, AbstentionReason, DeterminismClass, PinRef, ResolveWith, StageResult, make_stage_result

__all__ = [
    "CASE_SPEC_RULES", "INTAKE_RULES", "INVARIANTS", "Abstention", "AbstentionReason", "CaseIntake", "CaseSpec", "DeterminismClass", "GovCode",
    "GovernanceRecord", "ImportResult", "Member", "PhenotypeTerm", "PinRef", "PriorTest", "ResolveWith", "RunRecord", "RunRequest", "RunStatus",
    "StageResult", "StageRun", "StageStatus", "TriageConfig", "TriageResult", "VariantEntry", "WesState", "__version__", "canonical_bytes",
    "canonical_json", "check_invariants", "completeness_triage", "export_json_schemas", "from_phenopacket", "gov_code_info", "hmac_sha256_hex",
    "identifier_shape", "json_schema", "make_stage_result", "map_wes_state", "sha256_hex", "to_phenopacket", "triage_raw",
]
