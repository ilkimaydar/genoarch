"""Typed contracts of the six SB12 data blocks (15b to 15g) and the pieces they share (SB12 section 2, S15 section 2).

Every model is frozen and forbids extra fields, so a dose, route, sequence, eligibility, contact or investigator field cannot exist without
editing this file (S15 section 2). Numbers are ``Measured``; registry, patent and funder text is ``Quoted`` and nothing else. Nothing is
predicted or calibrated: the only guarantees a block can carry are ``none`` and ``curated_assertion`` (SB12 section 5).

Rules that compare fields are model validators with the message the spec gives (for example "a class without a classifier").
Where this file follows a "my pick" of the spec the vocabulary module says so.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated, Dict, List, Literal, Optional, Union

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictFloat, StrictInt, StringConstraints, model_serializer, model_validator

from . import texts
from .keys import norm_text
from .vocab import (
    QUOTED_MAX_CHARS,
    AssayClass,
    BestCategory,
    ChecklistItemName,
    CoaType,
    CounselQuestion,
    CriterionKind,
    FixedId,
    FundingFlag,
    MeasuredLabel,
    MechanismRelation,
    ModelClass,
    ModelLimit,
    OutboundKey,
    PrecedentId,
    RegistryKind,
    ResolveWith,
    ResourceDb,
)

Sha = Annotated[str, StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$")]
Prov = Annotated[str, StringConstraints(pattern=r"^(?:prov_event:\d+|pin:\d+|ledger:S\d{2}|reg:[A-Z0-9-]+)$")]
StageId = Annotated[str, StringConstraints(pattern=r"^S(?:0[1-9]|1[0-4])$")]
UnverifiedFlag = Annotated[str, StringConstraints(pattern=r"^UNVERIFIED:[a-z0-9_]+:[a-z0-9_ ,.()-]+$")]
NctId = Annotated[str, StringConstraints(pattern=r"^(?:NCT\d{8}|SYNTH-NCT\d{8})$")]
_DATE_SHAPE = re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4}")


def _not_a_date(value: str) -> str:
    """A case id is an identifier, never a date (an ISO date or a day/month/year date inside it is refused; the message repeats nothing)."""
    if _DATE_SHAPE.search(value):
        raise ValueError("a case id may not hold a date")
    return value


# An identifier shape (up to 64 characters, no white space) without a date: a pattern cannot keep a name out of a free string, but it stops a sentence and a
# date of birth in the usual shapes (VER14-F23). An eight-digit date such as 19800101 is not recognised and stays a limit.
CaseId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9:._/-]{0,63}$"), AfterValidator(_not_a_date)]
Number = Union[StrictInt, StrictFloat]


class Strict(BaseModel):
    """Base of every contract model: frozen, no extra fields."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Measured(Strict):
    """A number with its unit, provenance and label. A bare number anywhere else in a block is refused (a pin id is the one exception)."""

    value: Number
    unit: str
    prov: List[Prov] = Field(min_length=1)
    label: MeasuredLabel
    ledger_ref: Optional[StageId] = None

    @model_serializer(mode="wrap")
    def _omit_empty_ledger_ref(self, handler):  # type: ignore[no-untyped-def]
        """``ledger_ref`` is written only when a calibrated label needs it (the S15 schema has no null for it)."""
        data = handler(self)
        if data.get("ledger_ref") is None:
            data.pop("ledger_ref", None)
        return data


class Quoted(Strict):
    """Registry, patent or funder text as retrieved: NFKC-normalised, at most 500 characters, labelled with source and time."""

    text: str = Field(max_length=QUOTED_MAX_CHARS)
    source: str = Field(min_length=1)
    retrieved_at: datetime
    truncated: bool = False

    @model_validator(mode="after")
    def _text_is_normalised(self) -> "Quoted":
        if self.text != norm_text(self.text):
            raise ValueError("quoted text must be NFKC-normalised, free of zero-width characters, with collapsed spaces")
        return self


class Abstention(Strict):
    """A block abstention: a code, its exact text from SB12 section 5 (slots filled) and a closed ``resolves_with`` list."""

    code: str
    message: str
    resolves_with: List[ResolveWith] = Field(min_length=1)

    @model_validator(mode="after")
    def _text_is_the_reviewed_text(self) -> "Abstention":
        if self.code not in texts.SB12_ABSTENTIONS:
            raise ValueError("unknown abstention code")
        if not texts.is_abstention_text(self.code, self.message):
            raise ValueError("abstention message is not the exact text of its code")
        if tuple(self.resolves_with) != tuple(texts.abstention_resolves_with(self.code)):
            raise ValueError("resolves_with does not match the list that goes with the code")
        return self


class RiskLedgerLite(Strict):
    """Nothing in 15b to 15g is calibrated: ``none``, or ``curated_assertion`` on 15d when every shown row is signed."""

    guarantee: Literal["none", "curated_assertion"]


class Outbound(Strict):
    """One query that left (or would leave) the platform: destination, the closed keys it used, and the digest of its payload (SB12 4.1.2)."""

    dest: str
    keys: List[OutboundKey]
    query_sha256: Sha


class Block(Strict):
    """What every SB12 block carries (SB12 section 2)."""

    status: Literal["SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED"]
    research_use_only: Literal[True]
    profile: Literal["internal", "partner_share", "question"]
    knowledge_asof: date
    abstentions: List[Abstention]
    unverified: List[UnverifiedFlag]
    pins: List[int]
    fixed: List[FixedId]
    outbound_queries: List[Outbound]
    risk_ledger: RiskLedgerLite
    skipped_reason: Optional[Literal["no_case", "lookup_off", "not_enabled", "asof_not_supported"]] = None

    @model_validator(mode="after")
    def _status_needs_its_companion(self) -> "Block":
        if self.status == "ABSTAINED" and not self.abstentions:
            raise ValueError("ABSTAINED needs at least one abstention with its exact message")
        if self.status == "SKIPPED" and not self.skipped_reason:
            raise ValueError("SKIPPED needs a skipped_reason")
        if self.status != "SKIPPED" and self.skipped_reason:
            raise ValueError("skipped_reason is only for a SKIPPED block")
        return self


# ---------------------------------------------------------------- 15b: outcome-measure precedent
class Classification(Strict):
    classified_by: Literal["none", "person", "rule"]
    best: Optional[BestCategory] = None
    coa: Optional[CoaType] = None

    @model_validator(mode="after")
    def _none_means_none(self) -> "Classification":
        if self.classified_by == "none" and (self.best or self.coa):
            raise ValueError("a class without a classifier")
        return self


class EndpointRow(Strict):
    item_key: Sha
    nct_id: NctId
    role: Literal["primary", "secondary", "other"]
    measure: Quoted
    time_frame: Optional[Quoted] = None
    classification: Classification
    mechanism_relation: Optional[MechanismRelation] = None
    first_posted: date
    status_verified_date: str
    pin_id: int


class MeasureGroup(Strict):
    group_key: str
    label: Quoted
    n_trials: Measured
    n_primary: Measured
    nct_ids: List[str] = Field(min_length=1)
    lower_bound: Literal[True]


class PrecedentLink(Strict):
    id: PrecedentId
    url: Optional[str]
    read_on: Optional[date]
    terms_state: Literal["read", "not_read"]
    state: Literal["link_out"]


class S15bOutput(Block):
    stage: Literal["S15b"]
    rows: List[EndpointRow]
    groups: List[MeasureGroup]
    n_trials_searched: Measured
    n_trials_with_outcomes: Measured
    n_trials_without_outcomes: Measured
    excluded_by_asof: Measured
    as_of_exactness: Literal["current", "existence_only"]
    links: List[PrecedentLink]


# ---------------------------------------------------------------- 15c: registries and natural history
class Access(Strict):
    mode: Literal["open", "on_request", "collaboration_required", "unknown"]
    terms_state: Literal["read", "not_read"]
    terms_read_on: Optional[date] = None
    url: Optional[str] = None

    @model_validator(mode="after")
    def _mode_needs_read_terms(self) -> "Access":
        if self.mode != "unknown" and not (self.terms_state == "read" and self.terms_read_on):
            raise ValueError("access mode may be stated only after the terms were read")
        return self


class RegistryRow(Strict):
    item_key: Sha
    registry_key: str
    name: Quoted
    kind: RegistryKind
    origin: Literal["ctgov_observational", "orphadata_expert_centre", "curated_link_out"]
    disease_match: Literal["exact", "broader", "narrower", "unknown"]
    state: Literal["recruiting", "active", "completed", "unknown"]
    enrollment: Optional[Measured] = None
    access: Access
    fields_unknown: List[str]
    first_posted: Optional[date] = None
    link: Optional[str]
    pin_id: int
    retrieved_at: datetime


class ChecklistItem(Strict):
    item: ChecklistItemName
    state: Literal["pass", "fail", "unknown"]
    source: Optional[str] = None


class ExternalControlChecklist(Strict):
    """Five items, no score field (SB12 4.3 step 7; R2)."""

    items: List[ChecklistItem]


class S15cOutput(Block):
    stage: Literal["S15c"]
    rows: List[RegistryRow]
    n_candidates: Measured
    excluded_by_asof: Measured
    as_of_exactness: Literal["current", "existence_only"]
    checklist: Optional[ExternalControlChecklist] = None


# ---------------------------------------------------------------- 15d: programme criteria
class Criterion(Strict):
    criterion_id: str
    kind: CriterionKind
    text: str = Field(max_length=300)
    machine_comparable: bool
    soft: bool
    threshold: Optional[Measured] = None
    threshold_relation: Optional[Literal["less_than", "at_most"]] = None
    compared_with: Optional[Measured] = None
    status: Literal["met", "not_met", "cannot_assess"]
    reason: Optional[Literal["no_prevalence_band", "no_population_figure", "band_straddles_threshold", "not_machine_comparable"]] = None

    @model_validator(mode="after")
    def _text_has_no_digits(self) -> "Criterion":
        if any(ch.isdigit() for ch in self.text):
            raise ValueError("criterion text is in own words with no digits; numbers live in the threshold field")
        return self


class ProgrammeRow(Strict):
    item_key: Sha
    reg_id: str
    jurisdiction: Literal["US", "EU", "INT"]
    instrument: str
    reg_status: Literal["in_force", "draft", "pending", "sunsetting", "not_mapped"]
    modalities: List[str]
    modalities_reviewed: bool
    criteria: List[Criterion]
    summary: Literal["met", "partly_met", "not_met", "cannot_assess"]
    source_urls: List[str] = Field(min_length=1)
    table_version: str
    read_on: date
    recorded_at: date
    verified: bool
    signed_off: bool
    age_days: Measured
    stale: bool


class PopulationPin(Strict):
    jurisdiction: Literal["US"]
    persons: Measured
    as_of: date


class PrevalenceBand(Strict):
    low: Measured
    high: Measured


class S15dOutput(Block):
    stage: Literal["S15d"]
    prevalence_band: Optional[PrevalenceBand] = None
    population_pin: Optional[PopulationPin] = None
    programmes: List[ProgrammeRow]


# ---------------------------------------------------------------- 15e: patents
class PatentFamily(Strict):
    item_key: Sha
    family_id: str
    title: Quoted
    assignee: Optional[Quoted] = None
    jurisdictions: List[str]
    first_publication: Optional[date] = None
    legal_status: Optional[Quoted] = None
    claims_read: Literal[False]
    link: str
    pin_id: int


class SourceRights(Strict):
    source: str
    terms_state: Literal["read", "not_read"]


class S15eOutput(Block):
    stage: Literal["S15e"]
    families: List[PatentFamily]
    excluded_by_asof: Measured
    as_of_exactness: Literal["current", "existence_only"]
    rights: List[SourceRights]
    counsel_questions: List[CounselQuestion]


# ---------------------------------------------------------------- 15f: funding
class FundingRow(Strict):
    item_key: Sha
    kind: Literal["opportunity", "funded_project"]
    number: str
    title: Quoted
    agency_code: str
    opp_status: Literal["forecasted", "posted", "closed", "archived", "awarded"]
    open_date: Optional[date] = None
    close_date: Optional[date] = None
    scope: Literal["disease_specific", "rare_disease_general"]
    flags: List[FundingFlag]
    link: str
    pin_id: int
    retrieved_at: datetime


class S15fOutput(Block):
    stage: Literal["S15f"]
    rows: List[FundingRow]
    n_returned: Measured
    n_dropped_unrelated: Measured


# ---------------------------------------------------------------- 15g: functional-validation plan card
class ResourceRef(Strict):
    db: ResourceDb
    kind: Literal["existing_allele_record", "existing_model_record", "cell_line_record", "ipsc_line_record"]
    id: str
    url: Optional[str] = None
    licence: Literal["CC-BY-4.0", "CC0-1.0", "BY-SA-4.0", "not_stated", "UNVERIFIED"]
    taint: Optional[Literal["CC-BY-SA-3.0", "CC-BY-SA-4.0"]] = None

    @model_validator(mode="after")
    def _share_alike_needs_taint(self) -> "ResourceRef":
        if self.licence == "BY-SA-4.0" and self.taint != "CC-BY-SA-4.0":
            raise ValueError("share-alike resource without taint")
        return self


class ModelOption(Strict):
    item_key: Sha
    model_class: ModelClass
    organism: Optional[Literal["mouse", "rat", "zebrafish", "fly", "worm"]] = None
    resources: List[ResourceRef]
    n_existing_alleles: Optional[Measured] = None
    limits: List[ModelLimit]


class TableBasis(Strict):
    table_version: str
    row_id: str
    reviewed: bool


class AssayOption(Strict):
    item_key: Sha
    assay_class: AssayClass
    applies_to_mechanism: Literal["LoF", "GoF", "DN", "any"]
    model_classes: List[ModelClass] = Field(min_length=1)
    basis: TableBasis


class MechanismIn(Strict):
    mechanism_set: List[Literal["LoF", "GoF", "DN"]]
    direction: Literal["increase", "decrease", "undetermined"]
    source: Literal["s09", "user_supplied", "none"]


class HandoffBrief(Strict):
    evidence_gap: Literal["functional_evidence", "model_organism_evidence", "mechanism_determination"]
    public_ids: List[str]
    message_code: Literal["S15G-HANDOFF"]


class S15gOutput(Block):
    stage: Literal["S15g"]
    gene: str
    mechanism: MechanismIn
    models: List[ModelOption]
    assays: List[AssayOption]
    reporting_links: List[Literal["ARRIVE_2_0", "BRNICH_2019"]]
    handoff: Optional[HandoffBrief] = None


BLOCK_MODELS: Dict[str, type] = {
    "S15b": S15bOutput,
    "S15c": S15cOutput,
    "S15d": S15dOutput,
    "S15e": S15eOutput,
    "S15f": S15fOutput,
    "S15g": S15gOutput,
}
BlockOutput = Union[S15bOutput, S15cOutput, S15dOutput, S15eOutput, S15fOutput, S15gOutput]
