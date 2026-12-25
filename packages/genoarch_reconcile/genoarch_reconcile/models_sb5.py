"""SB5 contract models for 5a (reverse phenotyping), 5b (next-best-test selection) and 6a (functional assay intake), from SB5 section 2.

Field sets follow the shapes printed in SB5 section 2 and the synthetic example files next to the spec. Fields this package adds beyond those
(`n_terms_dropped`, `flags` on 5b outputs, `unranked`, `provenance`) are marked in the docstrings; each is a place where the spec says what to do
(section 7: drop and count, flag, list unranked) but gives no field name, so the name is UNVERIFIED.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal, Optional

from pydantic import Field

from . import constants as C
from ._base import HpoId, Prob, Strict, VariantId

# ---------------------------------------------------------------------------------------------------------------- 5a
Status5a = Literal["unexamined", "refinement", "contradicted", "not_yet_expected", "matched", "record_conflict"]


class AnnRow(Strict):
    """One non-aggregated annotation row of the sidecar (SB5 section 4, 5a item 1): source, term, qualifier, evidence code, frequency, onset."""

    source_db: Literal["OMIM", "ORPHA", "DECIPHER"]
    hpo_id: HpoId
    qualifier: Literal["", "NOT"] = ""
    evidence: Literal["IEA", "PCS", "TAS"]
    frequency: str = ""  # "", an HPO frequency class id, "n/m" or "p%"
    onset: Optional[HpoId] = None
    reference: str


class RecordedTerm(Strict):
    hpo_id: HpoId
    status: Literal["present", "excluded"]


class S5aInput(Strict):
    case_id: str
    knowledge_asof: date
    hypothesis_rank: Annotated[int, Field(ge=1)]
    disease_id: str
    annotation_release: str
    annotations: list[AnnRow]
    recorded: list[RecordedTerm]
    age_years: Optional[Annotated[float, Field(ge=0)]] = None
    iea_policy: Literal["show_labelled", "exclude"] = "show_labelled"
    min_terms: Annotated[int, Field(ge=1)] = C.MIN_TERMS_5A


class ChecklistItem(Strict):
    """One feature the annotated disease predicts. `p_recorded` is a shrunk annotated frequency, a recorded share, never a probability of presence."""

    hpo_id: HpoId
    label: str
    status: Status5a
    p_recorded: Prob
    frequency_basis: Literal["ratio_laplace", "max_mixed", "class_or_percent", "unknown_half"]
    n_obs: Optional[int] = None
    n_rows: int
    evidence_codes: list[str]
    sources: list[str]
    by_record_term: Optional[HpoId] = None
    onset_note: Optional[str] = None
    calibrated_p: Optional[Prob] = None  # null until the isotonic map of SB5-03 is fitted


class Interval(Strict):
    lo: Optional[Prob]
    hi: Optional[Prob]


class S5aOutput(Strict):
    abstained: bool
    code: Optional[Literal["ANNOTATION_SPARSE"]] = None
    message: Optional[str] = None
    resolves_with: list[dict[str, Any]] = []
    hypothesis_rank: int
    disease_id: str
    annotation_release: str
    knowledge_asof: date
    n_annotated_terms: int
    n_iea_rows_dropped: int
    n_terms_dropped: int = 0  # added here: SB5 section 7 says "drop and count" for terms that cannot be placed; no field name is given
    checklist: list[ChecklistItem] = []
    weights: dict[str, float] = {}
    consistency: Optional[Interval] = None  # descriptive; not a probability and never thresholded
    recorded_not_annotated: list[HpoId] = []
    research_use_only: Literal[True] = True


# ---------------------------------------------------------------------------------------------------------------- 5b
CostClass = Literal["C0", "C1", "C2", "C3", "C4"]
Kind5b = Literal["parental_genotypes", "segregation", "extra_hpo_terms", "variant_reclassification", "rna_or_sv_analysis",
                 "ancestry_matched_frequencies", "reanalysis_later", "functional_assay", "second_allele_search", "intake_item"]


class Hyp5b(Strict):
    rank: Annotated[int, Field(ge=1)]
    score: float  # log_lr_phenotype + log_lr_genotype from S05


class S05Ref(Strict):
    """What 5b needs from S05: scores over the hypotheses, the NOTA score, the temperature (SB5 section 2)."""

    hypotheses: list[Hyp5b]
    nota_score: float = 0.0
    temperature: Annotated[float, Field(gt=0)]


class Likelihood(Strict):
    """`p[o][j]` = P(outcome o | hypothesis j); columns are the hypotheses in rank order, then NOTA. Each column must sum to 1."""

    outcomes: list[str]
    p: list[list[float]]
    n_eff: Optional[Annotated[int, Field(ge=1)]] = None


class Candidate(Strict):
    id: str
    kind: Kind5b
    source: str
    cost_class: CostClass
    target_ranks: list[int]
    detail: str
    likelihood: Optional[Likelihood] = None
    source_value: Optional[dict[str, Any]] = None  # a producer's own number, passed through unchanged with its unit
    tests_done_key: Optional[str] = None


class Ledger(Strict):
    tests_done: list[str] = []


class S5bInput(Strict):
    case_id: str
    knowledge_asof: date
    s05: S05Ref
    candidates: list[Candidate]
    ledger: Optional[Ledger] = Ledger()  # None: the ledger is missing (SB5 section 7, LEDGER_MISSING)
    null_draws: Annotated[int, Field(ge=1)] = C.NULL_DRAWS
    null_quantile: Annotated[float, Field(gt=0, lt=1)] = C.NULL_QUANTILE
    seed: int = C.NULL_SEED
    ordering: Literal["cost_class_then_gain", "gain_per_cost"] = "cost_class_then_gain"
    cost_weights: Optional[dict[str, float]] = None  # owner-set ordinal weights; none by default


class RankedItem(Strict):
    order: int
    id: str
    kind: Kind5b
    source: str
    cost_class: str
    target_ranks: list[int]
    eig_bits_s05: float
    eig_bits_bayes: float
    eps_null_bits: Optional[float]
    above_noise: bool
    gain_per_cost: Optional[float] = None
    flags: list[str] = []
    detail: str


class RuleItem(Strict):
    id: str
    kind: Kind5b
    source: str
    cost_class: str
    target_ranks: list[int]
    basis: Literal["rule"] = "rule"
    gain: None = None
    source_value: Optional[dict[str, Any]] = None
    detail: str
    flags: list[str] = []  # added here: a rejected table is named in a flag (SB5 section 7)


class Removed(Strict):
    id: str
    reason: Literal["ALREADY_DONE"]


class S5bOutput(Strict):
    abstained: bool
    code: Optional[Literal["NO_ITEM_ABOVE_NOISE"]] = None
    message: Optional[str] = None
    resolves_with: list[dict[str, Any]] = []
    prior: list[float]
    prior_entropy_bits: float
    temperature: float
    ranked: list[RankedItem] = []
    below_noise: list[RankedItem] = []
    rule_items: list[RuleItem] = []
    removed: list[Removed] = []
    unranked: list[RuleItem] = []  # added here: LEDGER_MISSING lists sequencing and omics kinds unranked (SB5 section 7)
    flags: list[str] = []  # added here: LEDGER_MISSING
    ordering: str
    research_use_only: Literal[True] = True


# ---------------------------------------------------------------------------------------------------------------- 6a
Code6a = Literal["NO_VALIDATED_CONTROLS", "MECHANISM_MISMATCH", "ASSAY_CLASS_NOT_APPLICABLE", "VARIANT_NOT_MAPPABLE", "CIRCULAR_CONTROLS",
                 "LICENCE_GATE", "RESULT_AFTER_ASOF", "ODDSPATH_MISMATCH", "AWAITING_ATTESTATION"]
Strength = Literal["none", "Supporting", "Moderate", "Strong", "Very Strong"]


class VariantMapping(Strict):
    status: Literal["exact", "approximate", "none"]
    basis: str


class AssayControls(Strict):
    plate_negative: bool
    plate_positive: bool
    replicates: bool
    n_p_abnormal: Annotated[int, Field(ge=0)]  # P/LP variant controls scored abnormal
    n_p_normal: Annotated[int, Field(ge=0)]
    n_b_abnormal: Annotated[int, Field(ge=0)]  # B/LB variant controls scored abnormal
    n_b_normal: Annotated[int, Field(ge=0)]
    n_indeterminate: Annotated[int, Field(ge=0)] = 0
    dynamic_range_attested: bool = False


class Attestations(Strict):
    """Four human booleans (SB5 section 2). The engine only reads them; no function in this package sets them."""

    human_confirmed: bool
    mechanism_match: bool
    assay_class_applicable: bool
    controls_independent: bool


class S6aAssay(Strict):
    assay_id: str
    citation: str
    origin: Literal["published", "in_house", "mavedb"]
    licence: Literal["CC0", "CC-BY", "CC-BY-NC-SA", "user_supplied", "unknown"]
    result_date: date
    gene: str
    variant: VariantId
    assay_variant: str
    assay_class: str
    result: Literal["abnormal", "normal", "indeterminate"]
    controls: AssayControls
    mapping: VariantMapping
    attest: Attestations
    route: Literal["control_count", "oddspath"] = "control_count"
    oddspath_supplied: Optional[float] = None
    p1_prior: Optional[Prob] = None


class S6aInput(Strict):
    case_id: str
    knowledge_asof: date
    hosted_copy: bool = False
    all_results_entered: bool = False  # human attestation: every assay result held for the variant is listed
    assays: list[S6aAssay]


class OddsPath(Strict):
    plain: Optional[float]
    conservative: Optional[float]
    band_plain: str
    band_conservative: str


class Assessment(Strict):
    assay_id: str
    abstained: bool
    code: Optional[Code6a] = None
    message: Optional[str] = None
    direction: Optional[Literal["PS3", "BS3"]] = None
    strength: Strength = "none"
    route: Optional[str] = None
    oddspath: Optional[OddsPath] = None
    concordance: Optional[float] = None
    flags: list[str] = []


class S04UserEvidenceDraft(Strict):
    """A draft for S04's `user_evidence` (integration shim). It is never confirmed here: a person accepts it in row 4g (SB5 section 4, 6a item 5)."""

    variant: VariantId
    code: Literal["PS3", "BS3"]
    strength: Literal["Supporting", "Moderate", "Strong", "Very Strong"]
    citation: str
    confirmed: Literal[False] = False
    label: Literal["user-supplied, not recomputed"] = "user-supplied, not recomputed"


class S6aOutput(Strict):
    assessments: list[Assessment]
    stacked: dict[str, Any]
    drafts: list[S04UserEvidenceDraft]
    research_use_only: Literal[True] = True
