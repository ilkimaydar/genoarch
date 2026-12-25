"""SF1 case governance record (schema `cgr/1.0`) and the GOV_* codes.

Source: `SF1 - Case intake consent and use limits.md` (sections 3 to 5) and `SF1_examples/case_governance_record.schema.json`
(fields, patterns, and the invariants INV-01 to INV-17). `GovernanceRecord` checks the same invariants in Python.
The gate that decides allow, deny or needs_human (`gov.check`) is a separate package and is not built here.

The record holds identifiers, hashes and enumerations only, never free text. Dates stay strings in the fixed forms of the SF1 schema
(`YYYY-MM-DD`, `YYYY-MM-DDTHH:MM:SSZ`), which sort correctly as text; each is also checked to be a real calendar date or time.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Annotated, Literal, Optional

from pydantic import Field, StrictBool, StrictInt, StringConstraints, field_validator, model_validator
from pydantic_core import PydanticCustomError

from ._types import IsoDate, IsoDateTimeZ, Sha256Hex, StrictModel, unique_list
from .canonical import sha256_hex

SCHEMA_VERSION = "cgr/1.0"
EXAMPLE_MARKER = "SYNTHETIC_EXAMPLE_NOT_REAL_DATA"

# ---- GOV_* codes ------------------------------------------------------------------------------------------------------------


class GovDecision(str, Enum):
    """The two outcomes that carry a GOV_* code (an allow carries none)."""

    DENY = "deny"
    NEEDS_HUMAN = "needs_human"


class GovGroup(str, Enum):
    """The rows of SF1 section 5; each group shares one message stem."""

    NO_VALID_RECORD = "no_valid_record"
    EGRESS = "egress"
    LOCAL_BUNDLE = "local_bundle"
    USE_LIMITS = "use_limits"
    LICENCE = "licence"
    ATTESTATION = "attestation"
    NEEDS_HUMAN = "needs_human"
    REFERENCE_GATE_ONLY = "reference_gate_only"


class GovCode(str, Enum):
    """Every GOV_* code. Full forms follow `SF1_examples/gate_reference.py`; the SF1 table abbreviates some as `_SUFFIX`."""

    GOV_NO_RECORD = "GOV_NO_RECORD"
    GOV_HASH_MISMATCH = "GOV_HASH_MISMATCH"
    GOV_NOT_ACTIVE = "GOV_NOT_ACTIVE"
    GOV_NOT_YET_VALID = "GOV_NOT_YET_VALID"
    GOV_EXPIRED = "GOV_EXPIRED"
    GOV_ACCESS_EXPIRED = "GOV_ACCESS_EXPIRED"
    GOV_EGRESS_CEILING = "GOV_EGRESS_CEILING"
    GOV_PROCESSOR_NOT_LISTED = "GOV_PROCESSOR_NOT_LISTED"
    GOV_DEPLOYMENT_OFF = "GOV_DEPLOYMENT_OFF"
    GOV_RETENTION = "GOV_RETENTION"
    GOV_MODEL_BLOCKED = "GOV_MODEL_BLOCKED"
    GOV_USE_NOT_PERMITTED = "GOV_USE_NOT_PERMITTED"
    GOV_DUO_NO_PERMISSION = "GOV_DUO_NO_PERMISSION"
    GOV_DUO_NO_ANCESTRY = "GOV_DUO_NO_ANCESTRY"
    GOV_DUO_NO_METHODS = "GOV_DUO_NO_METHODS"
    GOV_DUO_GENETIC_ONLY = "GOV_DUO_GENETIC_ONLY"
    GOV_DUO_NONCOMMERCIAL = "GOV_DUO_NONCOMMERCIAL"
    GOV_DUO_NONPROFIT = "GOV_DUO_NONPROFIT"
    GOV_DUO_IRB = "GOV_DUO_IRB"
    GOV_DUO_PARTY = "GOV_DUO_PARTY"
    GOV_DUO_REGION = "GOV_DUO_REGION"
    GOV_LICENCE_CLASS_C = "GOV_LICENCE_CLASS_C"
    GOV_LICENCE_MODE = "GOV_LICENCE_MODE"
    GOV_LICENCE_NONCOMMERCIAL = "GOV_LICENCE_NONCOMMERCIAL"
    GOV_LICENCE_UNKNOWN = "GOV_LICENCE_UNKNOWN"
    GOV_ATTESTATION_REQUIRED = "GOV_ATTESTATION_REQUIRED"
    GOV_CONSENT = "GOV_CONSENT"
    GOV_SHARING_LEVEL = "GOV_SHARING_LEVEL"
    GOV_CONTROLLED_ACCESS = "GOV_CONTROLLED_ACCESS"
    GOV_CLASS_DOWNGRADE = "GOV_CLASS_DOWNGRADE"
    GOV_DUO_DISEASE = "GOV_DUO_DISEASE"
    GOV_DUO_AMBIGUOUS = "GOV_DUO_AMBIGUOUS"
    GOV_DUO_SECTOR = "GOV_DUO_SECTOR"
    GOV_DUO_TIME_LIMIT = "GOV_DUO_TIME_LIMIT"
    GOV_DUO_RESEARCH_TYPE = "GOV_DUO_RESEARCH_TYPE"
    GOV_DUO_UNMAPPED = "GOV_DUO_UNMAPPED"
    GOV_AI_USE = "GOV_AI_USE"
    GOV_LICENCE_ACCEPTANCE = "GOV_LICENCE_ACCEPTANCE"
    GOV_UNKNOWN_ACTION = "GOV_UNKNOWN_ACTION"


class GovCodeInfo(StrictModel):
    """What the specs say about one code. `resolves_with` is filled only where a spec gives text for that code."""

    code: GovCode
    decision: GovDecision
    group: GovGroup
    in_sf1_table: StrictBool
    fires_when: str
    message_stem: Optional[str]
    resolves_with: Optional[str]
    resolves_with_source: Optional[str]
    also_needs_human: StrictBool = False


_STEMS = {
    GovGroup.NO_VALID_RECORD: "No valid governance record. Nothing was run.",
    GovGroup.EGRESS: "This would send data beyond what you allowed. Nothing was sent.",
    GovGroup.LOCAL_BUNDLE: "Not allowed for this case. A local bundle is available.",
    GovGroup.USE_LIMITS: "Your use limits do not permit this.",
    GovGroup.LICENCE: "This source is off under your settings.",
    GovGroup.ATTESTATION: "This needs your attestation in this session.",
    GovGroup.NEEDS_HUMAN: "A person must decide this. Paused.",
}
_SF6_EXAMPLES = "SF6_examples/placement_examples.json (synthetic example)"
_RESOLVES_WITH = {
    GovCode.GOV_EGRESS_CEILING: (
        "use the browser path where one exists, or ask the case owner to raise the ceiling (E3 is for open-consent or institution-hosted data)"
    ),
    GovCode.GOV_PROCESSOR_NOT_LISTED: "ask the case owner to add the processor in the governance record (F1), or skip the stage",
    GovCode.GOV_DEPLOYMENT_OFF: "use the browser path, or run on an institution-hosted deployment where E3 is enabled",
    GovCode.GOV_RETENTION: "keep the stage in the browser, or ask the case owner for a retention class above R0 (SF1)",
}
G, D, H = GovGroup, GovDecision.DENY, GovDecision.NEEDS_HUMAN
# (code, group, decision, fires_when). The group and decision follow the SF1 section 5 table; the wording of fires_when follows the reasons
# returned by SF1_examples/gate_reference.py. UNKNOWN_ACTION is returned by that gate but is not in the SF1 table.
_TABLE: list[tuple[GovCode, GovGroup, GovDecision, str]] = [
    (GovCode.GOV_NO_RECORD, G.NO_VALID_RECORD, D, "no governance record for this case"),
    (GovCode.GOV_HASH_MISMATCH, G.NO_VALID_RECORD, D, "the record does not match its stored hash"),
    (GovCode.GOV_NOT_ACTIVE, G.NO_VALID_RECORD, D, "the record status is not active"),
    (GovCode.GOV_NOT_YET_VALID, G.NO_VALID_RECORD, D, "the ethics determination or consent window has not started"),
    (GovCode.GOV_EXPIRED, G.NO_VALID_RECORD, D, "the ethics determination or consent window has ended, or a time limit on use has passed"),
    (GovCode.GOV_ACCESS_EXPIRED, G.NO_VALID_RECORD, D, "a controlled-access approval is not active today"),
    (GovCode.GOV_EGRESS_CEILING, G.EGRESS, D, "the requested egress level is above the record's ceiling"),
    (GovCode.GOV_PROCESSOR_NOT_LISTED, G.EGRESS, D, "the processor is not on the case allow-list"),
    (GovCode.GOV_DEPLOYMENT_OFF, G.EGRESS, D, "this deployment has E3 switched off"),
    (GovCode.GOV_RETENTION, G.LOCAL_BUNDLE, D, "a server save is beyond the retention class, or R0 allows no server storage"),
    (GovCode.GOV_MODEL_BLOCKED, G.LOCAL_BUNDLE, D, "the model kind is not enabled for this case"),
    (GovCode.GOV_USE_NOT_PERMITTED, G.USE_LIMITS, D, "the platform purpose is not enabled for this case"),
    (GovCode.GOV_DUO_NO_PERMISSION, G.USE_LIMITS, D, "POA or CC alone is not a research permission on this platform"),
    (GovCode.GOV_DUO_NO_ANCESTRY, G.USE_LIMITS, D, "ancestry research is prohibited by the use limits"),
    (GovCode.GOV_DUO_NO_METHODS, G.USE_LIMITS, D, "general methods research is not permitted"),
    (GovCode.GOV_DUO_GENETIC_ONLY, G.USE_LIMITS, D, "genetic studies only, and the case holds no genotype data"),
    (GovCode.GOV_DUO_NONCOMMERCIAL, G.USE_LIMITS, D, "non-commercial use only, and the operator is commercial or charging"),
    (GovCode.GOV_DUO_NONPROFIT, G.USE_LIMITS, D, "not-for-profit use only, and the use sector is commercial"),
    (GovCode.GOV_DUO_IRB, G.USE_LIMITS, D, "ethics approval is required and none is recorded"),
    (GovCode.GOV_DUO_PARTY, G.USE_LIMITS, D, "the user, project or institution is not on the approved list"),
    (GovCode.GOV_DUO_REGION, G.USE_LIMITS, D, "the processing region is outside the approved regions"),
    (GovCode.GOV_LICENCE_CLASS_C, G.LICENCE, D, "share-alike (class C) evidence is not opted in for this case"),
    (GovCode.GOV_LICENCE_MODE, G.LICENCE, D, "a class D source needs licence mode academic_nc or byo"),
    (GovCode.GOV_LICENCE_NONCOMMERCIAL, G.LICENCE, D, "the resource bars commercial use and the operator is commercial or charging"),
    (GovCode.GOV_LICENCE_UNKNOWN, G.LICENCE, D, "unknown licence class"),
    (GovCode.GOV_ATTESTATION_REQUIRED, G.ATTESTATION, D, "no live human attestation for this sharing level, or a widening has no fresh attestation"),
    (GovCode.GOV_CONSENT, G.ATTESTATION, D, "the consent element or ethics decision does not permit onward sharing"),
    (GovCode.GOV_SHARING_LEVEL, G.ATTESTATION, D, "the requested sharing level is above the case setting"),
    (GovCode.GOV_CONTROLLED_ACCESS, G.ATTESTATION, D, "controlled-access data stay local and are never exported"),
    (GovCode.GOV_CLASS_DOWNGRADE, G.ATTESTATION, D, "lowering the data class needs a fresh human attestation"),
    (GovCode.GOV_DUO_DISEASE, G.NEEDS_HUMAN, H, "disease-specific permission and no matching disease id"),
    (GovCode.GOV_DUO_AMBIGUOUS, G.NEEDS_HUMAN, H, "HMB and DS leave ancestry stratification to a human reading"),
    (GovCode.GOV_DUO_SECTOR, G.NEEDS_HUMAN, H, "not-for-profit use only, and the use sector is unknown"),
    (GovCode.GOV_DUO_TIME_LIMIT, G.NEEDS_HUMAN, H, "time-limited use and no end date recorded"),
    (GovCode.GOV_DUO_RESEARCH_TYPE, G.NEEDS_HUMAN, H, "a research-type restriction needs a human reading"),
    (GovCode.GOV_DUO_UNMAPPED, G.NEEDS_HUMAN, H, "a DUO term is not in the gate table"),
    (GovCode.GOV_AI_USE, G.NEEDS_HUMAN, H, "a data access approval does not state that AI use is permitted"),
    (GovCode.GOV_LICENCE_ACCEPTANCE, G.NEEDS_HUMAN, H, "a human must record acceptance of the resource terms"),
    (GovCode.GOV_UNKNOWN_ACTION, G.REFERENCE_GATE_ONLY, D, "the action is not in the gate table"),
]
# The reference gate also returns these codes as needs_human, when the context a check needs was not supplied or the basis is an exemption.
_ALSO_NEEDS_HUMAN = {GovCode.GOV_DUO_IRB, GovCode.GOV_DUO_PARTY, GovCode.GOV_DUO_REGION}

GOV_CODE_INFO: dict[GovCode, GovCodeInfo] = {
    code: GovCodeInfo(
        code=code,
        decision=decision,
        group=group,
        in_sf1_table=group is not GovGroup.REFERENCE_GATE_ONLY,
        fires_when=fires,
        message_stem=_STEMS.get(group),
        resolves_with=_RESOLVES_WITH.get(code),
        resolves_with_source=_SF6_EXAMPLES if code in _RESOLVES_WITH else None,
        also_needs_human=code in _ALSO_NEEDS_HUMAN,
    )
    for code, group, decision, fires in _TABLE
}


def gov_code_info(code: GovCode | str) -> GovCodeInfo:
    """Look up one code (an enum member or its string); raises ValueError for a string that is not a GOV_* code."""
    return GOV_CODE_INFO[GovCode(code)]


# ---- coded types of the record ----------------------------------------------------------------------------------------------

Ref = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]{2,63}$")]
GovernanceId = Annotated[str, StringConstraints(pattern=r"^gov_[0-9a-z]{8,26}$")]
CaseId = Annotated[str, StringConstraints(pattern=r"^case_[0-9a-z]{8,26}$")]
UserId = Annotated[str, StringConstraints(pattern=r"^usr_[0-9a-z]{8,26}$")]
ProjectId = Annotated[str, StringConstraints(pattern=r"^prj_[0-9a-z]{8,26}$")]
OrgId = Annotated[str, StringConstraints(pattern=r"^org_[0-9a-z]{8,26}$")]
AttestationId = Annotated[str, StringConstraints(pattern=r"^att_[0-9a-z]{8,26}$")]
DuoId = Annotated[str, StringConstraints(pattern=r"^DUO:[0-9]{7,8}$")]
Jurisdiction = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}(-[A-Z0-9]{1,3})?$")]
ProcessorName = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9._-]{1,39}$")]
ResourceId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9._-]{2,47}$")]
DiseaseId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_]{1,15}:[A-Za-z0-9_.-]{1,24}$")]
Region = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]
Tri = Literal["yes", "no", "unknown", "not_applicable"]
DataClass = Literal["C0", "C1", "C2", "C3"]
RetentionClass = Literal["R0", "R1", "R2", "R3"]
EgressCeiling = Literal["E0", "E1", "E2", "E3"]
EthicsBasis = Literal["non_human_subjects_determination", "irb_exempt_determination", "irb_approved", "other_ethics_approval"]
ETHICS_BASES = frozenset(EthicsBasis.__args__)  # type: ignore[attr-defined]
Determiner = Literal["institution_irb", "institution_designee", "external_ethics_committee"]
AttestationScope = Literal["intake", "amendment_widen", "level1_terms", "level2_phenotype_variant"]


def _check_date(value: Optional[str]) -> Optional[str]:
    if value is not None:
        datetime.strptime(value, "%Y-%m-%d")
    return value


def _check_datetime(value: Optional[str]) -> Optional[str]:
    if value is not None:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    return value


class Operator(StrictModel):
    operator_profile: Literal["non_commercial_org", "commercial"]
    charged: StrictBool
    profile_hash: Sha256Hex


class ConsentElements(StrictModel):
    data_sharing: Tri
    recontact_for_matching: Tri
    data_linkage: Tri
    return_of_results_to_family: Tri
    familial_participation: Tri


class LegalBasis(StrictModel):
    basis: Literal[
        "synthetic", "public_data_no_review", "non_human_subjects_determination", "irb_exempt_determination", "irb_approved", "other_ethics_approval"
    ]
    determination_ref: Optional[Ref]
    determined_by: Literal["not_applicable", "institution_irb", "institution_designee", "external_ethics_committee"]
    valid_from: Optional[IsoDate]
    valid_to: Optional[IsoDate]
    consent_model: Literal["not_applicable", "explicit_consent", "broad_consent", "waiver_of_consent", "deceased_or_unknown"]
    consent_elements: ConsentElements

    @field_validator("valid_from", "valid_to")
    @classmethod
    def _real_date(cls, value: Optional[str]) -> Optional[str]:
        return _check_date(value)


class Contains(StrictModel):
    genotype_data: StrictBool
    phenotype_terms: StrictBool
    free_text: StrictBool
    dates: StrictBool
    images: StrictBool
    family_members: StrictBool
    includes_minors: StrictBool


class DuoTerm(StrictModel):
    id: DuoId


class DuoItem(StrictModel):
    id: DuoId
    version: IsoDate
    modifiers: Annotated[list[DuoTerm], Field(max_length=12)]

    @field_validator("version")
    @classmethod
    def _real_date(cls, value: str) -> str:
        return _check_date(value) or value


class UseLimitParams(StrictModel):
    valid_to: Optional[IsoDate]
    moratorium_until: Optional[IsoDate]
    regions: unique_list(Region, 30)  # type: ignore[valid-type]
    users: unique_list(UserId, 50)  # type: ignore[valid-type]
    projects: unique_list(ProjectId, 50)  # type: ignore[valid-type]
    institutions: unique_list(OrgId, 50)  # type: ignore[valid-type]
    disease_ids: unique_list(DiseaseId, 30)  # type: ignore[valid-type]

    @field_validator("valid_to", "moratorium_until")
    @classmethod
    def _real_date(cls, value: Optional[str]) -> Optional[str]:
        return _check_date(value)


class UseLimits(StrictModel):
    duo: Annotated[list[DuoItem], Field(max_length=10)]
    params: UseLimitParams


class PlatformUses(StrictModel):
    research: StrictBool
    ancestry_stratification: StrictBool
    drug_development_research: StrictBool
    method_development: StrictBool
    operator_protocol_ref: Optional[Ref]
    reanalysis_watch: StrictBool
    sharing_level: Literal[0, 1, 2]

    @field_validator("sharing_level", mode="before")
    @classmethod
    def _not_a_bool(cls, value: object) -> object:
        """Python reads False as 0 and True as 1, so the Literal alone lets a boolean through; the exported schema refuses it."""
        if isinstance(value, bool):
            raise ValueError("sharing_level is an integer level, not a boolean")
        return value


class Retention(StrictModel):
    retention_class: RetentionClass = Field(alias="class")
    purge_after_days: Annotated[StrictInt, Field(ge=0, le=1095)]
    determination_ref: Optional[Ref]


class Licence(StrictModel):
    licence_mode: Literal["open_only", "academic_nc", "byo"]
    class_c_evidence: Literal["excluded", "included_by_researcher"]
    use_sector: Literal["academic_nonprofit", "government", "commercial_org", "unknown"]


class AccessItem(StrictModel):
    resource_id: ResourceId
    access_type: Literal["dbgap_data_access_request", "ega_data_access_agreement", "institutional_dua", "other_agreement"]
    approval_ref: Ref
    recorded_by: UserId
    valid_from: IsoDate
    valid_to: IsoDate
    duo: Annotated[list[DuoItem], Field(max_length=10)]
    security_attestation: Literal["nist_sp_800_171", "iso_27001", "none", "unknown"]
    third_party_compute_attested: StrictBool
    ai_use: Literal["permitted", "prohibited", "unknown"]
    obligations: unique_list(  # type: ignore[valid-type]
        Literal["publication_notice", "collaboration", "return_derived_data", "retention_limit", "deposit_notice", "no_recontact"], 8
    )
    status: Literal["pending", "active", "expired", "revoked"]

    @field_validator("valid_from", "valid_to")
    @classmethod
    def _real_date(cls, value: str) -> str:
        return _check_date(value) or value


class Attestation(StrictModel):
    attestation_id: AttestationId
    attested_by: UserId
    attested_at: IsoDateTimeZ
    scope: AttestationScope
    consent_basis: Literal["explicit_consent", "ethics_committee_decision", "other_documented"]
    jurisdiction: Jurisdiction
    ethics_ref: Optional[Ref]
    expires_at: Optional[IsoDateTimeZ]
    revoked_at: Optional[IsoDateTimeZ]
    statement_sha256: Sha256Hex
    wording_version: Annotated[StrictInt, Field(ge=1, le=10000)]
    session_kind: Literal["interactive_human"]

    @field_validator("attested_at", "expires_at", "revoked_at")
    @classmethod
    def _real_datetime(cls, value: Optional[str]) -> Optional[str]:
        return _check_datetime(value)


class Audit(StrictModel):
    prev_hash: Optional[Sha256Hex]
    entry_hash: Sha256Hex


# ---- invariants -------------------------------------------------------------------------------------------------------------

INVARIANTS: dict[str, str] = {
    "INV-01": "C0 is synthetic or public data: no review reference, no de-identification method",
    "INV-02": "C1 de-identified: an ethics basis, a stated method, at least one use limit",
    "INV-03": "C2 limited data set or coded data: an ethics basis, limited or coded method, at least one use limit",
    "INV-04": "C3 identifiable: an ethics basis, no de-identification, at least one use limit",
    "INV-05": "any ethics basis needs a determination reference and a named kind of determiner",
    "INV-06": "hosted prototype keeps C2 and C3 local: egress at most E1 and nothing retained",
    "INV-07": "hosted prototype caps C1 at E2",
    "INV-08a": "R0 means no server persistence",
    "INV-08b": "R1 is at most 30 days",
    "INV-08c": "R2 is at most 365 days",
    "INV-08d": "R3 is at most 1095 days",
    "INV-09a": "R2 is for C0 or C1 only",
    "INV-09b": "R3 is for C0 only",
    "INV-09c": "R2 on C1 needs a retention determination reference",
    "INV-10": "controlled-access data: register entry, not hosted public, E0, R0, no hosted models, no processors, no sharing",
    "INV-11": "a register entry forces the controlled-access flag",
    "INV-12a": "onward sharing of non-public data needs the consent element or ethics decision to say yes",
    "INV-12b": "level 1 sharing needs a level 1 or level 2 attestation on the record",
    "INV-12c": "level 2 sharing needs a level 2 attestation on the record",
    "INV-13": "an active record carries a human intake attestation",
    "INV-14": "a commercial operator or any charging excludes the academic non-commercial licence mode",
    "INV-15": "operator use of non-public cases for method development needs a protocol reference",
    "INV-16": "hosted generative models count as E3 egress",
    "INV-17": "the first version has no predecessor hash, later versions must have one",
}
_RETENTION_DAYS = {"R0": (0, 0, "INV-08a"), "R1": (1, 30, "INV-08b"), "R2": (1, 365, "INV-08c"), "R3": (1, 1095, "INV-08d")}


class GovernanceRecord(StrictModel):
    """One record per case version (SF1 `cgr/1.0`). Construction fails with `type == "cgr_invariant"` when an INV rule is broken."""

    schema_version: Literal["cgr/1.0"]
    example_marker: Optional[Literal["SYNTHETIC_EXAMPLE_NOT_REAL_DATA"]] = None
    governance_id: GovernanceId
    case_id: CaseId
    record_version: Annotated[StrictInt, Field(ge=1, le=100000)]
    created_at: IsoDateTimeZ
    status: Literal["draft", "active", "suspended", "expired", "revoked", "closed"]
    deployment_kind: Literal["hosted_public", "institution_hosted", "local_only"]
    jurisdiction: Jurisdiction
    operator: Operator
    legal_basis: LegalBasis
    data_class: DataClass
    deid_method: Literal[
        "not_applicable", "safe_harbor", "expert_determination", "other_documented", "limited_data_set", "coded_key_held_elsewhere", "none"
    ]
    contains: Contains
    use_limits: UseLimits
    platform_uses: PlatformUses
    egress_ceiling: EgressCeiling
    processors_allowed: unique_list(ProcessorName, 40)  # type: ignore[valid-type]
    generative_model_use: Literal["none", "local_only", "platform_hosted", "third_party_hosted"]
    retention: Retention
    licence: Licence
    controlled_access: StrictBool
    access_register: Annotated[list[AccessItem], Field(max_length=50)]
    attestations: Annotated[list[Attestation], Field(max_length=200)]
    audit: Audit

    @field_validator("created_at")
    @classmethod
    def _real_datetime(cls, value: str) -> str:
        return _check_datetime(value) or value

    @model_validator(mode="after")
    def _invariants(self) -> "GovernanceRecord":
        broken = check_invariants(self)
        if broken:
            raise PydanticCustomError("cgr_invariant", "invariants broken: {rules}", {"rules": ",".join(broken)})
        return self

    def hash_body(self) -> dict:
        """The record as JSON-like data without `audit.entry_hash` (and without an unset `example_marker`): what the entry hash covers."""
        body = self.model_dump(mode="json", by_alias=True)
        body["audit"].pop("entry_hash")
        if body.get("example_marker") is None:
            body.pop("example_marker", None)
        return body

    def compute_entry_hash(self) -> str:
        """SHA-256 of the canonical body. For ASCII content this equals SF1's `canonical_hash` (sorted keys, no whitespace)."""
        return sha256_hex(self.hash_body())

    def verify_entry_hash(self) -> bool:
        """True when the stored `audit.entry_hash` matches the record (the gate denies with GOV_HASH_MISMATCH otherwise)."""
        return self.compute_entry_hash() == self.audit.entry_hash


def check_invariants(rec: GovernanceRecord) -> list[str]:
    """Ids of the SF1 invariants (INV-01 to INV-17) the record breaks, sorted; empty when it is consistent."""
    broken: set[str] = set()
    cls, basis, deid = rec.data_class, rec.legal_basis, rec.deid_method
    ethics = basis.basis in ETHICS_BASES
    has_duo = len(rec.use_limits.duo) >= 1
    ret = rec.retention
    scopes = {a.scope for a in rec.attestations}
    non_public = cls in ("C1", "C2", "C3")
    public_basis = basis.basis in ("synthetic", "public_data_no_review") and basis.determination_ref is None and basis.determined_by == "not_applicable"
    if cls == "C0" and not (deid == "not_applicable" and public_basis):
        broken.add("INV-01")
    if cls == "C1" and not (deid in ("safe_harbor", "expert_determination", "other_documented") and ethics and has_duo):
        broken.add("INV-02")
    if cls == "C2" and not (deid in ("limited_data_set", "coded_key_held_elsewhere") and ethics and has_duo):
        broken.add("INV-03")
    if cls == "C3" and not (deid == "none" and ethics and has_duo):
        broken.add("INV-04")
    if ethics and not (basis.determination_ref is not None and basis.determined_by in ("institution_irb", "institution_designee", "external_ethics_committee")):
        broken.add("INV-05")
    if rec.deployment_kind == "hosted_public":
        if cls in ("C2", "C3") and not (rec.egress_ceiling in ("E0", "E1") and ret.retention_class == "R0"):
            broken.add("INV-06")
        if cls == "C1" and rec.egress_ceiling == "E3":
            broken.add("INV-07")
    low, high, retention_rule = _RETENTION_DAYS[ret.retention_class]
    if not low <= ret.purge_after_days <= high:
        broken.add(retention_rule)
    if ret.retention_class == "R2" and cls not in ("C0", "C1"):
        broken.add("INV-09a")
    if ret.retention_class == "R3" and cls != "C0":
        broken.add("INV-09b")
    if cls == "C1" and ret.retention_class == "R2" and ret.determination_ref is None:
        broken.add("INV-09c")
    if rec.controlled_access and not (
        len(rec.access_register) >= 1
        and rec.deployment_kind in ("institution_hosted", "local_only")
        and rec.egress_ceiling == "E0"
        and rec.generative_model_use in ("none", "local_only")
        and rec.platform_uses.sharing_level == 0
        and not rec.processors_allowed
        and ret.retention_class == "R0"
    ):
        broken.add("INV-10")
    if rec.access_register and not rec.controlled_access:
        broken.add("INV-11")
    level = rec.platform_uses.sharing_level
    if non_public and level >= 1 and rec.legal_basis.consent_elements.data_sharing != "yes":
        broken.add("INV-12a")
    if level == 1 and not scopes & {"level1_terms", "level2_phenotype_variant"}:
        broken.add("INV-12b")
    if level == 2 and "level2_phenotype_variant" not in scopes:
        broken.add("INV-12c")
    if rec.status == "active" and "intake" not in scopes:
        broken.add("INV-13")
    if (rec.operator.operator_profile == "commercial" or rec.operator.charged) and rec.licence.licence_mode == "academic_nc":
        broken.add("INV-14")
    if non_public and rec.platform_uses.method_development and rec.platform_uses.operator_protocol_ref is None:
        broken.add("INV-15")
    if rec.generative_model_use in ("platform_hosted", "third_party_hosted") and rec.egress_ceiling != "E3":
        broken.add("INV-16")
    if (rec.record_version == 1) != (rec.audit.prev_hash is None):
        broken.add("INV-17")
    return sorted(broken)
