"""Input models for the block builders: what the runner step hands over, already fetched and pinned (SB12 section 2, "built by a runner step").

These are integration shims. The services behind them (ClinicalTrials.gov, Orphadata, Grants.gov, the Alliance, patent sources) are reached by
other steps; here each is a snapshot the builders read, with the shape of the SYNTHETIC example files of the specification (``SB12_examples/data``).
Real API field names are UNVERIFIED (SB12 section 3). ``S09Shim`` and ``S21Shim`` carry only the fields SB12 reads from Steps 9 and 21:
named after the upstream stage, to be replaced by the stage packages when they exist.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from .models import CaseId


class In(BaseModel):
    """Base of every input model: frozen, no extra fields, and the ``_label`` header the synthetic files carry."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


class Labelled(In):
    label: Optional[str] = Field(default=None, alias="_label")


# ---------------------------------------------------------------- the case slice the blocks read (S15 input, S09 and S21 shims)
class DiseaseRef(In):
    id: str
    label: str
    mapping: Optional[str] = None


class GeneRef(In):
    hgnc: str


class S09Shim(In):
    """integration shim: what 15d, 15g and the registry landscape read from S09 (target assessment)."""

    decision: Literal["proceed", "proceed_with_flags", "no_modality_fit", "abstain"]
    direction: Literal["increase", "decrease", "undetermined", "none"]
    mechanism_set: List[Literal["LoF", "GoF", "DN"]]
    modalities_supported: List[str]


class Band(In):
    low: float
    high: float


class S21Shim(In):
    """integration shim: what 15d reads from S21 (indication and unmet-need landscape): the prevalence band per 100,000 and its pin."""

    band_per_100k: Band
    pin_id: int


class BlockCase(Labelled):
    """One case as the six blocks see it. No phenotype, age, variant or free text is part of it (SB12 4.1.2)."""

    model_config = ConfigDict(hide_input_in_errors=True)  # a validation error names the field and the rule, never the typed case id (VER28D-004)

    profile: Literal["internal", "partner_share", "question"]
    case_id: CaseId
    run_id: str
    knowledge_asof: date
    run_at: datetime
    disease: Optional[DiseaseRef] = None
    genes: List[GeneRef] = Field(default_factory=list)
    s09: Optional[S09Shim] = None
    s21: Optional[S21Shim] = None
    pins: Dict[str, int]
    jurisdictions: List[Literal["US", "EU"]] = Field(default_factory=lambda: ["US", "EU"])

    @property
    def run_date(self) -> date:
        return self.run_at.date()


# ---------------------------------------------------------------- ClinicalTrials.gov-shaped snapshot (15b, 15c, registry landscape)
class CtgovOutcome(In):
    role: Literal["primary", "secondary", "other"]
    measure: str
    time_frame: Optional[str] = None


class CtgovStudy(In):
    id: str
    title: str
    study_type: str
    status: str
    phase: List[str] = Field(default_factory=list)
    first_posted: date
    status_verified_date: str
    enrollment: Optional[int] = None
    enrollment_type: Optional[Literal["ACTUAL", "ESTIMATED"]] = None
    last_update_posted: Optional[date] = None
    mechanism_relation: Optional[Literal["consistent_with_s09_set", "inconsistent_with_s09_set", "not_stated", "not_comparable"]] = None
    mechanism_terms: List[str] = Field(default_factory=list)
    matched_gene: Optional[str] = None
    interventions: List[str] = Field(default_factory=list)
    outcomes: List[CtgovOutcome] = Field(default_factory=list)
    conditions: List[str] = Field(default_factory=list)


class CtgovSnapshot(Labelled):
    registry: str
    mode: Literal["snapshot", "live"]
    pin_id: int
    retrieved_at: datetime
    query: Dict[str, List[str]]
    studies: List[CtgovStudy]
    api_docs_verified: bool = False
    n_total: Optional[int] = None
    truncated: bool = False
    prov_event: Optional[str] = None


# ---------------------------------------------------------------- 15c directory inputs
class OrphaCentre(In):
    id: str
    name: str
    disease_ids: List[str]
    link: Optional[str] = None


class OrphaFile(In):
    pin_id: int
    release: str
    retrieved_at: datetime
    rows: List[OrphaCentre]


class CuratedAccess(In):
    mode: Literal["open", "on_request", "collaboration_required", "unknown"]
    terms_state: Literal["read", "not_read"]
    terms_read_on: Optional[date] = None
    url: Optional[str] = None


class CuratedRow(In):
    id: str
    name: str
    kind: Literal[
        "patient_registry", "natural_history_study", "biobank_cohort", "expert_centre_network", "data_platform", "patient_organisation", "unclassified"
    ]
    disease_match: Literal["exact", "broader", "narrower", "unknown"]
    state: Literal["recruiting", "active", "completed", "unknown"]
    link: Optional[str] = None
    access: CuratedAccess
    retrieved_at: datetime


class CuratedFile(In):
    pin_id: int
    file_version: str
    rows: List[CuratedRow]


class RegistrySources(Labelled):
    orphadata_expert_centres: OrphaFile
    curated: CuratedFile


# ---------------------------------------------------------------- 15d inputs: the dated regulatory table and the criteria file
class Review(In):
    signed_off: bool
    reviewer: Optional[str] = None


class RegTableRow(In):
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
    caveats: List[str] = Field(default_factory=list)
    review: Review


class RegulatoryTable(Labelled):
    """The versioned, dated, information-level regulatory table (S15 section 4.7): summaries in own words, source URLs, dates, review state."""

    table_version: str
    rows: List[RegTableRow]


class CriterionThreshold(In):
    value: float
    unit: Literal["persons", "per_10000"]
    relation: Literal["less_than", "at_most"]


class CriterionSpec(In):
    criterion_id: str
    kind: Literal["population_threshold", "disease_severity", "evidence_stage", "procedural", "sponsor", "other"]
    text: str
    machine_comparable: bool
    soft: bool
    threshold: Optional[CriterionThreshold] = None


class ProgrammeSpec(In):
    modalities: List[str]
    modalities_reviewed: bool
    criteria: List[CriterionSpec]


class ProgrammeCriteria(Labelled):
    """The criteria file of 15d, keyed by ``reg_id`` (SB12 4.4 step 1). The shipped draft is unreviewed."""

    table_version: str
    criteria_reviewed: bool
    programmes: Dict[str, ProgrammeSpec]


class PopulationPinIn(In):
    """A person's dated entry of an official US population figure (SB12-D6); the spec contains no figure."""

    persons: float
    as_of: date
    pin_id: int


# ---------------------------------------------------------------- 15e, 15f, 15g inputs
class PatentFamilyIn(In):
    family_id: str
    title: str
    assignee: Optional[str] = None
    jurisdictions: List[str]
    first_publication: Optional[date] = None
    legal_status: Optional[str] = None
    link: str


class PatentResponse(Labelled):
    source: str
    terms_state: Literal["read", "not_read"]
    pin_id: int
    retrieved_at: datetime
    families: List[PatentFamilyIn]


class GrantsRecord(In):
    id: str
    number: str
    title: str
    agencyCode: str
    oppStatus: Literal["forecasted", "posted", "closed", "archived", "awarded"]
    openDate: Optional[str] = None
    closeDate: Optional[str] = None


class GrantsResponse(Labelled):
    source: str
    pin_id: int
    retrieved_at: datetime
    query: Dict[str, List[str]]
    records: List[GrantsRecord]


class AllianceModelIn(In):
    organism: Literal["mouse", "rat", "zebrafish", "fly", "worm"]
    db: Literal["MGI", "ZFIN", "FlyBase", "WormBase", "RGD", "IMPC", "Alliance", "Cellosaurus", "hPSCreg"]
    model_id: Optional[str] = None
    kind: Literal["existing_allele_record", "existing_model_record", "cell_line_record", "ipsc_line_record"]
    n_alleles: int
    orthology: Literal["one_to_one", "one_to_many", "many_to_many", "none"]


class AllianceModels(Labelled):
    source: str
    via: Literal["s06_evidence", "direct"] = "s06_evidence"
    pin_id: int
    retrieved_at: datetime
    gene: str
    models: List[AllianceModelIn]


class AssayRowIn(In):
    row_id: str
    mechanism: Literal["LoF", "GoF", "DN", "any"]
    assay_class: str
    model_classes: List[str]


class AssayTable(Labelled):
    """The reviewer-owned table of closed assay-class names (SB12-D9). The shipped one is a draft and unreviewed."""

    table_version: str
    reviewed: bool
    rows: List[AssayRowIn]
