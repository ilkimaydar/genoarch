"""Integration shims: the small local input and output models that stand in for stages with no package yet.

SB13 reads S04, S06, S09 and S21 (upstream summaries), the SB12 plan blocks 15b, 15c and 15g (item keys only), the S15 regulatory table, the S15
trial snapshot, and writes into the S15 dossier through `S15Input.sub_blocks`. None of those has a package on this branch (the S15 core is built in
parallel and is not imported), so each model below is written from S15 section 2 and SB13 sections 2 to 4 and named after the stage it stands for.
Each is an integration shim: when the real package exists, replace the shim by an import and keep the tests. Research use only.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import vocab as V
from .contract import Slug
from .shared import Refused, lint_block, norm_text, refusal_event

STAGE_STATUS = Literal["SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED", "BLOCKED", "DENIED"]


class Shim(BaseModel):
    """Strict base for the local models of this module (an unknown field is an error, so drift upstream is noticed)."""

    model_config = ConfigDict(extra="forbid")


class Lenient(BaseModel):
    """Base for records that arrive from a snapshot: unknown fields are dropped on entry, so they can never be copied (SB13 section 4.1, item b)."""

    model_config = ConfigDict(extra="ignore")


# ------------------------------------------------------------------ the case and the upstream stages
class DiseaseView(Shim):
    id: str
    label: str
    mapping: str


class GeneView(Shim):
    hgnc: str


class CandidateView(Shim):
    variant_key: str
    gene: str


class CaseView(Shim):
    """The part of the S15 input that SB13 reads (S15 section 2: case_id, run_id, knowledge_asof, profile, attestation, pins)."""

    label: Optional[str] = Field(default=None, alias="_label")
    profile: Literal["internal", "partner_share", "question"]
    case_id: Optional[str]
    question_id: Optional[str] = None
    run_id: str
    knowledge_asof: date
    run_at: datetime
    country: str
    disease: DiseaseView
    genes: list[GeneView] = Field(min_length=1)
    gene_synonyms: list[str] = []
    disease_synonyms: list[str] = []
    variant_normalised: Optional[str] = None
    share_attestation: bool = False
    candidates: list[CandidateView] = []
    person_entered_sources: dict[str, list[str]] = {}
    pins: dict[str, int]

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _one_identity(self):
        if self.case_id is None and self.question_id is None:
            raise ValueError("a case or a question id is needed")
        return self


class S04Summary(Shim):
    """Integration shim for S04 (variant interpretation): the call tier and whether a call was issued."""

    status: STAGE_STATUS
    pin: int
    call_tier: Optional[str] = None
    call_status: Optional[str] = None


class S06Summary(Shim):
    """Integration shim for S06 (functional evidence): how many functional items exist."""

    status: STAGE_STATUS
    pin: int
    functional_items: int = 0


class S09Summary(Shim):
    """Integration shim for S09 (mechanism and target assessment): the decision, the mechanism set and the supported modalities."""

    status: STAGE_STATUS
    pin: int
    decision: Optional[str] = None
    mechanism_set: list[str] = []
    tier: Optional[int] = None
    supported_modalities: list[Literal[V.MODALITIES]] = []
    resolves_quantity: Optional[int] = None


class S21Summary(Shim):
    """Integration shim for S21 (carrier landscape): the population band and the trial ids it already lists."""

    status: STAGE_STATUS
    pin: int
    frame_label: Optional[Literal[V.BAND]] = None
    nct_ids: list[str] = []


class PlanKeys(Shim):
    """Integration shim for the SB12 plan blocks 15b, 15c and 15g: item keys only (they are `plan_refs`, related and never evidence)."""

    status: STAGE_STATUS
    item_keys: list[str] = []


class Upstream(Shim):
    """The upstream summaries SB13 reads. A missing entry means the step was not run."""

    label: Optional[str] = Field(default=None, alias="_label")
    s04: Optional[S04Summary] = None
    s06: Optional[S06Summary] = None
    s09: Optional[S09Summary] = None
    s21: Optional[S21Summary] = None
    s15b: Optional[PlanKeys] = None
    s15c: Optional[PlanKeys] = None
    s15g: Optional[PlanKeys] = None

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


def computable(summary: Optional[Shim]) -> bool:
    """True when an upstream step gave an answer (an abstention counts as an answer); a skipped, failed, denied or absent step does not."""
    return summary is not None and getattr(summary, "status", None) in ("SUCCEEDED", "ABSTAINED")


# ------------------------------------------------------------------ the S15 regulatory table (read only)
class RegReview(Lenient):
    signed_off: bool = False


class RegRow(Lenient):
    id: str
    verified: bool
    read_on: date
    recorded_at: date
    source_urls: list[str] = []
    review: RegReview


class RegTable(Lenient):
    """Integration shim for the S15 regulatory table (`regulatory_pathways.dated.json`): only the fields 15h reads."""

    table_version: str
    rows: list[RegRow]

    def by_id(self) -> dict[str, RegRow]:
        return {row.id: row for row in self.rows}


# ------------------------------------------------------------------ the reviewer-owned document register (SB13-03)
ASK_MAX_CHARS = 200


class AskEntry(Shim):
    ask_id: Slug
    text: str
    locator: str = Field(max_length=80)
    maps_to: Literal[V.MAPS_TO]
    element: Optional[Literal[V.ELEMENTS]] = None

    @field_validator("text")
    @classmethod
    def _one_short_sentence(cls, text: str) -> str:
        clean = norm_text(text)
        if len(clean) > ASK_MAX_CHARS:
            raise ValueError("an ask is one sentence of at most 200 characters")
        if len([part for part in clean.replace("?", ".").split(".") if part.strip()]) > 1:
            raise ValueError("an ask is one sentence")
        findings = lint_block({"text": clean})
        if findings:
            event = refusal_event("S15h", findings[0])
            raise Refused("an ask holds wording the lint refuses (" + findings[0][2] + ")", event)
        return clean


class DocEntry(Shim):
    doc_id: Slug
    reg_id: Optional[str] = None
    kind: Literal[V.DOC_KINDS]
    title: str = Field(max_length=500)
    status_on_page: str = Field(max_length=500)
    date_on_page: Optional[str] = Field(default=None, max_length=500)
    url: Optional[str] = None  # a document with a reg_id takes url, dates and sign-off from the S15 table row (SB13 section 4.2, item 2)
    read_on: Optional[date] = None
    recorded_at: Optional[date] = None
    signed_off: Optional[bool] = None
    modalities_listed: list[Literal[V.MODALITIES]]
    asks: list[AskEntry]
    pathway: Literal[V.PATHWAYS]

    @model_validator(mode="after")
    def _own_fields_and_asks(self):
        keys = [ask.ask_id for ask in self.asks]
        if len(keys) != len(set(keys)):
            raise ValueError("ask keys are unique inside one document")
        if self.reg_id is None and any(v is None for v in (self.url, self.read_on, self.recorded_at, self.signed_off)):
            raise ValueError("a document without a reg_id needs its own url, read_on, recorded_at and signed_off")
        return self


class DocRegister(Shim):
    """The reviewer-owned register: per pathway each document with its status as the page states it, dates, URL, modalities and ask rows."""

    label: Optional[str] = Field(default=None, alias="_label")
    version: str
    pin_id: int
    documents: list[DocEntry]

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _unique_docs(self):
        ids = [d.doc_id for d in self.documents]
        if len(ids) != len(set(ids)):
            raise ValueError("document ids are unique")
        return self


# ------------------------------------------------------------------ the S15 trial snapshot (allow-list on entry)
class SnapshotIntervention(Lenient):
    name: str
    type: Optional[str] = None


class SnapshotRecord(Lenient):
    """One per-trial record from the shared S15 snapshot, reduced to the fields SB13 may use. Investigator names, contacts, locations, arms, eligibility
    and outcome text are not declared here, so they are dropped when a record is read and can never reach a block (SB13 section 4.4, item 1).
    The field names are those the ClinicalTrials.gov MCP wrapper returned on 2026-12-23; the live API's own names are UNVERIFIED."""

    nct_id: str
    title: Optional[str] = None
    brief_title: Optional[str] = None
    status: Optional[str] = None
    status_verified_date: str
    why_stopped: Optional[str] = None
    phase: list[str] = []
    study_type: Optional[str] = None
    conditions: list[str] = []
    interventions: list[str] = []
    intervention_details: list[SnapshotIntervention] = []
    enrollment: Optional[int] = None
    enrollment_type: Optional[str] = None
    start_date: Optional[str] = None
    primary_completion_date: Optional[str] = None
    completion_date: Optional[str] = None
    brief_summary: Optional[str] = None
    detailed_description: Optional[str] = None
    has_results: bool = False
    first_posted: Optional[date] = None


class TrialSnapshot(Lenient):
    """The shared snapshot for one run: one record per NCT id, pinned, with its retrieval time."""

    label: Optional[str] = Field(default=None, alias="_label")
    pin_id: int
    retrieved_at: datetime
    records: list[SnapshotRecord]

    model_config = ConfigDict(extra="ignore", populate_by_name=True)


# ------------------------------------------------------------------ the S15 dossier-block interface (downstream)
SUB_BLOCK_KEYS = ("s15h", "s15i", "s15j", "s15k", "s15l")
DOSSIER_SLOTS = {"s15h": "pathways", "s15i": "mechanism_gaps", "s15j": "trials", "s15k": "prior_attempts", "s15l": "claim_audit"}


class S15DossierSlots(Shim):
    """Integration shim for the five new optional `Dossier` keys that S15's assembler copies from `S15Input.sub_blocks` (SB13 section 2)."""

    pathways: Optional[dict] = None
    mechanism_gaps: Optional[dict] = None
    trials: Optional[dict] = None
    prior_attempts: Optional[dict] = None
    claim_audit: Optional[dict] = None


def dossier_slots(sub_blocks: dict[str, dict]) -> S15DossierSlots:
    """Map `sub_blocks` (keys `s15h` to `s15l`) to the five dossier slots. An unknown key is an error; a missing block leaves its slot empty."""
    unknown = sorted(set(sub_blocks) - set(SUB_BLOCK_KEYS))
    if unknown:
        raise ValueError("unknown sub_blocks key: " + ", ".join(unknown))
    return S15DossierSlots(**{DOSSIER_SLOTS[key]: block for key, block in sub_blocks.items()})
