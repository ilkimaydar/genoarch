"""The S06 contract as pydantic v2 models (S06 section 2: S06Input and S06Output), with the invariants the specification states.

Every model is immutable and rejects unknown fields. Field names follow section 2 exactly; the few extra optional fields (`bin`, `reason`, `note`, `mapping`,
`stage_note` and the L2 stamp fields of section 6) come from the specification's own worked example (S06_examples/S06_worked_example.synthetic.json) or from
section 6 and are named so in their docstrings. A JSON key that is not a Python name is an alias: `_prov` is `prov`, `from` is `from_`.
Identifier shapes are format filters, not lookups: the worked example uses SYNTH placeholders, so a real HGNC or Ensembl id and a SYNTH one both pass.
"""

from __future__ import annotations

import math
import re
from datetime import date
from typing import Annotated, Any, Literal, Optional, Union

from genoarch_interop import is_canonical_key
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from .constants import DEFAULT_ALPHA6, DEFAULT_LR_PLAUSIBLE, DEFAULT_MIN_FAMILIES

HpoId = Annotated[str, StringConstraints(pattern=r"^HP:[0-9]{7}$")]
UberonId = Annotated[str, StringConstraints(pattern=r"^(UBERON:[0-9]{7}|SYNTH:[A-Z0-9_]{1,40})$")]
ClId = Annotated[str, StringConstraints(pattern=r"^(CL:[0-9]{7}|SYNTH:[A-Z0-9_]{1,40})$")]
Symbol = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,39}$")]
HgncId = Annotated[str, StringConstraints(pattern=r"^(HGNC:[0-9]{1,8}|SYNTH:[A-Za-z0-9_]{1,30})$")]
EnsgId = Annotated[str, StringConstraints(pattern=r"^(ENSG[0-9]{11}(\.[0-9]{1,3})?|ENSG_SYNTH_[A-Za-z0-9_]{1,30})$")]
Token = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,79}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
CaseId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")]
Number = Annotated[float, Field(allow_inf_nan=False)]
Unit = Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False)]
_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
Scalar = Union[str, int, float, bool, None]


class StrictModel(BaseModel):
    """Immutable, no unknown fields, no coercion of numbers to strings."""

    # An error names the place, never the value (a value may be a genotype, a name or free text).
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True, hide_input_in_errors=True)


def real_date(text: str) -> str:
    """The text itself when it is a real calendar date written YYYY-MM-DD, else ValueError."""
    if not _DATE.match(text):
        raise ValueError("a date is written YYYY-MM-DD")
    date.fromisoformat(text)
    return text


# ----------------------------------------------------------------------------------------------------------------------- input


class Gene(StrictModel):
    """S06Input.candidates[].gene: `{ symbol, hgnc, ensg }`."""

    symbol: Symbol
    hgnc: HgncId
    ensg: EnsgId


class VariantIn(StrictModel):
    """S06Input.candidates[].variants[]: `{ id, consequence, splice_dist? }`. `id` is a canonical `chrom-pos-ref-alt` key (genoarch_interop)."""

    id: str
    consequence: Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_]{1,63}$")]
    splice_dist: Optional[Annotated[int, Field(ge=0)]] = None

    @field_validator("id")
    @classmethod
    def _canonical_key(cls, value: str) -> str:
        if not is_canonical_key(value):
            raise ValueError("a variant id is a canonical chrom-pos-ref-alt key")
        return value


class Candidate(StrictModel):
    """S06Input.candidates[]. `prior` is the S01 posterior: passed through, never multiplied in (section 2)."""

    gene: Gene
    prior: Optional[Unit] = None
    variants: tuple[VariantIn, ...] = ()

    @model_validator(mode="after")
    def _unique_variants(self) -> Candidate:
        ids = [v.id for v in self.variants]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate variant id in one candidate")
        return self


class PhenotypeIn(StrictModel):
    """S06Input.phenotype: `{ present, absent, onset }`, each a list of HPO ids."""

    present: tuple[HpoId, ...] = ()
    absent: tuple[HpoId, ...] = ()
    onset: tuple[HpoId, ...] = ()

    @model_validator(mode="after")
    def _disjoint(self) -> PhenotypeIn:
        if set(self.present) & set(self.absent):
            raise ValueError("a term cannot be both present and absent")
        return self


class TissueOverride(StrictModel):
    """S06Input.tissue_override: `{ uberon, cell_types?, stage? }`. It replaces the computed affected set (section 4.1)."""

    uberon: tuple[UberonId, ...]
    cell_types: tuple[ClId, ...] = ()
    stage: Optional[Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,40}$")]] = None


class Params(StrictModel):
    """S06Input.params: defaults alpha6 0.05, min_families 2, lr_plausible 4 (section 2)."""

    alpha6: Annotated[float, Field(gt=0.0, lt=1.0)] = DEFAULT_ALPHA6
    min_families: Annotated[int, Field(ge=1, le=4)] = DEFAULT_MIN_FAMILIES
    lr_plausible: Annotated[float, Field(gt=1.0, allow_inf_nan=False)] = DEFAULT_LR_PLAUSIBLE


class S06Input(StrictModel):
    """S06Input (section 2). `as_of` is the knowledge date D of section 6; without it the run uses the newest pins its tables hold."""

    case_id: CaseId
    as_of: Optional[str] = None
    build: Literal["GRCh38", "GRCh37"]
    phenotype: PhenotypeIn
    tissue_override: Optional[TissueOverride] = None
    candidates: tuple[Candidate, ...]
    operator_profile: Literal["non_commercial_org", "commercial"] = "commercial"
    params: Params = Params()

    @field_validator("as_of")
    @classmethod
    def _as_of_is_a_date(cls, value: Optional[str]) -> Optional[str]:
        return value if value is None else real_date(value)

    @model_validator(mode="after")
    def _unique_genes(self) -> S06Input:
        symbols = [c.gene.symbol for c in self.candidates]
        if len(set(symbols)) != len(symbols):
            raise ValueError("duplicate gene symbol among the candidates")
        return self


# ---------------------------------------------------------------------------------------------------------------------- output


class Affected(StrictModel):
    """S06Output.affected: `{ tissues, cell_types, stage, coverage_weight }` plus `mapping` and `stage_note` from the worked example."""

    tissues: tuple[UberonId, ...]
    cell_types: tuple[ClId, ...] = ()
    stage: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,40}$")]
    coverage_weight: dict[Token, Unit]
    mapping: Optional[str] = None
    stage_note: Optional[str] = None


class Evidence(StrictModel):
    """One evidence item: `{ source, version, key, value, url, persisted?, payload_sha256?, _prov }` (section 2) plus `note` from the worked example.

    Class D content is never persisted (section 3, section 12): such an item has `persisted` false and no value, only its digest and `_prov`.
    """

    source: Token
    version: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    key: Optional[Token] = None
    value: Scalar = None
    url: Optional[Annotated[str, StringConstraints(max_length=300)]] = None
    persisted: Optional[bool] = None
    payload_sha256: Optional[Digest] = None
    prov: Optional[Annotated[int, Field(ge=1)]] = Field(default=None, alias="_prov")
    note: Optional[Annotated[str, StringConstraints(max_length=300)]] = None

    @field_validator("value")
    @classmethod
    def _finite(cls, value: Scalar) -> Scalar:
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("a value is finite")
        return value

    @model_validator(mode="after")
    def _class_d_holds_no_value(self) -> Evidence:
        if self.persisted is False and self.value is not None:
            raise ValueError("an item that is not persisted holds no value")
        if self.value is not None and self.key is None:
            raise ValueError("a value needs a key")
        return self


class FamilyOut(StrictModel):
    """One evidence family of one gene: `{ name, llr, ci80, n_cal, evidence }` (section 2) plus `bin` and `reason` from the worked example.

    `llr` is the natural log of a likelihood ratio. A family with no LLR says why in `reason`.
    """

    name: Literal["expression", "network", "organism", "variant_effect"]
    llr: Optional[Number] = None
    ci80: Optional[tuple[Number, Number]] = None
    n_cal: Optional[Annotated[int, Field(ge=0)]] = None
    bin: Optional[Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9+_.-]{1,40}$")]] = None
    evidence: tuple[Evidence, ...] = ()
    reason: Optional[Annotated[str, StringConstraints(max_length=300)]] = None

    @model_validator(mode="after")
    def _consistent(self) -> FamilyOut:
        if self.llr is None:
            if self.ci80 is not None:
                raise ValueError("a family without an LLR has no interval")
            if not self.reason:
                raise ValueError("a family without an LLR says why")
        else:
            if self.ci80 is None:
                raise ValueError("a family with an LLR has an interval")
            lo, hi = self.ci80
            if lo > hi or not lo - 0.0051 <= self.llr <= hi + 0.0051:
                raise ValueError("the interval is ordered and holds the LLR")
        return self


class ResolveStep(StrictModel):
    """One entry of `resolves_with`: `{ action, quantity? }` (section 2)."""

    action: Annotated[str, StringConstraints(min_length=3, max_length=200)]
    quantity: Optional[Annotated[int, Field(ge=1)]] = None


class AbstentionOut(StrictModel):
    """One entry of `abstentions`: `{ code, message, resolves_with }` (section 2, section 5)."""

    code: Literal["TISSUE_NOT_COVERED", "FAMILY_COVERAGE_LOW", "INCONCLUSIVE", "IMPLAUSIBLE_WITHHELD", "LICENCE_GATE"]
    message: Annotated[str, StringConstraints(min_length=10, max_length=900)]
    resolves_with: tuple[ResolveStep, ...] = ()


class VerdictOut(StrictModel):
    """One element of `verdicts` (section 2). Invariants from sections 1, 4.6 and 5: unassessable is the default; an abstention explains every
    unassessable verdict; plausible and implausible carry an LLR with an interval; plausible needs a lower bound above 0 (a likelihood ratio above 1)."""

    gene: Symbol
    verdict: Literal["plausible", "implausible", "unassessable"]
    llr: Optional[Number] = None
    llr_ci80: Optional[tuple[Number, Number]] = None
    families: tuple[FamilyOut, ...] = ()
    abstentions: tuple[AbstentionOut, ...] = ()

    @model_validator(mode="after")
    def _invariants(self) -> VerdictOut:
        if (self.llr is None) != (self.llr_ci80 is None):
            raise ValueError("llr and llr_ci80 are both set or both null")
        if self.llr_ci80 is not None and self.llr_ci80[0] > self.llr_ci80[1]:
            raise ValueError("the interval is ordered")
        names = [f.name for f in self.families]
        if len(set(names)) != len(names):
            raise ValueError("one entry per family")
        codes = [a.code for a in self.abstentions]
        gate_only = all(code == "LICENCE_GATE" for code in codes)
        if self.verdict == "unassessable":
            if not codes or gate_only:
                raise ValueError("an unassessable verdict names the reason that stopped it")
        else:
            if self.llr is None or self.llr_ci80 is None:
                raise ValueError("a plausible or implausible verdict carries an LLR with an interval")
            if not gate_only:
                raise ValueError("a plausible or implausible verdict carries no abstention except a licence gate")
            counted = [f for f in self.families if f.llr is not None]
            if self.verdict == "plausible" and not (self.llr_ci80[0] > 0 and any(f.name != "network" for f in counted)):
                raise ValueError("plausible needs an interval above 0 and a family other than network")
            if self.verdict == "implausible" and self.llr >= 0:
                raise ValueError("implausible needs a negative LLR")
        if "IMPLAUSIBLE_WITHHELD" in codes and self.verdict != "unassessable":
            raise ValueError("a withheld implausible verdict is unassessable")
        return self


class ResourceStamp(StrictModel):
    """S06Output.resources[]: `{ name, version, licence_class, attribution_req? }`, plus the stamp fields of section 6 (release date, retrieval time,
    pin kind) and `persisted` from the worked example, all optional."""

    name: Token
    version: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    licence_class: Literal["A", "B", "C", "D"]
    attribution_req: Optional[Annotated[str, StringConstraints(max_length=500)]] = None
    persisted: Optional[bool] = None
    release_date: Optional[str] = None
    retrieved_at: Optional[str] = None
    pin_kind: Optional[Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,30}$")]] = None

    @field_validator("release_date")
    @classmethod
    def _date(cls, value: Optional[str]) -> Optional[str]:
        return value if value is None else real_date(value)


class ModuleBlock(StrictModel):
    """run_flags.modules_blocked[]: `{ module, reason }`."""

    module: Token
    reason: Annotated[str, StringConstraints(min_length=3, max_length=300)]


class RunFlags(StrictModel):
    """S06Output.run_flags: `{ licence_taint?, modules_blocked, stale_evidence }`."""

    licence_taint: Optional[Literal["CC-BY-SA-3.0"]] = None
    modules_blocked: tuple[ModuleBlock, ...] = ()
    stale_evidence: bool = False


class RiskLedger(StrictModel):
    """S06Output.risk_ledger (L1): `{ stage, alpha_spent, guarantee, stratum, n_cal }`."""

    stage: Literal["S06"] = "S06"
    alpha_spent: Optional[Annotated[float, Field(ge=0.0, le=1.0)]] = None
    guarantee: Literal["stratum", "marginal", "none"]
    stratum: Optional[Token] = None
    n_cal: Optional[Annotated[int, Field(ge=0)]] = None

    @model_validator(mode="after")
    def _guarantee_needs_spend(self) -> RiskLedger:
        if self.guarantee == "none" and self.alpha_spent is not None:
            raise ValueError("no guarantee, no spent budget")
        if self.guarantee != "none" and self.alpha_spent is None:
            raise ValueError("a guarantee names the budget it spent")
        return self


class GraphEdge(StrictModel):
    """S06Output.graph_edges[] (L3): `{ from, to, type, source, date, stage }`."""

    from_: Token = Field(alias="from")
    to: Token
    type: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{2,60}$")]
    source: Token
    date: str
    stage: Literal["S06"] = "S06"

    @field_validator("date")
    @classmethod
    def _date(cls, value: str) -> str:
        return real_date(value)


class S06Output(StrictModel):
    """S06Output (section 2) with the research-use-only notice every report carries (section 12)."""

    notice: Annotated[str, StringConstraints(min_length=20)]
    affected: Affected
    verdicts: tuple[VerdictOut, ...]
    resources: tuple[ResourceStamp, ...] = ()
    run_flags: RunFlags = RunFlags()
    risk_ledger: RiskLedger
    graph_edges: tuple[GraphEdge, ...] = ()

    @model_validator(mode="after")
    def _checks(self) -> S06Output:
        genes = [v.gene for v in self.verdicts]
        if len(set(genes)) != len(genes):
            raise ValueError("one verdict per gene")
        if "implausible" in (v.verdict for v in self.verdicts) and self.risk_ledger.guarantee == "none":
            raise ValueError("an implausible verdict needs a guarantee in the ledger")
        return self


KEEP_NULL = frozenset({"llr", "llr_ci80", "value", "alpha_spent"})
"""Keys whose null is part of the contract (section 2 writes `llr: number|null`); every other null is an absent optional field and is left out."""


def prune(node: Any) -> Any:
    """Drop null-valued optional keys from a dumped model, keeping the ones in KEEP_NULL. Order of keys is not changed."""
    if isinstance(node, dict):
        return {k: prune(v) for k, v in node.items() if v is not None or k in KEEP_NULL}
    if isinstance(node, (list, tuple)):
        return [prune(v) for v in node]
    return node


def to_jsonable(model: BaseModel) -> dict[str, Any]:
    """The JSON form of a model: aliases (`_prov`, `from`) as keys, absent optional fields left out, floats as they are."""
    return prune(model.model_dump(mode="json", by_alias=True))
