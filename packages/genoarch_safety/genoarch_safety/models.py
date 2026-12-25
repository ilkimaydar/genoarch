"""Typed contracts of the S14 safety and liability screen (spec section 2), as pydantic v2 models.

Every model is immutable and rejects unknown fields. That is how "no field holds a score, probability, rate or rank" is enforced: a `score`,
`probability` or `incidence` key is an unknown field and is refused. The rules that the example JSON Schema writes as `allOf` blocks are model
validators here: the evidence level, scope and direction of a flag are a function of its kind (`rules.KINDS`); class D flags are not persisted; a
spontaneous-report flag carries counts; a row that was assessed names its pin and row count; a row that was not assessed names its reason and the fixed
gap message; the notice, the headline, the summary and the hand-off are recomputed and must equal what the output states.

S14 never abstains: `status` can only be COMPLETED and there is no `abstentions` field (section 5).
"""

from __future__ import annotations

import re
from typing import Any, Literal, Optional, Union

from genoarch_schema import identifier_shape
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, field_validator, model_validator

from . import rules

Number = Union[StrictInt, StrictFloat]
_ENSEMBL = re.compile(r"^(ENSG[0-9]{11}|SYNTH:.+)$")
_FLAG_ID = re.compile(r"^F[0-9]{2,3}$")
_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class _Model(BaseModel):
    """Immutable, no unknown fields. Errors do not echo rejected input."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


def _screen_identifier(text: str, what: str) -> str:
    """Refuse a value that looks like an email address, a government or record number or a phone number (a format filter, not a PII detector)."""
    if identifier_shape(text, digit_runs=False, phone=False) is not None:
        raise ValueError(f"{what} looks like a personal identifier")
    return text


def _clean_text(text: str, what: str) -> str:
    """Visible text only: no control characters, and never wording that the never-imply lint rejects."""
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise ValueError(f"{what} holds a control character")
    hits = rules.lint(text)
    if hits:
        raise ValueError(f"{what} is rejected by the never-imply lint ({', '.join(hits)})")
    return text


# ----------------------------------------------------------------------------------------------------------------------------------- input


class Params(_Model):
    """Section 2 `params`. The defaults are the spec's; `include_trials` is in the examples' input schema, not in the section 2 text."""

    loeuf_tolerance_min: float = Field(default=0.6, ge=0, allow_inf_nan=False)
    expr_min_tpm: float = Field(default=1.0, ge=0, allow_inf_nan=False)
    phewas_mlogp_min: float = Field(default=7.3, ge=0, allow_inf_nan=False)
    faers_min_reports: StrictInt = Field(default=3, ge=1)
    vital_panel: str = "v1"
    share_alike_panel: StrictBool = False
    include_trials: StrictBool = True

    @field_validator("vital_panel")
    @classmethod
    def _known_panel(cls, value: str) -> str:
        if value not in rules.VITAL_PANELS:
            raise ValueError("unknown vital-organ panel")
        return value


class GeneRef(_Model):
    ensembl: str
    symbol: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")

    @field_validator("symbol")
    @classmethod
    def _symbol_not_personal(cls, value: str) -> str:
        return _screen_identifier(value, "a gene symbol")

    @field_validator("ensembl")
    @classmethod
    def _ensembl_shape(cls, value: str) -> str:
        if not _ENSEMBL.match(value) or len(value) > 60:
            raise ValueError("ensembl must be an ENSG id or a SYNTH: id")
        return value


class DiseaseRef(_Model):
    id: str = Field(min_length=1, max_length=80)
    label: Optional[str] = Field(default=None, max_length=200)

    @field_validator("id", "label")
    @classmethod
    def _not_personal(cls, value: Optional[str]) -> Optional[str]:
        return value if value is None else _screen_identifier(value, "a disease id or label")


class CompoundRef(_Model):
    names: list[str] = Field(min_length=1, max_length=20)
    chembl_id: Optional[str] = Field(default=None, max_length=40)
    inchikey: Optional[str] = Field(default=None, max_length=40)
    unii: Optional[str] = Field(default=None, max_length=40)
    application_numbers: Optional[list[str]] = Field(default=None, max_length=20)
    role: Optional[Literal["repurposing", "class_exemplar", "user_supplied"]] = None

    @field_validator("names")
    @classmethod
    def _names_ok(cls, names: list[str]) -> list[str]:
        for name in names:
            if not name.strip() or len(name) > 200:
                raise ValueError("a compound name must be 1 to 200 characters")
            _screen_identifier(name, "a compound name")
        return names


class Subject(_Model):
    """One target or one compound (section 2). A target needs a gene, a compound needs a compound block."""

    kind: Literal["target", "compound"]
    gene: Optional[GeneRef] = None
    disease: Optional[DiseaseRef] = None
    direction: Optional[Literal["increase", "decrease", "undetermined"]] = None
    modality_rows: Optional[list[str]] = None
    compound: Optional[CompoundRef] = None

    @model_validator(mode="after")
    def _kind_block(self) -> "Subject":
        if self.kind == "target" and self.gene is None:
            raise ValueError("a target subject needs a gene")
        if self.kind == "compound" and self.compound is None:
            raise ValueError("a compound subject needs a compound block")
        if self.kind == "compound" and (self.gene is not None or self.direction is not None):
            raise ValueError("a compound subject has no gene and no direction")
        if self.kind == "target" and self.compound is not None:
            raise ValueError("a target subject has no compound block")
        return self

    @property
    def name(self) -> str:
        """The name shown in headlines: the gene symbol, or the first compound name."""
        if self.kind == "target":
            assert self.gene is not None
            return self.gene.symbol
        assert self.compound is not None
        return self.compound.names[0]

    @property
    def effective_direction(self) -> str:
        """Standalone mode (no S09 direction) is undetermined; a compound has no direction."""
        if self.kind == "compound":
            return "not_applicable"
        return self.direction or "undetermined"


class S14Input(_Model):
    """Section 2 `S14Input`. `alpha` is accepted and ignored: S14 spends none."""

    case_id: str = Field(min_length=1, max_length=80)
    as_of: Optional[str] = None
    alpha: Optional[float] = Field(default=None, allow_inf_nan=False)
    params: Params = Field(default_factory=Params)
    subjects: list[Subject] = Field(min_length=1, max_length=200)
    upstream: Optional[dict[str, Any]] = None

    @field_validator("case_id")
    @classmethod
    def _case_id_ok(cls, value: str) -> str:
        if identifier_shape(value) is not None:  # the strict form (phone and long digit runs too): the case id is our own opaque reference
            raise ValueError("case_id looks like a personal identifier")
        return value

    @field_validator("as_of")
    @classmethod
    def _as_of_real_date(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            if not _DATE.match(value):
                raise ValueError("as_of must be YYYY-MM-DD")
            rules.latest_day(value)  # raises ValueError for a date that does not exist
        return value


# ---------------------------------------------------------------------------------------------------------------------------------- output


class Organ(_Model):
    label: Optional[str] = Field(default=None, max_length=80)
    uberon: Optional[str] = Field(default=None, max_length=40)
    hpo: Optional[str] = Field(default=None, max_length=40)
    mp: Optional[str] = Field(default=None, max_length=40)
    meddra_pt: Optional[str] = Field(default=None, max_length=120)


class SourceRef(_Model):
    name: str = Field(min_length=1, max_length=120)
    datasource: Optional[str] = Field(default=None, max_length=80)
    record_id: Optional[str] = Field(default=None, max_length=120)
    url: Optional[str] = Field(default=None, max_length=300)


class Severity(_Model):
    """Severity is only ever what the source states, or not graded: S14 grades nothing."""

    basis: Literal["source_stated", "not_graded"]
    text: Optional[str] = Field(default=None, max_length=120)

    @field_validator("text")
    @classmethod
    def _text_clean(cls, value: Optional[str]) -> Optional[str]:
        return None if value is None else _clean_text(value, "severity text")


class Flag(_Model):
    """One flag from one source record (section 2). No score, probability, rate or rank field exists, by design."""

    id: str
    scope: Literal["target", "compound", "class"]
    kind: str
    evidence_level: Literal["EV1", "EV2", "EV3", "EV4", "EV5"]
    applies_to: Literal["increase", "decrease", "both", "direction_unknown"]
    statement: str = Field(min_length=1, max_length=300)
    organ: Optional[Organ] = None
    source: SourceRef
    pin: str = Field(min_length=1)
    as_of_date: str = Field(min_length=1)
    licence_class: Literal["A", "B", "D"]
    persist: StrictBool
    severity: Severity
    counts: Optional[dict[str, Number]] = None
    join: Optional[Literal["exact_id", "name_only"]] = None
    same_as: Optional[list[str]] = None
    regulatory_ref: Optional[str] = None

    @field_validator("id")
    @classmethod
    def _id_shape(cls, value: str) -> str:
        if not _FLAG_ID.match(value):
            raise ValueError("flag id must look like F01")
        return value

    @field_validator("statement")
    @classmethod
    def _statement_clean(cls, value: str) -> str:
        return _clean_text(value, "statement")

    @model_validator(mode="after")
    def _kind_rules(self) -> "Flag":
        rule = rules.KINDS.get(self.kind)
        if rule is None:
            raise ValueError("unknown flag kind")
        if self.evidence_level != rule.level:
            raise ValueError("evidence level is a function of the kind")
        if self.scope != rule.scope:
            raise ValueError("scope is a function of the kind")
        if rule.applies_to is not None and self.applies_to != rule.applies_to:
            raise ValueError("direction is a function of the kind")
        if self.licence_class == "D" and self.persist:
            raise ValueError("a class D flag is request-scoped and is not persisted")
        if self.kind == "faers_signal" and not self.counts:
            raise ValueError("a spontaneous-report flag carries its raw counts")
        if self.counts is not None:
            for value in self.counts.values():
                if isinstance(value, float) and value != value or value in (float("inf"), float("-inf")):
                    raise ValueError("counts must be finite")
        return self


class NotApplicableFlag(_Model):
    id: str
    kind: str
    applies_to: str
    subject_direction: str
    reason: Literal["direction_mismatch"]


class Coverage(_Model):
    """One row per source: what was read, or exactly why it was not (section 2)."""

    source: str = Field(min_length=1, max_length=160)
    status: Literal["ASSESSED", "NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "CONFLICT", "NOT_APPLICABLE"]
    n_rows: Optional[StrictInt] = Field(default=None, ge=0)
    pin: Optional[str] = None
    reason: Optional[str] = Field(default=None, max_length=300)
    message: Optional[str] = None

    @model_validator(mode="after")
    def _status_rules(self) -> "Coverage":
        if self.status == "ASSESSED":
            if not self.pin or self.n_rows is None:
                raise ValueError("an assessed row names its pin and row count")
            if self.reason is not None or self.message is not None:
                raise ValueError("an assessed row has no reason or gap message")
            return self
        if not self.reason or not self.message:
            raise ValueError("a row that was not assessed names its reason and message")
        if self.message != rules.gap_message(self.source, self.reason):
            raise ValueError("the gap message must equal the fixed template")
        _clean_text(self.reason, "reason")
        return self

    @property
    def is_gap(self) -> bool:
        """True for the statuses that go to Step 15 as 'could not check' (a source that does not apply is not a gap)."""
        return self.status in ("NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "CONFLICT")


class Summary(_Model):
    n_flags: StrictInt = Field(ge=0)
    by_level: dict[Literal["EV1", "EV2", "EV3", "EV4", "EV5"], StrictInt]
    sources_assessed: StrictInt = Field(ge=0)
    sources_total: StrictInt = Field(ge=1)
    headline: str


class ContextItem(_Model):
    """A published population-level figure shown beside the flags (section 8). It is never a figure for the subject."""

    ref: str
    doi: str
    statement: str
    kind: Literal["population_base_rate"]

    @field_validator("statement")
    @classmethod
    def _population_label(cls, value: str) -> str:
        if not value.endswith(rules.CONTEXT_SUFFIX):
            raise ValueError("a context statement ends with the population-level label")
        return _clean_text(value, "context statement")


class RegulatoryRef(_Model):
    id: str
    label: str
    url: str
    read_on: str


class Resource(_Model):
    name: str
    version: str
    released: Optional[str] = None
    endpoint: Optional[str] = None
    retrieved_utc: str
    licence_class: Literal["A", "B", "C", "D"]


class SharedAlikePanel(_Model):
    """Class C rows (ChEMBL-derived, CC BY-SA 3.0). Excluded from flags, from the headline and from any verdict (decision D1)."""

    licence_class: Literal["C"]
    excluded_from_verdict: Literal[True]
    licence_label: str
    release: Optional[str] = None
    rows: list[dict[str, str]]


class RiskLedger(_Model):
    """The cascade books no risk for S14 and must not read its silence as a pass (section 5)."""

    stage: Literal["S14"]
    guarantee: Literal["none"]
    alpha_spent: None = None


class HandoffS15(_Model):
    flag_ids: list[str]
    coverage_gaps: list[str]


class Handoff(_Model):
    s15: HandoffS15


class SubjectOut(_Model):
    kind: Literal["target", "compound"]
    name: str
    gene: Optional[dict[str, str]] = None
    compound: Optional[dict[str, str]] = None
    direction: Literal["increase", "decrease", "undetermined", "not_applicable"]


class S14Output(_Model):
    """The output for one subject (section 2 `S14Output`)."""

    case_id: str
    subject: SubjectOut
    as_of: Optional[str] = None
    knowledge_asof: Literal["full", "partial", "not_reproducible"]
    status: Literal["COMPLETED"]
    notice: str
    direction_note: Optional[str] = None
    summary: Summary
    flags: list[Flag]
    not_applicable_flags: list[NotApplicableFlag]
    coverage: list[Coverage] = Field(min_length=1)
    context_panel: Optional[list[ContextItem]] = None
    regulatory_refs: Optional[list[RegulatoryRef]] = None
    share_alike_panel: Optional[SharedAlikePanel] = None
    resources: list[Resource]
    risk_ledger: RiskLedger
    handoff: Handoff

    @field_validator("notice")
    @classmethod
    def _fixed_notice(cls, value: str) -> str:
        if value != rules.NOTICE:
            raise ValueError("the notice is the fixed text of section 5")
        return value

    @model_validator(mode="after")
    def _consistency(self) -> "S14Output":
        ids = [f.id for f in self.flags]
        if len(set(ids)) != len(ids):
            raise ValueError("flag ids repeat")
        if [rules.order_key(f.model_dump()) for f in self.flags] != sorted(rules.order_key(f.model_dump()) for f in self.flags):
            raise ValueError("flags are ordered by evidence level, then id, never by counts")
        if set(ids) & {f.id for f in self.not_applicable_flags}:
            raise ValueError("a flag is either kept or not applicable")
        by_level: dict[str, int] = {}
        for flag in self.flags:
            by_level[flag.evidence_level] = by_level.get(flag.evidence_level, 0) + 1
        assessed = sum(1 for c in self.coverage if c.status == "ASSESSED")
        summary = self.summary
        if summary.n_flags != len(self.flags) or dict(summary.by_level) != by_level:
            raise ValueError("the summary counts must equal the flags")
        if summary.sources_assessed != assessed or summary.sources_total != len(self.coverage):
            raise ValueError("the summary source counts must equal the coverage rows")
        if summary.headline != rules.headline(len(self.flags), by_level, assessed, len(self.coverage), self.subject.name):
            raise ValueError("the headline must equal the fixed template")
        if self.handoff.s15.flag_ids != ids or self.handoff.s15.coverage_gaps != [c.source for c in self.coverage if c.is_gap]:
            raise ValueError("the hand-off must list the flags and the gaps of this output")
        expected_note = rules.undetermined_note(self.subject.name) if self.subject.kind == "target" and self.subject.direction == "undetermined" else None
        if self.direction_note != expected_note:
            raise ValueError("the undetermined-direction note is present exactly when the direction is undetermined")
        if self.knowledge_asof != "full" and self.as_of is None:
            raise ValueError("a run without an as-of date is a full-knowledge run")
        if self.share_alike_panel is not None and any(f.licence_class == "C" for f in self.flags):
            raise ValueError("no class C row in flags")
        return self

    def to_dict(self) -> dict[str, Any]:
        """Plain JSON data. Absent optional fields are left out; `as_of` and `alpha_spent` stay as explicit nulls, as in the contract."""
        return _drop_absent(self.model_dump(mode="json"), keep=("as_of", "alpha_spent"))


def _drop_absent(value: Any, *, keep: tuple[str, ...]) -> Any:
    if isinstance(value, dict):
        return {k: _drop_absent(v, keep=keep) for k, v in value.items() if v is not None or k in keep}
    if isinstance(value, list):
        return [_drop_absent(v, keep=keep) for v in value]
    return value
