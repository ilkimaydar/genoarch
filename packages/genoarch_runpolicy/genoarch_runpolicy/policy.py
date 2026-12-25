"""F6a, the run policy object and its hash (SX1 section 2 and section 4, task SX1-12).

`RunPolicy = { policy_name? (not hashed), alpha: "0.05"|"0.10"|"0.20"|"stage_default", asof?: { knowledge_asof, rule, resources[{resource_id, required,
allow_approximate?}] }, exclude: { resource_ids[], licence_classes[] }, carry_forward: bool }`; `policy_hash = sha256(canonical JSON, sorted, name dropped)`.

The hash is taken over a normalised body so that the same policy always gives the same hash: the name is dropped, resource lists are sorted by id,
exclusions are sorted and de-duplicated, an absent `asof` and a null one are the same, the rule defaults to `on_or_before`, and `allow_approximate: false`
is the same as leaving it out. Canonical JSON and the SHA-256 are `genoarch_schema`'s (imported, not copied). Nothing here reads a clock.

Choices this package makes that the specification does not state (UNVERIFIED, listed in the README): the decimal shape of a non-preset `alpha`; that the
rule defaults to `on_or_before` (SX1 lists `rule` as required, SF5 `AsOfRequest` as optional); the policy-name length cap of 80; and the rule that one
resource may not be both required by the as-of block and excluded (POL-05).
"""
import re
from datetime import date, datetime
from fractions import Fraction
from typing import Any, Dict, List, Literal, Optional, Tuple

from genoarch_resources import asof as _resources_asof
from genoarch_schema import canonical_json, sha256_hex
from pydantic import Field, StrictBool, field_validator, model_validator

from ._base import Closed

ALPHA_PRESETS: Tuple[str, ...] = ("0.05", "0.10", "0.20")
STAGE_DEFAULT = "stage_default"
ASOF_RULES: Tuple[str, ...] = _resources_asof.RULES  # ("on_or_before", "strictly_before"), SF5 section 5, from genoarch_resources
LICENCE_LETTERS: Tuple[str, ...] = ("A", "B", "C", "D", "U")  # A10 4.1 / SF5 4.2 platform classes, as genoarch_resources maps them
NAME_MAX_CHARS = 80
_RESOURCE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/+\-]{0,63}$")  # the id shape genoarch_resources.Resource enforces
_FREE_ALPHA = re.compile(r"^0\.[0-9]{1,6}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

Rule = Literal["on_or_before", "strictly_before"]
LicenceLetter = Literal["A", "B", "C", "D", "U"]


def _check_id(value: str) -> str:
    if not isinstance(value, str) or not _RESOURCE_ID.match(value):
        raise ValueError("a resource id starts with a letter or digit and uses letters, digits and . _ : / + -")
    return value


def is_real_date(text: Any) -> bool:
    """True for a calendar date written `YYYY-MM-DD` (month 13 and 30 February are refused)."""
    if not isinstance(text, str) or not _DATE.match(text):
        return False
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return False
    return True


class AsOfResource(Closed):
    """One resource of the as-of block: whether the run needs a dated release of it, and whether an approximate one may stand in (SF5 `AsOfRequest`)."""

    resource_id: str
    required: StrictBool
    allow_approximate: StrictBool = False

    @field_validator("resource_id")
    @classmethod
    def _id(cls, value: str) -> str:
        return _check_id(value)


class AsOf(Closed):
    """The as-of block: the knowledge date, the rule (`on_or_before` or `strictly_before`) and the resources the date applies to."""

    knowledge_asof: str
    rule: Rule = "on_or_before"
    resources: Tuple[AsOfResource, ...] = ()

    @field_validator("knowledge_asof")
    @classmethod
    def _date(cls, value: str) -> str:
        if not is_real_date(value):
            raise ValueError("POL-01: knowledge_asof is a real calendar date written YYYY-MM-DD")
        return value

    @model_validator(mode="after")
    def _distinct(self) -> "AsOf":
        ids = [r.resource_id for r in self.resources]
        if len(ids) != len(set(ids)):
            raise ValueError("POL-02: a resource appears twice in the as-of block")
        return self

    @property
    def as_date(self) -> date:
        """The knowledge date as a `date`."""
        return date.fromisoformat(self.knowledge_asof)


class Exclude(Closed):
    """Resources and licence classes left out of the run."""

    resource_ids: Tuple[str, ...] = ()
    licence_classes: Tuple[LicenceLetter, ...] = ()

    @field_validator("resource_ids")
    @classmethod
    def _ids(cls, values: Tuple[str, ...]) -> Tuple[str, ...]:
        for value in values:
            _check_id(value)
        return values


class RunPolicy(Closed):
    """The saved run policy: error budget, as-of date and rule, exclusions and carry-forward. `policy_name` is a label and is not hashed."""

    policy_name: Optional[str] = Field(default=None)
    alpha: str = STAGE_DEFAULT
    asof: Optional[AsOf] = None
    exclude: Exclude = Exclude()
    carry_forward: StrictBool = False

    @field_validator("policy_name")
    @classmethod
    def _name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if not value.strip() or len(value) > NAME_MAX_CHARS or any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            raise ValueError("POL-04: a policy name is 1 to 80 printable characters")
        return value

    @field_validator("alpha")
    @classmethod
    def _alpha(cls, value: str) -> str:
        if value == STAGE_DEFAULT or value in ALPHA_PRESETS:
            return value
        if _FREE_ALPHA.match(value) and Fraction(value) > 0:
            return value  # a non-preset error budget is storable; dispatch refuses it unless the owner enables free alpha (OD-142 option b)
        raise ValueError("POL-03: alpha is a preset, stage_default, or a decimal between 0 and 1 written 0.xxx")

    @model_validator(mode="after")
    def _no_required_and_excluded(self) -> "RunPolicy":
        if self.asof is not None:
            required = {r.resource_id for r in self.asof.resources if r.required}
            if required & set(self.exclude.resource_ids):
                raise ValueError("POL-05: a resource cannot be both required by the as-of block and excluded")
        return self

    # ---- normal form and hash ------------------------------------------------------------------------------------------------

    def normalised(self) -> Dict[str, Any]:
        """The hashed body as plain JSON: name dropped, lists sorted and de-duplicated, defaults written out."""
        asof: Optional[Dict[str, Any]] = None
        if self.asof is not None:
            resources: List[Dict[str, Any]] = []
            for item in sorted(self.asof.resources, key=lambda r: r.resource_id):
                entry: Dict[str, Any] = {"resource_id": item.resource_id, "required": item.required}
                if item.allow_approximate:
                    entry["allow_approximate"] = True
                resources.append(entry)
            asof = {"knowledge_asof": self.asof.knowledge_asof, "rule": self.asof.rule, "resources": resources}
        return {
            "alpha": self.alpha,
            "asof": asof,
            "carry_forward": bool(self.carry_forward),
            "exclude": {"licence_classes": sorted(set(self.exclude.licence_classes)), "resource_ids": sorted(set(self.exclude.resource_ids))},
        }

    def canonical(self) -> str:
        """Canonical JSON text of the normalised body (what is hashed)."""
        return canonical_json(self.normalised())

    @property
    def policy_hash(self) -> str:
        """Lower-case hex SHA-256 (64 characters) of the canonical normalised body. Renaming the policy or reordering its lists does not change it."""
        return sha256_hex(self.normalised())

    @property
    def knowledge_asof(self) -> Optional[str]:
        """The as-of date the policy carries, or None: the run request takes its date from here (SX1 section 2: as-of derived from policy)."""
        return self.asof.knowledge_asof if self.asof is not None else None


def parse_policy(raw: Any) -> RunPolicy:
    """Validate a policy given as a dictionary (or return a `RunPolicy` unchanged). Raises pydantic's ValidationError; the error never repeats the input."""
    return raw if isinstance(raw, RunPolicy) else RunPolicy.model_validate(raw)
