"""Contract models of sub-step 4a (SB3 section 2: S4aInput and S4aOutput) plus the two local shims it needs.

Integration shims (marked in the README): `S20ChrMEvent` stands for one entry of `S20Output.handoffs.to_step4[]`, whose fields S20 does not list
(S20 section 4.6 only says S20 hands chrM events to Step 4), so the fields here follow the SB3 example (`start`, `end`, `hf`) plus a breakpoint interval.
`GeneSpan` and `FrequencyTable` stand for the pinned rCRS annotation and gnomAD mtDNA tables of SB3-04, which are LICENCE-flagged and not built.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Literal, Optional, Tuple, Union

from pydantic import Field, field_validator, model_validator

from .common import Abstention, Strict, check_date_field, is_digest
from .mt_reference import BASES, RCRS_LENGTH
from .mt_spec import SPEC_ID, STRENGTHS

_CITATION = re.compile(r"^(PMID:[0-9]{1,9}|DOI:10\.[0-9]{4,9}/[^\s]{1,100}|SYN:[0-9]{1,9})$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_CALL_FIELDS = ("pos", "ref", "alt", "hf", "depth", "tissue", "filters")


class MtCall(Strict):
    """One external caller record (SB3 section 2 `calls`). `hf` is the heteroplasmy fraction from 0 to 1; None means the caller gave none."""

    pos: int
    ref: str
    alt: str
    hf: Optional[float] = None
    depth: Optional[int] = None
    tissue: Optional[str] = None
    filters: Tuple[str, ...] = ()

    @field_validator("pos")
    @classmethod
    def _pos_in_range(cls, value: int) -> int:
        if not 1 <= value <= RCRS_LENGTH:
            raise ValueError("position must be from 1 to 16569")
        return value

    @field_validator("ref", "alt")
    @classmethod
    def _single_base(cls, value: str) -> str:
        if value not in BASES:
            raise ValueError("ref and alt must each be one base from A, C, G, T (other variant types are not handled: SB3 gives no rule)")
        return value

    @field_validator("hf")
    @classmethod
    def _hf_in_range(cls, value: Optional[float]) -> Optional[float]:
        if value is not None and not 0.0 <= value <= 1.0:
            raise ValueError("hf must be a fraction from 0 to 1")
        return value

    @field_validator("tissue")
    @classmethod
    def _tissue_name(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not _NAME.match(value):
            raise ValueError("tissue is a short name, not free text")
        return value

    @field_validator("filters")
    @classmethod
    def _filter_names(cls, value: Tuple[str, ...]) -> Tuple[str, ...]:
        if any(not _NAME.match(item) for item in value):
            raise ValueError("a filter is a short name")
        return value

    @model_validator(mode="after")
    def _ref_differs(self) -> "MtCall":
        if self.ref == self.alt:
            raise ValueError("ref and alt must differ")
        return self


class S20ChrMEvent(Strict):
    """Integration shim for one S20 chrM deletion hand-off. `ci_start` and `ci_end` are breakpoint uncertainty in bases (0 means precise)."""

    id: str
    type: Literal["DEL"] = "DEL"
    start: int
    end: int
    hf: Optional[float] = None
    ci_start: int = 0
    ci_end: int = 0
    tissue: Optional[str] = None

    @field_validator("id")
    @classmethod
    def _id_shape(cls, value: str) -> str:
        if not _NAME.match(value):
            raise ValueError("event id is a short name")
        return value

    @field_validator("start", "end")
    @classmethod
    def _positions(cls, value: int) -> int:
        if not 1 <= value <= RCRS_LENGTH:
            raise ValueError("position must be from 1 to 16569")
        return value

    @field_validator("ci_start", "ci_end")
    @classmethod
    def _ci(cls, value: int) -> int:
        if value < 0 or value > RCRS_LENGTH:
            raise ValueError("breakpoint uncertainty must be from 0 to 16569 bases")
        return value

    @field_validator("hf")
    @classmethod
    def _hf_in_range(cls, value: Optional[float]) -> Optional[float]:
        if value is not None and not 0.0 <= value <= 1.0:
            raise ValueError("hf must be a fraction from 0 to 1")
        return value

    @field_validator("tissue")
    @classmethod
    def _tissue_name(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not _NAME.match(value):
            raise ValueError("tissue is a short name, not free text")
        return value


class Haplogroup(Strict):
    """Imported haplogroup call (SB3 section 2 `qc_imports.haplogroup`). The meaning of `quality` is UNVERIFIED, so it is shown and never thresholded."""

    name: str
    quality: Optional[Union[float, str]] = None
    tool: Optional[str] = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        if not _NAME.match(value):
            raise ValueError("haplogroup name is a short name")
        return value


class QcImports(Strict):
    """Imported QC (SB3 section 2 `qc_imports`). contamination None means unknown, which is not the same as none."""

    haplogroup: Optional[Haplogroup] = None
    contamination: Optional[Literal["none", "suspected"]] = None


class GeneSpan(Strict):
    """One gene of the rCRS annotation (integration shim for the pinned table of SB3-04). `control` regions are not genes for PVS1."""

    name: str
    start: int
    end: int
    kind: Literal["protein", "tRNA", "rRNA", "control"]

    @field_validator("name")
    @classmethod
    def _gene_name(cls, value: str) -> str:
        if not _NAME.match(value):
            raise ValueError("gene name is a short name")
        return value

    @field_validator("start", "end")
    @classmethod
    def _positions(cls, value: int) -> int:
        if not 1 <= value <= RCRS_LENGTH:
            raise ValueError("position must be from 1 to 16569")
        return value


class FrequencyTable(Strict):
    """Injected allele counts per variant id for one source (shim for SB3-04). `complete` says an id absent from `counts` was seen in no genome.

    `table_digest` is the SHA-256 of the pinned file the counts came from; `released` is its release date when known.
    """

    source: Literal["gnomad_v3.1"] = "gnomad_v3.1"
    n: int
    counts: Dict[str, int]
    complete: bool = False
    table_digest: Optional[str] = None
    released: Optional[str] = None

    @field_validator("n")
    @classmethod
    def _n_positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError("n must be at least 1")
        return value

    @field_validator("table_digest")
    @classmethod
    def _digest(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not is_digest(value):
            raise ValueError("table_digest must be 64 lower-case hex characters")
        return value

    @field_validator("released")
    @classmethod
    def _released(cls, value: Optional[str]) -> Optional[str]:
        return check_date_field(value, "released")

    @model_validator(mode="after")
    def _counts_valid(self) -> "FrequencyTable":
        for name, count in self.counts.items():
            if count < 0 or count > self.n:
                raise ValueError("an allele count is from 0 to n")
            if not _NAME.match(name):
                raise ValueError("a count key is a variant id")
        return self


class UserEvidence(Strict):
    """Human-entered evidence (S04 `user_evidence`: variant, code, strength, citation) plus the criterion form fields (`form`)."""

    variant: str
    code: str
    strength: str
    citation: str
    form: Dict[str, Any] = {}

    @field_validator("code")
    @classmethod
    def _code(cls, value: str) -> str:
        if not re.match(r"^(PVS1|P[SMP][1-6]|BA1|B[SP][1-7])$", value):
            raise ValueError("code is an ACMG criterion code such as PS3 or BP4")
        return value

    @field_validator("strength")
    @classmethod
    def _strength(cls, value: str) -> str:
        if value not in STRENGTHS:
            raise ValueError("strength is one of " + ", ".join(STRENGTHS))
        return value

    @field_validator("citation")
    @classmethod
    def _citation(cls, value: str) -> str:
        if not _CITATION.match(value):
            raise ValueError("citation is a PMID, a DOI or a SYN id, written PMID:n, DOI:10.x/y or SYN:n")
        return value


class S4aParams(Strict):
    """SB3 section 2 `params`. `freq_source` defaults to none: SB3-D2 keeps chrM frequency criteria person-entered until O3 is settled."""

    spec_id: Literal["mtdna_mseqdr_2020"] = SPEC_ID
    freq_source: Literal["gnomad_v3.1", "none"] = "none"
    field_map: Dict[str, str] = {}
    spec_released: Optional[str] = None  # release dates of the specification and of the table are UNVERIFIED (SB3 section 6); supplied by the owner

    @field_validator("spec_released")
    @classmethod
    def _spec_released(cls, value: Optional[str]) -> Optional[str]:
        return check_date_field(value, "spec_released")

    @field_validator("field_map")
    @classmethod
    def _field_map(cls, value: Dict[str, str]) -> Dict[str, str]:
        for target, source in value.items():
            if target not in _CALL_FIELDS:
                raise ValueError("field_map targets must be call fields: " + ", ".join(_CALL_FIELDS))
            if not _NAME.match(source):
                raise ValueError("field_map sources are short caller field names")
        return value


class S4aInput(Strict):
    """SB3 section 2 `S4aInput`. `reference_length` carries the chrM length the caller used (not in the SB3 contract; the SB3 example has it)."""

    case_id: str
    as_of: Optional[str] = None
    build: str = "rCRS"
    reference_length: Optional[int] = None
    calls: Tuple[MtCall, ...] = ()
    events: Tuple[S20ChrMEvent, ...] = ()
    qc_imports: QcImports = QcImports()
    user_evidence: Tuple[UserEvidence, ...] = ()
    params: S4aParams = S4aParams()
    genes: Tuple[GeneSpan, ...] = ()
    frequency: Optional[FrequencyTable] = None
    haplogroup_markers: Dict[str, Tuple[str, ...]] = {}

    @field_validator("as_of")
    @classmethod
    def _as_of(cls, value: Optional[str]) -> Optional[str]:
        return check_date_field(value, "as_of")

    @field_validator("case_id")
    @classmethod
    def _case_id(cls, value: str) -> str:
        if not _NAME.match(value):
            raise ValueError("case_id is a short pseudonymous id")
        return value

    @model_validator(mode="after")
    def _unique_ids(self) -> "S4aInput":
        seen = [f"MT-{c.pos}-{c.ref}-{c.alt}" for c in self.calls] + [e.id for e in self.events]
        if len(seen) != len(set(seen)):
            raise ValueError("variant and event ids must be unique")
        return self


class Hf(Strict):
    """Heteroplasmy block of an output variant: value, class (adds `hf_unknown` per SB3 section 7) and tissue."""

    value: Optional[float]
    class_: Literal["homoplasmic", "heteroplasmic", "below_floor", "hf_unknown"] = Field(alias="class")
    tissue: Optional[str]


class Freq(Strict):
    """Frequency block: source, allele count, sample count and the state of the frequency evidence."""

    source: Literal["gnomad_v3.1", "none"]
    ac: Optional[int]
    n: Optional[int]
    state: str


class Evidence(Strict):
    """One S04-shaped evidence item. `points` is always None here: S04 combines the codes and no points are shown (SB3 section 4a)."""

    code: str
    strength: Optional[str]
    points: None = None
    status: Literal["automated", "person_entered", "withheld", "rejected"]
    source: str
    reasons: Tuple[str, ...] = ()


class ToS04(Strict):
    """Routing for S04's `classify`: the combining ruleset and the specification id (SB3 section 2 `to_S04`)."""

    ruleset: Literal["acmg2015_combining"]
    spec_id: Literal["mtdna_mseqdr_2020"]


class MtVariant(Strict):
    """One output variant (SB3 section 2 `variants[]`)."""

    id: str
    hgvs_m: Optional[str]
    locus: Optional[Literal["protein", "tRNA", "rRNA", "control", "deletion"]]
    gene: Optional[str]
    hf: Hf
    freq: Freq
    flags: Tuple[str, ...]
    deviations: Tuple[str, ...]
    evidence: Tuple[Evidence, ...]
    to_S04: ToS04
    entry_forms: Tuple[str, ...]


class Modality(Strict):
    """The mitochondrial modality record for S17 (SB3 section 4a Hand-offs)."""

    name: Literal["mitochondrial"] = "mitochondrial"
    status: Literal["SUCCEEDED", "ABSTAINED", "NOT_RUN"]


class S4aOutput(Strict):
    """SB3 section 2 `S4aOutput`, with the notice and the digest of the output body."""

    verdict: Literal["complete", "partial", "abstained"]
    abstentions: Tuple[Abstention, ...]
    resources: Dict[str, Any]
    qc: Dict[str, Any]
    variants: Tuple[MtVariant, ...]
    modality: Modality
    notice: str
    output_digest: str


def list_ids(output: S4aOutput) -> List[str]:
    """The variant ids of an output, in output order."""
    return [variant.id for variant in output.variants]
