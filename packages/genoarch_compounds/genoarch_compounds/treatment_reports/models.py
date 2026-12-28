"""Models for 11e treatment-response report mining, as a reading list (SB10 sections 2 and 4). Research use only.

The reading list is a dated list of published treatment attempts for a gene and disease, successes and failures alike, with a design class, a size band and the
authors' stated outcome. It is never a score or a ranking of treatments: nothing here has a field for one, and the order is by study design and size.

INTEGRATION SHIM: `LiteratureRecord` stands for the record that the shared literature client of SB3 (SB3-11, not built yet) would return. Its fields follow SB10
section 3 (Europe PMC: abstract, `firstIndexDate`, `firstPublicationDate`, `pubTypeList`, source, where PPR is a preprint). The records in the
tests are SYNTHETIC.
"""

import re
from typing import Dict, List, Literal, Optional

from pydantic import ConfigDict, Field, field_validator, model_validator

from .. import vocab
from ..models import Frozen, check_date

_ID = r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$"


class LiteratureRecord(Frozen):
    """One retrieved record (a shim). `abstract` is untrusted text: it is data, never an instruction (SB10 section 12, injection)."""

    id: str = Field(pattern=_ID)
    source: Literal["MED", "PPR", "PMC", "AGR", "PAT", "CTX"]  # Europe PMC source codes; PPR marks a preprint (SB10 section 3). Other codes: UNVERIFIED
    pub_types: List[str] = Field(default_factory=list)
    first_index: str
    first_pub: str
    abstract: str = Field(max_length=8000)

    @field_validator("first_index", "first_pub")
    @classmethod
    def _dates(cls, value: str) -> str:
        return check_date(value) or value

    @model_validator(mode="after")
    def _preprint_prefix(self) -> "LiteratureRecord":
        # SB10 section 2: the register's "preprint flag" is the `PPR` prefix of `id`
        if (self.source == "PPR") != bool(re.search(r"(^|-)PPR", self.id)):
            raise ValueError("a preprint id carries the PPR prefix and only a preprint does")
        return self


class ResourceRef(Frozen):
    """SB10 section 2 `Common.resources: [{ name, version, retrieved, licence_class }]` (a shorter shape than S11's `resources`)."""

    name: str = Field(pattern=_ID)
    version: str = Field(pattern=_ID)
    retrieved: str
    licence_class: Literal["A", "B", "C", "D"]

    @field_validator("retrieved")
    @classmethod
    def _retrieved(cls, value: str) -> str:
        return check_date(value) or value


class CrossrefUpdate(Frozen):
    """A retraction or correction notice and its date (SB10 section 4: counted only if dated at or before the as-of date)."""

    type: Literal["retraction", "correction"]
    date: str

    @field_validator("date")
    @classmethod
    def _date(cls, value: str) -> str:
        return check_date(value) or value


class ExtractionAudit(Frozen):
    """The result of an extraction audit (SB10 AT-11e-2): `n` labelled records and, per field, how many were read correctly. The counts are inputs;
    this package computes the Wilson lower bounds and the gate. The tests use invented counts that exercise the gate and are not results."""

    n: int = Field(ge=1)
    k: Dict[str, int]
    min_lower_bound: float = Field(default=vocab.MIN_LOWER_BOUND, gt=0.0, lt=1.0)

    @model_validator(mode="after")
    def _counts(self) -> "ExtractionAudit":
        for name, count in self.k.items():
            if name not in vocab.EXTRACTED_FIELDS:
                raise ValueError("audit names a field that is not extracted")
            if not 0 <= count <= self.n:
                raise ValueError("audit count outside 0..n")
        return self


class ReportsCase(Frozen):
    """What 11e reads of the case: the gene, its aliases, the disease terms and the as-of date. Queries carry these terms only (SB10 E1)."""

    gene: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
    aliases: List[str] = Field(default_factory=list)
    alias_collides: bool = False  # UNVERIFIED: the alias source is not read (SB10 section 4); a caller sets this from its alias list
    disease: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9 _.:-]{0,95}$")  # the term shown in messages
    disease_terms: List[str] = Field(default_factory=list)
    asof: Optional[str] = None
    now: str
    sources: List[Literal["europepmc", "pubmed"]] = Field(default_factory=lambda: ["europepmc", "pubmed"])

    @field_validator("asof", "now")
    @classmethod
    def _dates(cls, value: Optional[str]) -> Optional[str]:
        return check_date(value)


class S11Names(Frozen):
    """From the same run's S11 result (SB10 section 1: every row takes its compounds only from the same run's results): the names that may be read in a
    report, mapped to a parent id, and the names S11 holds back under its hazard rule, which are counted and never named."""

    names: Dict[str, str] = Field(default_factory=dict)
    withheld_names: Dict[str, str] = Field(default_factory=dict)


class ReportsInput(Frozen):
    """Everything 11e reads: the case, the same run's S11 names, the class lexicon, literature records, preprint links,
    Crossref notices, the audit and resource pins."""
    case: ReportsCase
    s11: S11Names = Field(default_factory=S11Names)
    class_lexicon: Dict[str, List[str]] = Field(default_factory=dict)
    records: List[LiteratureRecord]
    preprint_links: Dict[str, str] = Field(default_factory=dict)
    crossref_updates: Dict[str, List[CrossrefUpdate]] = Field(default_factory=dict)
    # False when the Crossref lane was not read: every report then has status `unchecked` (SB10 section 2); the field name is mine
    crossref_checked: bool = True
    extraction_audit: Optional[ExtractionAudit] = None
    resources: List[ResourceRef] = Field(default_factory=list)

    @field_validator("class_lexicon")
    @classmethod
    def _classes(cls, value: Dict[str, List[str]]) -> Dict[str, List[str]]:
        for name in value:
            if name not in vocab.INTERVENTION_CLASSES or name == "small_molecule":
                raise ValueError("the class lexicon names an intervention class it may not hold")
        return value


# ---- outputs (SB10 section 2 `Out11e`) -------------------------------------------------------------------------------------------------------------
class QueryRecord(Frozen):
    """One E1 query as recorded in the output: source, kind and the hash of its text (the text itself is not stored)."""
    egress: Literal["E1"] = "E1"
    source: Literal["europepmc", "pubmed"]
    kind: Literal["tag", "text"]
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class NReported(Frozen):
    """The size the authors report, with its band and character offset."""
    value: int = Field(ge=1)
    size_band: Literal["n1", "n2_9", "n10_49", "n50_plus", "not_stated"]
    offset: List[int]


class Intervention(Frozen):
    """One intervention read from an abstract: a label, a class and a character offset (no dose field exists)."""
    label: str
    class_: Literal["small_molecule", "biologic", "nucleic_acid", "cell_or_gene", "diet_or_supplement", "procedure", "other"] = Field(alias="class")
    parent_chembl: Optional[str] = None
    offset: List[int]

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True, hide_input_in_errors=True)


class Outcome(Frozen):
    """The outcome category the authors state, with attribution and harm; never an effect size."""
    category: Literal["improvement_reported", "no_improvement_reported", "worsening_reported", "mixed"]
    attribution: Literal["single", "not_separable", "unclear"]
    harm_reported: bool
    offset: Optional[List[int]] = None


class Report(Frozen):
    """One listed report with its extracted fields, all `unconfirmed`."""
    id: str
    first_index: str
    first_pub: str
    status: Literal["clear", "corrected", "retracted", "unchecked"]
    group: Optional[str] = None
    design: Literal["randomized_trial", "nonrandomized_trial", "n_of_1_trial", "cohort_or_series", "case_report", "other", "unclassified"]
    n_reported: Optional[NReported] = None
    interventions: List[Intervention] = Field(default_factory=list)
    outcome: Optional[Outcome] = None
    fields_status: Literal["unconfirmed"] = "unconfirmed"
    licence_class: Literal["A", "B", "C", "D"]


class ExcludedRecord(Frozen):
    """A record left out of the list, with its reason (after the cutoff, a review or retracted)."""
    id: str
    reason: Literal["after_cutoff", "review", "retracted"]


class Group(Frozen):
    """A preprint and its journal version, counted once."""
    id: str
    members: List[str]
    n_counted: int = Field(ge=0)


class Withheld(Frozen):
    """How many reports were withheld because they name a compound that S11 holds back; the names are never listed."""
    n: int = Field(ge=1)
    code: Literal["HAZARD_WITHHELD"] = "HAZARD_WITHHELD"


class Statement(Frozen):
    """A fixed statement that accompanies a short list."""
    code: Literal["FEWER_THAN_THREE"] = "FEWER_THAN_THREE"
    text: str


class Abstention11(Frozen):
    """SB10 section 2 `Abstention11 = { reason, detail_code, message, resolves_with }`; `resolves_with` holds kinds from the closed list of eight."""

    reason: str
    detail_code: str
    message: str
    resolves_with: List[str]

    @model_validator(mode="after")
    def _closed(self) -> "Abstention11":
        if self.detail_code not in vocab.CODES_11E:
            raise ValueError("unknown 11e abstention code")
        if any(kind not in vocab.RESOLVES_WITH_KINDS for kind in self.resolves_with):
            raise ValueError("resolves_with kind is not in the closed list")
        return self


class AsOf(Frozen):
    """The as-of mode and date of a run."""
    mode: Literal["none", "exact", "approximate", "refused"]
    date: Optional[str] = None


class RiskLedger11e(Frozen):
    """The risk-ledger stub of 11e: no guarantee and nothing spent."""
    stage: Literal["treatment_reports"] = "treatment_reports"
    guarantee: Literal["none"] = "none"
    alpha_spent: None = None


class HandoffS15(Frozen):
    """The hand-off block for Step 15: report ids and opaque trial pointers."""
    report_ids: List[str] = Field(default_factory=list)
    trial_ids_opaque: List[str] = Field(default_factory=list)


class Handoff11e(Frozen):
    """The hand-off blocks of an 11e result."""
    s15: HandoffS15 = Field(default_factory=HandoffS15)


class Out11e(Frozen):
    """The reading list. Rules R11E-01 to R11E-05 are the invariants of SB10 G08 that apply to 11e."""

    stage: Literal["treatment_reports"] = "treatment_reports"
    verdict: Literal["listed", "abstained"]
    notice: str
    asof: AsOf
    resources: List[ResourceRef] = Field(default_factory=list)
    risk_ledger: RiskLedger11e = Field(default_factory=RiskLedger11e)
    abstentions: List[Abstention11] = Field(default_factory=list)
    queries: List[QueryRecord] = Field(default_factory=list)
    reports: List[Report] = Field(default_factory=list)
    excluded: List[ExcludedRecord] = Field(default_factory=list)
    groups: List[Group] = Field(default_factory=list)
    withheld: Optional[Withheld] = None
    statement: Optional[Statement] = None
    handoff: Handoff11e = Field(default_factory=Handoff11e)

    @model_validator(mode="after")
    def _rules(self) -> "Out11e":
        if self.verdict == "abstained" and (self.reports or not self.abstentions):
            raise ValueError("R11E-01 nothing is listed after an abstention, and an abstained verdict names its reason")
        if self.verdict == "listed" and not self.reports:
            raise ValueError("R11E-02 a listed verdict has at least one report")
        if self.statement is not None and not 0 < len(self.reports) < vocab.FEWER_THAN:
            raise ValueError("R11E-03 the fixed statement goes with one or two listed reports only")
        if self.statement is None and 0 < len(self.reports) < vocab.FEWER_THAN:
            raise ValueError("R11E-03 one or two listed reports carry the fixed statement")
        if self.handoff.s15.report_ids != [r.id for r in self.reports]:
            raise ValueError("R11E-04 the S15 hand-off lists the reports in listed order")
        listed = set(self.handoff.s15.report_ids)
        for group in self.groups:
            if len(listed & set(group.members)) > 1:
                raise ValueError("R11E-05 a preprint grouped with its journal version is counted once")
        return self
