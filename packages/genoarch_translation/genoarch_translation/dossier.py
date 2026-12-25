"""The S15 dossier contract (S15 section 2): the intake models (``DossierInput`` and its shims) and the output models (``Dossier``).

The dossier is one dated research document for a qualified clinical or translational team. It predicts and calibrates nothing; its guarantee is
completeness: every upstream abstention and UNVERIFIED flag appears, every number points to a dated source, and the document states no
recommendation, efficacy, dosing or eligibility. Every model forbids extra fields.

Integration shims (marked in the README and the report): ``StageEnvelope`` carries the common envelope S15 reads from each stage but its ``payload`` stays
opaque, so the production adapters for S01 to S14 (S15 task 2) are not built. ``CaseSummaryIn``, ``TargetIn`` and ``RetrievalIn`` are small local
models of what S01 to S04, S09 and S11 hand over; ``ConsentAttestation`` stands for the S08 type. Sections for S12, S13 and S14 (screening, safety)
are not modelled.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import ConfigDict, Field, model_validator

from .inputs import CtgovSnapshot, Labelled, RegulatoryTable
from .models import (
    BlockOutput,
    CaseId,
    Measured,
    Quoted,
    S15bOutput,
    S15cOutput,
    S15dOutput,
    S15eOutput,
    S15fOutput,
    S15gOutput,
    Sha,
    StageId,
    Strict,
)
from .vocab import Direction, Guarantee, Mechanism, PartnerType, S15FixedId

_Date = date  # a field named ``date`` would shadow the type inside its own class body


# ---------------------------------------------------------------- intake
class RiskLedger(Strict):
    stage: StageId
    guarantee: Guarantee
    stratum: Optional[str] = None
    n_cal: Optional[int] = None
    alpha_spent: Optional[float] = None
    calibration_asof: Optional[date] = None  # PROPOSED cross-stage field (S15 section 6); no stage emits it yet


class Pin(Strict):
    """A resource pin as S15 reads it (A10 ``resource_pin``): version, dates, digest, date quality and licence class."""

    pin_id: int
    resource: str
    version_label: str
    version_kind: str
    published_at: Optional[date]
    retrieved_at: datetime
    digest: Sha
    date_quality: Literal["release", "observed", "unknown"]
    licence_class: Literal["A", "B", "C", "D"]
    verified: bool
    licence_verified: bool


class StageEnvelope(Strict):
    stage: StageId
    stage_version: str
    status: Literal["SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED", "BLOCKED", "DENIED"]
    research_use_only: Literal[True]
    knowledge_asof: Optional[date]
    abstentions: List[Dict[str, Any]]  # stage-specific shape; S15 normalises, never rewrites
    risk_ledger: RiskLedger
    pins: List[int]
    prov_events: List[str]
    payload: Dict[str, Any]  # opaque to the contract
    output_hash: Optional[Sha] = None
    ran_for: Optional[List[str]] = None  # PROPOSED runner field: genes the stage ran for


class ProvEventIn(Strict):
    id: str
    stage: str
    kind: str
    pin_ids: List[int]


class ConsentAttestation(Strict):
    """integration shim: the S08 ConsentAttestation, reduced to what S15 reads (a level and whether it is live)."""

    level: int
    live: bool


class TermIn(Strict):
    id: str = Field(pattern=r"^HP:\d{7}$")
    label: Optional[str] = None


class VariantRow(Strict):
    id: str
    gene: str
    freq_state: str
    points_total: Optional[Measured] = None
    call_tier: Optional[Literal["P", "LP", "VUS", "LB", "B"]] = None
    call_status: Literal["issued", "withheld"]


class CaseSummary(Strict):
    present_terms: List[TermIn]
    absent_terms: List[TermIn]
    n_present: Measured
    n_absent: Measured
    qc_tier: Optional[Literal["A", "B", "C"]] = None
    variants: List[VariantRow]  # empty in partner_share without a live level-2 attestation


class EvidenceRow(Strict):
    evidence_id: str
    stage: StageId
    subject: str
    claim: str
    value: Optional[Measured] = None  # None for class D: only id, link and digest persist
    licence_class: Literal["A", "B", "C", "D"]
    taint: Optional[Literal["CC-BY-SA-3.0"]] = None
    url: Optional[str] = None
    payload_sha256: Optional[Sha] = None
    pin_id: int
    date_kind: Literal["release", "observed", "unknown"]
    date: Optional[_Date] = None


class NegEvidence(Strict):
    claim: str
    status: str
    as_of: date


class StructureStatus(Strict):
    answered: Optional[bool] = None
    stopped_at: Optional[str] = None
    detail_code: Optional[str] = None


class Target(Strict):
    gene: str
    disease_id: str
    decision: Literal["proceed", "proceed_with_flags", "no_modality_fit", "abstain"]
    direction: Direction
    mechanism_set: List[Mechanism]
    mechanism_tier: Optional[Literal["tier_1", "tier_2", "tier_3"]] = None
    modalities_supported: List[str]
    modalities_blocked: List[str]
    modalities_conditional: List[str]
    negative_evidence: List[NegEvidence]
    constraint_lof_oe_upper: Optional[Measured] = None
    structure: StructureStatus


class RetrievalRow(Strict):
    gene: str
    entity_id: str
    entity_type: Literal["named_compound"]
    relation: str
    tier: Optional[Literal["T1", "T2", "T3", "T4", "T5"]] = None  # S11's category of evidence strength; never a score
    direction_match: Optional[Literal["compatible", "opposed", "unknown"]] = None
    s09_direction: Direction
    evidence_level: Literal["annotation_only", "measured_activity"]
    max_phase: Optional[Measured] = None
    n_independent_documents: Optional[Measured] = None
    median_pchembl: Optional[Measured] = None
    p_repro: Optional[Measured] = None  # labelled calibrated only if S11's own ledger says so
    source: str
    pin_id: int
    licence_class: Literal["A", "B", "C"]  # class D is refused
    taint: Optional[Literal["CC-BY-SA-3.0"]] = None
    limitations: List[str] = Field(min_length=1)  # a retrieval row without a stated limit is not allowed


class MatchOption(Strict):
    kind: str
    artefact_id: Optional[str] = None
    status: Literal["prepared_not_sent", "not_prepared"]
    requires: List[str]


class DossierInput(Labelled):
    """What the assembler reads. The six sub-blocks arrive already built by the runner step (``sub_blocks``); the assembler only copies them in
    (SB12 section 2), so S15 section 4.1 holds: no network, clock or language model at assembly."""

    model_config = ConfigDict(hide_input_in_errors=True)  # a validation error names the field and the rule, never the typed case id (VER28D-004)

    case_id: CaseId
    run_id: str
    knowledge_asof: date
    assembled_at: datetime
    profile: Literal["internal", "partner_share"]
    jurisdictions: List[Literal["US", "EU"]]
    partner_types: List[PartnerType]
    share_attestation: Optional[ConsentAttestation] = None
    pins: List[Pin]
    prov_events: List[ProvEventIn]
    envelopes: List[StageEnvelope]
    case_summary: CaseSummary
    evidence: List[EvidenceRow]
    targets: List[Target] = Field(default_factory=list)
    retrieval: List[RetrievalRow] = Field(default_factory=list)
    trial_lookup: Optional[CtgovSnapshot] = None
    matchmaking: List[MatchOption] = Field(default_factory=list)
    s11_seed_ids: List[str] = Field(default_factory=list)  # opaque registry ids S11 passes on (S15 section 4.6)
    regulatory_table: RegulatoryTable
    sub_blocks: List[BlockOutput] = Field(default_factory=list)


# ---------------------------------------------------------------- output
class FixedText(Strict):
    id: S15FixedId
    text: str


class Header(Strict):
    dossier_id: str
    case_id: str
    run_id: str
    profile: Literal["internal", "partner_share"]
    assembled_at: datetime
    knowledge_asof: date
    assembler_version: str
    jurisdictions: List[str]
    ruo_notice: str
    ruo_notice_sha256: Sha
    fixed: List[FixedText]
    content_sha256: Sha  # excludes assembled_at and the lint block, so reassembly is byte-stable


class Cell(Strict):
    state: Literal["answered", "answered_with_flags", "abstained", "skipped", "not_run", "not_applicable", "failed"]
    ledger_ids: List[str]


class CoverageRow(Strict):
    subject: str  # "case" or a gene symbol
    cells: Dict[StageId, Cell]


class Coverage(Strict):
    stages: List[StageId]
    rows: List[CoverageRow]


class Hypothesis(Strict):
    rank: int
    disease_id: str
    gene: str
    variants: List[str]
    posterior: Measured
    gate_state: Literal["answered", "withheld"]
    withheld_because: Optional[str] = None
    carried_forward: bool
    evidence_ids: List[str]


class StageLedgerRow(Strict):
    stage: StageId
    guarantee: str
    stratum: Optional[str] = None
    n_cal: Optional[Measured] = None
    alpha_spent: Optional[Measured] = None
    calibration_asof: Optional[date] = None


class Cascade(Strict):
    gate_answered: bool
    gate_confidence: Measured
    gate_threshold: Measured
    target_risk: Measured
    nota_mass: Measured
    stage_ledger: List[StageLedgerRow]
    end_to_end_guarantee: Literal["none_claimed"]


class SnapshotPin(Strict):
    pin_id: int
    resource: str
    version_label: str
    version_kind: str
    published_at: Optional[date] = None
    retrieved_at: datetime
    digest: Sha
    date_quality: Literal["release", "observed", "unknown"]
    licence_class: Literal["A", "B", "C", "D"]
    verified: bool
    age_days: Optional[Measured] = None


class StageSnapshot(Strict):
    stage: StageId
    pin_ids: List[int]
    newest_pin_published: Optional[date] = None
    snapshot_gap_days: Optional[Measured] = None
    calibration_asof: Optional[date] = None
    calibration_gap_days: Optional[Measured] = None  # instrumentation for the A7 decay experiment; no result is claimed


class Snapshot(Strict):
    pins: List[SnapshotPin]
    stages: List[StageSnapshot]


class Study(Strict):
    """One registry record in the landscape (S15 section 4.6). Registry text is ``Quoted``; contacts, sites and eligibility text are not copied."""

    registry: str
    id: str
    title: Quoted
    status: str
    phase: List[str]
    conditions: List[Quoted]
    interventions: List[Quoted]
    study_type: str
    enrollment: Optional[Measured] = None
    enrollment_type: Optional[Literal["ACTUAL", "ESTIMATED"]] = None
    status_verified_date: str
    first_posted: date
    last_update_posted: Optional[date] = None
    matched_gene: Optional[str] = None
    mechanism_relation: Literal["consistent_with_s09_set", "inconsistent_with_s09_set", "not_stated", "not_comparable"]


class SeedId(Strict):
    id: str
    in_snapshot: bool  # False: S11 met this registry id but the snapshot did not return it


class TrialLandscape(Strict):
    status: Literal["queried", "not_queried"]
    registry: str
    mode: Literal["snapshot", "live", "off"]
    query: Dict[str, List[str]]  # gene symbols and condition terms only; never case data
    query_sha256: Optional[Sha] = None
    retrieved_at: Optional[datetime] = None
    pin_id: Optional[int] = None
    api_docs_verified: bool = False
    n_total: Optional[Measured] = None
    n_returned: Optional[Measured] = None
    excluded_by_asof: Optional[Measured] = None
    truncated: bool = False
    as_of_exactness: Literal["current", "existence_only"] = "current"
    studies: List[Study] = Field(default_factory=list)
    s11_seed_ids: List[SeedId] = Field(default_factory=list)


class OrphanDesignations(Strict):
    status: Literal["not_queried"]  # v1: designation lookups are a backlog task (S15 task 10)


class RegRow(Strict):
    id: str
    jurisdiction: Literal["US", "EU", "INT"]
    instrument: str
    kind: str
    status: Literal["in_force", "draft", "pending", "sunsetting", "not_mapped"]
    summary: str
    source_urls: List[str]
    source_kind: str
    retrieved_at: Optional[datetime] = None
    read_on: date
    content_current: Optional[date] = None
    effective_from: Optional[date] = None
    effective_to: Optional[date] = None
    recorded_at: date
    verified: bool
    caveats: List[str]
    signed_off: bool
    age_days: Measured

    @model_validator(mode="after")
    def _a_mapped_row_names_its_source(self) -> "RegRow":
        if self.status != "not_mapped" and not self.source_urls:
            raise ValueError("a mapped regulatory row needs at least one source URL")
        return self


class RegulatoryMap(Strict):
    table_version: str
    rows: List[RegRow]


class Resolves(Strict):
    action: str
    kind: Optional[str] = None
    quantity: Optional[Measured] = None


class LedgerEntry(Strict):
    ledger_id: str
    stage: StageId
    kind: Literal["abstention", "gate_withheld", "state_flag", "skip"]
    code: Optional[str] = None
    message: str  # upstream wording, verbatim
    resolves_with: List[Resolves]
    source_pointer: str  # stage:/json/pointer into the input envelope
    subject: str


class UnverifiedEntry(Strict):
    unverified_id: str
    pointer: str
    stage: str
    reason: str


class Question(Strict):
    qid: str
    template_id: str
    partner_type: str
    text: str
    derived_from: List[str]


class ProvEvent(Strict):
    id: str
    stage: str
    kind: str
    pin_ids: List[int]


class InputDigest(Strict):
    stage: StageId
    digest: Sha
    status: str


class Provenance(Strict):
    events: List[ProvEvent]
    inputs: List[InputDigest]


class LintBlock(Strict):
    assembler_version: str
    result: Literal["passed"]
    checks: List[str]


class Dossier(Strict):
    """The assembled dossier. The six optional keys at the end hold the SB12 blocks, copied in unchanged by the assembler."""

    header: Header
    case_summary: CaseSummary
    coverage: Coverage
    hypotheses: List[Hypothesis]
    cascade: Cascade
    evidence: List[EvidenceRow]
    snapshot: Snapshot
    targets: List[Target]
    retrieval: List[RetrievalRow]
    trial_landscape: TrialLandscape
    orphan_designations: OrphanDesignations
    matchmaking: List[MatchOption]
    regulatory_map: RegulatoryMap
    partner_questions: List[Question]
    abstention_ledger: List[LedgerEntry]
    unverified_register: List[UnverifiedEntry]
    provenance: Provenance
    lint: LintBlock
    endpoints: Optional[S15bOutput] = None
    registries: Optional[S15cOutput] = None
    programmes: Optional[S15dOutput] = None
    patents: Optional[S15eOutput] = None
    funding: Optional[S15fOutput] = None
    validation_plan: Optional[S15gOutput] = None
