"""Record models for S11: inputs (S09 hand-off shim, rows of measured actives, mechanism rows, Drugs@FDA records, display-only repurposing rows)
and the S11Output contract of S11 section 2.

Every model is immutable and rejects unknown fields. Rows carry documents, years, source version (`pin`) and licence class, as S11 section 1 asks.
No model has a field for a dose, a structure string, a score of a treatment or a recommendation (see scope.py for the scan of every emitted key).

Integration shims (mark in the README): `S09Output` and its parts are a local input model written from S09 section 2, because no package for Step 9
exists yet. `ChemblTargetRecord`, `MechanismRow`, `DrugsFdaRecord` and `ActivityRow` are local input models for the clients that are not built here (a live
service is out of scope); their field names follow the worked example of S11 section 2 and the live field names the spec quotes, and each name that the
spec does not give is marked UNVERIFIED.
"""

import re
from datetime import date
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import vocab

_ID = r"^[A-Za-z0-9][A-Za-z0-9_.:/#-]{0,127}$"
_COMPOUND_ID = r"^(CHEMBL[0-9]+|SYN-[A-Z0-9][A-Z0-9-]{0,30})$"  # a ChEMBL parent id or a plainly synthetic id (S11 worked example uses SYN-A)
_INCHIKEY = re.compile(r"^[A-Z]{14}-[A-Z]{10}-[A-Z]$")
_UNIPROT = re.compile(r"^[A-Z][A-Z0-9]{5,9}$")  # shape only; the accession grammar itself was not read (UNVERIFIED)
_DISEASE = re.compile(r"^(MONDO|ORPHA|EFO):[A-Za-z0-9_]+$")  # S11 section 2: disease id is MONDO, ORPHA or EFO


class Frozen(BaseModel):
    """Base: immutable, no unknown fields, no echo of rejected input in the printed error beyond pydantic's own location and reason."""

    # hide_input_in_errors: the printed error (str, repr) names the field and the rule and never repeats the failing value;
    # errors() and json() keep it (VER16-10, VER33C-006)
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=False, hide_input_in_errors=True)


def check_date(value: Optional[str]) -> Optional[str]:
    """A calendar date written YYYY-MM-DD, or None."""
    if value is None:
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("date must be written YYYY-MM-DD")
    date.fromisoformat(value)
    return value


# ----------------------------------------------------------------------------------------------------------------------------------------------------
# Inputs
# ----------------------------------------------------------------------------------------------------------------------------------------------------
class GeneRef(Frozen):
    """S11 section 2 `gene:{ensembl, symbol?, uniprot?}`."""

    ensembl: str = Field(pattern=_ID)
    symbol: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
    uniprot: Optional[str] = None

    @field_validator("uniprot")
    @classmethod
    def _uniprot_shape(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not _UNIPROT.match(value):
            raise ValueError("uniprot accession has an unexpected shape")
        return value


class DiseaseRef(Frozen):
    """S11 section 2 `disease:{id: MONDO|ORPHA|EFO}`."""

    id: str

    @field_validator("id")
    @classmethod
    def _shape(cls, value: str) -> str:
        if not _DISEASE.match(value):
            raise ValueError("disease id must start with MONDO:, ORPHA: or EFO:")
        return value


class S09View(Frozen):
    """Base of the views of a Step 9 object: the same as `Frozen`, but unknown fields are ignored, not refused.

    S09 emits more than S11 reads (audit, conditional, facts, not_applicable, not_offered, mechanism, panels ...), so a view that forbade them refused
    every real S09 output (VER16-08). Only the parts S11 reads are kept, and their own rules (closed words, direction agreement) still apply.
    """

    model_config = ConfigDict(frozen=True, extra="ignore", str_strip_whitespace=False, hide_input_in_errors=True)


class S09Modalities(S09View):
    """The part of S09's `modalities` block that S11 reads (S11 M3)."""

    supported: List[str] = Field(default_factory=list)
    blocked: List[str] = Field(default_factory=list)


class S09HandoffS11(S09View):
    """S09 `handoff.s11` (S09 section 2): `mode`, `direction`, `blocked_rows`."""

    mode: Literal["direction_conditioned", "none"]
    direction: Optional[Literal["increase", "decrease", "undetermined"]] = None
    blocked_rows: List[str] = Field(default_factory=list)


class S09Handoff(S09View):
    """S09 `handoff` (S09 section 2); only the part for Step 11 is read."""
    s11: S09HandoffS11


class S09Output(S09View):
    """INTEGRATION SHIM for Step 9 (no package exists): the fields of S09Output that S11 reads, written from S09 section 2.

    S11 requires `direction` and `handoff.s11`; an S09 abstention (`decision: abstain`) SKIPs S11 with `upstream_abstained` (S11 section 2).
    """

    decision: Literal["proceed", "proceed_with_flags", "no_modality_fit", "abstain"]
    direction: Literal["increase", "decrease", "undetermined"]
    modalities: S09Modalities = Field(default_factory=S09Modalities)
    handoff: S09Handoff

    @model_validator(mode="after")
    def _rules(self) -> "S09Output":
        if self.decision != "abstain" and self.handoff.s11.mode == "direction_conditioned" and self.handoff.s11.direction != self.direction:
            raise ValueError("S09 hand-off direction differs from the S09 direction")
        return self


class SignatureIn(Frozen):
    """S11 section 2 `signature?:{up, down, tissue, n_case, n_control, source}`. S07 has no such hand-off yet (spec), so this is an input shim."""

    up: List[str]
    down: List[str]
    tissue: str = Field(pattern=_ID)
    n_case: int = Field(ge=0)
    n_control: int = Field(ge=0)
    source: Literal["S07", "user"]


class S11Params(Frozen):
    """S11 section 2 `params`, with the spec's defaults."""

    share_alike_panel: bool = False
    pubchem: bool = False
    graph_lane: bool = False
    signature_lane: bool = False
    theta: float = Field(default=vocab.THETA_DEFAULT, ge=0.0, le=14.0)
    human_only: bool = False


class S11Target(Frozen):
    """S11 section 2 `targets[]`: one gene, one disease, the Step 9 assessment and an optional signature."""
    gene: GeneRef
    disease: DiseaseRef
    target_assessment: S09Output
    signature: Optional[SignatureIn] = None


class S11Input(Frozen):
    """S11 section 2 `S11Input`. `alpha` comes from the L1 cascade; it is recorded, not spent, because no calibrated floor exists in this build."""

    case_id: str = Field(pattern=_ID)
    as_of: Optional[str] = None
    alpha: float = Field(gt=0.0, lt=1.0)
    params: S11Params = Field(default_factory=S11Params)
    targets: List[S11Target] = Field(min_length=1)

    @field_validator("as_of")
    @classmethod
    def _asof(cls, value: Optional[str]) -> Optional[str]:
        return check_date(value)


class ChemblTargetRecord(Frozen):
    """Input to the M0 resolver: one ChEMBL target with the UniProt accessions of its components.

    `target_type` is the local normalisation of ChEMBL's target type; the exact ChEMBL strings were not read in this session (UNVERIFIED).
    """

    target_chembl_id: str = Field(pattern=r"^(CHEMBL[0-9]+|SYN-[A-Z0-9-]+)$")
    target_type: Literal["single_protein", "protein_family", "protein_complex", "other"]
    component_accessions: List[str]
    organism: Optional[str] = None


class DocumentRef(Frozen):
    """The identifiers a row can carry for its document. S11 M1: the key is the DOI, else the PMID, else the ChEMBL document or the assay id (AID)."""

    doi: Optional[str] = Field(default=None, pattern=r"^10\.[0-9]{4,9}/\S+$")
    pmid: Optional[str] = Field(default=None, pattern=r"^[0-9]{1,9}$")
    chembl_document: Optional[str] = Field(default=None, pattern=r"^(CHEMBL[0-9]+|SYN-[A-Z0-9-]+)$")
    aid: Optional[str] = Field(default=None, pattern=r"^[0-9]{1,12}$")

    @model_validator(mode="after")
    def _one_identifier(self) -> "DocumentRef":
        if not (self.doi or self.pmid or self.chembl_document or self.aid):
            raise ValueError("a document needs at least one identifier")
        return self


class ActivityRow(Frozen):
    """One measured-activity record. Field names follow the worked example of S11 section 2 (`s11_fixture.synthetic.json`): `source`, `compound`,
    `document`, `year`, `standard_type`, `relation`, `pchembl`, `assay`, `licence_class`, `provenance`, plus the live ChEMBL field meanings that the
    spec quotes (`data_validity_comment` as `validity_flag`, `assay_variant_mutation` as `variant`, `potential_duplicate`, `bao_format`).
    """

    ref: str = Field(pattern=_ID)  # the row's own id within its source (S11 section 2 `evidence[].ref`)
    source: Literal["chembl", "bindingdb", "pubchem"]
    compound: str = Field(pattern=_COMPOUND_ID)  # the ChEMBL parent after salt normalisation (S11 M2)
    document: DocumentRef
    year: int = Field(ge=1900, le=2200)
    standard_type: Literal["Ki", "Kd", "IC50", "EC50"]
    relation: Literal["=", ">", "<", ">=", "<=", "~"]
    pchembl: Optional[float] = Field(default=None, ge=0.0, le=14.0)
    assay: str = Field(pattern=_ID)
    bao_format: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9_ -]{1,64}$")  # S11 section 7: a calibration feature
    licence_class: Literal["A", "B", "C", "D"]
    provenance: Optional[Literal["curated", "chembl_derived", "pubchem_derived"]] = None  # BindingDB rows only (S11 section 3)
    validity_flag: Optional[str] = None
    variant: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9_.*>-]{1,32}$")
    potential_duplicate: bool = False
    organism: Optional[str] = Field(default=None, pattern=r"^[A-Za-z][A-Za-z .-]{1,63}$")  # UNVERIFIED field name; None means not stated
    pin: str = Field(pattern=_ID)

    @model_validator(mode="after")
    def _rules(self) -> "ActivityRow":
        # a "=" row without a pChEMBL value is a record that cannot be used; it is kept and later excluded as not_a_measurement, not rejected
        if self.provenance is not None and self.source != "bindingdb":
            raise ValueError("provenance is a BindingDB field")
        return self


class MechanismRow(Frozen):
    """One ChEMBL mechanism row (S11 M2): `action_type`, `direct_interaction`, `max_phase`, `mechanism_refs`.

    `mechanism_refs` holds PubMed or PMC identifiers; a row with none is flagged weak (S11 M2). `trial_ids` are opaque pointers (never resolved).
    """

    compound: str = Field(pattern=_COMPOUND_ID)
    action_type: Optional[str] = Field(default=None, pattern=r"^[A-Z][A-Z -]{1,40}$")
    direct_interaction: Optional[bool] = None
    max_phase: Optional[int] = Field(default=None, ge=0, le=4)
    mechanism_refs: List[str] = Field(default_factory=list)
    trial_ids: List[str] = Field(default_factory=list)
    open_targets_stage: Optional[str] = Field(default=None, pattern=r"^[A-Z_]{2,40}$")  # a cross-check only; never read as US status (S11 M2)
    licence_class: Literal["A", "B", "C", "D"] = "C"  # ChEMBL mechanism rows are CC BY-SA 3.0, class C (S11 section 3)
    pin: str = Field(pattern=_ID)

    @field_validator("mechanism_refs")
    @classmethod
    def _refs(cls, value: List[str]) -> List[str]:
        # a PubMed id, a PMC id, or another labelled reference such as a label id (S11 section 7: a live KIT row cites DailyMed only)
        for ref in value:
            if not re.fullmatch(r"(PMID:[0-9]{1,9}|PMC[0-9]{1,9}|[A-Z]{3,12}:[A-Za-z0-9._-]{1,40})", ref):
                raise ValueError("mechanism reference has an unexpected shape")
        return value

    @field_validator("trial_ids")
    @classmethod
    def _trial_ids(cls, value: List[str]) -> List[str]:
        # opaque pointers for Step 15; never resolved here (S11 section 1)
        for trial in value:
            if not re.fullmatch(r"(NCT[0-9]{8}|SYN-NCT-[0-9]{4})", trial):
                raise ValueError("trial id has an unexpected shape")
        return value


class DrugsFdaRecord(Frozen):
    """The Drugs@FDA facts S11 M2 keeps: the application, the first ORIG approval with status AP, and the marketing status."""

    compound: str = Field(pattern=_COMPOUND_ID)
    application: str = Field(pattern=r"^(NDA|BLA|ANDA)[0-9]{6}$")
    first_approval: str
    marketing_status: Optional[str] = Field(default=None, pattern=r"^[A-Za-z ]{2,40}$")
    licence_class: Literal["A", "B", "C", "D"] = "A"  # Drugs@FDA is CC0, class A (S11 section 3)
    pin: str = Field(pattern=_ID)

    @field_validator("first_approval")
    @classmethod
    def _date(cls, value: str) -> str:
        return check_date(value) or value


class PathPath(Frozen):
    """M4: a signed pathway path of at most two hops from the target to a protein with an approved drug. Display only, unscored (S11 M4)."""

    to_protein: str = Field(pattern=_ID)
    hops: int = Field(ge=1, le=2)
    sign_agreement: Literal["agrees", "disagrees", "unsigned"]
    compound: str = Field(pattern=_COMPOUND_ID)
    licence_class: Literal["A", "B", "C", "D"] = "A"  # Reactome (S11 section 3: class A; the class is taken from the row, not assumed)
    pin: str = Field(pattern=_ID)


class ImportedPrediction(Frozen):
    """M5: an imported knowledge-graph prediction (TxGNN style). Imported, not run: no probability field exists (S11 M5), only the KG cutoff stamp."""

    compound: str = Field(pattern=_COMPOUND_ID)
    kg_cutoff: str
    source_ref: str = Field(pattern=_ID)
    licence_class: Literal["A", "B", "C", "D"] = "D"  # PrimeKG licence chain unread: class D, off by default (S11 section 3)
    pin: str = Field(pattern=_ID)

    @field_validator("kg_cutoff")
    @classmethod
    def _date(cls, value: str) -> str:
        return check_date(value) or value


class SignatureHit(Frozen):
    """M5 signature lane: a compound whose signature reverses the case signature. Display only, with a permutation null (S11 M5, Lim21)."""

    compound: str = Field(pattern=_COMPOUND_ID)
    permutation_null_exceeded: bool
    licence_class: Literal["A", "B", "C", "D"] = "D"  # CLUE terms unread: class D, off by default (S11 section 3)
    pin: str = Field(pattern=_ID)


class LaneInputs(Frozen):
    """Everything the offline engine reads for one target. A live client (not built) would fill this; a lane that could not be read is passed in
    `lane_errors` and is never read as absence (S11 section 5)."""

    activity_rows: List[ActivityRow] = Field(default_factory=list)
    mechanisms: List[MechanismRow] = Field(default_factory=list)
    drugs_fda: List[DrugsFdaRecord] = Field(default_factory=list)
    pathway_paths: List[PathPath] = Field(default_factory=list)
    predictions: List[ImportedPrediction] = Field(default_factory=list)
    signature_hits: List[SignatureHit] = Field(default_factory=list)
    lane_errors: List[Literal["open", "share_alike", "graph", "signature"]] = Field(default_factory=list)
    resources: List["ResourcePin"] = Field(default_factory=list)


# ----------------------------------------------------------------------------------------------------------------------------------------------------
# Outputs (S11 section 2)
# ----------------------------------------------------------------------------------------------------------------------------------------------------
class ResourcePin(Frozen):
    """S11 section 2 `resources:[{name, version, released, endpoint, retrieved_utc, licence_class}]`."""

    name: str = Field(pattern=_ID)
    version: str = Field(pattern=_ID)
    released: Optional[str] = None
    endpoint: str = Field(pattern=r"^[A-Za-z0-9_.:/#-]{1,160}$")
    retrieved_utc: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}:\d{2}Z)?$")
    licence_class: Literal["A", "B", "C", "D"]

    @field_validator("released")
    @classmethod
    def _released(cls, value: Optional[str]) -> Optional[str]:
        return check_date(value)


LaneInputs.model_rebuild()


class CompoundRef(Frozen):
    """S11 section 2 `compound`: the ChEMBL parent id with an optional display name. No structure field exists."""
    parent_chembl: str = Field(pattern=_COMPOUND_ID)
    inchikey: Optional[str] = None
    name: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$")

    @field_validator("inchikey")
    @classmethod
    def _shape(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not _INCHIKEY.match(value):
            raise ValueError("inchikey has an unexpected shape")
        return value


class UsStatus(Frozen):
    """S11 `maturity.us`. Status comes only from Drugs@FDA, never from an Open Targets stage; under an as-of date the marketing status is
    `status_not_asof` because the history cannot be rebuilt (S11 section 6)."""

    application: str
    first_approval: str
    status: str


class Maturity(Frozen):
    """S11 section 2 `maturity`: the highest clinical phase of the mechanism row and the US status from Drugs@FDA."""
    max_phase: Optional[int] = Field(default=None, ge=0, le=4)
    us: Optional[UsStatus] = None


class Evidence(Frozen):
    """S11 section 2 `evidence:[{source, ref, doc_key, year, licence_class, pin}]`."""

    source: Literal["chembl", "bindingdb", "pubchem", "open_targets", "drugs_fda", "reactome", "txgnn", "signature"]
    ref: str
    doc_key: Optional[str] = None
    year: Optional[int] = None
    licence_class: Literal["A", "B", "C", "D"]
    pin: str


class Activity(Frozen):
    """S11 section 2 `activity`. `p_repro` is null in this build (the calibration of S11 B10 needs ChEMBL release archives). `p_noise` is the noise-floor
    baseline of S11 section 5, a stand-in that is not calibrated and not a probability of benefit."""

    n_independent_documents: int = Field(ge=1)
    median_pchembl: float
    mad: Optional[float] = None
    formats: List[str] = Field(default_factory=list)
    earliest_year: int
    flags: List[str] = Field(default_factory=list)
    p_repro: Optional[float] = None
    p_noise: Optional[float] = None


class CompoundRow(Frozen):
    """A listed compound. `tier` is a category, not a score (S11 section 2). A row in `below_floor` has no tier."""

    compound: CompoundRef
    tier: Optional[Literal["T1", "T2", "T3", "T5"]] = None
    direction_match: Literal["compatible", "opposed", "unknown"]
    action_type: Optional[str] = None
    maturity: Maturity = Field(default_factory=Maturity)
    activity: Optional[Activity] = None
    # S11 M2 weak-mechanism flag; the field's place in the row is UNVERIFIED (spec names the flag only)
    mechanism_flags: List[str] = Field(default_factory=list)
    evidence: List[Evidence] = Field(default_factory=list)


class ContextRow(Frozen):
    """T4 context: a mechanism-annotated drug without passing potency. Unranked, listed without potency, not a suggestion (S11 section 5 message)."""

    compound: CompoundRef
    tier: Literal["T4", "T5"] = "T4"
    direction_match: Literal["compatible", "opposed", "unknown"]
    action_type: Optional[str] = None
    maturity: Maturity = Field(default_factory=Maturity)
    flags: List[str] = Field(default_factory=list)
    evidence: List[Evidence] = Field(default_factory=list)


class Excluded(Frozen):
    """A record that was left out of the list, with its reason from the closed list `vocab.EXCLUSION_REASONS`."""
    ref: Optional[str] = None
    compound: Optional[str] = None
    why: str


class NegativeEvidence(Frozen):
    """S11 section 2 `negative_evidence:[{claim, status, scope:{resources[]}, as_of}]`, with S09's status vocabulary."""

    claim: str = Field(pattern=r"^[a-z][a-z0-9_]{2,63}$")
    status: Literal["CONFIRMED_ABSENT", "PRESENT", "NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "CONFLICT"]
    resources: List[str]
    as_of: Optional[str] = None


class S11Abstention(Frozen):
    """S11 section 2 `abstentions:[{reason, detail_code, message, resolves_with[]}]`."""

    reason: str
    detail_code: str
    message: str
    resolves_with: List[str]

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        if value not in vocab.A10_REASONS:
            raise ValueError("reason is not in the A10 list")
        return value


class RunFlags(Frozen):
    """Run-level flags of an S11 result."""
    licence_taint: bool = False
    asof_exactness: Literal["none", "exact", "approximate", "refused"] = "none"


class RiskLedger(Frozen):
    """S11 section 2 `risk_ledger`. No calibration is built here, so `guarantee` is `none`, `alpha_spent` is null and no list floor lambda exists."""

    stage: Literal["S11"] = "S11"
    guarantee: Literal["stratum", "none"] = "none"
    stratum: Optional[str] = None
    n_cal: int = Field(default=0, ge=0)
    lambda_hat: Optional[float] = None
    alpha_spent: Optional[float] = None


class HandoffS12(Frozen):
    """S12 splits by document or assay (S11 section 1): `rows_ref` holds document keys, then assay ids. `scaffold_keys` stays empty: it needs
    structures, which this package never holds."""

    rows_ref: List[str] = Field(default_factory=list)
    assay_ids: List[str] = Field(default_factory=list)
    scaffold_keys: List[str] = Field(default_factory=list)


class ApprovedForS14(Frozen):
    """Approved drugs that Step 14 may look up, as pointers only."""
    parent_chembl: str
    application: str


class HandoffS14(Frozen):
    """The hand-off block for Step 14."""
    approved: List[ApprovedForS14] = Field(default_factory=list)


class HandoffS15(Frozen):
    """The hand-off block for Step 15: opaque trial pointers, never resolved here."""
    trial_ids_opaque: List[str] = Field(default_factory=list)


class Handoff(Frozen):
    """The hand-off blocks of an S11 result (S11 section 2)."""
    s12: HandoffS12 = Field(default_factory=HandoffS12)
    s14: HandoffS14 = Field(default_factory=HandoffS14)
    s15: HandoffS15 = Field(default_factory=HandoffS15)


class S11Output(Frozen):
    """One result per target (S11 section 2). Rules S11-01 to S11-08 are the invariants of the reference script (`s11_contract.py check`) plus the
    lane and decision rules of section 2 and 5."""

    case_id: str
    gene_symbol: Optional[str] = None
    notice: str
    as_of: Optional[str] = None
    decision: Literal["ranked", "ranked_with_flags", "not_applicable", "abstain"]
    lanes: Dict[str, Literal["RAN", "OFF_LICENCE", "OFF_PARAM", "ERROR"]]
    compounds: List[CompoundRow] = Field(default_factory=list)
    below_floor: List[CompoundRow] = Field(default_factory=list)
    excluded: List[Excluded] = Field(default_factory=list)
    context: List[ContextRow] = Field(default_factory=list)
    negative_evidence: List[NegativeEvidence] = Field(default_factory=list)
    abstentions: List[S11Abstention] = Field(default_factory=list)
    resources: List[ResourcePin] = Field(default_factory=list)
    run_flags: RunFlags = Field(default_factory=RunFlags)
    risk_ledger: RiskLedger = Field(default_factory=RiskLedger)
    handoff: Handoff = Field(default_factory=Handoff)
    graph_edges: List[str] = Field(default_factory=list)  # shape of the L3 edges is UNVERIFIED (not read); always empty in this build
    stats: Dict[str, int] = Field(default_factory=dict)
    watermark: Optional[str] = None

    @field_validator("as_of")
    @classmethod
    def _asof(cls, value: Optional[str]) -> Optional[str]:
        return check_date(value)

    @model_validator(mode="after")
    def _rules(self) -> "S11Output":
        if set(self.lanes) != set(vocab.LANES):
            raise ValueError("S11-01 lanes must name open, share_alike, graph and signature")
        listed = list(self.compounds) + list(self.below_floor)
        if any(row.direction_match == "opposed" for row in listed):
            raise ValueError("S11-02 an opposed row is never listed or ranked")
        if any(row.tier is None for row in self.compounds) or any(row.tier is not None for row in self.below_floor):
            raise ValueError("S11-03 listed rows carry a tier and below-floor rows carry none")
        if self.as_of:
            year = int(self.as_of[:4])
            for row in listed:
                if row.activity is not None and row.activity.earliest_year >= year:
                    raise ValueError("S11-04 evidence dated at or after the as-of year")
                for item in row.evidence:
                    if item.year is not None and item.year >= year:
                        raise ValueError("S11-04 evidence dated at or after the as-of year")
        if self.abstentions and self.compounds:
            raise ValueError("S11-05 an abstention never comes with a ranked list")
        if self.decision in ("ranked", "ranked_with_flags") and (not self.compounds or self.abstentions):
            raise ValueError("S11-06 a ranked decision needs listed compounds and no abstention")
        if self.decision in ("abstain", "not_applicable") and self.compounds:
            raise ValueError("S11-06 an abstained or not-applicable result lists no compound")
        if self.decision == "abstain" and not self.abstentions:
            raise ValueError("S11-07 an abstain decision names its reason")
        if self.lanes.get("share_alike") != "RAN":
            for row in listed + list(self.context):
                if any(item.licence_class == "C" for item in row.evidence):
                    raise ValueError("S11-08 a class C field with the share-alike lane off")
        return self
