"""S10 typed contract (backlog task 1), research use only.

The field names, types and literals are those of `S10_examples/s10_contract.py` in the specification folder (section 2 of
`S10 - Structure and binding site.md`); nothing is added or renamed. The spec asks for the models to move into the shared schema package; this
package cannot edit another package, so they live here and the move is a proposed diff in `docs/impl/IMP43/PATCH_NOTES.md`.
`schemas()` returns the two JSON Schemas; the tests validate every fixture against the spec's own schema files as well.
"""

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Prob = Annotated[float, Field(ge=0, le=1)]
UniProt = Annotated[str, StringConstraints(pattern=r"^([OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9]([A-Z][A-Z0-9]{2}[0-9]){1,2})(-[0-9]+)?$")]
AA = Annotated[str, StringConstraints(pattern=r"^[ACDEFGHIKLMNPQRSTVWY]$")]
Origin = Literal[
    "experimental",
    "alphafold_db",
    "alphafold_server",
    "af3_weights",
    "boltz",
    "chai",
    "openfold3",
    "esmfold",
    "other_predictor",
    "unknown",
]
Tier = Literal["E1", "E2", "M", "P", "U"]
DetailCode = Literal[
    "no_structure",
    "variant_residue_mismatch",
    "low_structural_confidence",
    "disordered_region",
    "no_site_above_threshold",
    "use_restricted_input",
    "coverage_gap_unpredictable",
]
GateReason = Literal[
    "below_threshold",
    "no_evidence_found",
    "ambiguous_mapping",
    "licence_forbids",
    "input_out_of_domain",
    "sequence_too_long",
    "insufficient_credits",
]
NextKind = Literal["experimental_structure", "ensemble_or_md", "homolog_with_ligand", "functional_site_evidence", "numbering_check", "reanalysis_later"]
SiteBasis = Literal["observed_ligand", "uniprot_curated", "detector_consensus", "detector_single"]
ConfidenceFlag = Literal[
    "short_sequence",
    "low_plddt_band",
    "disordered_region",
    "no_ligands_modelled",
    "engineered_mutation_near_site",
    "isoform_numbering",
    "asof_approximate",
]


class Base(BaseModel):
    """Every contract model rejects unknown fields and is immutable."""

    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid", frozen=True)


# ---------------------------------------------------------------- input
class Target(Base):
    uniprot: UniProt  # isoform suffix allowed; canonical numbering is the default
    taxid: int = 9606  # non-human targets need an owner decision (spec section 12, new D9)
    sequence_sha256: str | None = None  # set only when the caller's sequence differs from UniProt


class ResidueQuery(Base):
    """A protein-level position, already mapped by Steps 3 to 4."""

    position: int = Field(ge=1)
    ref_aa: AA
    alt_aa: AA | None = None


class UserStructure(Base):
    """Bring-your-own coordinates: always licence class D."""

    file_ref: str  # opaque upload id, never a URL
    origin: Origin = "unknown"
    declared_terms: list[str] = []


class S10Input(Base):
    case_id: str
    knowledge_asof: date
    alpha: Prob = 0.10  # user error budget
    target: Target
    residues: list[ResidueQuery] = []  # empty: target-level site search only
    user_structure: UserStructure | None = None
    allow_prediction: bool = True  # fallback predictor only for coverage gaps
    max_prediction_credits: int = Field(240, ge=0)  # A10 ceiling for structure_predict


# ---------------------------------------------------------------- output
class ResidueContext(Base):
    position: int
    ref_aa: AA
    model_aa: str | None = None  # residue found at the mapped position
    ref_matches: bool | None = None  # None: position could not be mapped
    observed: bool | None = None  # PDB: coordinates present; None for models
    plddt: float | None = Field(None, ge=0, le=100)
    in_site_ranks: list[int] = []


class Confidence(Base):
    estimand: Literal["p_local_lddt_ge_tau", "experimental_observed"]
    tau: float | None = None
    p: Prob | None = None
    p_lower: Prob | None = None  # conformal lower bound; the gate compares this with 1 - alpha
    calibration_id: str | None = None  # calibrator artefact: data, date, method, predictor
    flags: list[ConfidenceFlag] = []


class StructureRecord(Base):
    source: Literal["pdb", "afdb", "esmfold", "user_upload"]
    entry_id: str  # "1ABC:A", "AF-P12345-F1@v6", "esmfold:<run_id>"
    tier: Tier  # experimental / AFDB model / predicted / user-supplied
    method: str
    resolution_A: float | None = None
    released: date | None = None
    uniprot_range: tuple[int, int]
    observed_fraction: Prob | None = None
    confidence: Confidence
    residues: list[ResidueContext] = []
    rejected: list[str] = []  # candidates not used, with the reason (auditable)


class Site(Base):
    rank: int = Field(ge=1)
    basis: SiteBasis
    residues: list[int]  # UniProt numbering
    p_site: Prob | None = None  # None for observed or curated sites (not a prediction)
    p_site_lower: Prob | None = None
    calibration_id: str | None = None
    detectors: dict[str, float] = {}  # native scores, never mixed into one number
    ligands_seen: list[str] = []  # chemical component ids of non-additive ligands in PDB entries
    contains_query: list[int] = []


class NextEvidence(Base):
    """Feeds the next-evidence recommender."""

    kind: NextKind
    detail: str


class Gate(Base):
    answered: bool
    stopped_at: Literal["structure", "site"] | None = None
    reason: GateReason | None = None
    detail_code: DetailCode | None = None
    message: str | None = None
    next_evidence: list[NextEvidence] = []


class Provenance(Base):
    knowledge_asof: date
    asof_exact: bool
    pdb_snapshot: date | None = None
    sifts_snapshot: date | None = None
    afdb_version: int | None = None
    afdb_model_created: date | None = None
    uniprot_seq_sha256: str
    predictor: str | None = None
    predictor_rev: str | None = None
    predictor_training_cutoff: date | None = None
    use_restrictions: list[str] = []  # taint: travels with the output to S11 and S12
    licence_class: Literal["A", "B", "C", "D"]
    contamination_flags: list[str] = []


class S10Output(Base):
    structure: StructureRecord | None = None
    sites: list[Site] = []  # empty with gate.answered=False means "not resolved", never "no site"
    gate: Gate
    provenance: Provenance


def schemas() -> dict[str, dict[str, Any]]:
    """The JSON Schemas of the input and the output model, keyed `s10_input` and `s10_output`."""
    return {"s10_input": S10Input.model_json_schema(), "s10_output": S10Output.model_json_schema()}
