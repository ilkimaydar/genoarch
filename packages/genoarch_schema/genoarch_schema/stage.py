"""Stage output envelope: `Abstention`, `ResolveWith`, `PinRef` and `StageResult`.

Sources: `A10_platform_architecture.md` (section 2.2 stage registry, 2.3 `Abstention`, the `resource_pin` table), SF6 section 2 (stage
envelope fields) and section 4.1 change (2) (`licence_forbids` and `insufficient_credits` leave `Abstention.reason` and become a denial
code), `S09 - Target assessment.md` task B1 (adds `evidence_conflict` to the reason list), `SF5` (pin fields `date_quality` and `sha256`).

A stage either returns a payload or abstains; `ABSTAINED` is a success state (A10 2.3). The payload itself is stage-specific and is
validated by that stage's own output model, not here. Hash fields are bare 64-character hex (the form SF6's example uses). Whether a hash
is plain or keyed is a policy of the caller: SF6 says `input_hash` and `output_hash` are keyed HMACs for case content, so the key is an
argument of the builder and verifier and is never stored.
"""
from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from enum import Enum
from hmac import compare_digest
from typing import Annotated, Any, Literal, Optional

from pydantic import Field, StrictFloat, StrictInt, StringConstraints, field_validator, model_validator
from pydantic_core import PydanticCustomError

from ._types import IsoDate, Quantity, Sha256Hex, StrictModel, Token
from .canonical import canonical_json, hmac_sha256_hex, sha256_hex
from .case import identifier_shape

STAGE_RULES: dict[str, str] = {
    "ST-01": "detail must not look like an email address, government number or record number",
    "ST-02": "date_quality needs published_at",
    "ST-03": "a stage result carries exactly one of payload and abstention",
    "ST-04": "provenance pins must be distinct (one entry per pin_id)",
    "ST-05": "the payload must be canonicalisable JSON (finite numbers, string keys, no sets or bytes)",
}

# A10 section 2.2 table: the eleven stages of the v1 platform plus the report step. Reference only: a `stage` field accepts any
# lower-case token because later specs (S01 to S22) add stages that A10's table does not list.
A10_STAGE_NAMES: tuple[str, ...] = (
    "phenotype_rank", "variant_consequence", "variant_frequency", "clinical_assertion", "expression_evidence", "mechanism_context",
    "target_assessment", "structure_resolve", "structure_predict", "pocket_and_ligand", "repurposing_hypotheses", "report_assemble",
)

# resolves_with actions named in the specs read for this module, with the spec that names each. This is a partial reading of the closed
# list that V04 SG-7 and owner decision OD-044 own (the list itself was not read: UNVERIFIED), so it is informative and not enforced.
KNOWN_RESOLVE_ACTIONS: dict[str, str] = {
    **{name: "SL06" for name in ("add_byok_key", "attest_org_type", "accept_terms", "wait_until", "buy_credits")},
    **{name: "SX1" for name in (
        "enter_case", "choose_looser_budget", "choose_later_asof", "supply_archived_copy", "fix_template", "ask_reviewer",
        "run_leakage_stratification", "run_test")},
    **{name: "SX3" for name in ("pin_corpus", "card_added", "dossier_hash", "person_confirm", "extra_hpo_terms", "report_template_issue", "enter_outcome")},
    **{name: "SB6" for name in ("parental_genotypes", "deeper_long_read_coverage")},
}

StageVersion = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}$")]  # A10 `Stage.version`, examples "1.0.0"
ProviderName = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,31}$")]  # SL06: `"provider":"alphagenome"`; too short to be a key
ResourceId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_:/.-]{1,79}$")]  # A10 resource ids, e.g. `gnomad_graphql`, `hf:facebook/esmfold_v1`
VersionLabel = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._:+-]{0,63}$")]  # A10: 'Ensembl 115', 'HPO 2026-09-01'
Code = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{1,63}$")]  # stage-specific codes such as `S07D-ABSTAIN-xyz`
StatKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,31}$")]
# Visible text only: no control characters. Length is bounded because the text is shown to the user and kept in run records.
Detail = Annotated[str, StringConstraints(min_length=1, max_length=300, pattern=r"^[^\x00-\x1f\x7f]+$")]


def screen_detail(text: str) -> str:
    """Return `text` unchanged, or raise rule ST-01 when it looks like an email address, government number or record number."""
    if identifier_shape(text, digit_runs=False, phone=False) is not None:
        raise PydanticCustomError("ST-01", STAGE_RULES["ST-01"])
    return text


class AbstentionReason(str, Enum):
    """Why a stage stopped without an answer. A10's list minus `licence_forbids` and `insufficient_credits` (now `denial.code`, SF6 4.1)."""

    BELOW_THRESHOLD = "below_threshold"
    NO_EVIDENCE_FOUND = "no_evidence_found"
    AMBIGUOUS_MAPPING = "ambiguous_mapping"
    INPUT_OUT_OF_DOMAIN = "input_out_of_domain"
    UPSTREAM_ABSTAINED = "upstream_abstained"
    SEQUENCE_TOO_LONG = "sequence_too_long"
    EVIDENCE_CONFLICT = "evidence_conflict"  # added by S09 task B1


class DeterminismClass(str, Enum):
    """SF6 section 2: how a replay is judged. `replay_stored_output` means the stored bytes are re-read and labelled, not recomputed."""

    EXACT = "exact"
    TOLERANCE = "tolerance"
    REPLAY_STORED_OUTPUT = "replay_stored_output"


class ResolveWith(StrictModel):
    """One typed action that would resolve an abstention or a denial (SL06, SX1, SX3, S05 and others use `{action, quantity?}`).

    The closed list of actions (V04 SG-7, OD-044) is not enforced here; see `KNOWN_RESOLVE_ACTIONS`. Fields some specs add (`id`, `needs`,
    `value`; S16) and a date for `wait_until` have no agreed name yet and are not modelled.
    """

    action: Token
    quantity: Optional[Quantity] = None
    provider: Optional[ProviderName] = None


class Abstention(StrictModel):
    """A structured "I do not know" (A10 2.3). `detail` takes the place of S09's `message`, `resolves_with` of A10's `next_action`."""

    reason: AbstentionReason
    detail: Detail
    code: Optional[Code] = None
    statistic: Optional[dict[StatKey, Annotated[StrictFloat, Field(allow_inf_nan=False)]]] = Field(default=None, max_length=16)
    resolves_with: list[ResolveWith] = Field(default_factory=list, max_length=8)

    @field_validator("detail")
    @classmethod
    def _no_identifier_in_detail(cls, text: str) -> str:
        return screen_detail(text)


class PinRef(StrictModel):
    """A resolved resource pin: one row of A10's `resource_pin` table in the SF5 vocabulary (`sha256`, `date_quality`)."""

    pin_id: Annotated[StrictInt, Field(ge=1)]
    resource_id: ResourceId
    version_label: VersionLabel
    published_at: Optional[IsoDate] = None
    date_quality: Optional[Literal["release", "observed"]] = None
    sha256: Optional[Sha256Hex] = None

    @field_validator("published_at")
    @classmethod
    def _real_date(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            datetime.strptime(value, "%Y-%m-%d")
        return value

    @model_validator(mode="after")
    def _quality_needs_date(self) -> "PinRef":
        if self.date_quality is not None and self.published_at is None:
            raise PydanticCustomError("ST-02", STAGE_RULES["ST-02"])
        return self


class StageResult(StrictModel):
    """The envelope every stage returns: identity, hashes, determinism class, provenance, and a payload or an abstention."""

    stage: Token
    version: StageVersion
    input_hash: Sha256Hex
    output_hash: Sha256Hex
    determinism_class: DeterminismClass
    payload: Optional[dict[str, Any]] = None
    abstention: Optional[Abstention] = None
    provenance: list[PinRef] = Field(default_factory=list, max_length=100)

    @field_validator("payload")
    @classmethod
    def _payload_is_canonical(cls, value: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
        if value is not None:
            try:
                canonical_json(value)
            except (TypeError, ValueError) as exc:
                raise PydanticCustomError("ST-05", STAGE_RULES["ST-05"]) from exc
        return value

    @field_validator("provenance")
    @classmethod
    def _sorted_distinct_pins(cls, pins: list[PinRef]) -> list[PinRef]:
        ids = [p.pin_id for p in pins]
        if len(ids) != len(set(ids)):
            raise PydanticCustomError("ST-04", STAGE_RULES["ST-04"])
        return sorted(pins, key=lambda p: p.pin_id)

    @model_validator(mode="after")
    def _payload_xor_abstention(self) -> "StageResult":
        if (self.payload is None) == (self.abstention is None):
            raise PydanticCustomError("ST-03", STAGE_RULES["ST-03"])
        return self

    @property
    def abstained(self) -> bool:
        """True when the stage abstained (platform status ABSTAINED, a success state)."""
        return self.abstention is not None

    def verify_output_hash(self, key: Optional[bytes] = None) -> bool:
        """Recompute the output hash from the payload or abstention (keyed when `key` is given) and compare it in constant time."""
        return compare_digest(self.output_hash, _digest(self.payload if self.payload is not None else self.abstention, key))


def _digest(obj: Any, key: Optional[bytes]) -> str:
    return sha256_hex(obj) if key is None else hmac_sha256_hex(obj, key)


def make_stage_result(
    stage: str,
    version: str,
    stage_input: Any,
    determinism_class: DeterminismClass,
    *,
    payload: Optional[dict[str, Any]] = None,
    abstention: Optional[Abstention] = None,
    provenance: Sequence[PinRef] = (),
    key: Optional[bytes] = None,
) -> StageResult:
    """Build a `StageResult`, computing `input_hash` from `stage_input` and `output_hash` from the payload or abstention.

    Plain SHA-256 by default; pass `key` (at least 16 bytes) for the keyed form SF6 asks for on case content. The key is not kept.
    """
    output = payload if payload is not None else abstention
    if output is None:
        raise ValueError(STAGE_RULES["ST-03"])
    return StageResult(
        stage=stage,
        version=version,
        input_hash=_digest(stage_input, key),
        output_hash=_digest(output, key),
        determinism_class=determinism_class,
        payload=payload,
        abstention=abstention,
        provenance=list(provenance),
    )
