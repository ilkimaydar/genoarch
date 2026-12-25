"""The S18 request and note models (S18 section 2, SB12 section 2 shared Block).

Every model is immutable and refuses unknown fields, so a verdict, rank, score, dose, sequence or design key cannot exist in a note: the key is not
in the model. A key that is optional in the contract is left out of the JSON when it was not set (`exclude_unset`), and a key that must be able to
say null (a failed lookup count, S18 rule R6) is always set. Research use only; every example is synthetic.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Any, Literal, Optional, Union

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, ValidationError, model_validator

from .s09_shim import S09Block
from .vocab import (
    APPROACHES,
    ASOF_PRECISION_VALUES,
    CANDIDATE_STATES,
    CONFLICT_STATES,
    CRITERIA_CATEGORIES,
    FAMILIES,
    FIXED_IDS,
    LIMITS,
    MECHANISM_CLASSES,
    MODALITY_FAMILY,
    MODALITY_ROWS,
    NOTE_STATES,
    OUTBOUND_KEYS,
    PRECEDENT_STATUS,
    REACH_STATES,
    REFUSAL_CODES,
    RESOLVES_WITH,
    S09_STATES,
    SCREEN_STATES,
    TEXTS,
)

_NUCLEOTIDE_RUN = re.compile(r"\b[ACGTUacgtu]{10,}\b")
_VARIANT_LIKE = re.compile(r"(?:\b(?:nm|np|nc|ng|enst)_?\d+[:.]|\b[cgpnmr]\.(?:\d|\*|-)|\b[acgt]>[acgt]\b|\bp\.[a-z][a-z]{2}\d)", re.IGNORECASE)
_HUMAN_GENE_ID = re.compile(r"^(ENSG\d{11}|SYNTH:[A-Z0-9_]+)$")
_UNVERIFIED_LINE = re.compile(r"^UNVERIFIED:[a-z0-9_]+:[a-z0-9_]+$")


def _identifier_screen(value: str) -> str:
    """Refuse nucleotide runs of 10 or more and HGVS-like strings in any identifier (S18 section 5 admission guard, schema-level part)."""
    if _NUCLEOTIDE_RUN.search(value) or _VARIANT_LIKE.search(value):
        raise ValueError("identifier looks like a sequence or a variant string")
    return value


def _iso_date(value: str) -> str:
    """A real calendar date written YYYY-MM-DD (no clock is read)."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("not a YYYY-MM-DD date")
    date.fromisoformat(value)
    return value


Ident = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:\-]{1,64}$"), AfterValidator(_identifier_screen)]
Token = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:\-]{1,40}$")]
Label = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:\-]{1,96}$")]
IsoDate = Annotated[str, AfterValidator(_iso_date)]
Hex64 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Unverified = Annotated[str, StringConstraints(pattern=_UNVERIFIED_LINE.pattern)]
Count = Annotated[int, Field(ge=0)]

ModalityId = Literal[MODALITY_ROWS]
FamilyId = Literal[FAMILIES]
S09State = Literal[S09_STATES]
ResolveWithId = Literal[RESOLVES_WITH]
AsofPrecision = Literal[ASOF_PRECISION_VALUES]


class RequestRejected(ValueError):
    """The request or a record does not fit the closed schema. The message lists field paths and error types, never the rejected values."""


class _M(BaseModel):
    """Base for every S18 model: immutable, unknown fields refused, and a validation error never repeats the value that failed (VER16-12)."""

    model_config = ConfigDict(hide_input_in_errors=True, frozen=True, extra="forbid")


def _safe_path(loc: tuple[Any, ...], kind: str) -> str:
    """The field path of one error without any caller-typed name (S18 section 5: an unknown field's name is never logged).

    For an unknown field the last part of the path is its name, so only the parent path is kept; for a dictionary key that failed its pattern pydantic puts the
    key itself before the `[key]` marker, and it is replaced by `*`. An empty parent path reads `(root)`.
    """
    parts = [str(part) for part in loc]
    if kind == "extra_forbidden":
        parts = parts[:-1]
    if "[key]" in parts[1:]:
        parts[parts.index("[key]", 1) - 1] = "*"
    return "/".join(parts) or "(root)"


def reject_message(error: ValidationError) -> str:
    """Paths and error types only, so a rejected value, an unknown field's name or a bad dictionary key (each could hold an identifier) is never echoed."""
    return "; ".join(f"{_safe_path(item['loc'], item['type'])}: {item['type']}" for item in error.errors())


# ----------------------------------------------------------------------------------------------------------------------------------------
# Request (S18 section 2 `S18Input` and `Target`)
# ----------------------------------------------------------------------------------------------------------------------------------------
class GeneRef(_M):
    """Human genes only: an Ensembl gene id (ENSG plus 11 digits) or the synthetic form SYNTH:<ID> (S18 section 2)."""

    symbol: Ident
    ensembl: Annotated[str, StringConstraints(pattern=_HUMAN_GENE_ID.pattern)]
    species: Literal["human"]


class DiseaseRef(_M):
    """Disease id and, when known, its MeSH heading (the second PubMed retrieval key, S18 M5)."""

    id: Ident
    mesh: Optional[Ident] = None


class RunRecordRef(_M):
    """The run's record of each S09 object's digest, by target id (S18 section 2 `run_record`)."""

    run_id: Ident
    s09_sha256: dict[Ident, Hex64]


class GeneFactsSource(_M):
    """Where the gene facts came from. `asof` is the precision word of S18 section 6 (the example's own name); `version` and `date` are optional additions."""

    name: str
    pin: Optional[int] = None
    asof: AsofPrecision
    version: Optional[str] = None
    date: Optional[IsoDate] = None


class GeneFacts(_M):
    """Gene size facts from the MANE Select pin only (S18 M3): descriptive, with no vector capacity and no fit statement."""

    mane_select: Ident
    cds_length_nt: Count
    n_coding_exons: Count
    genomic_span_nt: Count
    isoform_scope: Literal["mane_select_only"]
    source: GeneFactsSource


class S21Echo(_M):
    """S21's `epidemiology`, `population` and `therapy_triage`, echoed unchanged (S18 M6, rung PR4). No allele-frequency key exists."""

    epidemiology: Optional[dict[str, Any]] = None
    population: Optional[dict[str, Any]] = None
    therapy_triage: Optional[dict[str, Any]] = None


class PersonLabel(_M):
    """A person's label for one record: it overrides the rule, is marked `by: person`, and holds a role, never a name (S18 M5)."""

    technology: Literal["replacement", "oligonucleotide", "small_molecule", "none"]
    rows: list[ModalityId] = []
    individual: Optional[bool] = None
    by: Token


class Target(_M):
    """One gene and disease pair with its S09 object (S18 section 2 `Target`)."""

    target_id: Ident
    gene: GeneRef
    disease: DiseaseRef
    s09: S09Block
    tissues: list[Ident]
    gene_facts: Optional[GeneFacts] = None
    s21: Optional[S21Echo] = None
    documents: Optional[list[Ident]] = None
    person_labels: Optional[dict[Ident, PersonLabel]] = None


class S18Request(_M):
    """`S18Input`: the purpose is fixed, the as-of date is required, and one to ten targets are accepted."""

    case_ref: Ident
    purpose: Literal["drug_development_research"]
    asof: IsoDate
    run_record: RunRecordRef
    usage_today: Count
    egress_ceiling: Literal["E0", "E1", "E2", "E3"]
    targets: Annotated[list[Target], Field(min_length=1, max_length=LIMITS["targets_per_run"])]


def parse_request(raw: dict[str, Any]) -> S18Request:
    """Validate a raw request. An unknown field, a wrong purpose, a non-human gene id or a sequence-like identifier raises RequestRejected."""
    try:
        return S18Request.model_validate(raw)
    except ValidationError as error:
        raise RequestRejected(reject_message(error)) from None


# ----------------------------------------------------------------------------------------------------------------------------------------
# Note (S18 section 2 `Note`, `Row`, `Precedent`; SB12 section 2 `Block`)
# ----------------------------------------------------------------------------------------------------------------------------------------
class Registered(_M):
    """Registered studies, interventional and observational apart (S18 M5, rung PR3)."""

    interventional: Count
    observational: Count


class Precedent(_M):
    """Counts per rung, never summed. A count is null, not zero, when its source failed or was off (rule R6)."""

    literature: Optional[Count] = None
    individual_patient: Optional[Count] = None
    registered: Optional[Registered] = None
    status: Literal[PRECEDENT_STATUS]
    gaps: Optional[list[Token]] = None
    text_id: Optional[Token] = None

    @model_validator(mode="after")
    def _counts_follow_status(self) -> "Precedent":
        if self.status == "not_assessable":
            if self.literature is not None or self.individual_patient is not None or self.registered is not None:
                raise ValueError("a not_assessable precedent carries no counts")
        elif self.status in ("NOT_ASSESSED_ERROR", "partial") and not self.gaps:
            raise ValueError("a failed or partial lookup names its gaps")
        elif self.status in ("ok", "none_retrieved") and self.gaps:
            raise ValueError("a complete lookup has no gaps")
        return self


class ReachEvidence(_M):
    """A 9b cell copied for this row: tissue, family, the reach verdict under the name `reach_state`, its conditions and flags."""

    tissue: Ident
    family: FamilyId
    reach_state: Literal[REACH_STATES]
    conditions: list[dict[str, Any]]
    flags: list[Label]


class CriteriaEvidence(_M):
    """A 9c category under 9c's own names, for one approach (no new word)."""

    approach: Literal[APPROACHES]
    category: Literal[CRITERIA_CATEGORIES]


class Evidence(_M):
    """What public sources say about one candidate row (S18 section 2 `Row.evidence`). It never changes the row's state (rule R2)."""

    sensitivity: Union[list[Label], Literal["not_run"]]
    reach: Union[list[ReachEvidence], Literal["not_run"]]
    criteria: Union[list[CriteriaEvidence], Literal["not_run", "not_applicable_family"]]
    precedent: Precedent


class ConflictFlag(_M):
    """Records that name an approach the S09 table blocks for this mechanism: listed for a person, never support (rule R4, test C6)."""

    text_id: Literal["conflict_flag"]
    text: str
    record_ids: list[Token]


class Row(_M):
    """One of S09's six rows: its state and unmet list copied unchanged (rule R1)."""

    modality: ModalityId
    family: FamilyId
    s09_state: S09State
    unmet: list[Label]
    evidence: Optional[Evidence] = None
    relation_to_s09: Optional[Literal["inconsistent"]] = None
    flag: Optional[ConflictFlag] = None

    @model_validator(mode="after")
    def _rules(self) -> "Row":
        if self.family != MODALITY_FAMILY[self.modality]:
            raise ValueError("family does not match the S09 family map")
        if self.evidence is not None and self.s09_state not in CANDIDATE_STATES:
            raise ValueError("evidence is shown on supported and conditional rows only")
        if (self.relation_to_s09 is not None or self.flag is not None) and self.s09_state not in CONFLICT_STATES:
            raise ValueError("a conflict flag belongs to a blocked, not applicable or not offered row")
        if (self.relation_to_s09 is None) != (self.flag is None):
            raise ValueError("relation_to_s09 and flag come together")
        if self.unmet and self.s09_state != "conditional":
            raise ValueError("only a conditional row lists unmet conditions")
        return self


class Abstention(_M):
    """SB12 section 2 abstention: code, the exact text, and a closed list of ways to resolve it."""

    code: Literal["NO_TISSUE"]
    message: str
    resolves_with: list[ResolveWithId]


class Refusal(_M):
    """A refusal: one of the six S18 codes, the rule id and the fixed text."""

    code: Literal[REFUSAL_CODES]
    rule_id: Token
    text_id: Token
    text: str


class Mechanism(_M):
    """S09's mechanism set, tier and allelic requirement, echoed and never derived here (S18 section 3, test A14)."""

    set: list[Literal[MECHANISM_CLASSES]]
    tier: Optional[int]
    moi: Optional[str]


class Upstream(_M):
    """The S09 code that stopped this step, carried unchanged."""

    stage: Literal["S09"]
    code: str


class Gap(_M):
    """A typed gap: what was not assessed and why. A gap is never a zero (rule R6)."""

    item: Label
    state: Literal["not_run", "off_by_egress_ceiling", "partial", "NOT_ASSESSED_ERROR"]
    resolves_with: list[ResolveWithId]


class DeferredSlot(_M):
    """One of the three items S18 defers to a later version (S18 M7). An empty slot is not a finding."""

    id: Token
    register_ref: Token
    state: Literal["not_assessed_v1"]
    text_id: Literal["deferred_slot"]


class Pointer(_M):
    """A pointer to a regulatory document: id, table version and the two review flags. No summary, no step order (S18 M6, test A13)."""

    reg_id: Token
    table_version: Token
    verified: bool
    signed_off: bool


class OutboundQuery(_M):
    """One query asked of a source: keys are from the closed outbound list and carry no personal identifier."""

    source: Literal["pubmed"]
    keys: dict[Literal[OUTBOUND_KEYS], str]


class Classified(_M):
    """How one record was placed on the ladder: its rung, who decided (rule or person), and what found it. Ids only, no record text."""

    id: Token
    rung: Literal["PR1", "PR2", "PR3"]
    by: Literal["rule", "person"]
    found_by: list[Token]
    linked_to: Optional[Token] = None
    technology_unverified: Optional[bool] = None


class Unattributed(_M):
    """Records that reach no row: family-level literature, registered studies with no technology term (S18 M5)."""

    family_only_literature: Count
    technology_unverified_registered: Count
    no_technology_term_registered: Count


class Excluded(_M):
    """Records left out because they are dated after the as-of date, or undated (S18 section 6)."""

    after_asof: Count
    undated: Count


class RiskLedger(_M):
    """No guarantee of any kind is claimed (rule R3)."""

    guarantee: Literal["none"]


class EvidenceRow(_M):
    """One public-evidence item with its source, version and date: the provenance register of a note.

    `date` is the date stamp the source record carries, or the as-of cut this step applied to a retrieval; it is null when neither exists.
    `version` is null when the source gave none. Field names follow the IMP47 task text; S18 section 2 has no such row type (see the README).
    """

    evidence_id: Label
    kind: Literal[
        "gene_size",
        "tissue_reach",
        "sensitivity_warning",
        "criteria_category",
        "precedent_literature",
        "precedent_registered",
        "regulatory_pointer",
        "population_frame",
        "therapy_on_record",
    ]
    modality: Optional[ModalityId] = None
    source: str
    version: Optional[str] = None
    date: Optional[IsoDate] = None
    asof_precision: AsofPrecision
    state: Literal["ok", "none_retrieved", "partial", "NOT_ASSESSED_ERROR", "not_assessable", "not_run", "off_by_egress_ceiling"]


FixedId = Literal[FIXED_IDS]
ScreenState = Literal[SCREEN_STATES]


class Note(_M):
    """The S18 note for one target: the shared Block keys, then the S18 keys (S18 section 2)."""

    # SB12 section 2 shared Block
    stage: Literal["S18"]
    status: Literal["SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED"]
    research_use_only: Literal[True]
    profile: Literal["internal"]
    knowledge_asof: IsoDate
    abstentions: list[Abstention]
    unverified: list[Unverified]
    pins: list[int]
    fixed: list[FixedId]
    outbound_queries: list[OutboundQuery]
    risk_ledger: RiskLedger
    skipped_reason: Optional[Literal["upstream_abstained"]] = None
    # S18 keys
    target_id: Ident
    screen_state: ScreenState
    gene_symbol: Optional[str]
    disease_id: Optional[str]
    deferred_slots: list[DeferredSlot]
    gaps: list[Gap]
    mechanism: Optional[Mechanism] = None
    egress_ceiling: Optional[Literal["E0", "E1", "E2", "E3"]] = None
    rows: Optional[list[Row]] = None
    gene_facts: Optional[GeneFacts] = None
    population: Optional[dict[str, Any]] = None
    therapy_on_record: Optional[dict[str, Any]] = None
    documents: Optional[list[Pointer]] = None
    precedent_sources: Optional[dict[Literal["pubmed", "registry"], str]] = None
    unattributed: Optional[Unattributed] = None
    excluded: Optional[Excluded] = None
    linked_pairs: Optional[Count] = None
    classified: Optional[list[Classified]] = None
    asof_precision: Optional[dict[str, AsofPrecision]] = None
    evidence_rows: Optional[list[EvidenceRow]] = None
    handoff: Optional[str] = None
    upstream: Optional[Upstream] = None
    resolves_with: Optional[list[ResolveWithId]] = None
    refusal: Optional[Refusal] = None
    text_id: Optional[Token] = None
    text: Optional[str] = None

    @model_validator(mode="after")
    def _state_rules(self) -> "Note":
        state = self.screen_state
        if "ending" not in self.fixed:
            raise ValueError("every note carries the fixed ending")
        if (self.status == "SKIPPED") != (self.skipped_reason is not None):
            raise ValueError("skipped_reason belongs to a SKIPPED block and to no other")
        if self.rows is not None and [row.modality for row in self.rows] != list(MODALITY_ROWS):
            raise ValueError("rows are S09's six, in S09's order")
        if state in NOTE_STATES:
            self._require(self.status == "SUCCEEDED" and self.rows is not None and self.egress_ceiling is not None, "a note has rows and a ceiling")
            self._require(self.handoff == TEXTS["handoff"] and "handoff" in self.fixed, "a note with candidate rows carries the hand-off statement")
            self._require((state == "NOTE_WITH_GAPS") == bool(self.gaps), "NOTE_WITH_GAPS exactly when gaps exist")
            self._require("genome_editing_not_assessed" in self.fixed, "a note carries the genome editing line")
        else:
            self._require(self.handoff is None and "handoff" not in self.fixed, "the hand-off statement belongs to notes with candidate rows only")
        if state == "NOT_OFFERED":
            self._require(self.status == "SUCCEEDED" and self.rows is not None, "NOT_OFFERED is a finding with six rows")
            self._require(all(row.evidence is None for row in self.rows or []), "NOT_OFFERED rows carry no evidence")
            self._require(not self.outbound_queries and "not_offered" in self.fixed, "NOT_OFFERED asks no source")
        if state == "ABSTAINED":
            self._require(self.status == "ABSTAINED" and len(self.abstentions) == 1 and self.rows is None, "an abstention has one code and no rows")
            self._require(not self.outbound_queries, "an abstention asks no source")
        if state == "SKIPPED":
            self._require(self.status == "SKIPPED" and self.upstream is not None and self.rows is None, "a skip names the S09 code and has no rows")
            self._require(not self.outbound_queries and self.resolves_with == ["run_upstream_step"], "a skip asks no source")
        if state == "REFUSED":
            self._require(self.status == "ABSTAINED" and self.refusal is not None and self.rows is None, "a refusal names its code and has no rows")
            self._require(not self.outbound_queries, "a refusal asks no source")
        if state != "REFUSED" and self.refusal is not None:
            raise ValueError("a refusal belongs to a REFUSED block")
        return self

    @staticmethod
    def _require(condition: bool, message: str) -> None:
        if not condition:
            raise ValueError(message)


class AuditEvent(_M):
    """A metadata-only audit event (S18 section 5, V04-15 and V04-18): keys fixed, values short tokens, no text from any record."""

    action: Literal["scope_guard.deny", "lint.refuse"]
    stage: Literal["S18"]
    rule_id: Token
    target_id: Token


class RunResult(_M):
    """What `run` returns: one note per target, in request order, and one audit event per refusal."""

    notes: list[Note]
    audit_events: list[AuditEvent]
