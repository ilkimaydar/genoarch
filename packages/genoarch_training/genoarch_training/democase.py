"""The demo-case record (SL11 section 2, `DemoCase`) and its loader (backlog B2, kind A only).

A demo case is a SYNTHETIC record drawn from disease-level annotations, never from a person. It carries its own label, a circularity declaration and
`accuracy_claims_allowed: false`; it can show the workflow and detect drift, and it never supports an accuracy claim (SL11 section 4.1).

`A10CaseSpecV1` is an **integration shim**: SL11 section 2 says `case_spec: CaseSpec /* A10 2.1 */`, and A10 section 2.1 defines that shape, but no package
implements it (`genoarch_schema.CaseSpec` is the v2 shape of SF4). `to_case_spec_v2` maps the shim onto the shared v2 model, so the shared admission rules
(identifier screens, term caps) also hold for every demo case.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any, Literal, Optional

from genoarch_schema import CaseSpec as CaseSpecV2
from pydantic import Field, StringConstraints, model_validator

from ._base import HashRef, StrictModel
from .policy import Problem, lint_envelope, load_policy, spec_hash_of

HpoId = Annotated[str, StringConstraints(pattern=r"^HP:[0-9]{7}$")]
HgvsG = Annotated[str, StringConstraints(pattern=r"^(chr)?[0-9XYM]+:g\.[0-9]+[ACGT]+>[ACGT]+$")]  # A10 section 2.1
Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class DemoCaseError(ValueError):
    """A demo case that fails the policy lint or the typed contract; `problems` holds the lint findings (rule, path, wording; never values)."""

    def __init__(self, problems: list[Problem]) -> None:
        super().__init__("; ".join(str(p) for p in problems) or "the demo case does not fit the contract")
        self.problems = problems


class A10CaseSpecV1(StrictModel):
    """Integration shim for A10 section 2.1 `CaseSpec` (v1): HPO ids plus a variant list, no free text. Every field is required here so the stored dictionary
    is the one that was hashed."""

    schema_version: Literal["1.0"]
    present_phenotypes: list[HpoId]
    absent_phenotypes: list[HpoId]
    variants: list[HgvsG]
    assembly: Optional[Literal["GRCh38", "GRCh37"]]
    inheritance: Literal["AD", "AR", "XLD", "XLR", "MT", "unknown"]
    sex: Literal["F", "M", "unknown"]
    onset_hpo: Optional[HpoId]
    requested_stages: list[str]
    engine_mode: Literal["blended", "asymmetric", "symmetric"]
    universe: list[Literal["OMIM", "ORPHA", "DECIPHER"]]


class KnownDisease(StrictModel):
    """The disease whose annotation profile was sampled."""

    id: str
    label: str


class KnownAnswer(StrictModel):
    """The known answer of a kind A case: where its terms came from, not a diagnosis."""

    disease: KnownDisease
    basis: str


class Circularity(StrictModel):
    """Kind A is circular for Step 1 by construction (SL11 section 4.1)."""

    step1: Literal["circular"]
    why: str


class Genotype(StrictModel):
    """A kind A case has no genotype."""

    status: Literal["none"]
    why: str


class GeneratorParams(StrictModel):
    """Draw parameters (policy file `kinds.A_profile_sample.params`)."""

    k_present: int
    n_distractor: int
    n_absent: int
    weights: str


class GeneratorSource(StrictModel):
    """What the draw was made from: index, HPO release, annotation release and the annotation file's SHA-256."""

    index: str
    hpo_release: str
    annotation_release: str
    phenotype_hpoa_sha256: Sha256Hex


class HumanReview(StrictModel):
    """Review status. SL11 section 4.1 asks for a person to review each case; `none` says nobody has."""

    status: str
    seed_choice: Optional[str] = None


class Generator(StrictModel):
    """How the case was drawn, so it can be regenerated from its seed."""

    tool: str
    tool_version: str
    policy_version: str
    seed: int
    params: GeneratorParams
    distractor_from: Optional[str]
    human_review: HumanReview
    source: GeneratorSource


class OverlapCheck(StrictModel):
    """The near-duplicate check (SL11 section 4.1): Jaccard on present-phenotype sets against a corpus."""

    method: str
    threshold: float
    against: str
    max_jaccard: float
    nearest: Optional[str]
    passed: bool


class DemoCase(StrictModel):
    """One SYNTHETIC demo case, kind A (SL11 section 2). `label` is the file's `_label`."""

    label: str = Field(alias="_label")
    case_id: Annotated[str, StringConstraints(pattern=r"^SYNTH-[0-9]{4}$")]
    kind: Literal["A_profile_sample"]
    ui_banner: str
    case_spec: A10CaseSpecV1
    spec_hash: HashRef
    known_answer: KnownAnswer
    circularity: Circularity
    use: Literal["workflow_demo_only"]
    accuracy_claims_allowed: Literal[False]
    genotype: Genotype
    generator: Generator
    overlap_check: OverlapCheck
    attribution: list[str]

    @model_validator(mode="after")
    def _hash_matches(self) -> "DemoCase":
        if self.spec_hash != spec_hash_of(self.case_spec.model_dump(mode="json")):
            raise ValueError("DC-09: spec_hash does not equal the hash of case_spec")
        return self

    def to_dict(self) -> dict[str, Any]:
        """The record as a plain dictionary with the file's own key names (`_label` first), ready for canonical hashing or writing."""
        return self.model_dump(mode="json", by_alias=True)

    def to_case_spec_v2(self, created_year: int = 2026) -> CaseSpecV2:
        """Map the shim onto the shared `genoarch_schema.CaseSpec` (v2). The v2 case id is derived from the demo id (letters and digits only);
        no `f1_case_ref` is set because a demo case has no governance record."""
        spec = self.case_spec
        terms = [{"hpo_id": t, "status": "present"} for t in spec.present_phenotypes] + [{"hpo_id": t, "status": "excluded"} for t in spec.absent_phenotypes]
        return CaseSpecV2.model_validate(
            {
                "case_id": "case_" + "".join(c for c in self.case_id.lower() if c.isalnum()).ljust(8, "0"),
                "created_year": created_year,
                "phenotype_terms": terms,
                "onset_hpo": spec.onset_hpo,
                "sex": spec.sex,
                "assembly": spec.assembly,
                "inheritance_models": [spec.inheritance],
                "requested_stages": spec.requested_stages,
                "engine_mode": spec.engine_mode,
                "universe": spec.universe,
            }
        )


def parse_demo_case(raw: Any, policy: Optional[Mapping[str, Any]] = None) -> DemoCase:
    """Lint a raw envelope and build the typed record; raises `DemoCaseError` with the lint findings when either step fails."""
    policy = policy if policy is not None else load_policy()
    problems = lint_envelope(raw, policy)
    if problems:
        raise DemoCaseError(problems)
    try:
        return DemoCase.model_validate(raw)
    except ValueError as exc:  # pydantic's ValidationError subclasses ValueError; its messages never echo the input (hide_input_in_errors)
        kinds = sorted({str(e["type"]) for e in getattr(exc, "errors", lambda: [])()})
        raise DemoCaseError([Problem("DC-00", "", "the envelope does not fit the typed contract (" + ", ".join(kinds[:5]) + ")")]) from None


def load_demo_case(path: Path) -> DemoCase:
    """Read a demo-case file (UTF-8 JSON) and parse it."""
    return parse_demo_case(json.loads(Path(path).read_text(encoding="utf-8")))


def democase_json_schema() -> dict[str, Any]:
    """JSON Schema of the demo-case record (backlog B2): what the typed model accepts, with the file's own key names. The envelope lint (rules DC-01 to DC-13)
    is stricter and is not expressed in this schema; `schemas/democase.schema.json` is this value written out."""
    schema = DemoCase.model_json_schema(by_alias=True)
    return {
        "$comment": "Typed contract of a SYNTHETIC demo-case record (genoarch_training). The policy lint rules DC-01 to DC-13 are checked in addition.",
        **schema,
    }
