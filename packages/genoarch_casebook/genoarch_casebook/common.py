"""Shared building blocks: the closed model base, pins, the output hash, the forbidden-key walk and the date helpers.

The hash scheme is the platform's canonical JSON (`genoarch_schema.canonical_json`), not the Python `json.dumps` form the SX3 examples use, so
a hash here differs from the stored example hash wherever a float is integral (`1.0` is `1`) or a character is not ASCII. The tests prove that the
content equals the examples by recomputing the example hash scheme on this package's output.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Mapping, Optional

from genoarch_schema import PinRef, canonical_json, sha256_hex
from pydantic import BaseModel, ConfigDict, field_validator

from .errors import RuleViolation
from .vocab import FORBIDDEN_KEYS, ZERO_HASH  # noqa: F401  (ZERO_HASH is re-exported for the ledger module)

HASH_PREFIX = "sha256:"
_HASH_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_ISO_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:+/-]{0,127}$")


class StrictModel(BaseModel):
    """Every model of the package: immutable, unknown fields refused (spec section 2: all models forbid extra fields)."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=False, hide_input_in_errors=True)

    def to_json_dict(self) -> dict[str, Any]:
        """The model as plain JSON values (tuples as lists)."""
        return self.model_dump(mode="json")


def is_iso_date(text: Any) -> bool:
    """True for a real calendar date written YYYY-MM-DD."""
    if not isinstance(text, str) or not _ISO_DATE_RE.match(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def check_date(value: str, field: str = "date") -> str:
    """Return `value` when it is a real YYYY-MM-DD date, else raise rule C-01."""
    if not is_iso_date(value):
        raise RuleViolation("C-01", "a date must be a real calendar date written YYYY-MM-DD", field)
    return value


def is_hash(text: Any) -> bool:
    """True for `sha256:` followed by 64 lower-case hex characters."""
    return isinstance(text, str) and _HASH_RE.match(text) is not None


def is_token(text: Any) -> bool:
    """True for a public identifier or code: letters, digits and `_ . : + / -`, 1 to 128 characters, no space."""
    return isinstance(text, str) and _TOKEN_RE.match(text) is not None


def object_hash(obj: Any) -> str:
    """`sha256:` plus the canonical-JSON SHA-256 of a JSON-like value or a model."""
    return HASH_PREFIX + sha256_hex(obj)


def text_hash(text: str) -> str:
    """`sha256:` plus the SHA-256 of the UTF-8 bytes of `text` (no canonical JSON: used for printable text and the notice)."""
    import hashlib

    return HASH_PREFIX + hashlib.sha256(text.encode("utf-8")).hexdigest()


_HASH_EXCLUDED = ("output_hash", "_label")


def output_hash_of(output: Mapping[str, Any]) -> str:
    """Hash of an output dictionary without its `output_hash` and `_label` fields (the S08 envelope rule)."""
    return object_hash({key: value for key, value in output.items() if key not in _HASH_EXCLUDED})


def verify_output_hash(output: Mapping[str, Any]) -> bool:
    """True when `output["output_hash"]` equals the hash of the rest of the output."""
    return output.get("output_hash") == output_hash_of(output)


def forbidden_key_paths(obj: Any, path: str = "$") -> list[str]:
    """Paths of every forbidden key anywhere in a JSON-like tree, including keys nested in lists (spec section 2)."""
    found: list[str] = []
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            here = f"{path}.{key}"
            if isinstance(key, str) and key.lower() in FORBIDDEN_KEYS:
                found.append(here)
            found.extend(forbidden_key_paths(value, here))
    elif isinstance(obj, (list, tuple)):
        for index, value in enumerate(obj):
            found.extend(forbidden_key_paths(value, f"{path}[{index}]"))
    return found


def assert_no_forbidden_keys(obj: Any) -> None:
    """Raise rule C-02 when a forbidden key sits anywhere in `obj`; the message names the path, never a value."""
    paths = forbidden_key_paths(obj)
    if paths:
        raise RuleViolation("C-02", "a forbidden key is present", paths[0])


class Pin(StrictModel):
    """A resource pin as the SX3 examples write it: resource, release, release date, date quality and (for a hashed artifact) a digest."""

    resource_id: str
    release_id: str
    released_at: str
    date_quality: str
    sha256: Optional[str] = None

    @field_validator("released_at")
    @classmethod
    def _real_date(cls, value: str) -> str:
        return check_date(value, "released_at")

    @field_validator("date_quality")
    @classmethod
    def _quality(cls, value: str) -> str:
        if value not in ("release", "observed"):
            raise RuleViolation("C-03", "date_quality is release or observed (the SF5 vocabulary)", "date_quality")
        return value

    @field_validator("sha256")
    @classmethod
    def _digest(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not is_hash(value):
            raise RuleViolation("C-04", "sha256 is the prefix sha256: and 64 lower-case hex characters", "sha256")
        return value

    def to_pinref(self, pin_id: int) -> PinRef:
        """The platform's `PinRef` (spec package genoarch_schema): the digest loses its prefix and the release id becomes the version label."""
        digest = self.sha256[len(HASH_PREFIX) :] if self.sha256 else None
        return PinRef(
            pin_id=pin_id,
            resource_id=self.resource_id,
            version_label=self.release_id,
            published_at=self.released_at,
            date_quality=self.date_quality,
            sha256=digest,
        )  # type: ignore[arg-type]


def pins_to_pinrefs(pins: list[Pin]) -> list[PinRef]:
    """Convert a list of pins to `PinRef` objects numbered from 1 in the given order."""
    return [pin.to_pinref(index) for index, pin in enumerate(pins, 1)]


def canonical(obj: Any) -> str:
    """Canonical JSON text of `obj` (re-export of the platform rule, kept here so callers import one module)."""
    return canonical_json(obj)
