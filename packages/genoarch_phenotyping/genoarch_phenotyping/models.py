"""Typed outputs of 1a, 1b and 1d, in the s1a, s1b and s1d shapes of S01 section 2.

Built on `genoarch_schema` (IMP01): `StrictModel` (frozen, no extra fields, errors never echo the input) and `HpoId` (`HP:` and seven digits).
The JSON form is `to_dict()`: keys are exactly the contract's, the contract's optional keys (`abstain`, `id`, `gain`) are left out when
empty, and the fields this package makes nullable (see below) are written as `null`.

Differences from the S01 section 2 contract, each also listed in the report:
* `s1a.terms[].review_reasons` (closed list) is an added field: the contract has no place for the reason a term needs review, and 1b needs
  it for the `family_history` flag.
* `s1b.flags[].code` has six codes beyond the five the spec names (rules the spec states without a code).
* `s1d.score` and `.threshold` may be null (R1.0 has no gate model), and `.conformal_set` and `.selection_record` may be absent (no conformal
  calibration exists yet; the worked example's abstain also omits the record and the set's lists).
* `s1d.reason_code` takes the closed set in `constants.REASON_CODES`.
"""
from __future__ import annotations

from typing import Annotated, Any, ClassVar, Literal, Optional

from genoarch_schema._types import HpoId, StrictModel
from pydantic import AfterValidator, Field, StrictBool, StrictInt, StringConstraints, model_serializer, model_validator

from . import constants as C

CodeStr = Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]{2,47}$")]
Visible = Annotated[str, StringConstraints(max_length=1000, pattern=r"^[^\x00-\x1f\x7f]*$")]
VisibleText = Annotated[str, StringConstraints(min_length=1, max_length=1000, pattern=r"^[^\x00-\x1f\x7f]+$")]
Unit = Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False)]
Gain = Annotated[float, Field(ge=0.0, allow_inf_nan=False)]
StratumLabel = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9*+_.|-]{1,64}$")]
Identifier = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")]
ReviewReason = Literal["negation", "uncertain", "hypothetical", "family", "low_confidence", "ambiguous"]
FlagCode = Literal[
    "over_general", "low_confidence", "obsolete_mapped", "family_history", "non_phenotypic_aspect", "antonym_pair",
    "absent_implied_by_present", "absent_folded", "replaced_chain_too_long", "replaced_by_cycle", "obsolete_no_replacement",
]
ReasonCode = Literal[
    "SET_WITHIN_KMAX", "SET_TOO_LARGE", "SET_EMPTY", "SCORE_AT_OR_ABOVE_TAU", "SCORE_BELOW_TAU", "UPSTREAM_ABSTAINED", "GATE_NOT_CALIBRATED",
]
PROCEED_CODES = (C.REASON_PROCEED_A, C.REASON_PROCEED_B)
# Cross-field rules a JSON Schema cannot state; the models enforce them and the exported schemas list them under `x-genoarch-rules`.
PHENOTYPING_RULES = {
    "S1-01": "s1a: needs_review is true exactly when review_reasons is not empty.",
    "S1-02": "s1d: a proceed verdict carries a proceed reason code, and an abstain verdict carries an abstain reason code.",
    "S1-03": "s1d: an abstain verdict carries a message.",
}


def _span(value: tuple[int, int]) -> tuple[int, int]:
    if value[0] < 0 or value[1] <= value[0]:
        raise ValueError("a span is a half-open character range with 0 <= start < end")
    return value


Span = Annotated[tuple[StrictInt, StrictInt], AfterValidator(_span)]


class ContractModel(StrictModel):
    """Base for the output objects: JSON form with the contract's optional keys left out when they are None."""

    OMIT_WHEN_NONE: ClassVar[tuple[str, ...]] = ()

    @model_serializer(mode="wrap")
    def _omit_empty_optional_keys(self, handler: Any) -> dict[str, Any]:
        data = handler(self)
        for key in self.OMIT_WHEN_NONE:
            if key in data and data[key] is None:
                del data[key]
        return data

    def to_dict(self) -> dict[str, Any]:
        """The contract's JSON object as a dict (field order as declared; use `canonical_json` for byte-stable text)."""
        return self.model_dump(mode="json", by_alias=True)


class Abstain(ContractModel):
    """`Abstain = {code, message}` of S01 section 2."""

    code: CodeStr
    message: VisibleText


# ------------------------------------------------------------------------------------------------------------------------------------ 1a
class S1aTerm(ContractModel):
    """One extracted term: grouped by id, assertion and whether the cue was about a relative."""

    id: HpoId
    label: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    assertion: Literal["present", "excluded"]
    conf: Unit
    spans: Annotated[list[Span], Field(min_length=1, max_length=500)]
    extractors: Annotated[list[Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,31}$")]], Field(min_length=1, max_length=8)]
    needs_review: StrictBool
    review_reasons: Annotated[list[ReviewReason], Field(max_length=6)] = Field(default_factory=list)

    @model_validator(mode="after")
    def _reasons_match_flag(self) -> "S1aTerm":
        if bool(self.review_reasons) != self.needs_review:
            raise ValueError(PHENOTYPING_RULES["S1-01"])
        return self


class S1aResult(ContractModel):
    """`s1a`: terms found in the text, or an abstention when too few reliable terms were found."""

    OMIT_WHEN_NONE = ("abstain",)
    terms: Annotated[list[S1aTerm], Field(max_length=2000)]
    abstain: Optional[Abstain] = None


# ------------------------------------------------------------------------------------------------------------------------------------ 1b
class Passthrough(ContractModel):
    """Metadata terms that are not ranked: inheritance, onset and modifier (clinical course is reported under modifier)."""

    inheritance: list[HpoId] = Field(max_length=100)
    onset: list[HpoId] = Field(max_length=100)
    modifier: list[HpoId] = Field(max_length=100)


class Folded(ContractModel):
    """A present ancestor `from` that was merged into a more specific present term `into`."""

    from_: HpoId = Field(alias="from")
    into: HpoId


class Flag(ContractModel):
    """A note for the person: the term (`id`) and why it is flagged (`code`); one term can carry several flags."""

    id: HpoId
    code: FlagCode


class S1bResult(ContractModel):
    """`s1b`: the normalised profile that goes to ranking, what was set aside, and why."""

    OMIT_WHEN_NONE = ("abstain",)
    present: list[HpoId] = Field(max_length=500)
    absent: list[HpoId] = Field(max_length=500)
    passthrough: Passthrough
    folded: list[Folded] = Field(max_length=2000)
    flags: list[Flag] = Field(max_length=2000)
    unresolved: list[Annotated[str, StringConstraints(max_length=C.MAX_UNRESOLVED_CHARS, pattern=r"^[^\x00-\x1f\x7f]*$")]] = Field(max_length=500)
    abstain: Optional[Abstain] = None


# ------------------------------------------------------------------------------------------------------------------------------------ 1d
class ConformalSet(ContractModel):
    """The conformal set. `diseases` and `genes` are listed only when the verdict is proceed (the worked example's abstain shows size only)."""

    OMIT_WHEN_NONE = ("diseases", "genes")
    diseases: Optional[list[Identifier]] = Field(default=None, max_length=100_000)
    genes: Optional[list[Annotated[str, StringConstraints(min_length=1, max_length=64)]]] = Field(default=None, max_length=100_000)
    size: Annotated[StrictInt, Field(ge=0)]
    alpha: Annotated[float, Field(gt=0.0, lt=1.0, allow_inf_nan=False)]
    stratum: StratumLabel


class SelectionRecord(ContractModel):
    """What the gate used for a proceed verdict: the stratum after merging, its calibration size, the quantile and the error budget spent."""

    stratum: StratumLabel
    n_cal: Annotated[StrictInt, Field(ge=0)]
    q_hat: Unit
    alpha_spent: Annotated[float, Field(ge=0.0, lt=1.0, allow_inf_nan=False)]


class NextEvidence(ContractModel):
    """A suggestion for what to add: a phenotype to examine (`id`, `gain` in bits) or, for 1a, more clinical text."""

    OMIT_WHEN_NONE = ("id", "gain")
    type: Literal["phenotype", "text"]
    id: Optional[HpoId] = None
    gain: Optional[Gain] = None


class S1dResult(ContractModel):
    """`s1d`: proceed or abstain, with the numbers and words behind it."""

    OMIT_WHEN_NONE = ("conformal_set", "selection_record")
    verdict: Literal["proceed", "abstain"]
    score: Optional[Annotated[float, Field(allow_inf_nan=False)]]
    threshold: Optional[Annotated[float, Field(allow_inf_nan=False)]]
    reason_code: ReasonCode
    message: Visible
    conformal_set: Optional[ConformalSet] = None
    next_evidence: list[NextEvidence] = Field(max_length=10)
    selection_record: Optional[SelectionRecord] = None

    @model_validator(mode="after")
    def _verdict_matches_reason(self) -> "S1dResult":
        if (self.verdict == "proceed") != (self.reason_code in PROCEED_CODES):
            raise ValueError(PHENOTYPING_RULES["S1-02"])
        if self.verdict == "abstain" and not self.message:
            raise ValueError(PHENOTYPING_RULES["S1-03"])
        return self


class Step1Result(ContractModel):
    """The three blocks this package produces, side by side; `s1c` (ranking) and `provenance` belong to other tasks."""

    OMIT_WHEN_NONE = ("s1a",)
    s1a: Optional[S1aResult] = None
    s1b: S1bResult
    s1d: S1dResult
