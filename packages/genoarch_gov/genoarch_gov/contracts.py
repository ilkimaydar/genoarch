"""Typed vocabulary of the gate: actions, verdicts, `Decision`, the request context and the deployment profile.

A `Decision` carries no record: only the governance hash, the verdict, a code from `genoarch_schema.GovCode`, a plain-language message, a
`resolves_with` hint and closed tokens (conditions, details). It never echoes a string the caller supplied.

The context and profile are validated before use; anything outside their closed vocabulary is refused, because a typo that is silently
dropped would loosen a rule (a misspelt `ttl_days` would read as "no time stated").
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional, Union

from genoarch_schema.canonical import canonical_json
from genoarch_schema.governance import GovCode, GovDecision, gov_code_info

from . import texts
from .decisions import ALL_CLASSES, D_SF1_2, D_SF1_3, D_SF1_4, RETENTION_MODELS_IMPLEMENTED, SUBMISSION_USE_VALUES
from .operator_profile import OperatorProfile


class Action(str, Enum):
    """What a stage asks the gate before it acts. The first six are the SF1 section 2 list; `class_change` is the seventh the reference gate routes."""

    EGRESS = "egress"
    PERSISTENCE = "persistence"
    MODEL_CALL = "model_call"
    PURPOSE = "purpose"
    LICENCE_USE = "licence_use"
    EXPORT = "export"
    CLASS_CHANGE = "class_change"


STAGE_ACTIONS: tuple[Action, ...] = (
    Action.EGRESS, Action.PERSISTENCE, Action.MODEL_CALL, Action.PURPOSE, Action.LICENCE_USE, Action.EXPORT,
)


class Verdict(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    ALLOW_WITH_CONDITIONS = "allow_with_conditions"
    NEEDS_HUMAN = "needs_human"


# How restrictive a verdict is. A tightening change may raise the rank of a decision, never lower it (the property tests check this).
VERDICT_RANK: dict[Verdict, int] = {Verdict.ALLOW: 0, Verdict.ALLOW_WITH_CONDITIONS: 1, Verdict.NEEDS_HUMAN: 2, Verdict.DENY: 3}

EGRESS_LEVELS: dict[str, int] = {"E0": 0, "E1": 1, "E2": 2, "E3": 3}
MODEL_KINDS: dict[str, int] = {"local_only": 1, "platform_hosted": 2, "third_party_hosted": 3}
MODEL_USE_LEVELS: dict[str, int] = {"none": 0, **MODEL_KINDS}
CLASS_LEVELS: dict[str, int] = {name: index for index, name in enumerate(ALL_CLASSES)}
PURPOSES: tuple[str, ...] = ("research", "ancestry_stratification", "drug_development_research", "method_development", "reanalysis_watch")
LICENCE_CLASSES: tuple[str, ...] = ("A", "B", "C", "D")


@dataclass(frozen=True, slots=True)
class Decision:
    """The gate's answer. `code` is None for allow and allow_with_conditions; otherwise it is a `GovCode` that fits the verdict."""

    verdict: Verdict
    action: Optional[Action]
    code: Optional[GovCode]
    reason: str
    message: str
    resolves_with: Optional[str]
    conditions: tuple[str, ...] = ()
    governance_hash: Optional[str] = None
    details: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.verdict in (Verdict.ALLOW, Verdict.ALLOW_WITH_CONDITIONS):
            if self.code is not None:
                raise ValueError("an allow carries no code")
            if (self.verdict is Verdict.ALLOW) == bool(self.conditions):
                raise ValueError("allow has no conditions and allow_with_conditions has at least one")
            return
        if self.code is None:
            raise ValueError("a deny or needs_human carries a code")
        info = gov_code_info(self.code)
        if self.verdict is Verdict.DENY and info.decision is not GovDecision.DENY:
            raise ValueError("this code is not a denial code")
        if self.verdict is Verdict.NEEDS_HUMAN and not (info.decision is GovDecision.NEEDS_HUMAN or info.also_needs_human):
            raise ValueError("this code is not a needs_human code")

    @property
    def allowed(self) -> bool:
        return self.verdict in (Verdict.ALLOW, Verdict.ALLOW_WITH_CONDITIONS)

    @property
    def denied(self) -> bool:
        return self.verdict is Verdict.DENY

    @property
    def needs_human(self) -> bool:
        return self.verdict is Verdict.NEEDS_HUMAN

    @property
    def rank(self) -> int:
        return VERDICT_RANK[self.verdict]

    def stamped(self, action: Optional[Action], governance_hash: Optional[str]) -> "Decision":
        """The same decision with the action asked and the hash of the record in force."""
        return Decision(self.verdict, action, self.code, self.reason, self.message, self.resolves_with, self.conditions, governance_hash, self.details)

    def as_dict(self) -> dict[str, Any]:
        """JSON-like form with fixed keys; lists keep the gate's order."""
        return {
            "action": self.action.value if self.action else None,
            "code": self.code.value if self.code else None,
            "conditions": list(self.conditions),
            "details": list(self.details),
            "governance_hash": self.governance_hash,
            "message": self.message,
            "reason": self.reason,
            "resolves_with": self.resolves_with,
            "verdict": self.verdict.value,
        }

    def to_json(self) -> str:
        """Canonical JSON text of `as_dict()` (sorted keys, no whitespace): the same decision always gives the same bytes."""
        return canonical_json(self.as_dict())


def make_allow(conditions: tuple[str, ...] = ()) -> Decision:
    conditions = tuple(conditions)
    if conditions:
        message = "Allowed with conditions: " + texts.describe_conditions(conditions) + "."
        return Decision(Verdict.ALLOW_WITH_CONDITIONS, None, None, "permitted with conditions", message, None, conditions)
    return Decision(Verdict.ALLOW, None, None, "permitted", "Allowed.", None)


def make_deny(code: GovCode, reason: str, details: tuple[str, ...] = ()) -> Decision:
    message = texts.stem_for(code) + " " + texts.sentence(reason)
    return Decision(Verdict.DENY, None, code, reason, message, texts.hint_for(code), (), None, tuple(details))


def make_human(code: GovCode, reason: str, conditions: tuple[str, ...] = (), details: tuple[str, ...] = ()) -> Decision:
    message = texts.NEEDS_HUMAN_STEM + " " + texts.sentence(reason)
    return Decision(Verdict.NEEDS_HUMAN, None, code, reason, message, texts.hint_for(code), tuple(conditions), None, tuple(details))


# ---- the request context ------------------------------------------------------------------------------------------------------------


class ContextError(ValueError):
    """The context is not a mapping, has a field the gate does not define, or has a field of the wrong type. `field` is a safe token."""

    def __init__(self, field: str, problem: str) -> None:
        super().__init__(f"{problem}: {field}")
        self.field = field
        self.problem = problem


_SAFE_FIELD = re.compile(r"^[a-z][a-z0-9_]{0,39}\Z")
_STR_FIELDS = ("level", "processor", "where", "kind", "purpose", "licence_class", "to_class", "user_id", "project_id", "institution_id", "processing_region")
_BOOL_FIELDS = ("noncommercial_only", "human_accepted_terms", "fresh_attestation")
_INT_FIELDS = ("ttl_days", "tier_cap_days", "sharing_level")
_LIST_FIELDS = ("disease_ids",)
CONTEXT_FIELDS: tuple[str, ...] = tuple(sorted((*_STR_FIELDS, *_BOOL_FIELDS, *_INT_FIELDS, *_LIST_FIELDS)))
_MAX_STR, _MAX_INT, _MAX_LIST = 80, 10_000_000, 30


@dataclass(frozen=True)
class Context:
    """The facts a stage supplies with one request. Every field is optional; each action names the ones it needs.

    `fresh_attestation` and `human_accepted_terms` are statements by the caller that a person did something in an interactive session. The gate
    cannot verify them: only the attestation service (SF1 task 6, not built here) may set them.
    """

    level: Optional[str] = None
    processor: Optional[str] = None
    where: Optional[str] = None
    ttl_days: Optional[int] = None
    tier_cap_days: Optional[int] = None
    kind: Optional[str] = None
    purpose: Optional[str] = None
    licence_class: Optional[str] = None
    noncommercial_only: bool = False
    human_accepted_terms: bool = False
    sharing_level: Optional[int] = None
    to_class: Optional[str] = None
    fresh_attestation: bool = False
    disease_ids: tuple[str, ...] = ()
    user_id: Optional[str] = None
    project_id: Optional[str] = None
    institution_id: Optional[str] = None
    processing_region: Optional[str] = None

    @classmethod
    def from_any(cls, value: Union["Context", Mapping[str, Any], None]) -> "Context":
        """A `Context` from a mapping (the reference gate's dict form) or None; anything outside the vocabulary raises ContextError."""
        if value is None:
            return cls()
        if isinstance(value, Context):
            return value
        if not isinstance(value, Mapping):
            raise ContextError("<context>", "the context must be a mapping")
        for key in value:
            if key not in CONTEXT_FIELDS:
                safe_key = key if isinstance(key, str) and _SAFE_FIELD.match(key) else "<invalid_key>"
                raise ContextError(safe_key, "the context has a field the gate does not define")
        clean: dict[str, Any] = {}
        for name in _STR_FIELDS:
            item = value.get(name)
            if item is not None and (not isinstance(item, str) or len(item) > _MAX_STR):
                raise ContextError(name, "the field must be a short string")
            clean[name] = item
        for name in _BOOL_FIELDS:
            item = value.get(name, False)
            if not isinstance(item, bool):
                raise ContextError(name, "the field must be true or false")
            clean[name] = item
        for name in _INT_FIELDS:
            item = value.get(name)
            if item is not None and (isinstance(item, bool) or not isinstance(item, int) or item < 0 or item > _MAX_INT):
                raise ContextError(name, "the field must be a whole number from 0 up")
            clean[name] = item
        diseases = value.get("disease_ids", ())
        if not isinstance(diseases, (list, tuple)) or len(diseases) > _MAX_LIST or any(not isinstance(d, str) or len(d) > 40 for d in diseases):
            raise ContextError("disease_ids", "the field must be a short list of short strings")
        clean["disease_ids"] = tuple(diseases)
        return cls(**clean)


# ---- the deployment profile ---------------------------------------------------------------------------------------------------------


class ProfileError(ValueError):
    """The deployment profile is outside its closed vocabulary."""


_NAME = re.compile(r"^[a-z][a-z0-9_]{1,31}\Z")


@dataclass(frozen=True)
class DeploymentProfile:
    """What the deployment offers. The gate enforces the intersection of this and what the record permits (SF1 section 2).

    * `e3_enabled`: false in the public prototype (S02); E3 egress and hosted model calls are refused where it is false.
    * `server_side_classes`: the data classes this deployment may compute on beyond the device (E2 or above, hosted models) or store
      server-side (D-SF1-4; default C0 and C1).
    * `operator`: a verified `OperatorProfile`, or None. When present the gate reads the stricter of it and the record's own operator block.
    * `operator_submission_use` (D-SF1-3) and `retention_model` (D-SF1-2) are the owner decisions the gate reads; defaults are the spec's
      recommendation.
    """

    name: str = "public_prototype"
    e3_enabled: bool = False
    server_side_classes: frozenset = D_SF1_4.value
    operator: Optional[OperatorProfile] = None
    operator_submission_use: str = D_SF1_3.value
    retention_model: str = D_SF1_2.value

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not _NAME.match(self.name):
            raise ProfileError("name must be a short lower-case token")
        if not isinstance(self.e3_enabled, bool):
            raise ProfileError("e3_enabled must be true or false")
        classes = self.server_side_classes
        if not isinstance(classes, frozenset) or not classes <= frozenset(ALL_CLASSES):
            raise ProfileError("server_side_classes must be a frozenset of C0 to C3")
        if self.operator is not None and not isinstance(self.operator, OperatorProfile):
            raise ProfileError("operator must be a verified OperatorProfile or None")
        if self.operator_submission_use not in SUBMISSION_USE_VALUES:
            raise ProfileError("operator_submission_use is not one of the known values")
        if self.retention_model not in RETENTION_MODELS_IMPLEMENTED:
            raise ProfileError("retention_model is not implemented (D-SF1-2 supports a and b)")

    @classmethod
    def from_any(cls, value: Union["DeploymentProfile", Mapping[str, Any], None]) -> "DeploymentProfile":
        """A profile from None (the public prototype), a profile, or a mapping such as the reference gate's `{"e3_enabled": True}`."""
        if value is None:
            return PUBLIC_PROFILE
        if isinstance(value, DeploymentProfile):
            return value
        if not isinstance(value, Mapping):
            raise ProfileError("the profile must be a DeploymentProfile or a mapping")
        names = {"name", "e3_enabled", "server_side_classes", "operator", "operator_submission_use", "retention_model"}
        if any(key not in names for key in value):
            raise ProfileError("the profile has a field the gate does not define")
        fields = dict(value)
        if "server_side_classes" in fields:
            raw = fields["server_side_classes"]
            if not isinstance(raw, (list, tuple, set, frozenset)):
                raise ProfileError("server_side_classes must be a collection of classes")
            try:
                fields["server_side_classes"] = frozenset(raw)
            except TypeError:
                raise ProfileError("server_side_classes must hold only class names") from None
        return cls(**fields)

    def with_changes(self, **changes: Any) -> "DeploymentProfile":
        """A copy with some fields replaced (validated again)."""
        values = {
            "name": self.name, "e3_enabled": self.e3_enabled, "server_side_classes": self.server_side_classes, "operator": self.operator,
            "operator_submission_use": self.operator_submission_use, "retention_model": self.retention_model,
        }
        values.update(changes)
        return DeploymentProfile(**values)


PUBLIC_PROFILE = DeploymentProfile()
INSTITUTION_PROFILE = DeploymentProfile(name="institution_hosted", e3_enabled=True, server_side_classes=frozenset(ALL_CLASSES))
