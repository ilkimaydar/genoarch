"""The S08 contract as pydantic v2 models (S08 task 1), written from S08 section 2 and `S08_examples/s08_contract.py`.

Integration shims, named after the neighbouring stage: `S08Input.candidates` stand in for the S05 and S06 outputs (no package exists for those stages
yet), and `PinRecord` follows S08's `PinRef` (field `resource`), which differs from `genoarch_schema.PinRef` (field `resource_id`); `to_schema_pinref`
converts one to the other. The models reject unknown fields. A level-2 `share` without a live attestation fails validation (S08 section 2, tested).

Nothing here reads a clock: whether an attestation is live on a given day is a function that takes the day (`consent.attestation_is_live`).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Dict, List, Literal, Optional

from genoarch_schema import PinRef, identifier_shape
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

Hpo = Annotated[str, StringConstraints(pattern=r"^HP:\d{7}$")]
HgvsG = Annotated[str, StringConstraints(pattern=r"^(chr)?[\dXYM]+:g\.\d+[ACGT]+>[ACGT]+$")]  # the A10 pattern, as S08 section 2 writes it
Sha = Annotated[str, StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$")]
# VER13-009: the shape of a gene symbol and of a case token, not a lookup. S08 section 2 keeps free text and identifiers out of the case record.
# The symbol shape is the one `exports` applies to the files; a case token keeps the `SYN-0001` form of the specification examples (README spec conflict 2),
# so it is not the `CaseSpec.case_id` pattern.
GENE_SYMBOL_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,30}$"
CASE_TOKEN_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"
GeneSymbol = Annotated[str, StringConstraints(pattern=GENE_SYMBOL_PATTERN)]
CaseToken = Annotated[str, StringConstraints(pattern=CASE_TOKEN_PATTERN)]
Prob = Annotated[float, Field(ge=0, le=1)]
Level = Literal["level1_terms", "level2_phenotype_variant"]  # the two levels of the MME consent guidance (S08 section 4.1)
Scope = Literal["level1_terms", "level2_phenotype_variant", "repository_deposit"]  # `repository_deposit` is SB7's addition (SB7-D2 default)
Category = Literal["case_level", "segregation", "case_control", "function", "functional_alteration", "model_or_rescue", "context"]
CATEGORIES = ("case_level", "segregation", "case_control", "function", "functional_alteration", "model_or_rescue", "context")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class ConsentAttestation(_Strict):
    """Written only by an interactive human session; never defaulted, prefilled or accepted through an API key (S08 section 4.1 (2)).

    Software cannot detect a false attestation (SB7 section 12); this model checks shape, not truth.
    """

    attestation_id: str
    attested_by: str
    attested_at: datetime
    scope: Scope
    consent_basis: Literal["explicit_consent", "ethics_committee_decision", "other_documented"]
    jurisdiction: str = Field(pattern=r"^[A-Z]{2}(-[A-Z0-9]{1,3})?$")
    ethics_ref: str  # an IRB or DPO reference; it must not hold patient identifiers
    expires_at: date
    revoked_at: Optional[datetime] = None
    statement_sha256: Sha  # hash of the exact wording the human saw

    @model_validator(mode="after")
    def _no_identifier(self) -> "ConsentAttestation":
        for name in ("attestation_id", "attested_by", "ethics_ref"):
            if identifier_shape(getattr(self, name)) is not None:
                raise ValueError(name + " looks like a personal identifier")
        return self


class Candidate(_Strict):
    # HGNC symbol. Kept a plain string on purpose: S08 section 5 (i) has the export gate DENY an identifier or free text in the payload with
    # `identifier_detected` (`exports.export_gate`, pinned by a test), so the contract must let such a value reach the gate.
    # `routing.CandidateState` and 8e check the shape.
    gene_symbol: str
    variants: List[HgvsG] = []  # exported at level 2 only
    evidence_edge_ids: List[str]  # prov_event ids from S03 to S06
    s06_verdict: Literal["plausible", "implausible", "unassessable"]


class Share(_Strict):
    mode: Literal["none", "export_only"] = "none"
    scope: Level = "level1_terms"
    targets: List[Literal["phenopacket", "mme", "genematcher"]] = ["phenopacket"]
    generalise_hpo_depth: Optional[int] = Field(None, ge=1)  # the privacy-utility knob: replace terms by ancestors
    include_absent_terms: bool = False
    gene_only: bool = False
    consent: Optional[ConsentAttestation] = None

    @model_validator(mode="after")
    def _level2_needs_attestation(self) -> "Share":
        if self.mode == "export_only" and self.scope == "level2_phenotype_variant":
            att = self.consent
            if att is None or att.scope != "level2_phenotype_variant" or att.revoked_at is not None:
                raise ValueError("level 2 export needs a live level-2 ConsentAttestation")
        return self


class Watch(_Strict):
    mode: Literal["off", "local", "hosted"] = "off"
    notify: Literal["inapp", "email"] = "inapp"  # email goes to the account holder only, labelled automated
    alpha_case: Prob = 0.05  # the cumulative false-alert budget per case (a TARGET, S08 section 5)
    horizon_looks: int = Field(36, ge=1, le=120)


class S08Input(_Strict):
    case_id: CaseToken
    spec_hash: Sha
    prior_run_id: str
    hpo_present: List[Hpo]
    hpo_absent: List[Hpo] = []
    candidates: List[Candidate] = []
    share: Share = Share()
    watch: Watch = Watch()
    knowledge_asof: Optional[date] = None

    @field_validator("case_id")
    @classmethod
    def _case_id_is_no_identifier(cls, value: str) -> str:
        if identifier_shape(value) is not None:
            raise ValueError("case_id looks like a personal identifier")
        return value


class PinRecord(_Strict):
    """S08's `PinRef`: the release date, never the record date; `observed` means the retrieval date stood in for a release date."""

    pin_id: int
    resource: str
    version_label: str
    published_at: date
    date_quality: Literal["release", "observed"]


def to_schema_pinref(pin: PinRecord) -> PinRef:
    """Convert S08's pin to `genoarch_schema.PinRef` (field `resource` becomes `resource_id`; the digest is not known here)."""
    return PinRef(
        pin_id=pin.pin_id,
        resource_id=pin.resource,
        version_label=pin.version_label,
        published_at=pin.published_at.isoformat(),
        date_quality=pin.date_quality,
    )


class S08Abstention(_Strict):
    reason: str  # one of common.ALL_REASONS (S08's six plus SB7's additions)
    detail: str
    statistic: Dict[str, float] = {}
    next_action: str
    resolves_with: Optional[str] = None  # SB7 section 2 adds the closed token


class DossierItem(_Strict):
    category: Category
    evidence_edge_id: str
    pin_id: Optional[int] = None
    note: str


class NoveltyCheck(_Strict):
    resource: str
    pin_id: int
    gene_absent: bool


class NovelGeneDossier(_Strict):
    gene_symbol: str
    label: Literal["Informal evidence inventory. Not a ClinGen classification. No points, no tier."]
    counts: Dict[Category, int]
    items: List[DossierItem]
    novel_at: date
    novelty_checks: List[NoveltyCheck]  # open resources only; OMIM is never consulted
    gaps: List[str]
    other_nominated: List[str] = []  # IMP29 addition: further nominated genes in candidate order (the spec names one dossier per run)


class PinChange(_Strict):
    resource: str
    from_pin: int
    to_pin: int
    published_at: date


class ReleaseDeltaReport(_Strict):
    run_from: str
    run_to: str
    transition: Literal["abstain_to_answer", "answer_changed", "downgrade", "refuted"]
    changed: List[PinChange]
    minimal_sets: List[List[int]]
    necessary_pins: List[int]
    chronological_flip_pin: Optional[int]
    method: Literal["exhaustive", "greedy"]
    code_only_replay: Literal["same", "flipped"]
    unattributable: List[str] = []
    integrity: Literal["reproduced", "mismatch", "not_run"]
    input_changes: List[str] = []  # SB7 section 2: 8h adds the non-release changes
    replays_run: Optional[int] = None  # IMP29 addition: how many distinct replays the attribution made (S08 section 4.4 (c) counts them)


class S08Output(_Strict):
    status: Literal["ANSWERED", "ABSTAINED", "DENIED", "SKIPPED"]
    cascade_status: Literal["ABSTAINED", "ANSWERED"]
    abstention: Optional[S08Abstention] = None
    exports: Dict[str, str] = {}
    dossier: Optional[NovelGeneDossier] = None
    watch_id: Optional[str] = None
    delta: Optional[ReleaseDeltaReport] = None
    pins: List[PinRecord]
    knowledge_asof: Optional[date] = None
    notice: Optional[str] = None
    output_hash: Sha
