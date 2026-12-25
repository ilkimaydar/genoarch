"""Typed contract for the SB13 blocks (SB13 section 2), as pydantic models that forbid extra fields.

The shared part (Measured, Quoted, Abstention, Block, Outbound) follows SB12 section 2 as SB13 section 2 restates it ("unchanged"); SB12 has no package
yet, so these are local copies of the shapes, marked `integration shim` in the README. Only the closed vocabularies in `vocab` widen. Every model
forbids extra fields, so a dose, route, sequence, eligibility, contact or investigator field cannot appear without editing this file. Research use only.
"""

import re
from datetime import date, datetime
from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from . import vocab as V

Sha = Annotated[str, StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$")]
Prov = Annotated[str, StringConstraints(pattern=r"^(?:prov_event:\d+|pin:\d+|ledger:S\d{2}|reg:[A-Z0-9-]+)$")]
UnverifiedFlag = Annotated[str, StringConstraints(pattern=r"^UNVERIFIED:[a-z0-9_]+:[a-z0-9_ ,.()-]+$")]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{3,64}$")]
MonthOrDay = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}(?:-\d{2})?$")]
Month = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}$")]
NctId = Annotated[str, StringConstraints(pattern=r"^(?:NCT\d{8}|SYNTH-NCT\d{8})$")]
SourceRef = Annotated[str, StringConstraints(pattern=r"^(?:sha256:[0-9a-f]{64}|pin:\d+|ledger:S\d{2})$")]
MEASURED_LABELS = ("calibrated_stratum", "calibrated_marginal", "uncalibrated", "reported_by_source", "derived")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Measured(Strict):
    """A number with its unit, provenance pointers and label (same shape as S15's Measured)."""

    value: Union[float, int]
    unit: str
    prov: list[Prov] = Field(min_length=1)
    label: Literal[MEASURED_LABELS]
    ledger_ref: Optional[str] = None


class Quoted(Strict):
    """Registry or reviewer text exactly as retrieved. Key-checked and labelled; never phrase-linted, never used to build our own sentences."""

    text: str = Field(max_length=500)
    source: str
    retrieved_at: datetime
    truncated: bool = False


class Abstention(Strict):
    code: str
    message: str
    resolves_with: list[Literal[V.RESOLVE]] = Field(min_length=1)


class RiskLedgerLite(Strict):
    guarantee: Literal["none", "curated_assertion"]


class Outbound(Strict):
    dest: str
    keys: list[Literal[V.OUTBOUND_KEYS]]
    query_sha256: Sha


class Block(Strict):
    """Fields common to every SB13 block (SB12 section 2)."""

    status: Literal["SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED"]
    research_use_only: Literal[True]
    profile: Literal["internal", "partner_share", "question"]
    knowledge_asof: date
    abstentions: list[Abstention]
    unverified: list[UnverifiedFlag]
    pins: list[int]
    fixed: list[Literal[V.FIXED_IDS]]
    outbound_queries: list[Outbound]
    risk_ledger: RiskLedgerLite
    skipped_reason: Optional[Literal["no_case", "lookup_off", "not_enabled", "asof_not_supported"]] = None

    @model_validator(mode="after")
    def _abstained_has_message(self):
        if self.status == "ABSTAINED" and not self.abstentions:
            raise ValueError("ABSTAINED needs at least one abstention with its exact message")
        if self.status == "SKIPPED" and not self.skipped_reason:
            raise ValueError("SKIPPED needs a skipped_reason")
        return self


# ---------------------------------------------------------------- 15h
class AskRow(Strict):
    """One thing a document asks for, in a reviewer's own words; the platform never writes this text."""

    ask_id: Slug
    text: str = Field(max_length=200)
    locator: str = Field(max_length=80)
    maps_to: Literal[V.MAPS_TO]
    element: Optional[Literal[V.ELEMENTS]] = None
    case_state: Literal[V.CASE_STATE]
    sources: list[SourceRef]

    @model_validator(mode="after")
    def _state_rules(self):
        if self.case_state == "cited" and not self.sources:
            raise ValueError("cited needs at least one source in the dossier")
        if self.case_state != "cited" and self.sources:
            raise ValueError("only a cited row carries sources")
        if (self.maps_to == "outside_platform") != (self.case_state == "outside_platform_scope"):
            raise ValueError("outside_platform and outside_platform_scope go together")
        if (self.maps_to == "s15i_element") != (self.element is not None):
            raise ValueError("element is set exactly when maps_to is s15i_element")
        return self


class DocRef(Strict):
    doc_id: Slug
    reg_id: Optional[str] = None
    title: Quoted
    kind: Literal[V.DOC_KINDS]
    status_on_page: Quoted  # as the page states it, never our word
    date_on_page: Optional[Quoted] = None
    url: str
    read_on: date
    recorded_at: date
    signed_off: bool
    modalities_listed: list[Literal[V.MODALITIES]]  # reviewer-listed; the platform infers none
    asks_state: Literal["reviewer_entered", "not_entered"]
    asks: list[AskRow]

    @model_validator(mode="after")
    def _asks_consistent(self):
        if (self.asks_state == "reviewer_entered") != bool(self.asks):
            raise ValueError("asks_state must match whether asks is empty")
        return self


class PathwayRow(Strict):
    item_key: Sha
    pathway: Literal[V.PATHWAYS]
    jurisdiction: Literal["US"]
    modality_match: Literal["listed", "not_listed", "not_assessable"]
    documents: list[DocRef] = Field(min_length=1)
    n_asks: Measured
    n_gaps: Measured


class S15hOutput(Block):
    stage: Literal["S15h"]
    scope: Literal["US_only"]
    carrier_band: Literal[V.BAND]
    document_register_version: str
    pathways: list[PathwayRow]

    @model_validator(mode="after")
    def _fixed_order(self):
        idx = [V.PATHWAYS.index(r.pathway) for r in self.pathways]
        if idx != sorted(set(idx)):
            raise ValueError("pathways must follow the fixed display order with no repeats (no ranking)")
        return self


# ---------------------------------------------------------------- 15i
class ElementSource(Strict):
    kind: Literal["s04", "s06", "s09", "s15b", "s15c", "s15g", "person_entered"]
    ref: SourceRef


class EvidenceAction(Strict):
    action: Literal[V.EVIDENCE_ACTIONS]
    quantity: Optional[Measured] = None


class ElementRow(Strict):
    element: Literal[V.ELEMENTS]
    status: Literal[V.ELEMENT_STATUS]
    prefilled: bool
    sources: list[ElementSource]
    resolves_with: list[EvidenceAction]
    plan_refs: list[SourceRef]  # item keys of planned or precedent rows in 15b, 15c, 15g: related, never evidence
    reason: Optional[Literal["upstream_skipped", "no_case"]] = None

    @model_validator(mode="after")
    def _status_rules(self):
        if self.status == "source_cited" and (not self.sources or self.resolves_with):
            raise ValueError("source_cited needs sources and no open action")
        if self.status == "no_source_cited" and (self.sources or not self.resolves_with):
            raise ValueError("no_source_cited needs at least one action and no sources")
        if self.status == "not_assessable" and (self.sources or self.resolves_with or not self.reason):
            raise ValueError("not_assessable needs a reason only")
        return self


class S15iOutput(Block):
    stage: Literal["S15i"]
    elements: list[ElementRow]

    @model_validator(mode="after")
    def _five_in_order(self):
        if [e.element for e in self.elements] != list(V.ELEMENTS):
            raise ValueError("exactly the five elements, in the register order")
        return self


# ---------------------------------------------------------------- 15j and 15k
class Coverage(Strict):
    registry: Literal["ClinicalTrials.gov"]
    scope: Literal["us_registry_only"]
    other_registries: Literal["not_searched"]
    searched_on: date


class Intervention(Strict):
    type: Literal[V.INTERVENTION_TYPES]
    name: Quoted  # the registered name only; no description, dose or arm text


class Match(Strict):
    basis: list[Literal[V.MATCH_BASIS]] = Field(min_length=1)
    confidence: Literal[V.MATCH_CONF]
    rule_id: str


class TrialRow(Strict):
    item_key: Sha
    nct_id: NctId
    title: Quoted
    study_type: Literal[V.STUDY_TYPES]
    phases: list[Literal[V.PHASES]]
    status: Literal[V.TRIAL_STATUS]
    status_verified: Month
    enrollment: Optional[Measured] = None
    enrollment_type: Optional[Literal["actual", "estimated"]] = None
    start_date: Optional[MonthOrDay] = None
    primary_completion: Optional[MonthOrDay] = None
    completion: Optional[MonthOrDay] = None
    first_posted: Optional[date] = None
    conditions: list[Quoted]
    interventions: list[Intervention]
    match: Match
    generic_condition: bool
    n_of_1: Literal[V.N_OF_1]
    variant_mention: Literal["stated", "not_stated", "withheld"]
    flags: list[Literal["status_may_be_stale"]]
    has_results: bool
    pin_id: int


class S15jOutput(Block):
    stage: Literal["S15j"]
    coverage: Coverage
    as_of_exactness: Literal["current", "existence_only"]
    rows: list[TrialRow]
    n_returned: Measured
    n_generic_condition: Measured
    n_n_of_1: Measured
    excluded_by_asof: Measured

    @model_validator(mode="after")
    def _sorted(self):
        ids = [r.nct_id for r in self.rows]
        if ids != sorted(ids):
            raise ValueError("rows are ordered by trial id, never by a score")
        return self


class AttemptRow(Strict):
    item_key: Sha
    nct_id: NctId
    phases: list[Literal[V.PHASES]]
    status: Literal[V.STOPPED_STATUSES]
    status_verified: Month
    enrollment: Optional[Measured] = None
    stop_reason: Optional[Quoted] = None  # exactly as the sponsor stated it; null when none is stated
    stop_classes: list[Literal[V.STOP_CLASSES]] = Field(min_length=1)
    classified_by: Literal["rule", "person", "none"]
    rule_ids: list[str]
    match_confidence: Literal[V.MATCH_CONF]
    has_results: bool
    pin_id: int

    @model_validator(mode="after")
    def _classes(self):
        if "unknown" in self.stop_classes and len(self.stop_classes) > 1:
            raise ValueError("unknown stands alone")
        if self.stop_classes != sorted(set(self.stop_classes)):
            raise ValueError("classes are sorted and unique")
        if self.stop_reason is None and self.stop_classes != ["unknown"]:
            raise ValueError("no stated reason means unknown")
        if self.classified_by == "none" and self.stop_classes != ["unknown"]:
            raise ValueError("a class without a classifier")
        return self


class S15kOutput(Block):
    stage: Literal["S15k"]
    coverage: Coverage
    as_of_exactness: Literal["current", "existence_only"]
    rows: list[AttemptRow]
    n_stopped: Measured
    n_unknown_reason: Measured

    @model_validator(mode="after")
    def _sorted(self):
        ids = [r.nct_id for r in self.rows]
        if ids != sorted(ids):
            raise ValueError("rows are ordered by trial id, never by a score")
        return self


# ---------------------------------------------------------------- 15l
class RefIn(Strict):
    kind: Literal[V.REF_KINDS]
    id: str


class NumberIn(Strict):
    token: str
    pointer: str  # JSON pointer to the Measured the token was rendered from, e.g. /s15j/n_returned


class ClaimRecord(Strict):
    """What a renderer emits for one sentence (task SB13-13). The text itself is not stored here, only its hash."""

    claim_id: Sha
    origin: Literal[V.CLAIM_ORIGINS]
    text_sha256: Sha
    numbers: list[NumberIn]
    refs: list[RefIn]


class RefOut(Strict):
    kind: Literal[V.REF_KINDS]
    id: str
    found: bool
    dated_on: Optional[date] = None
    citation_status: Optional[Literal[V.CITATION_STATUS]] = None
    preprint: Optional[bool] = None


class ClaimAuditRow(Strict):
    claim_id: Sha
    origin: Literal[V.CLAIM_ORIGINS]
    result: Literal["pass", "fail"]
    reasons: list[Literal[V.AUDIT_REASONS]]
    flags: list[Literal[V.AUDIT_FLAGS]]
    refs: list[RefOut]

    @model_validator(mode="after")
    def _result_matches_reasons(self):
        if (self.result == "fail") != bool(self.reasons):
            raise ValueError("fail exactly when there is a reason")
        return self


class S15lOutput(Block):
    stage: Literal["S15l"]
    semantic_check: Literal["not_performed"]
    rows: list[ClaimAuditRow]
    unsupported: list[Sha]
    n_claims: Measured
    n_fail: Measured
    n_unsupported: Measured
    n_preprint: Measured
    export_gate: Literal["open", "banner", "blocked"]
    reporting_links: list[Literal["TRIPOD_LLM"]]


# ---------------------------------------------------------------- 15m (packet fields as SF4's ExportRequest and ExportResult)
class ExportRequest(Strict):
    run_id: str
    target: Literal[V.EXPORT_TARGETS]
    level: Literal[1, 2]
    attestation_id: Optional[str] = None


class ColumnDef(Strict):
    name: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,47}$")]
    dtype: Literal[V.DTYPES]
    unit: Optional[str] = None
    description: str = Field(max_length=200)
    allowed_values: Optional[list[str]] = None
    nullable: bool
    origin: Literal[V.COLUMN_ORIGIN]


class TableDef(Strict):
    table: Slug
    source_block: str
    columns: list[ColumnDef] = Field(min_length=1)


class ExportHeader(Strict):
    ruo_notice: str
    as_of: date
    dossier_sha256: Sha
    dictionary_version: str
    level: Literal[1, 2]


class AbsentBlock(Strict):
    block: str
    status: Literal["ABSTAINED", "SKIPPED", "FAILED"]
    codes: list[str]


class Sidecar(Strict):
    header: ExportHeader
    tables: list[TableDef]
    absent_blocks: list[AbsentBlock]


class FileEntry(Strict):
    name: str
    format: Literal[V.EXPORT_TARGETS]
    table: Optional[str] = None
    sha256: Sha


class LossEntry(Strict):
    what: Literal["quoted_text_prefixed_for_spreadsheets", "variants_withheld", "sample_columns_dropped", "abstained_blocks_absent", "prov_joined_in_one_cell"]
    detail: str = Field(max_length=160)


class ExportResult(Strict):
    artefact: list[FileEntry] = Field(min_length=1)
    sidecar: Sidecar
    loss_manifest: list[LossEntry]
    ruo_notice: str
    content_sha256: Sha


class S15mOutput(Block):
    stage: Literal["S15m"]
    request: ExportRequest
    result: Optional[ExportResult] = None

    @model_validator(mode="after")
    def _result_iff_succeeded(self):
        if (self.status == "SUCCEEDED") != (self.result is not None):
            raise ValueError("a result exists exactly when the export succeeded")
        return self


# ---------------------------------------------------------------- 15n
class ExtractRow(Strict):
    item_key: Sha
    category_key: Slug
    n: Measured
    source: str
    extract_date: date


class ExtractDetail(Strict):
    reason: Literal[V.EXTRACT_REASONS]
    locator: str = Field(max_length=60)  # a column name or a row number, never a cell value


class ExtractRefusal(Strict):
    reasons: list[Literal[V.EXTRACT_REASONS]] = Field(min_length=1)
    detail: list[ExtractDetail]


class S15nOutput(Block):
    stage: Literal["S15n"]
    registry_name: Quoted
    extract_date: Optional[date] = None
    schema_version: str
    file_sha256: Sha
    rows: list[ExtractRow]
    refusal: Optional[ExtractRefusal] = None

    @model_validator(mode="after")
    def _refusal_means_no_rows(self):
        if self.refusal is not None and (self.rows or self.status != "ABSTAINED"):
            raise ValueError("a refused extract keeps no rows and is ABSTAINED")
        if self.refusal is None and self.status == "SUCCEEDED" and not self.rows:
            raise ValueError("an accepted extract has rows")
        return self


BLOCKS = {
    "s15h": S15hOutput,
    "s15i": S15iOutput,
    "s15j": S15jOutput,
    "s15k": S15kOutput,
    "s15l": S15lOutput,
    "s15m": S15mOutput,
    "s15n": S15nOutput,
}

_SHA_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


def is_sha(text: object) -> bool:
    """True when `text` has the `sha256:<64 hex>` shape used for item keys and digests."""
    return isinstance(text, str) and _SHA_RE.match(text) is not None


def dump(model: BaseModel) -> dict:
    """The JSON-mode dictionary of a validated model (the form that is hashed, linted and written to golden files)."""
    return model.model_dump(mode="json")


def finish(model_cls: type[BaseModel], data: dict) -> dict:
    """Validate `data` against a block model and return its JSON-mode dictionary: every builder ends here, so no block leaves unvalidated."""
    return dump(model_cls.model_validate(data))
