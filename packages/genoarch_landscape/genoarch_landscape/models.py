"""Record models of S21 (task B1): the input and output contracts of both nodes, as strict pydantic v2 models.

Sources: spec section 2 (the contract), `S21_examples/s21_input.schema.json` and `s21_output.schema.json` (field names, enums, patterns and the cross-field
rules written as `if/then`), and `validate_examples.py` (the arithmetic checks). Each cross-field rule has an id (`S21-O-nn` for a landscape output,
`S21-P-nn` for a population output). The models reject unknown fields, so a variant, phenotype or age cannot be put into node 1 (spec section 2:
"no variants, phenotypes or age"). Dumping a model with `to_plain` keeps exactly the keys that were set, so an output equals its source dictionary.

Differences from the example schema are listed in the README under "spec conflicts"; the main ones are that `trials.union_n` may be null when the trial
source was not assessed, and that an abstained output also carries no epidemiology and no literature block (spec section 5: no counts shown).
"""

from typing import Annotated, Any, Literal, Optional

from genoarch_schema import identifier_shape
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool, StrictInt, field_validator, model_validator

from .dated import UndatedKnowledgeError, dated_numbers, parse_iso_date, parse_iso_utc

RULES = {
    "S21-O-01": "an abstained output stops for review and carries at least one abstention",
    "S21-O-02": "an abstained output shows no counts, no triage, no stratum and no statement",
    "S21-O-03": "a succeeded output carries epidemiology, literature, trials, designations, therapy triage, maturity and a statement field",
    "S21-O-04": "stratum K4 needs THERAPY_FOUND",
    "S21-O-05": "THERAPY_FOUND cannot end in a plain proceed",
    "S21-O-06": "THERAPY_FOUND needs at least one row",
    "S21-O-07": "NO_THERAPY_FOUND_IN_SCOPE has no rows and names its sources and the search date",
    "S21-O-08": "an existence-only trial block has no status counts",
    "S21-O-09": "a designation part that was not assessed shows no counts",
    "S21-O-10": "the designation total equals M1 + M2 + M3",
    "S21-O-11": "trial counts are consistent (interventional <= total, max of keys <= union <= sum of keys, status counts sum to the union)",
    "S21-O-12": "every number carries a source, a version and an as-of date",
    "S21-O-13": "a component status that is not ASSESSED leaves its counts null",
    "S21-P-01": "an individualized frame has at most 2 observations for its group",
    "S21-P-02": "no group definition means frame not_assessable",
    "S21-P-03": "the haplospecific hint appears exactly when the group definition is variant",
    "S21-P-04": "every number carries a source, a version and an as-of date",
    "S21-P-05": "a count block that is not ASSESSED leaves its counts null and its frame not_assessable",
}


def _iso_date(value: str) -> str:
    parse_iso_date(value)
    return value


def _iso_utc(value: str) -> str:
    parse_iso_utc(value)
    return value


def _no_identifier(value: str) -> str:
    if identifier_shape(value, digit_runs=False, phone=False) is not None:
        raise ValueError("the text looks like an email address or an identifier; S21 inputs carry no personal identifier")
    return value


def _not_blank(value: str) -> str:
    if not value.strip():
        raise UndatedKnowledgeError("a source, version or date field is blank")
    return value


IsoDate = Annotated[str, AfterValidator(_iso_date)]
IsoUtc = Annotated[str, AfterValidator(_iso_utc)]
Text = Annotated[str, Field(min_length=1, max_length=2000), AfterValidator(_not_blank)]
SafeText = Annotated[str, Field(min_length=1, max_length=300), AfterValidator(_no_identifier)]
DiseaseId = Annotated[str, Field(pattern=r"^(ORPHA:[0-9]+|MONDO:[0-9]{7}|SYNTH:[A-Z0-9_]+)$")]  # s21_input.schema.json $defs.disease_id
EnsemblId = Annotated[str, Field(pattern=r"^(ENSG[0-9]{11}|SYNTH:[A-Z0-9_]+)$")]  # s21_input.schema.json $defs.gene
NctId = Annotated[str, Field(pattern=r"^(NCT[0-9]{8}|SYNTH:NCT_[0-9]+)$")]
Count = Annotated[StrictInt, Field(ge=0)]
ComponentStatus = Literal["ASSESSED", "NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "CONFLICT", "NOT_APPLICABLE"]


class _Model(BaseModel):
    """Strict, immutable and closed: unknown fields are errors, numbers are not coerced from text. The printed error (str, repr) of a validation error names
    the path and the kind of failure and never repeats the value that failed (`hide_input_in_errors`; VER16-11): a label, an identifier or a local variant
    must not travel into a log. `errors()` and `json()` keep the typed value (VER33C-006), so a caller that serialises either must drop it."""

    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid", frozen=True, strict=True, populate_by_name=True)

    def to_plain(self) -> dict[str, Any]:
        """Plain JSON values with exactly the keys that were set (an explicit null stays null; an unset field is absent)."""
        return self.model_dump(mode="json", by_alias=True, exclude_unset=True)


# ================================================ node 1 input =================================================================================
class GeneRef(_Model):
    """A candidate gene by Ensembl id, optionally with an HGNC id and a symbol (the symbol is the only gene text that may leave: `gene_symbol`)."""

    ensembl: EnsemblId
    hgnc: Optional[SafeText] = None
    symbol: Optional[SafeText] = None


class DiseaseRef(_Model):
    """A disease by ORPHA or MONDO id (or a SYNTH id in the examples), with an optional label."""

    id: DiseaseId
    label: Optional[SafeText] = None


class Candidate(_Model):
    """One candidate disease from S05, S08 or a researcher (spec section 2). No variant, phenotype or age field exists."""

    rank: Annotated[StrictInt, Field(ge=1)]
    origin: Literal["S05", "S08", "user"]
    disease: DiseaseRef
    genes: list[GeneRef] = Field(default_factory=list)
    moi: Optional[Literal["AD", "AR", "XLD", "XLR", "MT", "unknown"]] = None


class LandscapeParams(_Model):
    """Spec section 2 `params` and their defaults."""

    max_candidates: Annotated[StrictInt, Field(ge=1, le=5)] = 3
    us_designations: StrictBool = True
    eu_designations: StrictBool = False
    treatable_seed: StrictBool = True
    drugcentral: StrictBool = False


class LandscapeInput(_Model):
    """`S21Input.landscape`. `case_id` is kept by the runner and never reaches an outside service."""

    node: Literal["indication_landscape"]
    case_id: Optional[SafeText] = None
    mode: Literal["case", "case_less"]
    as_of: Optional[IsoDate] = None
    params: LandscapeParams = Field(default_factory=LandscapeParams)
    candidates: Annotated[list[Candidate], Field(min_length=1, max_length=5)]


# ================================================ node 2 input (S09 shim) ======================================================================
class S09Decision(_Model):
    """INTEGRATION SHIM for the S09 target decision that node 2 reads (`S09` has no package yet). Field names follow `s21_input.schema.json`; they are
    UNVERIFIED against the S09 specification. `modalities_supported` is a list of S09 modality names; only `allele_selective_reduction` is read."""

    decision: Literal["proceed", "proceed_with_flags", "no_modality_fit", "abstain"]
    mechanism_set: list[Literal["LoF", "GoF", "DN"]]
    modalities_supported: list[SafeText]


class LocalVariant(_Model):
    """A case variant. It stays local: it is joined against a gene-level list and never placed in an outbound query or an output (spec 4.8, G02-062)."""

    id: str = Field(repr=False, min_length=1)
    consequence: str = Field(repr=False, min_length=1)


class Target(_Model):
    """One gene-disease target after Step 9."""

    gene: GeneRef
    disease: DiseaseRef
    s09: S09Decision
    variants: list[LocalVariant] = Field(default_factory=list)


class PopulationInput(_Model):
    """`S21Input.population`; the as-of date is required here."""

    node: Literal["addressable_population"]
    case_id: Optional[SafeText] = None
    as_of: IsoDate
    targets: Annotated[list[Target], Field(min_length=1)]


# ================================================ shared output parts ==========================================================================
class Resource(_Model):
    """A pin: the resource, its version, when it was retrieved, its licence class and how well it supports an as-of date (spec section 6)."""

    name: Text
    version: Text
    released: Optional[str] = None
    endpoint: Optional[str] = None
    retrieved_utc: IsoUtc
    licence_class: Literal["A", "B", "C", "D"]
    asof_support: Literal["exact", "approximate", "none"]


class OutboundQuery(_Model):
    """One value sent to an outside service. The key kinds are a closed list: no variant, phenotype, age or case id can be sent (G02-062)."""

    resource: str
    key_kind: Literal["disease_term", "disease_id", "gene_symbol", "gene_id", "nct_id"]
    value: str


class ResolveAction(_Model):
    """One thing that would resolve an abstention; it feeds layer L4 (spec section 5)."""

    action: str
    quantity: Optional[str] = None


class S21Abstention(_Model):
    """An abstention of node 1 (spec section 5). The message is a fixed template; `resolves_with` has at least one entry."""

    reason: Literal[
        "below_threshold",
        "no_evidence_found",
        "ambiguous_mapping",
        "licence_forbids",
        "input_out_of_domain",
        "upstream_abstained",
        "sequence_too_long",
        "insufficient_credits",
    ]
    code: str
    message: str
    resolves_with: Annotated[list[ResolveAction], Field(min_length=1)]


class RiskLedger(_Model):
    """Counts, bands and rule tables are curated assertions: nothing is calibrated, so no stratum, marginal or class-conditional claim exists (spec 5)."""

    stage: Literal["S21"]
    guarantee: Literal["none", "curated_assertion"]
    stratum: Optional[str] = None
    n_cal: None = None
    alpha_spent: None = None


class CoverageRow(_Model):
    component: str
    status: ComponentStatus


# ================================================ node 1 output ================================================================================
class CandidateEcho(_Model):
    rank: StrictInt
    disease: DiseaseRef
    genes: Optional[list[str]] = None


class Mapping(_Model):
    status: Literal["exact", "broader", "narrower", "ambiguous", "none"]
    orpha: list[str] = Field(default_factory=list)
    mondo: list[str] = Field(default_factory=list)
    via: list[str]


class EpiRow(_Model):
    type: Literal["Point prevalence", "Prevalence at birth", "Lifetime Prevalence", "Annual incidence", "Case(s)", "Family(ies)"]
    klass: Literal[">1/1,000", "1-5/10,000", "6-9/10,000", "1-9/100,000", "1-9/1,000,000", "<1/1,000,000", "Not yet documented", "Unknown"] = Field(
        alias="class"
    )
    geography: str
    avg_per_100k: Optional[float] = None
    validated: Optional[bool] = None


class Band(_Model):
    low: float
    high: Optional[float]


class Epidemiology(_Model):
    status: ComponentStatus
    release: str
    rows: list[EpiRow]
    band_per_100k: Optional[Band]


class Literature(_Model):
    status: ComponentStatus
    n_pubmed_tiab: Optional[Count]
    n_open_targets: Optional[Count]
    discordant: Optional[bool]
    query: str


class TrialKey(_Model):
    kind: Literal["disease_terms", "gene_symbol"]
    query_area: Literal["condition", "all_fields"]
    query: str
    n_total: Count
    n_interventional: Count


class Trials(_Model):
    status: ComponentStatus
    by_key: list[TrialKey]
    union_n: Optional[Count]
    status_counts: Optional[dict[str, Count]] = None
    phase_counts: Optional[dict[str, Count]] = None
    lower_bound: Literal[True]
    existence_only: StrictBool
    nct_ids: Optional[list[NctId]] = None


class MatchCounts(_Model):
    M1: Count
    M2: Count
    M3: Count


class Snapshot(_Model):
    exported: str
    sha256: str


class DesignationPart(_Model):
    status: ComponentStatus
    n_designations: Optional[Count]
    n_with_approved_product: Optional[Count]
    match_level_counts: Optional[MatchCounts]
    snapshot: Optional[Snapshot] = None


class Designations(_Model):
    us: DesignationPart
    eu: DesignationPart


class TherapyRow(_Model):
    match_level: Literal["M1", "M2"]
    kind: Literal["approved_product_us", "approved_anywhere_open_targets", "label_text", "treatable_list"]
    source: str
    pointer: str
    source_level: Optional[str] = None
    scope_text: Optional[str] = None
    source_date: Optional[str] = None


class TherapyScope(_Model):
    sources: list[str]
    searched_on: Optional[IsoDate] = None


class TherapyTriage(_Model):
    status: Literal["THERAPY_FOUND", "NO_THERAPY_FOUND_IN_SCOPE", "NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "CONFLICT"]
    rows: list[TherapyRow]
    scope: TherapyScope
    manifestation_directed: Literal["NOT_ASSESSED"]


class MaturityInputs(_Model):
    orphanet_gene_association: Optional[bool]


class Rungs(_Model):
    pub: StrictBool
    trial: StrictBool
    designation: StrictBool
    therapy: StrictBool


class Maturity(_Model):
    inputs: MaturityInputs
    stratum: Literal["K0", "K1", "K2", "K3", "K4"]
    rule_id: Annotated[str, Field(pattern=r"^K[0-4]\.[a-z_]+$")]
    off_sequence: StrictBool
    floor_only: StrictBool
    rungs: Rungs


class StopRule(_Model):
    outcome: Literal["proceed", "proceed_with_context", "stop_for_review"]
    reasons: list[Literal["THERAPY_RECORDED", "MAPPING_NOT_EXACT", "AMBIGUOUS_MAPPING", "OUT_OF_DOMAIN"]]


class LandscapeOutput(_Model):
    """`S21Output.landscape` for one candidate. Cross-field rules S21-O-01 to S21-O-13 run on construction."""

    node: Literal["indication_landscape"]
    status: Literal["SUCCEEDED", "ABSTAINED"]
    as_of: IsoDate
    asof_mode: Literal["live", "replay"]
    candidate: CandidateEcho
    mapping: Mapping
    epidemiology: Optional[Epidemiology] = None
    literature: Optional[Literature] = None
    trials: Optional[Trials] = None
    designations: Optional[Designations] = None
    therapy_triage: Optional[TherapyTriage] = None
    maturity: Optional[Maturity] = None
    unmet_need_statement: Optional[str] = None
    stop_rule: StopRule
    coverage: list[CoverageRow]
    abstentions: list[S21Abstention]
    resources: list[Resource]
    outbound_queries: list[OutboundQuery]
    risk_ledger: RiskLedger
    handoff: Optional[dict[str, Any]] = None
    ruo: Literal["Research use only; not a treatment recommendation."]

    @model_validator(mode="after")
    def _rules(self) -> "LandscapeOutput":
        present = self.model_fields_set
        blocks = ("epidemiology", "literature", "trials", "designations", "therapy_triage", "maturity", "unmet_need_statement")
        if self.status == "ABSTAINED":
            if self.stop_rule.outcome != "stop_for_review" or not self.abstentions:
                raise ValueError("S21-O-01: " + RULES["S21-O-01"])
            if any(name in present for name in blocks):
                raise ValueError("S21-O-02: " + RULES["S21-O-02"])
            if self.mapping.status not in ("ambiguous", "none"):
                raise ValueError("S21-O-01: an abstained output has an ambiguous or absent mapping")
            return self
        if not all(name in present for name in blocks):
            raise ValueError("S21-O-03: " + RULES["S21-O-03"])
        triage, maturity = self.therapy_triage, self.maturity
        assert triage is not None and maturity is not None and self.trials is not None and self.designations is not None and self.epidemiology is not None
        if maturity.stratum == "K4" and triage.status != "THERAPY_FOUND":
            raise ValueError("S21-O-04: " + RULES["S21-O-04"])
        if triage.status == "THERAPY_FOUND":
            if self.stop_rule.outcome == "proceed":
                raise ValueError("S21-O-05: " + RULES["S21-O-05"])
            if not triage.rows:
                raise ValueError("S21-O-06: " + RULES["S21-O-06"])
        if triage.status == "NO_THERAPY_FOUND_IN_SCOPE" and (triage.rows or not triage.scope.sources or not triage.scope.searched_on):
            raise ValueError("S21-O-07: " + RULES["S21-O-07"])
        trials = self.trials
        if trials.existence_only and trials.status_counts is not None:
            raise ValueError("S21-O-08: " + RULES["S21-O-08"])
        for part in (self.designations.us, self.designations.eu):
            if part.status != "ASSESSED":
                if part.n_designations is not None or part.n_with_approved_product is not None or part.match_level_counts is not None:
                    raise ValueError("S21-O-09: " + RULES["S21-O-09"])
            elif part.match_level_counts is None or part.n_designations is None:
                raise ValueError("S21-O-09: an assessed designation part needs its counts")
            elif part.n_designations != part.match_level_counts.M1 + part.match_level_counts.M2 + part.match_level_counts.M3:
                raise ValueError("S21-O-10: " + RULES["S21-O-10"])
        self._check_trials(trials)
        if self.epidemiology.status != "ASSESSED" and (self.epidemiology.rows or self.epidemiology.band_per_100k is not None):
            raise ValueError("S21-O-13: " + RULES["S21-O-13"])
        # the literature status describes the PubMed count; an Open Targets count is a separate dated number and may stand beside an unavailable PubMed count
        if self.literature.status != "ASSESSED" and (self.literature.n_pubmed_tiab is not None or self.literature.discordant is not None):
            raise ValueError("S21-O-13: " + RULES["S21-O-13"])
        try:
            dated_numbers(self)
        except UndatedKnowledgeError as exc:
            raise ValueError("S21-O-12: " + str(exc)) from exc
        return self

    @staticmethod
    def _check_trials(trials: Trials) -> None:
        if trials.status != "ASSESSED":
            if trials.union_n is not None or trials.status_counts is not None:
                raise ValueError("S21-O-13: " + RULES["S21-O-13"])
            return
        if trials.union_n is None:
            raise ValueError("S21-O-11: an assessed trial block needs a union count")
        totals = [key.n_total for key in trials.by_key]
        if any(key.n_interventional > key.n_total for key in trials.by_key):
            raise ValueError("S21-O-11: " + RULES["S21-O-11"])
        if totals and not (max(totals) <= trials.union_n <= sum(totals)):
            raise ValueError("S21-O-11: " + RULES["S21-O-11"])
        if trials.status_counts is not None and sum(trials.status_counts.values()) != trials.union_n:
            raise ValueError("S21-O-11: " + RULES["S21-O-11"])


# ================================================ node 2 output ================================================================================
class CountSource(_Model):
    name: str
    retrieved_utc: IsoUtc


class PopulationCounts(_Model):
    status: ComponentStatus
    unit: Literal["independent_reported_observations"]
    lower_bound: Literal[True]
    n_variant_observations: Optional[Count]
    n_group_variants: Optional[Count]
    sources: list[CountSource]


class Frame(_Model):
    label: Literal["individualized", "cluster", "broader", "not_assessable"]
    rule_id: Annotated[str, Field(pattern=r"^F[0-3]\.[a-z_]+$")]
    basis: Literal["observed_count", "absence_in_scope", "no_count"]


class Hint(_Model):
    code: Literal["HAPLOSPECIFIC_MAY_WIDEN_POOL"]
    refs: list[str]


class TargetEcho(_Model):
    gene: str
    disease: str


class PopulationOutput(_Model):
    """`S21Output.population` for one target. Node 2 never abstains: a count that cannot be made gives `not_assessable` (spec section 5)."""

    node: Literal["addressable_population"]
    status: Literal["SUCCEEDED"]
    as_of: IsoDate
    target: TargetEcho
    group_definition: Optional[Literal["variant", "mechanism_group"]]
    counts: PopulationCounts
    frame: Frame
    hints: Optional[list[Hint]] = None
    message: str
    coverage: list[CoverageRow]
    abstentions: list[S21Abstention]
    resources: list[Resource]
    outbound_queries: list[OutboundQuery]
    risk_ledger: RiskLedger
    ruo: Literal["Research use only; not a treatment recommendation."]

    @model_validator(mode="after")
    def _rules(self) -> "PopulationOutput":
        if self.group_definition is None and self.frame.label != "not_assessable":
            raise ValueError("S21-P-02: " + RULES["S21-P-02"])
        if self.frame.label == "individualized":
            if self.group_definition == "variant" and (self.counts.n_variant_observations is None or self.counts.n_variant_observations > 2):
                raise ValueError("S21-P-01: " + RULES["S21-P-01"])
            if self.group_definition == "mechanism_group" and (self.counts.n_group_variants is None or self.counts.n_group_variants > 2):
                raise ValueError("S21-P-01: " + RULES["S21-P-01"])
        if bool(self.hints) != (self.group_definition == "variant"):
            raise ValueError("S21-P-03: " + RULES["S21-P-03"])
        if self.counts.status != "ASSESSED":
            if self.counts.n_variant_observations is not None or self.counts.n_group_variants is not None or self.frame.label != "not_assessable":
                raise ValueError("S21-P-05: " + RULES["S21-P-05"])
        try:
            dated_numbers(self)
        except UndatedKnowledgeError as exc:
            raise ValueError("S21-P-04: " + str(exc)) from exc
        return self

    @field_validator("hints")
    @classmethod
    def _hints_have_refs(cls, hints: Optional[list[Hint]]) -> Optional[list[Hint]]:
        if hints is not None and not hints:
            raise ValueError("an empty hint list is written as no hint field")
        return hints
