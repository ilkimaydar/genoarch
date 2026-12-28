"""Typed models of the SB10 output contract for 12b, 14a and 12a (SB10-01; SB10 section 2).

Every model is immutable and rejects unknown fields. No model has a field for a dose, a regimen, a route, a frequency, a duration, a schedule, a structure
string, a sequence, a score, a probability, a rank, an eligibility or a recommendation, or for any toxicity endpoint (SB10 section 2). The closed
vocabularies are written out as `Literal` types here; a test compares each of them with `vocab.py`, so the two cannot drift apart.

Shape and closed enums are enforced by the models; the cross-field rules of gate G08 (fewer-than-three statement, nothing listed after an abstention, basis
agrees with direction, no prediction above a label) are in `guard.validate_output`, which is the one place that holds them.

`default_assumed` is the only field not in SB10 section 2: the R13 brief asks every output built under a recommended default to say so with the decision id.
"""

from typing import Any, ClassVar, Dict, List, Literal, Optional, Tuple

from genoarch_compounds.models import Frozen
from pydantic import ConfigDict, Field, model_serializer

_ID = r"^[A-Za-z0-9][A-Za-z0-9_.:/#-]{0,127}$"
_COMPOUND_ID = r"^(CHEMBL[0-9]+|SYN-[A-Z0-9][A-Z0-9-]{0,30})$"
_DATE = r"^\d{4}-\d{2}-\d{2}$"
LicenceLetter = Literal["A", "B", "C", "D"]
ResolveKind = Literal[
    "published_report",
    "published_measurement",
    "label_statement",
    "user_assay_table",
    "human_review_of_records",
    "source_enabled",
    "audit_pass",
    "disease_term",
]


class Model(Frozen):
    """Frozen model whose optional keys are left out of the dump when they are None (the contract writes an absent key, not a null, for these)."""

    OMIT_WHEN_NONE: ClassVar[Tuple[str, ...]] = ()
    # hide_input_in_errors: the printed error (str, repr) names the field and the rule and never repeats the failing value;
    # errors() and json() keep it (VER16-01, VER16-02, VER16-10, VER33C-006)
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True, hide_input_in_errors=True)

    @model_serializer(mode="wrap")
    def _omit_none(self, handler: Any) -> Dict[str, Any]:
        data = handler(self)
        for name in self.OMIT_WHEN_NONE:
            if name in data and data[name] is None:
                del data[name]
        return data


# --- common parts (SB10 section 2 Common) ------------------------------------------------------------------------------------------------------------
class Resource(Model):
    """A pinned source: name, version, retrieval date and licence class (SB10 `Common.resources`)."""

    name: str = Field(pattern=_ID)
    version: str = Field(pattern=_ID)
    retrieved: str = Field(pattern=_DATE)
    licence_class: LicenceLetter


class AsOf(Model):
    """The knowledge date handling of a run: none, exact, approximate or refused."""

    OMIT_WHEN_NONE = ("date",)
    mode: Literal["none", "exact", "approximate", "refused"]
    date: Optional[str] = Field(default=None, pattern=_DATE)


class RiskLedger(Model):
    """No row spends risk: guarantee none, alpha_spent null (SB10 section 5)."""

    stage: Literal["compound_profile", "compound_exposure"]
    guarantee: Literal["none"] = "none"
    alpha_spent: None = None


class ResolveAction(Model):
    """One `resolves_with` item of the S12 shape: an action from the closed list of eight kinds."""

    action: ResolveKind


class Abstention12(Model):
    """The S12 abstention shape (SB10 section 2): code, scope, message, resolves_with with actions."""

    code: Literal["NO_MEASURED_PROFILE", "NOT_ASSESSED_LICENCE", "ADMET_OUT_OF_DOMAIN", "ADMET_ENDPOINT_NOT_AUDITED"]
    scope: Literal["target", "compound", "structure"]
    message: str
    resolves_with: List[ResolveAction] = Field(min_length=1)


class CompoundKey(Model):
    """A compound by its ChEMBL parent id (SB10 section 2). A synthetic id (SYN-...) is accepted for the examples only; production refuses it at admission."""

    parent_chembl: str = Field(pattern=_COMPOUND_ID)


class Assumption(Model):
    """A decision built under the spec's recommended default (brief item 9): decision id, the label and the assumed value."""

    decision_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{1,30}$")
    label: Literal["DEFAULT_ASSUMED"] = "DEFAULT_ASSUMED"
    assumed: str


class Statement(Model):
    """The fixed statement for one or two listed rows (SB10 section 5)."""

    code: Literal["FEWER_THAN_THREE"]
    text: str


# --- 12b ------------------------------------------------------------------------------------------------------------------------------------------------
class Censored(Model):
    """A `>` or `<` row: kept with its relation and value, never read as inactive (SB10 section 4)."""

    relation: Literal[">", "<"]
    value_nM: float = Field(gt=0)
    doc_key: str


class ByType(Model):
    """Per standard type: documents, median of per-document medians, MAD, formats, earliest year and censored rows (SB10 section 2)."""

    type: Literal["Ki", "Kd", "IC50", "EC50"]
    n_independent_documents: int = Field(ge=0)
    median_pchembl: Optional[float] = None
    mad: Optional[float] = None
    formats: List[str]
    earliest_year: int = Field(ge=1900, le=2200)
    censored: List[Censored]


class PairedGap(Model):
    """A pair of values from one document, one standard type and one assay format, for the index target and another target (SB10 section 4)."""

    type: Literal["Ki", "Kd", "IC50", "EC50"]
    doc_key: str
    format: str
    index_pchembl: float
    this_pchembl: float
    diff: float


class EvidenceRow(Model):
    """One kept row: ChEMBL source, row ref, document key, year, class C (share-alike) and the release pin."""

    source: Literal["chembl"]
    ref: str
    doc_key: str
    year: int
    licence_class: Literal["C"]
    pin: str = Field(pattern=_ID)


class IndexTarget(Model):
    """The index target of the profile (the gene S09 and S11 worked on) and its own values."""

    uniprot: str = Field(pattern=_ID)
    symbol: str
    by_type: List[ByType]


class ExcludedCounts(Model):
    """Counts of rows left out, by kind. Counts only: no excluded row is shown (SB10 section 4)."""

    after_cutoff: int = Field(ge=0)
    non_human: int = Field(ge=0)
    non_single_protein: int = Field(ge=0)
    cell_or_unchecked: int = Field(ge=0)
    validity_flagged: int = Field(ge=0)
    duplicate_rows: int = Field(ge=0)


class TargetProfile(Model):
    """Another target a compound was measured against. The status never reads `inactive` (SB10 section 4)."""

    uniprot: str = Field(pattern=_ID)
    symbol: str
    chembl_targets: List[str]
    status: Literal["MEASURED", "TESTED_WEAKER_THAN", "VARIANT_ONLY", "NOT_MEASURED_IN_SOURCES"]
    by_type: List[ByType]
    paired_gaps: List[PairedGap]
    flags: List[Literal["variant_assay_only", "variant_rows_not_counted", "safety_panel_row"]]
    evidence: List[EvidenceRow]


class ProfileCompound(Model):
    """One compound of a 12b profile: its index-target values, the counts of excluded rows, the other targets and its abstentions."""

    compound: CompoundKey
    index_target: IndexTarget
    excluded: ExcludedCounts
    targets: List[TargetProfile]
    abstentions: List[Abstention12]


class Out12b(Model):
    """12b selectivity and off-target profile (SB10 section 2 Out12b)."""

    stage: Literal["compound_profile"]
    verdict: Literal["profiled", "abstained"]
    notice: str
    asof: AsOf
    abstentions: List[Abstention12]
    resources: List[Resource]
    risk_ledger: RiskLedger
    lane: Literal["share_alike_panel", "OFF_LICENCE"]
    compounds: List[ProfileCompound]
    default_assumed: List[Assumption] = Field(default_factory=list)


# --- 14a and 12a ----------------------------------------------------------------------------------------------------------------------------------------
class Tissue(Model):
    """The tissue of the view; brain only in v1 (SB10 section 4)."""

    id: str = Field(pattern=_ID)
    label: str
    supported: bool


class LabelStatement(Model):
    """One label statement with its class, species basis, the label set id, section, character offset and effective time. Text is linked, never copied."""

    class_: Literal["csf_level_stated", "crosses_stated", "limited_penetration_stated"] = Field(alias="class")
    species: Literal["human", "animal", "unstated"]
    set_id: str = Field(pattern=_ID)
    section: Literal["pharmacokinetics", "clinical_pharmacology"]
    offset: List[int] = Field(min_length=2, max_length=2)
    effective_time: str = Field(pattern=_DATE)


class LabelBlock(Model):
    """What the label rung read: how many labels, whether they disagree, and the statements."""

    n_labels: int = Field(ge=0)
    conflict: bool
    statements: List[LabelStatement]


class MeasuredBlock(Model):
    """A measured exposure row class from the pinned assay-class list: the class, how many documents and their keys. No cut-off is adopted (SB10 section 4)."""

    assay_class: str
    n_documents: int = Field(ge=1)
    doc_keys: List[str]


class Calculated(Model):
    """Calculated properties, labelled calculated, no composite (SB10 section 2)."""

    kind: Literal["calculated"] = "calculated"
    mw: float
    alogp: float
    psa: float
    hba: int
    hbd: int
    rtb: int
    ro5_violations: int


class ModelPin(Model):
    """The prediction model that was served: name, version and pin."""

    name: str
    version: str
    pin: str


class Domain(Model):
    """The applicability check of a prediction: the largest similarity to the training compounds, its band and whether the band is served."""

    max_sim: float = Field(ge=0.0, le=1.0)
    band: str
    served: bool


class AuditRef(Model):
    """The audit that allowed the prediction to be shown."""

    status: Literal["passed"]
    pin: str


class Predicted(Model):
    """A predicted brain-barrier class: a class, never a probability (SB10 section 2 and 5)."""

    endpoint: Literal["bbb"]
    class_: Literal["BBB+", "BBB-"] = Field(alias="class")
    kind: Literal["predicted"] = "predicted"
    model: ModelPin
    domain: Domain
    audit: AuditRef


class Exposure(Model):
    """The exposure block of 14a: the tissue, the basis (which source kind speaks), the direction and the blocks that were read."""

    OMIT_WHEN_NONE = ("label", "measured", "calculated", "predicted")
    tissue: str
    basis: Literal["label", "measured", "predicted_only", "calculated_only", "none"]
    direction: Literal["reach_stated", "limited_stated", "mixed_stated", "measured_unclassified", "predicted_reach", "predicted_limited", "not_stated"]
    label: Optional[LabelBlock] = None
    measured: Optional[List[MeasuredBlock]] = None
    calculated: Optional[Calculated] = None
    predicted: Optional[Predicted] = None


class Coverage(Model):
    """One typed coverage row: a source and a status; a gap row carries the fixed gap sentence (SB10 section 5)."""

    OMIT_WHEN_NONE = ("reason", "message")
    source: Literal["label_pk", "measured_exposure", "calculated_properties", "predicted_bbb"]
    status: Literal["ASSESSED", "NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "CONFLICT", "NOT_APPLICABLE"]
    reason: Optional[str] = None
    message: Optional[str] = None


class CompoundExposure(Model):
    """One compound of 14a: no flag (14a adds none) and no abstention key, only an exposure block and coverage rows."""

    compound: CompoundKey
    status: Literal["COMPLETED"]
    flags: List[str]
    exposure: Exposure
    coverage: List[Coverage]


class Out14a(Model):
    """14a brain exposure evidence by source (SB10 section 2 Out14a). There is no abstention key."""

    OMIT_WHEN_NONE = ("statement",)
    stage: Literal["compound_exposure"]
    view: Literal["14a"]
    status: Literal["COMPLETED"]
    notice: str
    asof: AsOf
    resources: List[Resource]
    risk_ledger: RiskLedger
    tissue: Tissue
    statement: Optional[Statement] = None
    compounds: List[CompoundExposure]
    default_assumed: List[Assumption] = Field(default_factory=list)


class Endpoint(Model):
    """A prediction endpoint and its audit status. The only id is bbb: no toxicity id exists (G13)."""

    id: Literal["bbb"]
    status: Literal["audited_served", "audit_failed", "not_audited"]


class Compound12a(Model):
    """One compound of 12a: calculated properties, served predictions (usually none or one) and the compound's own abstentions."""

    OMIT_WHEN_NONE = ("calculated",)
    compound: CompoundKey
    calculated: Optional[Calculated] = None
    predicted: List[Predicted]
    abstentions: List[Abstention12]


class Out12a(Model):
    """12a absorption and distribution flags without toxicity (SB10 section 2 Out12a)."""

    OMIT_WHEN_NONE = ("statement",)
    stage: Literal["compound_exposure"]
    view: Literal["12a"]
    verdict: Literal["completed", "abstained"]
    notice: str
    asof: AsOf
    abstentions: List[Abstention12]
    resources: List[Resource]
    risk_ledger: RiskLedger
    endpoints: List[Endpoint]
    statement: Optional[Statement] = None
    compounds: List[Compound12a]
    default_assumed: List[Assumption] = Field(default_factory=list)


VIEW_MODELS = {"12b": Out12b, "14a": Out14a, "12a": Out12a}


def dump(model: Model) -> Dict[str, Any]:
    """The JSON-ready dictionary of an output (aliases applied, optional keys left out when absent)."""
    return model.model_dump(mode="json", by_alias=True)
