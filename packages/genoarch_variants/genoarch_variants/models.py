"""Typed contracts of Step 2 (S02 section 2) and its sub-steps 2a to 2c (SB1 section 2), plus the named, versioned QC thresholds.

Field names are the ones the two specifications use. Where this package had to add a field (marked "package addition" below) the field is listed in the
README under "spec gaps". Nothing here holds a coordinate, a sample name or a digest of a person's data: the report is the aggregate that S02 section 2 calls
`S02Report`. The in-memory `VariantSet` is a plain object that refuses to be pickled or turned into JSON (S02 section 2: "never serialised by S02").
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field

NOTICE = "Research use only. Not a clinical result. Technical triage of a variant file; it says nothing about a person's health."
SYNTHETIC_MARKER = "SYNTHETIC, not a real person"
STAGE = "S02"
BUILDS = ("GRCh37", "GRCh38", "CHM13")  # S02 section 2: determined is one of these or null; CHM13 is detected and then abstains (section 4.5)

Build = Literal["GRCh37", "GRCh38", "CHM13"]
Tier = Literal["A", "B", "C"]
QcState = Literal["ok", "flagged", "unassessable", "unreferenced"]
Permit = Union[bool, Literal["n/a", "limited"]]  # "limited" is SB1-01's amendment (owner decision SB1-D2)


class _M(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)  # a validation error names the field, never the typed value (VER11-008)


# --- thresholds ---------------------------------------------------------------------------------------------------------------------------------

# Where each default comes from. "S02" and "SB1" are the specification notes read for this task; "UNVERIFIED" means the number is a placeholder of this
# package (no value in the notes) that the owner has to set; "S03 (UNVERIFIED there)" means S03 itself calls the number an engineering default.
THRESHOLD_SOURCES: dict[str, str] = {
    "eps0": "S02 section 5 default (my pick there)",
    "p_cap": "S02 section 5 default (my pick there)",
    "alpha_build": "S02 section 5 (type I error per build)",
    "beta_build": "S02 section 5 (wrong build accepted)",
    "alpha_qc": "S02 section 2 params (my pick there)",
    "lift_fail_max": "S02 section 2 params; unused here because no liftover is built",
    "holm_k": "S02 section 5 (Holm over K = 8)",
    "contamination_cutoff": "S02 section 5 (3 percent placeholder from the NHS WGS example, to be validated)",
    "sex_f_female_max": "S02 section 4.6 (PLINK default F < 0.2 female)",
    "sex_f_male_min": "S02 section 4.6 (PLINK default F > 0.8 male)",
    "min_dp": "S03 section 2 params and section 4.5 (engineering default, UNVERIFIED there)",
    "min_gq": "S03 section 2 params and section 4.5 (engineering default, UNVERIFIED there)",
    "het_ab_low": "S03 section 4.5 (engineering default, UNVERIFIED there)",
    "het_ab_high": "S03 section 4.5 (engineering default, UNVERIFIED there)",
    "max_trimmed_allele": "interop key cap (SF4 task 3), reused through genoarch_interop",
    "mendel_error_max": "UNVERIFIED placeholder of this package; neither S02 nor SB1 gives a value",
    "min_trio_sites": "UNVERIFIED placeholder of this package; neither S02 nor SB1 gives a value",
    "kinship_first_degree_min": (
        "UNVERIFIED: first-degree boundary of the KING paper, written from memory (S02 cites the paper, 10.1093/bioinformatics/btq559, but gives no number)"
    ),
    "read_support_min": "SB1 section 4 (2a): 0.5 floor, uncalibrated default (my pick there)",
    "read_support_min_calls": "SB1 section 4 (2a): 50-call minimum, uncalibrated default (my pick there)",
    "callable_dp": "SB1 section 4 (2c): depth 20 (my pick there)",
    "callable_gq": "SB1 section 4 (2c): GQ 20 (my pick there)",
    "flank_bp": "SB1 section 2 (2c) params: flank_bp 2",
    "min_fraction": "SB1 section 2 (2c) params: min_fraction 1",
}


class QcThresholds(_M):
    """A named, versioned set of thresholds. The report records the name, the version and a hash of the values, so a run says which numbers it used."""

    name: str = "s02-r1-defaults"
    version: str = "0.1.0"
    eps0: float = 0.02
    p_cap: float = 0.5
    alpha_build: float = 1e-6
    beta_build: float = 1e-6
    alpha_qc: float = 0.05
    lift_fail_max: float = 0.02
    holm_k: int = 8
    contamination_cutoff: float = 0.03
    sex_f_female_max: float = 0.2
    sex_f_male_min: float = 0.8
    min_dp: int = 10
    min_gq: int = 20
    het_ab_low: float = 0.25
    het_ab_high: float = 0.75
    max_trimmed_allele: int = 50
    mendel_error_max: float = 0.02
    min_trio_sites: int = 50
    kinship_first_degree_min: float = 0.177
    read_support_min: float = 0.5
    read_support_min_calls: int = 50
    callable_dp: int = 20
    callable_gq: int = 20
    flank_bp: int = 2
    min_fraction: float = 1.0

    def sources(self) -> dict[str, str]:
        """Field name to the place the default comes from (a specification section, or UNVERIFIED)."""
        return dict(THRESHOLD_SOURCES)


# --- report pieces (S02 section 2) --------------------------------------------------------------------------------------------------------------


class BuildDesign(_M):
    eps0: float
    alpha: float
    n_min: int


class BuildEvidence(_M):
    hits: int
    mismatches: int
    p_reject: float
    supported: bool


class BuildReport(_M):
    determined: Optional[Build] = None
    declared: Optional[Build] = None
    declared_from: Optional[str] = None
    header_agrees: Optional[bool] = None  # package addition: null when the header has no contig lengths (the spec's examples show true and false only)
    verified: bool = False
    design: Optional[BuildDesign] = None
    evidence: dict[str, BuildEvidence] = Field(default_factory=dict)


class Counts(_M):
    records: int = 0
    snv: int = 0
    indel: int = 0
    mnv: int = 0  # package addition: records = snv + indel + mnv
    split_multiallelic: int = 0
    unnormalisable: int = 0


class SexReport(_M):
    declared: Optional[str] = None
    inferred: Optional[str] = None
    f_x_nonpar: Optional[float] = None
    y_calls: Optional[bool] = None
    state: str = "unassessable"


class QcRow(_M):
    metric: str
    value: Optional[float] = None
    stratum: Optional[str] = None
    n_ref: Optional[int] = None
    p: Optional[float] = None
    gated: bool = True
    state: QcState
    why: Optional[str] = None
    sample: Optional[str] = None  # package addition: pseudonym (S1, S2 ...) for a multi-sample file


class Finding(_M):
    code: str
    text: str


class Permits(_M):
    singleton: Permit = "n/a"
    recessive: Permit = "n/a"
    denovo: Permit = "n/a"
    segregation: Permit = "n/a"
    mito: Permit = "n/a"


class Relatedness(_M):
    a: str
    b: str
    kinship: Optional[float] = None
    mendel_error_rate: Optional[float] = None
    state: str


class ResolvesWith(_M):
    action: str
    quantity: Optional[float] = None


class AbstentionRecord(_M):
    code: str
    message: str
    resolves_with: list[ResolvesWith] = Field(default_factory=list)


class ResourceRow(_M):
    name: str
    version: str
    released: Optional[str] = None
    sha256: Optional[str] = None
    retrieved_utc: str


class RiskLedger(_M):
    stage: str = STAGE
    alpha_spent: float = 0.0
    guarantee: Literal["stratum", "marginal", "none"] = "none"
    stratum: Optional[str] = None
    n_cal: Optional[int] = None


class Egress(_M):
    requests: int = 0
    ledger: list[dict[str, Any]] = Field(default_factory=list)


class RecordQcSummary(_M):
    """Package addition: how many records were kept, flagged or dropped, by reason code. No coordinate, no key, no sample."""

    thresholds_name: str
    thresholds_version: str
    thresholds_hash: str
    kept: int = 0
    flagged: int = 0
    dropped: int = 0
    by_reason: dict[str, int] = Field(default_factory=dict)


class Degraded(_M):
    """Package addition: a pinned asset that could not be used (S02 section 7: hash mismatch or missing asset caps the tier at B)."""

    code: str
    text: str


class S02Report(_M):
    """The egress-safe aggregate (S02 section 2). It has no coordinates, names, per-sample vectors or digests of a person's data."""

    synthetic: Optional[bool] = None
    stage: str = STAGE
    notice: str = NOTICE
    verdict: Literal["pass", "abstained"]
    qc_tier: Optional[Tier] = None
    qc_scope: Literal["vcf-derived only"] = "vcf-derived only"
    build: BuildReport
    assay: Optional[str] = None
    counts: Counts
    lift: Optional[dict[str, Any]] = None
    sex: SexReport
    qc: list[QcRow] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    permits: dict[str, Permit] = Field(default_factory=dict)  # empty when the run abstained (as in the S02 conflict example)
    relatedness: list[Relatedness] = Field(default_factory=list)
    abstentions: list[AbstentionRecord] = Field(default_factory=list)
    resources: list[ResourceRow] = Field(default_factory=list)
    risk_ledger: RiskLedger = Field(default_factory=RiskLedger)
    egress: Egress = Field(default_factory=Egress)
    record_qc: Optional[RecordQcSummary] = None
    degraded: list[Degraded] = Field(default_factory=list)
    pipeline: Optional[dict[str, Any]] = None  # SB1 2a fingerprint summary (closed vocabulary, no text from the file)


# --- declared inputs (S02 section 2: attested, never verified) ----------------------------------------------------------------------------------


class LabQc(_M):
    contamination: Optional[float] = Field(default=None, ge=0.0, le=1.0)  # a fraction, for example 0.01
    source: Optional[str] = None


class PedMember(_M):
    """One pedigree row. `id` is the sample name as written in the file; the report never repeats it (S1, S2 ... are used instead)."""

    id: str
    father: Optional[str] = None
    mother: Optional[str] = None
    sex: Literal["M", "F", "unknown"] = "unknown"


class Declared(_M):
    build: Optional[Build] = None
    sex: Optional[Literal["M", "F"]] = None  # the sex of the first sample
    assay: Optional[str] = None
    pedigree: list[PedMember] = Field(default_factory=list)
    lab_qc: Optional[LabQc] = None
    caller_family: Optional[str] = None


# --- the in-memory handle -------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SampleCall:
    """One sample's call at one variant: genotype alleles (0 reference, 1 this ALT, None missing), depth, quality and allele depths."""

    gt: Optional[tuple[Optional[int], ...]]
    dp: Optional[int] = None
    gq: Optional[int] = None
    ad: Optional[tuple[int, ...]] = None  # (reference depth, this ALT depth)


@dataclass(frozen=True)
class S02Variant:
    """One normalised, biallelic variant. Integration shim: S03 has no package yet, so this is the shape S02 section 2 gives for `VariantSet.variants`.

    `id` is `chr-pos-ref-alt` from genoarch_interop. `orig` is kept when normalisation changed the record. `reasons` are the record-QC reason codes.
    """

    id: str
    contig: str
    pos: int
    ref: str
    alt: str
    variant_class: str
    disposition: str
    reasons: tuple[str, ...]
    calls: dict[str, SampleCall]
    orig: Optional[tuple[str, int, str, str]] = None


@dataclass
class VariantSet:
    """Memory-only handle for S03 on the same device (S02 section 2). It never leaves the process: pickling and JSON conversion are refused."""

    build: Optional[str]
    variants: list[S02Variant] = field(default_factory=list)
    dropped: dict[str, int] = field(default_factory=dict)  # reason code -> count; the dropped records themselves are not kept
    failed_lift: list[Any] = field(default_factory=list)
    roh_segments: list[Any] = field(default_factory=list)
    sample_map: dict[str, str] = field(default_factory=dict)  # pseudonym -> original name; never exported

    def __repr__(self) -> str:
        return f"VariantSet(build={self.build!r}, variants={len(self.variants)}, samples={len(self.sample_map)})"

    def __reduce__(self) -> Any:
        raise TypeError("a VariantSet stays in memory and cannot be pickled (S02 section 2)")

    def __getstate__(self) -> Any:
        raise TypeError("a VariantSet stays in memory and cannot be serialised (S02 section 2)")

    def to_json(self) -> str:
        raise TypeError("a VariantSet is never serialised by S02 (section 2)")
