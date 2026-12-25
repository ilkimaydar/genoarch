"""Strict input models of S07 section 2 and the bundle parser (research use only).

The models follow the Python sketch in S07 section 2 field by field. Unknown fields are refused, because S07 section 7 says a bundle with extra
fields (names, read ids) is refused whole with `S07-BUNDLE-INVALID` and nothing is parsed. `parse_model` raises `BundleInvalid`, which carries
the location of every problem and never a value, so a refused bundle cannot leak what it held.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date
from typing import Annotated, Any, Literal, Optional, TypeVar, Union

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from .rules import ALPHA, CONTRADICT_POWER, GATE_POWER, LR_CAP

BUNDLE_INVALID_CODE = "S07-BUNDLE-INVALID"  # S07 section 7
SYNTHETIC_HEADER_KEYS = ("_synthetic", "_label", "synthetic")  # the header of the synthetic example files; a real bundle has none of them

Prob = Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False)]
Token = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]
Symbol = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$")]
# S07 section 2 types the variant as HgvsG. Real HgvsG forms use an accession and the S05 variant id is chrom-pos-ref-alt (V01 F06); both are
# accepted as an opaque label here, and the example form `chr3:g.50000200G>A` too. Nothing in this package interprets it.
VariantLabel = Annotated[str, Field(pattern=r"^([A-Za-z0-9_.]{1,32}:g\.[0-9]+[ACGTN>_a-z0-9]{1,64}|[0-9XYM]{1,2}-[0-9]+-[ACGT]+-[ACGT]+)$")]
_TEXT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:+ -]{0,63}$")
Label = Annotated[str, Field(pattern=_TEXT.pattern)]

Mechanism = Literal["LoF_NMD", "LoF_other", "splice", "dosage", "GoF_DN", "unknown"]
LaneName = Literal["expression", "splicing", "allelic", "protein", "metabolite"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class Candidate(_Strict):
    """S07 section 2 `Candidate`: one per S05 hypothesis that carries a variant."""

    id: Token
    gene_symbol: Symbol
    variant: Optional[VariantLabel] = None
    prior: Prob
    mechanism: Mechanism
    s04_bin: Optional[Literal["low", "mid", "high"]] = None
    expected_fc: Optional[Annotated[float, Field(gt=0.0, le=1.0, allow_inf_nan=False)]] = None


class Reference(_Strict):
    """S07 section 2 `Reference`: the cohort a lane's outlier model was fitted on. `sha256` is a digest (or the word SYNTHETIC in examples)."""

    kind: Literal["byo", "public"]
    n_ref: Annotated[int, Field(ge=0)]
    sha256: Annotated[str, Field(pattern=r"^([0-9a-f]{64}|SYNTHETIC)$")]
    licence_class: Literal["A", "B", "C", "D"]
    doi: Optional[Annotated[str, Field(pattern=r"^10\.[0-9]{4,9}/[^\s]{1,100}$")]] = None
    version: Optional[Label] = None
    published_at: Optional[date] = None
    build: Label
    annotation: Label
    strand: Label
    paired: bool
    library: Literal["polyA", "ribodepleted"]
    tissue: Label


class LaneRow(_Strict):
    """S07 section 2 `LaneRow`: one pre-specified (candidate, lane) test. `p` is the raw p-value, not adjusted."""

    candidate_id: Token
    p: Prob
    effect: Annotated[float, Field(allow_inf_nan=False)]
    mu: Optional[Annotated[float, Field(ge=0.0, allow_inf_nan=False)]] = None
    phi: Optional[Annotated[float, Field(gt=0.0, allow_inf_nan=False)]] = None
    depth: Optional[Annotated[int, Field(ge=0)]] = None
    alt: Optional[Annotated[int, Field(ge=0)]] = None

    @model_validator(mode="after")
    def _alt_within_depth(self) -> "LaneRow":
        if self.alt is not None and self.depth is not None and self.alt > self.depth:
            raise ValueError("alt exceeds depth")
        return self


class Lane(_Strict):
    """S07 section 2 `Lane`: one assay lane of the researcher's pipeline. `pipeline` holds exactly tool, version and params_sha256."""

    lane: LaneName
    pipeline: dict[str, str]
    reference: Reference
    qc: dict[Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,47}$")], Union[bool, Annotated[float, Field(allow_inf_nan=False)]]]
    rows: list[LaneRow]

    @field_validator("pipeline")
    @classmethod
    def _pipeline_fields(cls, value: dict[str, str]) -> dict[str, str]:
        if set(value) != {"tool", "version", "params_sha256"}:
            raise ValueError("pipeline holds exactly tool, version and params_sha256")
        if not all(isinstance(v, str) and 1 <= len(v) <= 80 and _TEXT.match(v.replace("(", "").replace(")", "")) for v in value.values()):
            raise ValueError("pipeline values must be short plain labels")
        return value

    @field_validator("rows")
    @classmethod
    def _one_row_per_candidate(cls, rows: list[LaneRow]) -> list[LaneRow]:
        ids = [row.candidate_id for row in rows]
        if len(ids) != len(set(ids)):
            raise ValueError("a candidate has two rows in one lane")
        return rows


class S07Input(_Strict):
    """S07 section 2 `S07Input`."""

    case_id: Token
    knowledge_asof: date
    assay_date: date
    tissue: Label
    candidates: list[Candidate]
    nota_prior: Prob
    lanes: list[Lane] = Field(default_factory=list)
    alpha: Prob = ALPHA
    gate_power: Prob = GATE_POWER
    contradict_power: Prob = CONTRADICT_POWER
    lr_cap: Annotated[float, Field(gt=1.0, allow_inf_nan=False)] = LR_CAP

    @model_validator(mode="after")
    def _references_resolve(self) -> "S07Input":
        ids = [candidate.id for candidate in self.candidates]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate candidate ids")
        known = set(ids)
        lanes = [lane.lane for lane in self.lanes]
        if len(lanes) != len(set(lanes)):
            raise ValueError("a lane appears twice")
        if any(row.candidate_id not in known for lane in self.lanes for row in lane.rows):
            raise ValueError("a row names an unknown candidate")
        if self.gate_power > self.contradict_power:
            raise ValueError("gate_power exceeds contradict_power")
        return self

    @property
    def k_tests(self) -> int:
        """K: the number of pre-specified (candidate, lane) tests, every row counts (S07 section 12, "K counts every test")."""
        return sum(len(lane.rows) for lane in self.lanes)


class SampleDescriptor(_Strict):
    """INTEGRATION SHIM. S07 section 4 says the reference must match on tissue, build, annotation, strandedness, pairing and library type, but
    section 2 has no field for the sample's own values (only `tissue`). This object carries them; its field names are UNVERIFIED."""

    build: Label
    annotation: Label
    strand: Label
    paired: bool
    library: Literal["polyA", "ribodepleted"]


class BundleInvalid(ValueError):
    """The whole bundle is refused (S07 section 7, `S07-BUNDLE-INVALID`). `paths` lists where it is wrong; no value is ever repeated."""

    code = BUNDLE_INVALID_CODE

    def __init__(self, paths: list[str]):
        super().__init__(f"{BUNDLE_INVALID_CODE}: {len(paths)} problem(s) at {', '.join(paths[:12])}")
        self.paths = paths


M = TypeVar("M", bound=BaseModel)


def _strip_synthetic_header(raw: Mapping[str, Any], allow: bool) -> dict[str, Any]:
    data = dict(raw)
    present = [key for key in SYNTHETIC_HEADER_KEYS if key in data]
    if not present:
        return data
    if not allow:
        raise BundleInvalid(["<header>"])
    label = data.get("_label")
    marked = data.get("_synthetic") is True or data.get("synthetic") is True
    if not marked or (label is not None and not (isinstance(label, str) and label.startswith("SYNTHETIC") and len(label) <= 300)):
        raise BundleInvalid(["<header>"])
    for key in present:
        del data[key]
    return data


def parse_model(model: type[M], raw: Mapping[str, Any], *, allow_synthetic_header: bool = False) -> M:
    """Validate a raw mapping against a strict model, or raise `BundleInvalid`.

    `allow_synthetic_header=True` accepts (and removes) the top-level header of the synthetic example files: `_synthetic` or `synthetic` true and
    a `_label` that starts with SYNTHETIC. A real bundle has no such header, so with the default a header is itself a refusal.
    """
    if not isinstance(raw, Mapping):
        raise BundleInvalid(["<root>"])
    data = _strip_synthetic_header(raw, allow_synthetic_header)
    try:
        return model.model_validate(data)
    except ValidationError as error:
        paths = []
        for item in error.errors():
            location = [str(part) for part in item["loc"]]
            if item["type"] == "extra_forbidden":
                location = location[:-1] + ["<extra field>"]
            paths.append(".".join(location) or "<root>")
        raise BundleInvalid(sorted(set(paths))) from None
