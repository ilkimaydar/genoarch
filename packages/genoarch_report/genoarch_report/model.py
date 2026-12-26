"""The typed contract of the research findings report (S17 section 2) and the report's claim-to-evidence trace.

This module is the single source of the report JSON Schema: `genoarch_report.schema` generates `examples/report.schema.json` and
`examples/input.schema.json` from `Report` and `S17Input`. Every contract model forbids extra fields, so a signature, free-text, diagnosis, dose or
recommendation field cannot appear without editing this file (S17 section 2). Field names and vocabularies are those of `S17_examples/s17_contract.py`;
the only additions are the `Trace` block (the claim register the task asks for) and a handful of typed sub-records where the spec uses `dict`.

Integration shims (marked `Shim`): the stage payload views `S04Payload`, `S05Payload`, `S06Payload`, `S07Payload`, `S08Payload` read only the fields S17
uses, in the shapes of the S17 synthetic example. No package for S04 to S08 exists yet and their section 2 was not re-read (UNVERIFIED).
"""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal, Optional, Union

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator

from .constants import EVIDENCE_ID_PATTERN, SHA_PATTERN

Sha = Field(pattern=SHA_PATTERN)
MeasuredLabel = Literal["calibrated_stratum", "calibrated_marginal", "uncalibrated", "reported_by_source", "derived"]
Decision = Literal["candidate", "rejected", "unknown", "contributory", "causative"]
AcmgClass = Literal["benign", "likely_benign", "uncertain_significance", "likely_pathogenic", "pathogenic", "not_provided"]
ReasonCode = Literal["evidence_reviewed", "insufficient_evidence", "phenotype_mismatch", "segregation_pending", "technical_artefact_suspected", "other_no_text"]
StageStatusName = Literal["PENDING", "READY", "RUNNING", "SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED", "BLOCKED", "DENIED"]
CoverageState = Literal["assessed_adequately", "assessed_with_gaps", "not_assessed"]
ReportCoverageState = Literal["assessed_adequately", "assessed_with_gaps", "not_assessed", "coverage_unknown"]
ReviewState = Literal["live", "stale", "not_reviewed", "needs_second_review"]


class Strict(BaseModel):
    """Base of every contract model: no extra fields, immutable."""

    # The printed error (str, repr) names the field and the rule, never the typed value; errors() and json() keep it (VER30C-002, VER33C-006).
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class Shim(BaseModel):
    """Base of the stage payload views: reads the fields S17 uses and ignores the rest. INTEGRATION SHIM."""

    model_config = ConfigDict(extra="ignore", frozen=True)


ID_TOKEN = r"^[A-Za-z0-9][A-Za-z0-9_.:@\-]{0,63}$"  # a gene symbol, disease id or gene key: an identifier, never a sentence (VER14-F05)
LABEL_TOKEN = r"^[a-z][a-z0-9_]{1,47}$"  # a stage vocabulary word such as `weakly_against`
# The case id of genoarch_translation, copied (this library may not import it: test_hygiene); tests/test_case_id_shape.py compares the two copies (VER28D-001).
# A pattern cannot keep a name out of a free string, but it stops a sentence and a date in the usual shapes; an eight-digit date stays a limit (VER14-F23).
CASE_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9:._/-]{0,63}$"
CASE_ID_DATE_SHAPE = re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4}")


def _not_a_date(value: str) -> str:
    """A case id is an identifier, never a date; the message repeats nothing of the value."""
    if CASE_ID_DATE_SHAPE.search(value):
        raise ValueError("a case id may not hold a date")
    return value


CaseId = Annotated[str, StringConstraints(pattern=CASE_ID_PATTERN), AfterValidator(_not_a_date)]


def _unit_interval(value: Any) -> Any:
    """A probability lies in [0, 1]; NaN fails the comparison and is refused too (VER14-F06)."""
    if value is None:
        return value
    if isinstance(value, bool) or not (0 <= value <= 1):
        raise ValueError("a probability lies in [0, 1]")
    return value


# ---------------------------------------------------------------------------------------------------------------------------------- input
class Measured(Strict):
    """A number with its unit, the evidence ids it cites and a label that says what kind of number it is (S17 section 2)."""

    value: Union[float, int, None]
    unit: str
    prov: list[str]
    label: MeasuredLabel

    @field_validator("value", mode="before")
    @classmethod
    def _no_bool(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("a boolean is not a number")
        return value


class Reviewer(Strict):
    """The person who decided. `orcid` is only ever set by an authenticated sign-in, never typed (S17 section 3)."""

    account_id: str
    display_name: Optional[str] = None
    orcid: Optional[str] = None
    orcid_authenticated: bool = False
    kind: Literal["person"]


class Subject(Strict):
    """What a sign-off is about, for example a variant key."""

    kind: str
    id: str


class SignOff(Strict):
    """A person's decision. The platform stores it; it never creates, edits or infers one (S17 section 4.4)."""

    signoff_id: str
    case_id: CaseId
    subject: Subject
    decision: Decision
    acmg_class: AcmgClass = "not_provided"
    reason_code: ReasonCode
    reviewer: Reviewer
    actor_type: Literal["human_session"]
    decided_at: str
    evidence_sha256: str = Sha
    wording_sha256: str = Sha
    status: Literal["active", "withdrawn"]
    supersedes: Optional[str] = None


class HgvsValidator(Strict):
    """The validator that produced a check: name, version and run date go in the methods block (S17 section 4.5)."""

    name: str
    version: str
    run_on: str


class HgvsCheck(Strict):
    """One validation record for one exact nomenclature string."""

    check_id: str
    variant_id: str
    input: str
    validator: HgvsValidator
    status: Literal["valid", "invalid", "error"]


class Pin(Strict):
    """A resource version pin (S17 section 2; licence classes A to D plus U, unresolved, from SF5)."""

    pin_id: int
    resource: str
    version_label: str
    published_at: str
    retrieved_at: str
    date_quality: Literal["exact", "approximate", "observed", "unknown"] = "exact"
    licence_class: Literal["A", "B", "C", "D", "U"]
    attribution_req: str


class Envelope(Strict):
    """One stage's result record (S01 to S08 in S15's envelope). Local to this package: it is not `genoarch_schema.StageResult` (see README)."""

    stage: str
    status: StageStatusName
    research_use_only: Literal[True]
    abstentions: list[dict[str, Any]]
    risk_ledger: dict[str, Any]
    pins: list[int]
    prov_events: list[int]
    model_version: Optional[str] = None
    payload: dict[str, Any]
    output_hash: Optional[str] = None


class CoverageRow(Strict):
    """One gene's typed coverage state from a coverage source (S17 section 4.3)."""

    gene: str
    state: CoverageState
    ref: str
    detail: Optional[str] = None


class CoverageSource(Strict):
    """Coverage as supplied. With no source every gene is `coverage_unknown`."""

    source: Optional[str] = None
    rows: list[CoverageRow] = Field(default_factory=list)


class Config(Strict):
    """Run configuration (S17 section 2). Secondary findings stay `not_sought` (S17 section 4.6, D-S17-5 recommended option)."""

    allow_causative: bool = False
    require_second_reviewer: bool = False
    secondary_findings: Literal["not_sought"] = "not_sought"


class S17Input(Strict):
    """What the assembler reads. No clock, network or language model is involved in assembling a report from it."""

    case_id: CaseId
    run_id: str
    profile: Literal["phase_a"]
    knowledge_asof: str
    assembled_at: str
    config: Config
    pins: list[Pin]
    envelopes: list[Envelope]
    coverage: CoverageSource = Field(default_factory=CoverageSource)
    hgvs_checks: list[HgvsCheck] = Field(default_factory=list)
    signoffs: list[SignOff] = Field(default_factory=list)


# ---------------------------------------------------------------------------------------------------------------------------------- shims
class S04Hgvs(Shim):
    transcript: Optional[str] = None
    c: Optional[str] = None
    p: Optional[str] = None


class S04Evidence(Shim):
    code: str
    status: str


class S04Points(Shim):
    pathogenic: Union[int, float] = 0
    benign: Union[int, float] = 0
    total: Union[int, float]


class S04Call(Shim):
    points_tier: str
    tier: str
    status: str


class S04Variant(Shim):
    """INTEGRATION SHIM: one S04 variant as the S17 example shows it."""

    id: str
    gene: str
    hgvs: Optional[S04Hgvs] = None
    evidence: list[S04Evidence] = Field(default_factory=list)
    points: S04Points
    call: S04Call


class S04Payload(Shim):
    variants: list[S04Variant] = Field(default_factory=list)


class S05Hypothesis(Shim):
    """INTEGRATION SHIM: one ranked hypothesis of S05."""

    rank: int
    disease_id: str = Field(pattern=ID_TOKEN)
    gene_symbol: str = Field(pattern=ID_TOKEN)
    variants: list[str] = Field(default_factory=list)
    posterior: Union[float, int]
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("posterior")
    @classmethod
    def _posterior_in_range(cls, value: Any) -> Any:
        return _unit_interval(value)


class S05Gate(Shim):
    """INTEGRATION SHIM: S05's answer gate."""

    answered: bool
    confidence: Union[float, int]
    margin: Union[float, int, None] = None
    threshold: Union[float, int]
    target_risk: Union[float, int]
    calibration_id: Optional[str] = None
    withheld_because: Optional[str] = None

    @field_validator("confidence", "threshold", "target_risk", "margin")
    @classmethod
    def _numbers_in_range(cls, value: Any) -> Any:
        return _unit_interval(value)


class S05Payload(Shim):
    hypotheses: list[S05Hypothesis] = Field(default_factory=list)
    gate: Optional[S05Gate] = None
    next_evidence: list[dict[str, Any]] = Field(default_factory=list)
    carry_forward: list[int] = Field(default_factory=list)


class S06Verdict(Shim):
    gene: str = Field(pattern=ID_TOKEN)
    verdict: str = Field(pattern=LABEL_TOKEN)
    abstentions: list[dict[str, Any]] = Field(default_factory=list)


class S06Payload(Shim):
    verdicts: list[S06Verdict] = Field(default_factory=list)


class S07Candidate(Shim):
    id: str
    rank: Optional[int] = None
    label: str = Field(pattern=LABEL_TOKEN)
    lanes: list[dict[str, Any]] = Field(default_factory=list)


class S07Payload(Shim):
    verdict: Optional[str] = None
    candidates: list[S07Candidate] = Field(default_factory=list)
    abstentions: list[dict[str, Any]] = Field(default_factory=list)
    next_evidence: list[dict[str, Any]] = Field(default_factory=list)


class S08Payload(Shim):
    status: Optional[str] = None
    cascade_status: Optional[str] = None
    abstention: Optional[dict[str, Any]] = None


# ---------------------------------------------------------------------------------------------------------------------------------- report
class FixedStatement(Strict):
    id: str
    text: str


class Header(Strict):
    """The banner and the fixed statements (S17 section 5). `content_sha256` leaves out the assembly time."""

    ruo_notice: str
    report_kind: Literal["research_findings_report"]
    fixed: list[FixedStatement]
    case_id: CaseId
    run_id: str
    knowledge_asof: str
    assembled_at: str
    assembler_version: str
    layout: list[str]
    content_sha256: str = Sha


class DowngradedBy(Strict):
    stage: str
    label: str


class StageLabel(Strict):
    stage: str
    label: str


class Verdict(Strict):
    """The composed status. It carries no number and never claims a composed guarantee (S17 section 4.2)."""

    status: Literal["answered", "candidate", "abstained"]
    answer_withheld: bool
    rule: Literal["monotone_downgrade_v1"]
    message: str
    downgraded_by: Optional[DowngradedBy]
    supports: list[StageLabel]
    caveats: list[StageLabel]
    carry_forward: list[int]
    s08_routing_status: Optional[str]
    composed_guarantee: Literal["none_claimed"]
    resolving_evidence: list[dict[str, Any]]


class Hypothesis(Strict):
    rank: int
    disease_id: str
    gene_symbol: str
    variants: list[str]
    posterior: Measured
    s06: Optional[str]
    s07: Optional[str]


class Nomenclature(Strict):
    printed: list[str]
    status: Literal["validated", "not_printed_unvalidated"]


class PlatformAssessment(Strict):
    label: str
    points_tier: str
    call_status: str
    points_total: Measured


class Review(Strict):
    """A variant's investigator review state. A decision or class appears only when `state` is `live`."""

    state: ReviewState
    decision: Optional[Decision] = None
    acmg_class: Optional[str] = None
    reason_code: Optional[str] = None
    reviewer_display: Optional[str] = None
    decided_at: Optional[str] = None
    signoff_id: Optional[str] = None
    statement: str


class VariantRow(Strict):
    variant_id: str
    gene: str
    coordinates: str
    nomenclature: Nomenclature
    platform_assessment: PlatformAssessment
    investigator_review: Review
    evidence_sha256: str = Sha


class ReviewSummary(Strict):
    n_total: int
    n_reviewed: int
    n_stale: int
    n_not_reviewed: int


class SignoffReviewer(Strict):
    display_name: Optional[str]
    account_id: str


class SignoffLogRow(Strict):
    signoff_id: str
    subject: Subject
    state: Literal["live", "stale", "superseded", "withdrawn"]
    decision: Decision
    acmg_class: str
    reason_code: str
    reviewer: SignoffReviewer
    decided_at: str
    supersedes: Optional[str]


class GeneCoverage(Strict):
    gene: str
    state: ReportCoverageState
    ref: Optional[str]
    detail: Optional[str]
    statement: Optional[str] = None


class ModalityCoverage(Strict):
    modality: str
    state: Literal["assessed_see_gene_coverage", "not_assessed"]
    owner_stages: list[str]


class CoverageReport(Strict):
    genes: list[GeneCoverage]
    modalities: list[ModalityCoverage]
    default_state: Literal["coverage_unknown"]


class SecondaryFindings(Strict):
    policy: Literal["not_sought"]
    list_version: Optional[str]
    statement: str


class StageGuarantee(Strict):
    stage: str
    guarantee: Optional[str]
    stratum: Optional[str]
    n_cal: Optional[int]


class Cascade(Strict):
    stage_ledger: list[StageGuarantee]
    end_to_end_guarantee: Literal["none_claimed"]


class LedgerEntry(Strict):
    stage: str
    kind: str
    code: Optional[str]
    message: str
    resolves_with: Optional[str]
    source_pointer: str
    subject: Optional[str]


class UnverifiedEntry(Strict):
    pointer: str
    reason: str


class PinRow(Strict):
    pin_id: int
    resource: str
    version_label: str
    published_at: str
    age_days_at_asof: Measured
    licence_class: Literal["A", "B", "C", "D", "U"]
    attribution: str


class Exports(Strict):
    """The Phenopacket fragment S17 prepares (S17 section 4.4). It leaves only on the investigator's opt-in."""

    phenopacket_interpretations: list[dict[str, Any]]
    progressStatus: Literal["IN_PROGRESS", "UNKNOWN_PROGRESS"]  # the Phenopacket schema's own field name


class Claim(Strict):
    """A statement or number of the report and the evidence it rests on. Added by this package; not in S17 section 2 (UNVERIFIED)."""

    claim_id: str = Field(pattern=r"^clm-[0-9]{4,}$")
    kind: Literal["number", "hypothesis", "assessment", "review", "nomenclature", "coverage", "verdict"]
    pointer: str
    evidence_ids: list[str] = Field(min_length=1)


class EvidenceRecord(Strict):
    """What an evidence id resolved to: an event of a stage, a pin of the table, or a stage's risk ledger."""

    evidence_id: str = Field(pattern=EVIDENCE_ID_PATTERN)
    kind: Literal["prov_event", "pin", "ledger"]
    stage: Optional[str]
    source: Literal["input_envelope", "pin_table", "stage_ledger", "own_ledger", "provenance_log"]
    digest: Optional[str] = None


class Trace(Strict):
    """The claim-to-evidence register: every claim, every evidence id the claims cite and where each resolved."""

    claims: list[Claim]
    evidence_index: list[EvidenceRecord]


class MethodStage(Strict):
    stage: str
    status: StageStatusName
    model_version: Optional[str]


class ValidatorRef(Strict):
    name: str
    version: str
    run_on: str


class TemplateSetRef(Strict):
    """The template set the report was built with (a stored report renders with this set, never a newer one)."""

    id: str
    version: str
    digest: str = Sha


class CardRef(Strict):
    """A 17e method card carried in the appendix; the hash is the card block's hash (bare hexadecimal, as in the card text)."""

    card_id: str
    card_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Methods(BaseModel):
    """The methods block. S17 section 2 lists `methods` without fields, so unknown keys are kept (`extra="allow"`); the known keys are typed here."""

    model_config = ConfigDict(extra="allow", frozen=True)

    stages: list[MethodStage]
    assembler: str
    rule: str
    author_only_items: list[str]
    validators: list[ValidatorRef]
    template_set: TemplateSetRef
    method_cards: list[CardRef] = Field(default_factory=list)


class Report(Strict):
    """The research findings report (S17 section 2) with its trace. Eight section titles, fixed notices, no result or interpretation heading."""

    header: Header
    verdict: Verdict
    hypotheses: list[Hypothesis]
    variants: list[VariantRow]
    investigator_review_summary: ReviewSummary
    signoff_log: list[SignoffLogRow]
    coverage: CoverageReport
    secondary_findings: SecondaryFindings
    cascade: Cascade
    abstention_ledger: list[LedgerEntry]
    unverified_register: list[UnverifiedEntry]
    methods: Methods
    pins: list[PinRow]
    exports: Exports
    trace: Trace
