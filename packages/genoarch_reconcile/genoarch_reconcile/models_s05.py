"""S05 contract models (S05 section 2) and the local models that surround them.

Names that start with S01, S03 or S04 are integration shims: S01 has a package (`genoarch_phenotyping`, adapter in `adapters.py`), S03 and S04 have
none yet, so their outputs are modelled here from S05 section 2. `S05Resources`, `CalibrationCertificate`, `ScoreWeights` and the feature-table
models are this package's own (UNVERIFIED shapes: the S05 contract does not carry them; see the README).
"""
from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal, Optional

from pydantic import Field, model_validator

from ._base import DiseaseId, Label, Prob, Strict, VariantId

Moi = Literal["AD", "AR", "XLD", "XLR", "MT"]
Tier = Literal["P", "LP", "VUS", "LB", "B"]
FreqState = Literal["COMMON", "RARE_RESOLVED", "UNRESOLVED_ANCESTRY", "UNRESOLVED_SPARSE"]
Mode = Literal["phenotype_and_genotype", "genotype_led", "phenotype_only"]
NextKind = Literal["parental_genotypes", "segregation", "extra_hpo_terms", "variant_reclassification", "rna_or_sv_analysis",
                   "ancestry_matched_frequencies", "reanalysis_later"]


class S01Disease(Strict):
    """S01 `s1c.diseases` entry (integration shim; S05 section 2 `Step1Disease`)."""

    id: DiseaseId
    name: Label
    posterior: Prob


class S01Evidence(Strict):
    """Subset of the S01 output (integration shim; S05 section 2 `Step1Evidence`). Request R1: every disease of every variant-carrying gene."""

    ontology_release: str
    annotation_release: str
    calibration_run_id: str
    diseases: list[S01Disease]
    no_known_gene_mass: Prob
    open_world_p: Optional[Prob] = None
    verdict: Literal["proceed", "abstain"]


class S04Variant(Strict):
    """S03 and S04 outputs joined by variant id (integration shim; S05 section 2 `VariantEvidence`, request R2)."""

    id: VariantId
    gene: str
    tier: Optional[Tier]
    p_bayes: Prob
    p_calibrated: Optional[Prob] = None
    freq_state: FreqState
    clinvar_stars: Optional[Annotated[int, Field(ge=0, le=4)]] = None
    vus_resolution: list[dict[str, Any]] = []


class S03GeneModel(Strict):
    """S03 `models` entry (integration shim; S05 section 2 `GeneModel`)."""

    gene: str
    variants: list[VariantId]
    phase: Optional[str] = None


class S05Input(Strict):
    """S05 section 2 `S05Input`. `phenotype` None: genotype-led. `variants` None: no VCF; empty list: VCF read, nothing retained."""

    case_id: str
    knowledge_asof: date
    alpha: Prob = 0.10
    phenotype: Optional[S01Evidence] = None
    variants: Optional[list[S04Variant]] = None
    models: dict[str, list[S03GeneModel]] = {}
    gene_moi: dict[str, list[Moi]] = {}


class GeneDiseaseLink(Strict):
    """One row of the gene-to-disease table (S05 section 4 names `genes_to_disease.txt`; the row shape is this package's own, UNVERIFIED)."""

    gene: str
    disease_id: DiseaseId
    gencc_tier: Optional[str] = None


class S05Resources(Strict):
    """Pinned local resources the contract does not carry (S05 sections 4 and 6): the gene-disease table, the MONDO crosswalk that merges OMIM and
    Orphanet ids, the resource pins the run used, and optional provenance event ids of the upstream evidence. Shape UNVERIFIED (spec gap)."""

    gene_disease: list[GeneDiseaseLink] = []
    mondo_crosswalk: dict[DiseaseId, DiseaseId] = {}
    pins: dict[str, str] = {}
    evidence_refs: dict[str, str] = {}


class AgeBucket(Strict):
    """A snapshot-age bucket: the gap in days between the certificate's training cutoff and the run's `knowledge_asof` (S05 section 6)."""

    label: str
    max_days: Annotated[int, Field(ge=0)]


class TauEntry(Strict):
    """One answer threshold of a certificate (S05 section 5: tau by alpha, mode and snapshot-age bucket)."""

    mode: Mode
    stratum: Literal["standard", "unresolved_ancestry"] = "standard"
    alpha: Prob
    age_bucket: str
    tau: Prob


class CalibrationCertificate(Strict):
    """What the gate needs from a calibration run (S05 sections 5 and 6). No certificate exists yet: every one in this repository is SYNTHETIC."""

    calibration_id: str
    status: Literal["SYNTHETIC", "FITTED"]
    training_cutoff: date
    temperature: Annotated[float, Field(gt=0)]
    nota_offset: float = 0.0
    pins: dict[str, str]
    age_buckets: list[AgeBucket]
    tau: list[TauEntry]
    stratum: str
    n_cal: Annotated[int, Field(ge=0)]
    guarantee: Literal["marginal"] = "marginal"


class ScoreWeights(Strict):
    """Weights of the v0 log-LR sum (S05 model M2 shape). UNFITTED: the specification fits them by conditional logit on real reference data
    (tasks T6, T7), which is not built; 1.0 is a placeholder, not a result."""

    status: Literal["UNFITTED_V0"] = "UNFITTED_V0"
    w_phenotype: float = 1.0
    w_genotype: float = 1.0


class Hypothesis(Strict):
    """S05 section 2 `Hypothesis`."""

    rank: Annotated[int, Field(ge=1)]
    disease_id: Optional[DiseaseId] = None
    source_ids: list[DiseaseId] = []
    gene_symbol: Optional[str] = None
    variants: list[VariantId] = []
    posterior: Prob
    log_lr_phenotype: float
    log_lr_genotype: float
    evidence_ids: list[str]


class Gate(Strict):
    """S05 section 2 `Gate`."""

    answered: bool
    confidence: Prob
    margin: Prob
    threshold: Optional[Prob] = None
    target_risk: Prob
    calibration_id: str
    withheld_because: Optional[Literal["below_threshold", "nota_leads", "calibration_void"]] = None


class NextEvidence(Strict):
    """S05 section 2 `NextEvidence`; `kind` is the closed S05 list, the three SB5 additions are allowed only when the caller asks for them."""

    kind: str
    source: Literal["S01", "S03", "S04", "S05", "5a", "5b", "6a"]
    target_ranks: list[int]
    detail: str
    gain: Optional[float] = None


class S05Output(Strict):
    """S05 section 2 `S05Output`."""

    mode: Mode
    hypotheses: list[Hypothesis]
    nota_mass: Prob
    temperature: Annotated[float, Field(gt=0)]
    gate: Gate
    next_evidence: list[NextEvidence] = []
    carry_forward: list[int] = []
    risk_ledger: dict[str, Any]
    graph_edges: list[dict[str, Any]] = []
    model_version: str
    knowledge_asof: date
    research_use_only: Literal[True] = True


class FeatureRow(Strict):
    """One row of the per-hypothesis feature table (S05 section 4, Evidence). Unexamined-style honesty: a missing value is None, never zero."""

    disease_id: Optional[DiseaseId]
    source_ids: list[DiseaseId]
    gene_symbol: Optional[str]
    variants: list[VariantId]
    step1_posterior: Optional[Prob]
    step1_rank: Optional[int]
    p_best_variant: Optional[Prob]
    p_best_basis: Optional[Literal["p_calibrated", "p_bayes"]]
    p_second_variant: Optional[Prob]
    n_variants: int
    tiers: list[str]
    clinvar_stars_max: Optional[int]
    freq_states: list[str]
    moi: list[str]
    model_group: Optional[str]
    gencc_tier: Optional[str]
    flags: list[str]


class FeatureContext(Strict):
    """Case-level context features (S05 section 4: candidate count, unresolved-ancestry variants; Step 1 margin, entropy, open-world p)."""

    candidate_count: int
    n_unresolved_ancestry: int
    step1_entropy_bits: Optional[float]
    step1_margin: Optional[float]
    open_world_p: Optional[Prob]


class S05Result(Strict):
    """What `reconcile` returns: the contract output, the feature table, the message, and the abstention envelope when the gate declines."""

    output: S05Output
    features: list[FeatureRow]
    context: FeatureContext
    message: Optional[str] = None
    abstention: Optional[dict[str, Any]] = None
    flags: list[str] = []

    @model_validator(mode="after")
    def _answered_has_no_abstention(self) -> S05Result:
        if self.output.gate.answered and self.abstention is not None:
            raise ValueError("an answered gate cannot carry an abstention")
        return self
