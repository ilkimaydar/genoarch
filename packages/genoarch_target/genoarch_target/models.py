"""Input models for Step 9 (backlog B1, SB9-01): `S09Input` with SB9's optional keys, and the small local models of upstream data.

`S09Input` follows S09 section 2 and `s09_input.schema.json`: unknown keys are refused on the input, `params` and each target. SB9 adds three optional
keys (`params.oligo_mode`, `targets[].cds_length_nt`, `targets[].variants[].exon_context`; the names are UNVERIFIED in SB9 section 2).

Integration shims (each is the minimum this package needs from a stage or a resource that has no package yet; names are mine, marked UNVERIFIED):
`OpenTargetsSlice` (what S09 reads from its two Open Targets queries, already normalised), `S4cOutput` (the subset of the SB3 4c resolver output that
9a and 9d read, shaped like `SB9_examples/s4c_mock.synthetic.json`), `Tier3Input` (a calibrated learned set's inputs), `ReachRuleTable` and
`CriteriaTable` live in their own modules.

Every model is immutable. Nothing here reads the network or a clock.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from genoarch_schema import identifier_shape
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .vocab import CLASSES, LOEUF_TOLERANCE_DEFAULT

ENSEMBL_PATTERN = r"^(ENSG[0-9]{11}|SYNTH:[A-Z0-9_]+)$"
DISEASE_PATTERN = r"^(MONDO:[0-9]{7}|ORPHA:[0-9]+|EFO:[0-9]+|SYNTH:[A-Z0-9_]+)$"
UBERON_PATTERN = r"^UBERON:[0-9]{7}$"
Cls = Literal["LoF", "GoF", "DN"]


class _Strict(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid", frozen=True)


class _Open(BaseModel):
    """For records that come from another stage: unknown fields are dropped, never echoed."""

    model_config = ConfigDict(hide_input_in_errors=True, extra="ignore", frozen=True)


def _date(value: str | None, name: str) -> str | None:
    if value is None:
        return value
    try:
        dt.date.fromisoformat(value)
    except ValueError as err:
        raise ValueError(f"{name} must be a calendar date written YYYY-MM-DD") from err
    return value


class Gene(_Open):
    ensembl: str = Field(pattern=ENSEMBL_PATTERN)
    hgnc: str | None = None
    symbol: str | None = None


class Disease(_Open):
    id: str = Field(pattern=DISEASE_PATTERN)
    label: str | None = None


class AcmgCode(_Open):
    code: str
    strength: str | None = None


class Acmg(_Open):
    model_config = ConfigDict(hide_input_in_errors=True, extra="ignore", frozen=True, populate_by_name=True)
    cls: Literal["P", "LP", "VUS", "LB", "B"] | None = Field(default=None, alias="class")
    codes: list[AcmgCode] = Field(default_factory=list)


class ExonContext(_Strict):
    """SB9 section 2 (names UNVERIFIED): the exon of the variant, how many exons the gene has, and whether skipping it keeps the frame."""

    exon_index: int = Field(ge=1)
    exon_count: int = Field(ge=1)
    frame_preserved_if_skipped: bool | None = None


class Variant(_Open):
    id: str
    consequence: str
    hgvsp: str | None = None
    zygosity: Literal["het", "hom", "hemi", "unknown"] | None = None
    nmd: Literal["predicted", "escape", "not_applicable", "unknown"] | None = None
    splice_evidence: bool | None = None
    acmg: Acmg | None = None
    exon_context: ExonContext | None = None


class ExpressionIn(_Open):
    uberon: str
    covered: bool
    median_tpm: float | None = None
    source: str | None = None


class StructureIn(_Open):
    n_experimental: int | None = None
    n_predicted: int | None = None
    pin: str | None = None  # shim: a CONFIRMED_ABSENT claim needs a pin (S09 section 4); the S10 contract does not say where it sits


class PhasingIn(_Open):
    """Integration shim for S03 phasing: S09's table asks whether the mutant allele can be told from the other (S09 section 4, row 4)."""

    mutant_allele_distinguishable: bool | None = None


class PathwayIn(_Open):
    """Integration shim for S06 pathway context (S09 section 4, row 6)."""

    pathway_context_available: bool | None = None


class Upstream(_Open):
    s06_expression: list[ExpressionIn] | None = None
    s10_structure: StructureIn | None = None
    s03_phasing: PhasingIn | None = None
    s06_pathway: PathwayIn | None = None


class Params(_Strict):
    share_alike_panel: bool = False
    pharos: bool = False
    vector_capacity_nt: int | None = Field(default=None, ge=1)
    loeuf_tolerance_min: float = LOEUF_TOLERANCE_DEFAULT
    oligo_mode: Literal["class", "variant"] = "class"


class Target(_Strict):
    gene: Gene
    disease: Disease
    moi: Literal["AD", "AR", "XLD", "XLR", "MT", "unknown"] | None = None
    variants: list[Variant] = Field(default_factory=list)
    affected_tissues: list[str] = Field(default_factory=list)
    upstream: Upstream | None = None
    cds_length_nt: int | None = Field(default=None, ge=1)

    @field_validator("affected_tissues")
    @classmethod
    def _tissues(cls, value: list[str]) -> list[str]:
        import re

        for item in value:
            if not re.fullmatch(UBERON_PATTERN, item):
                raise ValueError("affected_tissues holds UBERON ids written UBERON: plus seven digits")
        return value


class S09Input(_Strict):
    case_id: str
    as_of: str | None = None
    alpha: float = Field(gt=0, lt=1)
    params: Params = Field(default_factory=Params)
    targets: list[Target] = Field(min_length=1)

    @field_validator("case_id")
    @classmethod
    def _pseudonymous(cls, value: str) -> str:
        if not value or identifier_shape(value) is not None:
            raise ValueError("case_id must be a pseudonymous reference, not an identifier-shaped string")
        return value

    @field_validator("as_of")
    @classmethod
    def _as_of(cls, value: str | None) -> str | None:
        return _date(value, "as_of")


# ---- evidence slots: what the two Open Targets queries give, already normalised ----------------------------------------------------------


class EvidenceRowIn(_Strict):
    """One `directionOnTarget` row (or a case-level functional result) before the normaliser decides whether it may be used (B4)."""

    datasource: str  # a key of `evidence.DATASOURCES`; the live datasource id strings are UNVERIFIED (SB9 section 3)
    asserted: list[Cls] = Field(default_factory=list)  # the classes the row asserts; empty means no direction
    species: Literal["human", "mouse"] = "human"
    variant_id: str | None = None  # set for a result on one case variant (tier 1)
    scope_consequences: list[str] | None = None  # None: gene-level assertion; else the SO terms the assertion covers (my design)
    date: str | None = None
    pin: str | None = None


class TractabilityIn(_Strict):
    small_molecule: bool | None = None
    antibody: bool | None = None
    protac: bool | None = None


class TractabilityFlagsIn(_Strict):
    approved_drug: bool | None = None
    high_quality_ligand: bool | None = None


class OpenTargetsSlice(_Strict):
    """The slice of the Open Targets target and evidences queries that S09 reads. The mapping from the live response is B3 and B4 (not built here)."""

    status: Literal["ok", "error", "empty"] = "ok"  # error: HTTP error or timeout; empty: empty body. Both turn claims into NOT_ASSESSED_ERROR
    version: str = "UNPINNED"  # `meta.dataVersion`
    released: str | None = None
    endpoint: str = "https://api.platform.opentargets.org/graphql"  # configurable path, S09 section 3
    retrieved_utc: str | None = None
    lof_oe_upper: float | None = None  # the raw upper bound of the LoF observed over expected ratio, never a bin
    is_essential: bool | None = None
    chronos: float | None = None  # DepMap Chronos effect, raw
    tractability: TractabilityIn | None = None
    tractability_flags: TractabilityFlagsIn | None = None
    safety_liabilities: list[str] | None = None  # None: not returned; []: returned empty, which is no information, not safety
    chemical_probes: list[str] | None = None  # class C (Probes and Drugs derived)
    clinical_precedent: bool | None = None  # class C (ChEMBL derived)
    human_lof_disease_elsewhere: bool | None = None
    known_gof_disease_elsewhere: bool | None = None
    pdb_xrefs: int | None = None
    expression_breadth_tissues: int | None = None
    evidence_rows: list[EvidenceRowIn] = Field(default_factory=list)

    @field_validator("released")
    @classmethod
    def _released(cls, value: str | None) -> str | None:
        return _date(value, "released")


class Tier3Input(_Strict):
    """A learned model's class probabilities and the calibration it was given (calibration itself is B8, B9, offline and not built here)."""

    p_hat: dict[Cls, float]
    n_cal: dict[Cls, int]
    q_hat: dict[Cls, float | None]  # None is an infinite threshold (the class is always included)
    model_id: str = "UNSET"

    @model_validator(mode="after")
    def _complete(self) -> "Tier3Input":
        for name, table in (("p_hat", self.p_hat), ("n_cal", self.n_cal), ("q_hat", self.q_hat)):
            if set(table) != set(CLASSES):
                raise ValueError(f"{name} must hold exactly the classes {list(CLASSES)}")
        if any(not 0.0 <= p <= 1.0 for p in self.p_hat.values()):
            raise ValueError("p_hat values are probabilities")
        return self


# ---- the 4c resolver output (integration shim, SB3 section 4c) -----------------------------------------------------------------------------


class S4cAssertion(_Open):
    submitter: str
    term: str
    evaluated: str | None = None
    submitted: str | None = None


class S4cPair(_Open):
    disease_mondo: str
    moi: str | None = None
    assertions: list[S4cAssertion] = Field(default_factory=list)
    headline: str | None = None
    state: Literal["OK", "UNKNOWN", "UNGRADED", "CONFLICT", "LIMITED_OR_BELOW"]
    asof: Literal["exact", "approximate", "refused"] = "exact"


class S4cDosage(_Open):
    hi: int | None = None
    ts: int | None = None
    date_last_evaluated: str | None = None


class S4cGene(_Open):
    hgnc: str
    pairs: list[S4cPair] = Field(default_factory=list)
    dosage: S4cDosage | None = None


class S4cResource(_Open):
    pin: str
    last_modified: str | None = None
    mode: str | None = None


class S4cResources(_Open):
    gencc: S4cResource | None = None
    dosage: S4cResource | None = None


class S4cOpenTargetsRow(_Open):
    tier: str | None = None


class S4cOutput(_Open):
    resources: S4cResources = Field(default_factory=S4cResources)
    open_targets_rows: dict[str, S4cOpenTargetsRow] = Field(default_factory=dict)  # keyed "<gene>|<disease>"
    genes: list[S4cGene] = Field(default_factory=list)

    def genes_for_disease(self, disease_mondo: str) -> list[tuple[S4cGene, S4cPair]]:
        """SB2-12: the disease-to-genes view of the same pinned 4c output (no second reader of the GenCC file), sorted by gene symbol."""
        return sorted(
            ((gene, pair) for gene in self.genes for pair in gene.pairs if pair.disease_mondo == disease_mondo),
            key=lambda item: item[0].hgnc,
        )


class MaveDataset(_Strict):
    id: str
    reviewed: bool = False
    semantics_recorded: bool = False
    licence: str = "UNREAD"


class SubstepInputs(_Strict):
    """What the four sub-steps read besides the target. `enabled` turns each one on; an empty tuple is S09 alone (the additivity baseline)."""

    enabled: tuple[Literal["9a", "9b", "9c", "9d"], ...] = ("9a", "9b", "9c", "9d")
    s4c: S4cOutput | None = None  # None: 4c unreadable; 9a states `unavailable`, 9d is not_replayable (SB9 section 7)
    reach_rules: dict[str, Any] | None = None  # a `ReachRuleTable` as a dict
    criteria_table: dict[str, Any] | None = None  # a `CriteriaTable` as a dict
    criteria_newer_version_known: bool = False
    mave_registry: dict[str, list[MaveDataset]] | None = None
    mane_pin: dict[str, str] | None = None  # shim for the SF5 annotation pin: {version, released}
    asof_mode: Literal["exact", "approximate", "refused"] = "exact"
    run_ref: str = "SYNTH-RUN-0000"
    assessor_record: dict[str, Any] | None = None  # a person's completed assessor record (9c); never produced by this package


class CaseBundle(_Strict):
    """The worked-example file: a header, the run values, the S09 input and every per-gene slot, keyed by the Ensembl id."""

    label: str = Field(alias="_label")
    run_id: str
    run_utc: str
    input: S09Input
    open_targets: dict[str, OpenTargetsSlice] = Field(default_factory=dict)
    tier3: dict[str, Tier3Input] = Field(default_factory=dict)
    substeps: SubstepInputs | None = None
    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid", frozen=True, populate_by_name=True)

    @field_validator("label")
    @classmethod
    def _synthetic(cls, value: str) -> str:
        if "SYNTHETIC" not in value:
            raise ValueError("a bundle must carry the SYNTHETIC header")
        return value
