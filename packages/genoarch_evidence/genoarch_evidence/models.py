"""Typed models: the evidence item, the input contract of S04 section 2, and the small upstream shims.

`EvidenceItem` holds what S04 section 2 lists for an evidence entry (criterion code, strength, points, status, source) plus the example's `direction` and
`automation`, and the two things this task adds: an as-of date and who asserted the item. All models are immutable, reject unknown fields, and screen
free-text-like fields with the identifier filter of `genoarch_schema` (an email address, a government or record number or a phone number is refused).

Integration shims (no package exists for S03 yet): `S03Variant`, `S03Vep`, `S03Freq` and `S03Clinvar` follow the S03 contract (S03 section 2) and the
S04 input line of S04 section 2. Fields that S03 does not list and that S04 needs are marked UNVERIFIED below; they are optional and absent means
"not supplied", never "false".
"""

from __future__ import annotations

import re
from enum import Enum
from typing import Any, Literal, Optional

from genoarch_interop import is_canonical_key
from genoarch_schema import identifier_shape
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .codes import AUTOMATED_CODES, ENTERED_CODES
from .points import DEFAULT_C, DEFAULT_PRIOR, STRENGTH_POINTS
from .tables import BANDS

_DATE = re.compile(r"^[0-9]{4}-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12][0-9]|3[01]))?$")
# Predictors whose score is scaled to 0 to 1 (probability-like, or a delta score for SpliceAI).
# The ranges come from general knowledge, not from the specification: UNVERIFIED.
UNIT_INTERVAL_PREDICTORS = ("alphamissense", "revel", "vest4", "mutpred2", "varity_r", "spliceai")
AS_OF_SHAPE = _DATE  # public name for the screen of person-entered items (a date or a month)
_DAY = re.compile(r"^[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])$")
_CODE = re.compile(r"^[A-Z]{2,3}[0-9]{1,2}$")
_REF = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{1,39}$")
_CASE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{1,63}$")
_GENE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,31}$")
CITATION = re.compile(r"^(?:doi:10\.[0-9]{4,9}/[A-Za-z0-9._;()/:+\-]{1,100}|pmid:[1-9][0-9]{0,8}|pmcid:PMC[1-9][0-9]{0,8})$")


class Base(BaseModel):
    """Immutable, no unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Strength(str, Enum):
    """Evidence strength labels and their points (S04 section 4.5)."""

    SUPPORTING = "supporting"
    MODERATE = "moderate"
    STRONG = "strong"
    VERY_STRONG = "very_strong"

    @property
    def points(self) -> int:
        return STRENGTH_POINTS[self.value]


class Direction(str, Enum):
    """The direction an item pushes: towards the pathogenic or the benign end of the points scale."""

    PATHOGENIC = "pathogenic"
    BENIGN = "benign"

    @property
    def sign(self) -> int:
        return 1 if self is Direction.PATHOGENIC else -1


def strength_for_points(points: int) -> Strength:
    """Label for a signed point value. 3 points has no named strength in S04 section 4.5; it is labelled moderate (the lower neighbour) and the points carry
    the number."""
    size = abs(points)
    if size >= 8:
        return Strength.VERY_STRONG
    if size == 4:
        return Strength.STRONG
    if size in (2, 3):
        return Strength.MODERATE
    return Strength.SUPPORTING


def _screen(text: str) -> str:
    if identifier_shape(text, digit_runs=False, phone=False) is not None:
        raise ValueError("looks like a personal identifier")
    return text


class EvidenceItem(Base):
    """One piece of evidence for one variant.

    `points` is signed (positive towards pathogenic). `status` is `met` (the only status that scores; criteria that were not evaluated are listed apart).
    `automation` is `auto` for a rule of this package and `person` for an item that a person entered. `asserted_by` says who stands behind it: `software_rule`
    or `person`; `asserted_by_ref` is the pseudonymous reference of that person (a reviewer token, never a name or an address). `as_of` is the date the
    evidence is current to: the date of the table or resource that a rule used, or the date a person gives for theirs (`YYYY-MM-DD`, or `YYYY-MM`).
    """

    code: str
    direction: Direction
    strength: Strength
    points: int
    status: Literal["met"] = "met"
    automation: Literal["auto", "person"]
    asserted_by: Literal["software_rule", "person"]
    asserted_by_ref: Optional[str] = None
    source: str = Field(min_length=1, max_length=200)
    as_of: Optional[str] = None
    detail: Optional[dict[str, Any]] = None

    @field_validator("code")
    @classmethod
    def _code(cls, value: str) -> str:
        if not _CODE.match(value):
            raise ValueError("criterion code shape")
        return value

    @field_validator("source")
    @classmethod
    def _source(cls, value: str) -> str:
        return _screen(value)

    @field_validator("as_of")
    @classmethod
    def _as_of(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not _DATE.match(value):
            raise ValueError("as_of must be YYYY-MM-DD or YYYY-MM")
        return value

    @field_validator("asserted_by_ref")
    @classmethod
    def _ref(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            if not _REF.match(value):
                raise ValueError("reviewer reference shape")
            _screen(value)
        return value

    @model_validator(mode="after")
    def _consistent(self) -> "EvidenceItem":
        if self.points == 0 or (self.points > 0) != (self.direction is Direction.PATHOGENIC):
            raise ValueError("points must be non-zero and carry the sign of the direction")
        if abs(self.points) > 8:
            raise ValueError("points are at most 8 in size")
        if (self.automation == "person") != (self.asserted_by == "person"):
            raise ValueError("automation and asserted_by must agree")
        if self.asserted_by == "person" and self.asserted_by_ref is None:
            raise ValueError("a person-asserted item needs the reviewer reference")
        if self.asserted_by == "software_rule" and self.asserted_by_ref is not None:
            raise ValueError("a software rule has no reviewer reference")
        if self.automation == "auto" and self.code not in AUTOMATED_CODES:
            raise ValueError("the software does not assert this criterion; only a person can enter it")
        if self.automation == "person" and self.code not in ENTERED_CODES:
            raise ValueError("this criterion cannot be entered by a person in this release")
        return self


# ---- upstream shims (S03) ----------------------------------------------------------------------------------------------------------------------


class S03Vep(Base):
    """`vep` block of an S03 variant (S03 section 2: gene, mane_select, consequence, impact, hgvsc, hgvsp). `lof`, `nmd` and `in_repeat_region` are
    not in S03's list: they stand for the VEP `LoF` and `NMD` flags (S04 section 3.2) and for a repeat-region annotation; UNVERIFIED as field names.

    `mane_select`, `hgvsc` and `hgvsp` are data: their text is copied unchanged into `variants[].hgvs` and is not checked here; show it as a data field,
    never as prose or as a message (review VER12-022)."""

    gene: str
    mane_select: Optional[str] = None
    consequence: str = Field(min_length=1, max_length=120)
    impact: Optional[str] = None
    hgvsc: Optional[str] = None
    hgvsp: Optional[str] = None
    lof: Optional[Literal["HC", "LC"]] = None
    nmd: Optional[bool] = None
    in_repeat_region: Optional[bool] = None

    @field_validator("gene")
    @classmethod
    def _gene(cls, value: str) -> str:
        if not _GENE.match(value):
            raise ValueError("gene symbol shape")
        return value


class S03Freq(Base):
    """`freq` block as S04 reads it (S04 section 2: state, pm2_eligible, ba1_candidate, bs1_candidate; the example adds `dataset`).

    S03 section 5 (line 86): Step 4 receives `pm2_eligible` only for RARE_RESOLVED, and `ba1_candidate` or `bs1_candidate` for COMMON.
    """

    dataset: Optional[str] = None
    state: Literal["COMMON", "RARE_RESOLVED", "UNRESOLVED_ANCESTRY", "UNRESOLVED_SPARSE"]
    pm2_eligible: bool = False
    ba1_candidate: bool = False
    bs1_candidate: bool = False

    @model_validator(mode="after")
    def _flags(self) -> "S03Freq":
        if self.pm2_eligible and self.state != "RARE_RESOLVED":
            raise ValueError("pm2_eligible needs state RARE_RESOLVED")
        if (self.ba1_candidate or self.bs1_candidate) and self.state != "COMMON":
            raise ValueError("ba1_candidate and bs1_candidate need state COMMON")
        return self


class S03Clinvar(Base):
    """`clinvar` block (S03 section 2). Carried for the record; no criterion of this release uses it (PP5 and BP6 are withheld by design, S04 4.4)."""

    vcv: Optional[str] = None
    class_: Optional[str] = Field(default=None, alias="class")
    review_status: Optional[str] = None
    stars: Optional[int] = Field(default=None, ge=0, le=4)
    last_evaluated: Optional[str] = None
    pinned: Optional[bool] = None

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)


class S03Variant(Base):
    """One variant as S04 receives it. `scores` holds predictor scores (name to number): the offline stand-in for the VEP lookup of backlog S4-05."""

    id: str
    vep: S03Vep
    freq: Optional[S03Freq] = None
    clinvar: Optional[S03Clinvar] = None
    scores: dict[str, float] = Field(default_factory=dict)

    @field_validator("id")
    @classmethod
    def _id(cls, value: str) -> str:
        if not is_canonical_key(value):
            raise ValueError("variant id must be a canonical chrom-pos-ref-alt key")
        return value

    @field_validator("scores", mode="before")
    @classmethod
    def _scores_raw(cls, value: Any) -> Any:
        """A score is a plain number (not a string or a boolean); a predictor that is scaled to the unit interval refuses a value outside it, so that a unit
        mix-up (93 for 0.93) cannot become the strongest evidence."""
        if isinstance(value, dict):
            for name, score in value.items():
                if isinstance(score, bool) or not isinstance(score, (int, float)):
                    raise ValueError("scores must be numbers")
                if name in UNIT_INTERVAL_PREDICTORS and not 0.0 <= score <= 1.0:
                    raise ValueError("score outside the range of its predictor")
        return value

    @field_validator("scores")
    @classmethod
    def _scores(cls, value: dict[str, float]) -> dict[str, float]:
        for name, score in value.items():
            if not re.match(r"^[a-z][a-z0-9_]{1,31}$", name) or score != score or score in (float("inf"), float("-inf")):
                raise ValueError("scores must be named finite numbers")
        return value


class GeneContext(Base):
    """`gene_context[gene]` (S04 section 2: moi, mechanism). `mechanism_set`, `pvs1_allowed` and `pp3_cap` are the fields S04's sub-step 4e adds (SB4
    section 2); `mechanism_set` is informational here (the engine reads `mechanism`, `pvs1_allowed` and `pp3_cap`)."""

    moi: Optional[str] = None
    mechanism: Literal["LoF", "GoF", "DN", "unknown"] = "unknown"
    mechanism_set: Optional[tuple[Literal["LoF", "GoF", "DN"], ...]] = None
    pvs1_allowed: Optional[bool] = None
    pp3_cap: Optional[Literal["supporting"]] = None
    loeuf: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    constraint_release: Optional[str] = None


class Params(Base):
    """`params` of S04 section 2 (ruleset, spec_id, primary_predictor, licence_mode, prior, c) plus the example's `second_predictor`."""

    ruleset: str = "tavtigian2020_points@1"
    spec_id: Optional[str] = Field(default=None, max_length=64)
    primary_predictor: str = "alphamissense"
    second_predictor: Optional[str] = None
    licence_mode: Literal["open_only", "academic_nc", "byo"] = "open_only"
    prior: float = Field(default=DEFAULT_PRIOR, gt=0.0, lt=1.0)
    c: float = Field(default=DEFAULT_C, gt=1.0)

    @field_validator("primary_predictor", "second_predictor")
    @classmethod
    def _calibrated(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in BANDS:
            raise ValueError("a predictor for PP3/BP4 must have a calibration table")
        return value

    @field_validator("spec_id")
    @classmethod
    def _spec(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not re.match(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$", value):
            raise ValueError("spec id shape")
        return value


class S04Input(Base):
    """S04 section 2 `S04Input`. `user_evidence` is kept raw: each item is checked on its own by `entered.screen_user_evidence`, so one bad item is refused
    by itself and never fails the run. `models` (S03's inheritance models) is carried and unused: it feeds sub-step 4f."""

    case_id: str
    as_of: Optional[str] = None
    build: Literal["GRCh38", "GRCh37"] = "GRCh38"
    variants: list[S03Variant] = Field(min_length=1, max_length=200)
    models: Optional[dict[str, Any]] = None
    gene_context: dict[str, GeneContext] = Field(default_factory=dict)
    user_evidence: list[Any] = Field(default_factory=list, max_length=1000)
    params: Params = Field(default_factory=Params)

    @field_validator("case_id")
    @classmethod
    def _case(cls, value: str) -> str:
        if not _CASE_ID.match(value):
            raise ValueError("case id shape")
        return _screen(value)

    @field_validator("as_of")
    @classmethod
    def _asof(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not _DAY.match(value):
            raise ValueError("as_of must be YYYY-MM-DD")
        return value

    @model_validator(mode="after")
    def _unique(self) -> "S04Input":
        ids = [v.id for v in self.variants]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate variant ids")
        return self
