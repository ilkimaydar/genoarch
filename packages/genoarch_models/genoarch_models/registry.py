"""The capability registry: what each model or service is, how it is reached, what its terms allow, and the evidence for each statement.

The registry is data (`data/models.json`); this module holds the typed shape, the loader and the checks that keep the data honest:

* every entry carries evidence (a file and a row of the project's plan files, with the date the source was read);
* the `hosted_platform_may_call_for_end_users` value must agree with the rules the entry lists (an entry cannot say "yes" and carry a bar, and a
  restrictive licence cannot be registered without a rule that holds it);
* a pinned model revision is never a branch name (the plan files require pinned revisions, never `main`);
* no string carries a secret, an e-mail address or an endpoint URL.

Nothing here reads the network, the clock or the environment. A violation raises `RegistryError`, whose message names field paths and never values.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from genoarch_schema.canonical import sha256_hex
from pydantic import Field, ValidationError, field_validator, model_validator

from ._base import IsoDate, ShortText, StrictModel, Text, Token
from .errors import RegistryError, UnknownModelError
from .hygiene import scan_text
from .vocab import (
    BLOCKING_RULES,
    FORBIDDEN_REVISIONS,
    GATING_RULES,
    AuthKind,
    CommercialUse,
    Cost,
    GatingKind,
    LicenceClass,
    MayCall,
    ModelKind,
    QuotaState,
    RevisionPolicy,
    RuleCode,
)

SCHEMA_VERSION = 1
DATA_DIR = Path(__file__).resolve().parent / "data"
MODELS_FILE = DATA_DIR / "models.json"

_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_STEP_ID = re.compile(r"^(?:[0-9]{1,2}[a-z]?|F[1-6])$")


class EvidenceRef(StrictModel):
    """One row of one plan file. `date_read` is the date the source says it was read; a design document that states none carries the date MODEL01 read it."""

    file: ShortText
    row: ShortText
    date_read: IsoDate
    note: Optional[ShortText] = None


class Authentication(StrictModel):
    kind: AuthKind
    note: Text


class Quota(StrictModel):
    """The quota exactly as the source states it. A number the source does not give is never filled in: the state says why there is no text."""

    state: QuotaState
    text: Optional[Text] = None
    source: Optional[EvidenceRef] = None
    note: Optional[Text] = None

    @model_validator(mode="after")
    def _text_needs_source(self) -> "Quota":
        if self.state == QuotaState.STATED and self.text is None:
            raise ValueError("a stated quota needs its text")
        if self.text is not None and self.source is None:
            raise ValueError("a quota text needs its source")
        return self


class LicenceInfo(StrictModel):
    name: Text
    klass: LicenceClass = Field(alias="class")
    commercial_use: CommercialUse
    cost: Cost
    note: Optional[Text] = None


class MayCallInfo(StrictModel):
    """`value` answers A2 section 1: may a hosted, multi-user platform call this on behalf of its end users? `reason` says why in one or two sentences."""

    value: MayCall
    reason: Text


class Gating(StrictModel):
    kind: GatingKind
    text: Text


class StepRef(StrictModel):
    """A platform step (HF01 / DS04 numbering) that may use the model, with the file that says so."""

    step: str
    source: EvidenceRef
    note: Optional[ShortText] = None

    @field_validator("step")
    @classmethod
    def _step_shape(cls, value: str) -> str:
        if not _STEP_ID.match(value):
            raise ValueError("step id is not of the form 13, 4b or F6")
        return value


class HardwareHint(StrictModel):
    text: Text
    source: EvidenceRef


class RuleSpec(StrictModel):
    """One gate rule that applies to the entry. `params` holds only JSON scalars and lists of strings."""

    rule: RuleCode
    basis: Tuple[EvidenceRef, ...] = Field(min_length=1)
    text: Text
    params: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("params")
    @classmethod
    def _json_simple(cls, value: Dict[str, Any]) -> Dict[str, Any]:
        for key, item in value.items():
            if not re.match(r"^[a-z][a-z0-9_]{0,31}$", key):
                raise ValueError("a rule parameter name is not a lower-case token")
            ok = isinstance(item, (str, bool, int)) or (isinstance(item, list) and all(isinstance(part, str) for part in item))
            if not ok:
                raise ValueError("a rule parameter must be a string, a boolean, an integer or a list of strings")
        return value


class Revision(StrictModel):
    """How the revision of the model is pinned. `pinned` is set only when a plan file gives the value; a branch name is refused."""

    policy: RevisionPolicy
    pinned: Optional[ShortText] = None
    note: Text

    @model_validator(mode="after")
    def _never_a_branch(self) -> "Revision":
        if self.pinned is not None:
            lowered = self.pinned.strip().lower()
            if lowered in FORBIDDEN_REVISIONS or lowered.endswith("/main") or lowered.startswith("refs/heads/"):
                raise ValueError("a pinned revision must not be a branch name or a floating label")
            if self.policy == RevisionPolicy.HUB_COMMIT_AT_DOWNLOAD and not _HEX40.match(self.pinned):
                raise ValueError("a Hub commit pin must be 40 hexadecimal characters")
        return self


class ModelEntry(StrictModel):
    id: Token
    name: ShortText
    kind: ModelKind
    primary_task: Text
    access_route: Text
    hub_repos: Tuple[ShortText, ...] = ()
    authentication: Authentication
    quota: Quota
    licence: LicenceInfo
    may_call: MayCallInfo
    output_restrictions: Tuple[Text, ...] = ()
    gating: Gating
    platform_steps: Tuple[StepRef, ...] = ()
    platform_steps_note: Optional[Text] = None
    hardware_hint: Optional[HardwareHint] = None
    rules: Tuple[RuleSpec, ...] = ()
    obligations: Tuple[Text, ...] = ()
    taint: Tuple[Token, ...] = ()
    revision: Revision
    adapter: Optional[Token] = None
    evidence: Tuple[EvidenceRef, ...] = Field(min_length=1)
    notes: Tuple[Text, ...] = ()
    unverified: Tuple[Text, ...] = ()

    @property
    def date_read(self) -> str:
        """The latest date any evidence of this entry was read."""
        return max(item.date_read for item in self.evidence)

    @property
    def platform_class(self) -> str:
        return self.licence.klass.platform_class

    def rule(self, code: RuleCode) -> Optional[RuleSpec]:
        for spec in self.rules:
            if spec.rule == code:
                return spec
        return None

    def has_rule(self, code: RuleCode) -> bool:
        return self.rule(code) is not None

    @model_validator(mode="after")
    def _consistent(self) -> "ModelEntry":
        codes = [spec.rule for spec in self.rules]
        if len(set(codes)) != len(codes):
            raise ValueError("an entry lists each rule at most once")
        blocking = [code for code in codes if code in BLOCKING_RULES]
        gating = [code for code in codes if code in GATING_RULES]
        value = self.may_call.value
        if value == MayCall.YES and (blocking or gating):
            raise ValueError("an entry that may be called carries no blocking or gating rule")
        if value == MayCall.NO and not blocking:
            raise ValueError("an entry that may not be called needs a blocking rule")
        if value == MayCall.CONDITIONAL and (blocking or not gating):
            raise ValueError("a conditional entry needs a gating rule and no blocking rule")
        if value == MayCall.UNVERIFIED and RuleCode.TERMS_REVIEW not in codes:
            raise ValueError("an entry whose may-call answer is UNVERIFIED needs the terms_review rule")
        klass = self.licence.klass
        if klass in (LicenceClass.NONCOMMERCIAL_ONLY, LicenceClass.ACADEMIC_ONLY) and not (blocking or RuleCode.NC_ORG_ONLY in codes):
            raise ValueError("a non-commercial or academic licence needs the nc_org_only rule or a blocking rule")
        if self.licence.commercial_use == CommercialUse.NO and not (blocking or RuleCode.NC_ORG_ONLY in codes):
            raise ValueError("a licence that bars commercial use needs the nc_org_only rule or a blocking rule")
        if klass in (LicenceClass.RESTRICTED_DUA, LicenceClass.UNKNOWN, LicenceClass.PAID) and not (blocking or gating):
            raise ValueError("a restricted, paid or unknown licence needs a blocking or gating rule")
        if self.hub_repos and self.kind != ModelKind.OPEN_WEIGHTS:
            raise ValueError("hub repositories belong to open-weights entries")
        if self.quota.state == QuotaState.NOT_APPLICABLE and self.kind in (ModelKind.KEYED_API, ModelKind.HOSTED_GATEWAY):
            raise ValueError("a hosted API or gateway is metered: its quota cannot be not_applicable")
        for text in self.unverified:
            if "UNVERIFIED" not in text:
                raise ValueError("each unverified item says UNVERIFIED in its own text")
        return self


class Registry(StrictModel):
    schema_version: int
    as_of: IsoDate
    description: Text
    entries: Tuple[ModelEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_ids(self) -> "Registry":
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported registry schema version")
        ids = [entry.id for entry in self.entries]
        if len(set(ids)) != len(ids):
            raise ValueError("entry ids must be unique")
        return self

    def ids(self) -> Tuple[str, ...]:
        return tuple(entry.id for entry in self.entries)

    def get(self, model_id: str) -> ModelEntry:
        for entry in self.entries:
            if entry.id == model_id:
                return entry
        raise UnknownModelError("the model id is not in the registry")

    def find(self, model_id: str) -> Optional[ModelEntry]:
        for entry in self.entries:
            if entry.id == model_id:
                return entry
        return None

    @property
    def digest(self) -> str:
        """`sha256:` plus the digest of the canonical JSON of the whole registry: the version stamp that goes into every provenance record."""
        return "sha256:" + sha256_hex(self.model_dump(mode="json", by_alias=True))


def _screen(raw: Any, path: str, problems: List[str]) -> None:
    """Walk the raw JSON and record where a string trips a hygiene screen (the pattern name and the path, never the text)."""
    if isinstance(raw, str):
        for name in scan_text(raw):
            problems.append(f"{path}: text trips the {name} screen")
    elif isinstance(raw, list):
        for index, item in enumerate(raw):
            _screen(item, f"{path}[{index}]", problems)
    elif isinstance(raw, dict):
        for key, item in raw.items():
            _screen(item, f"{path}.{key}" if path else str(key), problems)


def _error_lines(error: ValidationError, limit: int = 20) -> List[str]:
    lines = []
    for item in error.errors(include_input=False, include_url=False):
        location = ".".join(str(part) for part in item["loc"]) or "<registry>"
        lines.append(f"{location}: {item['msg']}")
    return sorted(set(lines))[:limit]


def parse_registry(raw: Any) -> Registry:
    """Validate a parsed registry document. Raises `RegistryError` listing field paths and rule messages, never values."""
    problems: List[str] = []
    _screen(raw, "", problems)
    if problems:
        raise RegistryError("registry text failed the hygiene screens: " + "; ".join(sorted(set(problems))[:20]))
    try:
        return Registry.model_validate(raw)
    except ValidationError as error:
        raise RegistryError("registry validation failed: " + "; ".join(_error_lines(error))) from None


def load_registry(path: Optional[Path] = None) -> Registry:
    """Read and validate the registry file (the packaged `data/models.json` unless a path is given)."""
    target = Path(path) if path is not None else MODELS_FILE
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except OSError:
        raise RegistryError("the registry file could not be read") from None
    except json.JSONDecodeError as error:
        raise RegistryError(f"the registry file is not valid JSON (line {error.lineno}, column {error.colno})") from None
    return parse_registry(raw)


@lru_cache(maxsize=1)
def get_registry() -> Registry:
    """The packaged registry, loaded once per process."""
    return load_registry()
