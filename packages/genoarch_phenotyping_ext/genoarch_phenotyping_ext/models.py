"""Typed contract objects of S01 section 2 that the genoarch_phenotyping package does not carry: the input, the provenance block, the `s1c` block
and the whole `S01Output`. `s1a`, `s1b` and `s1d` are the blocks of genoarch_phenotyping, imported unchanged.

Built on the same bases as that package (`StrictModel` of genoarch_schema, `ContractModel` of genoarch_phenotyping): frozen, no extra fields,
errors that never echo the input, and a JSON form (`to_dict()`) whose keys are the contract's.

Differences from S01 section 2, each also listed in the README and the report:
* `provenance.releases_behind` and `provenance.calibration_run_id` may be null (no release registry given; no calibration run in use).
* `S01Output` adds `case_id`, `notice` and `run` (the extra items of section 6: path, flags, marginalisation settings, input digest).
* `s1c.open_world.z` and `.p` may be null (the open-world test is off when `null_samples` is 0).
* The clinical-text field of the input is never serialised: `to_dict()` and the digest leave the text out, and the digest holds its hash only.
"""
from __future__ import annotations

import hashlib
from datetime import date
from typing import Annotated, Literal, Optional

from genoarch_phenotyping.constants import MAX_TEXT_CHARS
from genoarch_phenotyping.models import ContractModel, Gain, Identifier, S1aResult, S1bResult, S1dResult, Unit
from genoarch_schema import sha256_hex
from genoarch_schema._types import HpoId, IsoDate, Sha256Hex
from pydantic import Field, StrictBool, StrictInt, StringConstraints, model_validator

from . import constants as C

ReleaseLabel = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$")]
EngineLabel = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$")]
Label = Annotated[str, StringConstraints(min_length=1, max_length=300, pattern=r"^[^\x00-\x1f\x7f]+$")]
Alpha = Annotated[float, Field(gt=0.0, lt=1.0, allow_inf_nan=False)]
EXT_RULES = {
    "S1X-01": "input: case text and/or HPO terms are required (S01 section 2).",
    "S1X-02": "s1c: top1_margin is not larger than top1_posterior.",
}


# ------------------------------------------------------------------------------------------------------------------------------------ input
class HpoTermInput(ContractModel):
    """A term typed or imported by a person: it carries confidence 1 (S01 section 2)."""

    id: HpoId
    excluded: StrictBool = False
    source: Literal["user", "phenopacket"] = "user"


class Consent(ContractModel):
    """`consent.send_text_to_server`: false keeps the text on the lexical path (S01 section 2)."""

    send_text_to_server: StrictBool


class S01Config(ContractModel):
    """`config` of the input: unset values mean the engine's or the gate's own default."""

    universe: Literal["all", "omim"] = "all"
    null_samples: Optional[Annotated[StrictInt, Field(ge=0, le=1000)]] = None
    k_max: Optional[Annotated[StrictInt, Field(ge=1, le=100_000)]] = None


class S01Input(ContractModel):
    """`S01Input` of S01 section 2. The text is held in memory for the call only: it is excluded from every serialised form."""

    case_id: Identifier
    clinical_text: Optional[str] = Field(default=None, exclude=True, repr=False, max_length=MAX_TEXT_CHARS)
    hpo_terms: list[HpoTermInput] = Field(default_factory=list, max_length=500)
    as_of_date: Optional[date] = None
    alpha: Alpha
    consent: Consent
    config: Optional[S01Config] = None

    @model_validator(mode="after")
    def _text_or_terms(self) -> "S01Input":
        if not (self.clinical_text and self.clinical_text.strip()) and not self.hpo_terms:
            raise ValueError(EXT_RULES["S1X-01"])
        return self

    def digest(self) -> str:
        """SHA-256 of the canonical JSON of the input with the text replaced by its own hash (the text itself is never hashed into a log)."""
        body = self.to_dict()
        body["text_digest"] = None if self.clinical_text is None else hashlib.sha256(self.clinical_text.encode("utf-8")).hexdigest()
        return sha256_hex(body)


# ------------------------------------------------------------------------------------------------------------------------------------ provenance
class Provenance(ContractModel):
    """`provenance` of S01 section 2: which releases, which index, which engine, which models and which date produced the result."""

    ontology_release: ReleaseLabel
    annotation_release: ReleaseLabel
    index_sha256: Sha256Hex
    engine: EngineLabel
    calibration_run_id: Optional[Identifier] = None
    models: dict[Identifier, ReleaseLabel]
    as_of_date: IsoDate
    releases_behind: Optional[Annotated[StrictInt, Field(ge=0)]] = None


class ExtractorRevision(ContractModel):
    """Revision of one extractor: a Hub commit sha or a rules version, with its date when one is known (S01 section 6)."""

    OMIT_WHEN_NONE = ("date",)
    revision: ReleaseLabel
    date: Optional[IsoDate] = None


class Marginalisation(ContractModel):
    """Settings and counts of the Monte-Carlo marginalisation (S01 section 4, 1c)."""

    rule: str
    n_draws_requested: Annotated[StrictInt, Field(ge=0)]
    n_draws_used: Annotated[StrictInt, Field(ge=0)]
    n_empty_draws: Annotated[StrictInt, Field(ge=0)]
    n_uncertain_terms: Annotated[StrictInt, Field(ge=0)]
    seed: Annotated[StrictInt, Field(ge=0)]


class RunExtras(ContractModel):
    """What S01 section 6 records per run beside the provenance block, and the settings this package adds."""

    OMIT_WHEN_NONE = ("phenopacket_store_version", "prompt_digest")
    path: Literal["lexical"]
    extractor_revisions: dict[Identifier, ExtractorRevision]
    phenopacket_store_version: Optional[ReleaseLabel] = None
    prompt_digest: Optional[Sha256Hex] = None
    flags: list[Literal["calibration_borrowed", "approximate_as_of"]]
    as_of_check: Literal["checked", "not_checked"]
    marginalisation: Marginalisation
    input_digest: Sha256Hex


# ------------------------------------------------------------------------------------------------------------------------------------ 1c
class S1cDisease(ContractModel):
    id: Identifier
    name: Label
    posterior: Unit


class S1cGene(ContractModel):
    symbol: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    posterior: Unit


class S1cUncertainty(ContractModel):
    top1_posterior: Unit
    top1_margin: Unit
    entropy_bits: Gain
    no_known_gene_mass: Unit


class S1cOpenWorld(ContractModel):
    """The open-world test of the ranker: `z` and `p` are null when the test was off; it enters the gate as a warning, not a hard stop."""

    z: Optional[Annotated[float, Field(allow_inf_nan=False)]]
    p: Optional[Unit]
    abstain: StrictBool


class S1cNext(ContractModel):
    id: HpoId
    label: Label
    gain: Gain


class S1cHypothesis(ContractModel):
    symbol: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    note: Annotated[str, StringConstraints(min_length=1, max_length=1000)]


class S1cResult(ContractModel):
    """`s1c` of S01 section 2: the ranking after marginalisation over uncertain terms, with its uncertainty and the next findings to look at."""

    diseases: list[S1cDisease] = Field(max_length=100_000)
    genes: list[S1cGene] = Field(max_length=100_000)
    uncertainty: S1cUncertainty
    open_world: S1cOpenWorld
    rank_stability: Unit
    next_phenotypes: list[S1cNext] = Field(max_length=100)
    hypotheses: list[S1cHypothesis] = Field(max_length=100)

    @model_validator(mode="after")
    def _margin_within_posterior(self) -> "S1cResult":
        if self.uncertainty.top1_margin > self.uncertainty.top1_posterior + 1e-9:
            raise ValueError(EXT_RULES["S1X-02"])
        return self


# ------------------------------------------------------------------------------------------------------------------------------------ output
class S01Output(ContractModel):
    """`S01Output` of S01 section 2 with the three additions named in the module docstring. `s1a` is absent when no text was given, `s1c` when
    ranking did not run (an earlier block stopped the run)."""

    OMIT_WHEN_NONE = ("s1a", "s1c")
    case_id: Identifier
    notice: Annotated[str, StringConstraints(min_length=1, max_length=400)] = C.NOTICE
    provenance: Provenance
    run: RunExtras
    s1a: Optional[S1aResult] = None
    s1b: S1bResult
    s1c: Optional[S1cResult] = None
    s1d: S1dResult
