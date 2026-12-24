"""Operator profile object and signing (SF1 section 4 "Operator status (F03)", backlog task 8).

One deployment-level object: `operator_profile` (non_commercial_org or commercial) plus `charged`, "signed by a human, hashed into each record".
Any charging counts as commercial for licence gating (SF1: conservative, for counsel).

* `OperatorProfile.profile_hash()` is the SHA-256 of the canonical JSON of the profile body. It is the value a new `GovernanceRecord` carries in
  `operator.profile_hash` (use `record_block()`).
* `sign_operator_profile(profile, key)` adds an HMAC-SHA-256 over a fixed purpose label, the hash and the body. The key is an argument: it is
  never stored, logged, defaulted or read from the environment.
* `verify_operator_profile` recomputes both and compares in constant time. `load_verified_operator` returns the profile or raises.

What a valid signature proves: that someone holding the key produced exactly this profile. It does not prove that a person did; SF1 requires a
human session for the write, and that rule belongs to the Step 0 service (SF1 task 6, not built here). Nothing in this module signs on anyone's
behalf, and no key ships with the package.
"""
from __future__ import annotations

import hmac
from collections.abc import Mapping
from datetime import datetime
from typing import Annotated, Any, Literal, Union

from genoarch_schema.canonical import canonical_json, hmac_sha256_hex, sha256_hex
from genoarch_schema.governance import UserId
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StringConstraints, ValidationError, field_validator

from .decisions import D_SF1_1

SIGNATURE_PURPOSE = "genoarch_operator_profile_signature_v1"
SIGNATURE_PREFIX = "hmac-sha256:"

IsoDateTimeZ = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")]
Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Signature = Annotated[str, StringConstraints(pattern=r"^hmac-sha256:[0-9a-f]{64}$")]


class OperatorProfileError(ValueError):
    """The signed profile is malformed, was altered, or was signed under another key."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class OperatorProfile(_Strict):
    """The deployment-level operator status. `signed_by` and `signed_at` are part of the hashed body, so re-signing changes the hash."""

    operator_profile: Literal["non_commercial_org", "commercial"]
    charged: StrictBool
    profile_version: Annotated[StrictInt, Field(ge=1, le=10000)]
    signed_by: UserId
    signed_at: IsoDateTimeZ

    @field_validator("signed_at")
    @classmethod
    def _real_time(cls, value: str) -> str:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        return value

    @property
    def commercial_or_charging(self) -> bool:
        """True when the operator is commercial or charges anything (SF1: any charging counts as commercial for licence gating)."""
        return self.operator_profile == "commercial" or self.charged

    def body(self) -> dict[str, Any]:
        """The profile as JSON-like data: what the hash and the signature cover."""
        return self.model_dump(mode="json")

    def profile_hash(self) -> str:
        """SHA-256 (64 lower-case hex characters) of the canonical JSON of the body."""
        return sha256_hex(self.body())

    def record_block(self) -> dict[str, Any]:
        """The `operator` block of a new governance record: status, charging flag and this profile's hash."""
        return {"operator_profile": self.operator_profile, "charged": self.charged, "profile_hash": self.profile_hash()}


class SignedOperatorProfile(_Strict):
    """An operator profile with its SHA-256 hash and an HMAC-SHA-256 signature made under a key the caller holds (`sign_operator_profile`)."""

    profile: OperatorProfile
    profile_hash: Sha256Hex
    signature: Signature

    def to_json(self) -> str:
        """Canonical JSON text (sorted keys, no whitespace), so the same object always gives the same bytes."""
        return canonical_json(self)


def default_operator_profile(signed_by: str, signed_at: str, profile_version: int = 1) -> OperatorProfile:
    """A profile at the D-SF1-1 recommended default (non_commercial_org, no charging). The caller still has to sign it."""
    return OperatorProfile(
        operator_profile=D_SF1_1.value.operator_profile,
        charged=D_SF1_1.value.charged,
        profile_version=profile_version,
        signed_by=signed_by,
        signed_at=signed_at,
    )


def _signed_payload(profile: OperatorProfile, profile_hash: str) -> dict[str, Any]:
    return {"purpose": SIGNATURE_PURPOSE, "profile_hash": profile_hash, "profile": profile.body()}


def _same(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode("ascii"), right.encode("ascii"))


def sign_operator_profile(profile: OperatorProfile, key: bytes) -> SignedOperatorProfile:
    """Hash the profile and sign it under `key` (bytes, at least 16: a shorter or non-bytes key raises ValueError or TypeError)."""
    profile_hash = profile.profile_hash()
    signature = SIGNATURE_PREFIX + hmac_sha256_hex(_signed_payload(profile, profile_hash), key)
    return SignedOperatorProfile(profile=profile, profile_hash=profile_hash, signature=signature)


def verify_operator_profile(signed: Union[SignedOperatorProfile, Mapping[str, Any]], key: bytes) -> bool:
    """True only when the stored hash and the signature both match the profile body under `key`. Malformed input is False, never an exception.

    A key that is not bytes or is shorter than 16 bytes still raises: that is a configuration error, not a tampered profile.
    """
    try:
        candidate = signed if isinstance(signed, SignedOperatorProfile) else SignedOperatorProfile.model_validate(signed)
        recomputed = candidate.profile.profile_hash()
    except (ValidationError, TypeError, ValueError, AttributeError):
        hmac_sha256_hex({}, key)  # still reject a bad key, so a caller cannot learn that a malformed profile "passed" key checks
        return False
    expected = SIGNATURE_PREFIX + hmac_sha256_hex(_signed_payload(candidate.profile, recomputed), key)
    hash_ok = _same(candidate.profile_hash, recomputed)
    signature_ok = _same(candidate.signature, expected)
    return hash_ok and signature_ok


def load_verified_operator(signed: Union[SignedOperatorProfile, Mapping[str, Any]], key: bytes) -> OperatorProfile:
    """The profile of a signed object whose hash and signature verify; otherwise OperatorProfileError. The key is not kept."""
    if not verify_operator_profile(signed, key):
        raise OperatorProfileError("the operator profile is malformed, altered, or signed under another key")
    return signed.profile if isinstance(signed, SignedOperatorProfile) else SignedOperatorProfile.model_validate(signed).profile


def operator_matches_record(profile: OperatorProfile, record_profile_hash: str) -> bool:
    """True when a record's `operator.profile_hash` is this profile's hash (the record was made under this exact profile)."""
    return _same(profile.profile_hash(), record_profile_hash) if isinstance(record_profile_hash, str) and record_profile_hash.isascii() else False
