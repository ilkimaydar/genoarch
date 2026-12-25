"""Typed entries of the hypothesis ledger (8i): one closed model per kind, and the hash-chain arithmetic (spec section 2, `S8iEntry`).

An entry is hash-chained: `entry_hash` is the SHA-256 of `prev_hash`, a bar and the canonical JSON of the entry without its two hash fields
(the recipe of the SX3 example generator; spec section 4.8 says "hash-chained like SF2's audit log", which was not read: UNVERIFIED).

Field names follow spec section 2 with one change: the hypothesis identifier that the spec calls `hypothesis_key` is serialised as
`hypothesis_hash`. The value is a 64-character SHA-256 digest, and the repository's secret scan flags a `*_key` field holding one
(_BRIEF_impl_r12.md item 4), so the name is changed and the recipe and the value are not.
"""

from __future__ import annotations

import hashlib
from typing import Annotated, Any, Literal, Mapping, Optional, Union

from genoarch_schema import canonical_json, identifier_shape
from pydantic import Field, TypeAdapter, field_validator, model_validator

from .common import HASH_PREFIX, StrictModel, check_date, is_hash, is_token
from .errors import RuleViolation
from .vocab import (
    CANDIDATE_STATES,
    CANDIDATE_STATUSES,
    ENTERED_BY,
    HYPOTHESIS_STATES,
    NOTE_CODES,
    OUTCOME_KINDS,
    RESULT_OWN_TEST,
    RESULT_TRIAL,
    SOURCE_TYPES,
    ZERO_HASH,
)

CASE_REF_PATTERN = r"^cr_[a-z0-9]{2,32}$"  # spec: `case_ref` is random; the examples use cr_01. The shape is this package's pick (UNVERIFIED).
TIER_PATTERN = r"^T[1-9]$"  # the examples use T2 to T4; the spec names the field `tier` only (UNVERIFIED shape)
_CASE_REF = Annotated[str, Field(pattern=CASE_REF_PATTERN)]
_TIER = Annotated[str, Field(pattern=TIER_PATTERN)]


def _token(value: str, field: str) -> str:
    if not is_token(value):
        raise RuleViolation("E-01", "an identifier holds only letters, digits and _ . : + / - (no space, no bar)", field)
    if identifier_shape(value, digit_runs=False, phone=False) is not None:
        raise RuleViolation("E-02", "an identifier looks like an email address or a record number", field)
    return value


def sha256_text_hex(text: str) -> str:
    """Bare hex SHA-256 of the UTF-8 bytes of `text`."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class KeyParts(StrictModel):
    """The five public fields a hypothesis key is built from: stage, subject, predicate, object, source (spec section 4.8, SL08 recipe)."""

    stage: str
    subject: str
    predicate: str
    object: str
    source: str

    @field_validator("stage", "subject", "predicate", "object", "source")
    @classmethod
    def _public_tokens(cls, value: str) -> str:
        return _token(value, "key_parts")

    def digest(self) -> str:
        """Bare 64-character SHA-256 of the five fields joined by `|` in the order stage, subject, predicate, object, source."""
        return sha256_text_hex("|".join([self.stage, self.subject, self.predicate, self.object, self.source]))


class SourceRef(StrictModel):
    """`source:{type: NCT|FDA_APPL|PMID|OWN_RECORD, id}` of spec section 2."""

    type: str
    id: str

    @field_validator("type")
    @classmethod
    def _type(cls, value: str) -> str:
        if value not in SOURCE_TYPES:
            raise RuleViolation("E-03", "the source type is not one of NCT, FDA_APPL, PMID, OWN_RECORD", "source.type")
        return value

    @field_validator("id")
    @classmethod
    def _id(cls, value: str) -> str:
        return _token(value, "source.id")


class Receipt(StrictModel):
    """The purge receipt a tombstone keeps: its own id and the hash of the entry it replaces (spec section 4.8)."""

    purge_receipt_id: str
    prior_entry_hash: str

    @field_validator("purge_receipt_id")
    @classmethod
    def _id(cls, value: str) -> str:
        if not value.startswith("pr_"):
            raise RuleViolation("E-04", "a purge receipt id starts with pr_", "receipt.purge_receipt_id")
        return _token(value, "receipt.purge_receipt_id")

    @field_validator("prior_entry_hash")
    @classmethod
    def _hash(cls, value: str) -> str:
        if not is_hash(value):
            raise RuleViolation("E-05", "prior_entry_hash is sha256: and 64 lower-case hex characters", "receipt.prior_entry_hash")
        return value


class _Chained(StrictModel):
    """Fields every entry carries."""

    seq: int = Field(ge=1)
    entry_id: str
    recorded_at: str
    prev_hash: str
    entry_hash: str

    @field_validator("entry_id")
    @classmethod
    def _entry_id(cls, value: str) -> str:
        return _token(value, "entry_id")

    @field_validator("recorded_at")
    @classmethod
    def _recorded(cls, value: str) -> str:
        return check_date(value, "recorded_at")

    @field_validator("prev_hash", "entry_hash")
    @classmethod
    def _hashes(cls, value: str) -> str:
        if not is_hash(value):
            raise RuleViolation("E-05", "a chain hash is sha256: and 64 lower-case hex characters", "hash")
        return value


class HypothesisEntry(_Chained):
    """A dated therapeutic hypothesis recorded from a stored dossier, or its tombstone (state `tombstoned`: keys and hashes are null)."""

    kind: Literal["hypothesis"] = "hypothesis"
    state: str
    case_ref: _CASE_REF
    dossier_sha256: Optional[str] = None
    key_parts: Optional[KeyParts] = None
    hypothesis_hash: Optional[str] = None
    asof: Optional[str] = None
    tier: Optional[_TIER] = None
    recorded_month: Optional[str] = None
    receipt: Optional[Receipt] = None
    supersedes: Optional[str] = None

    @model_validator(mode="after")
    def _state_shape(self) -> "HypothesisEntry":
        if self.state not in HYPOTHESIS_STATES:
            raise RuleViolation("E-06", "state is active or tombstoned", "state")
        keyed = (self.dossier_sha256, self.key_parts, self.hypothesis_hash, self.asof, self.tier)
        if self.state == "active":
            if any(item is None for item in keyed) or self.receipt is not None or self.recorded_month is not None:
                raise RuleViolation("E-07", "an active hypothesis has every key field and no receipt", "state")
            if not is_hash(self.dossier_sha256):
                raise RuleViolation("E-05", "dossier_sha256 is sha256: and 64 lower-case hex characters", "dossier_sha256")
            check_date(str(self.asof), "asof")
            assert self.key_parts is not None
            if self.hypothesis_hash != self.key_parts.digest():
                raise RuleViolation("E-08", "hypothesis_hash is not the digest of key_parts", "hypothesis_hash")
        else:
            if any(item is not None for item in keyed) or self.receipt is None or self.supersedes is None:
                raise RuleViolation("E-09", "a tombstone keeps no key or hash, carries a receipt and supersedes the entry it replaces", "state")
            if self.recorded_month is None or not self.recorded_month[:4].isdigit() or self.recorded_month[4:5] != "-":
                raise RuleViolation("E-10", "a tombstone keeps the month it was recorded, written YYYY-MM", "recorded_month")
        return self


class OutcomeEntry(_Chained):
    """What later became of a hypothesis: an approval, a trial result or an own test, with its public source and its event date."""

    kind: Literal["outcome"] = "outcome"
    hypothesis_hash: str
    outcome_kind: str
    result: Optional[str] = None
    source: SourceRef
    event_date: str
    entered_by: str
    note_code: str = "none"
    candidate_id: Optional[str] = None
    supersedes: Optional[str] = None

    @field_validator("event_date")
    @classmethod
    def _event_date(cls, value: str) -> str:
        return check_date(value, "event_date")

    @model_validator(mode="after")
    def _closed_lists(self) -> "OutcomeEntry":
        if len(self.hypothesis_hash) != 64 or not all(char in "0123456789abcdef" for char in self.hypothesis_hash):
            raise RuleViolation("E-08", "hypothesis_hash is 64 lower-case hex characters", "hypothesis_hash")
        if self.outcome_kind not in OUTCOME_KINDS:
            raise RuleViolation("E-11", "outcome_kind is approval, trial_result or own_test", "outcome_kind")
        allowed = {"approval": (None,), "trial_result": RESULT_TRIAL, "own_test": RESULT_OWN_TEST}[self.outcome_kind]
        if self.result not in allowed:
            raise RuleViolation("E-12", "result is not allowed for this outcome kind", "result")
        if self.entered_by not in ENTERED_BY:
            raise RuleViolation("E-13", "entered_by is person or person_confirmed", "entered_by")
        if self.note_code not in NOTE_CODES:
            raise RuleViolation("E-14", "note_code is not in the closed list", "note_code")
        if (self.entered_by == "person_confirmed") != (self.candidate_id is not None):
            raise RuleViolation("E-15", "a person-confirmed outcome names its candidate, and only a person-confirmed one does", "candidate_id")
        return self


class CandidateEntry(_Chained):
    """A registry status found by a worker: a suggestion only, never scored, counted only through a person-confirmed outcome."""

    kind: Literal["candidate"] = "candidate"
    candidate_id: str
    hypothesis_hash: str
    source: SourceRef
    observed_status: str
    observed_on: str
    state: str
    auto_scored: Literal[False] = False
    supersedes: Optional[str] = None

    @field_validator("candidate_id")
    @classmethod
    def _candidate_id(cls, value: str) -> str:
        return _token(value, "candidate_id")

    @field_validator("observed_on")
    @classmethod
    def _observed_on(cls, value: str) -> str:
        return check_date(value, "observed_on")

    @model_validator(mode="after")
    def _closed_lists(self) -> "CandidateEntry":
        if len(self.hypothesis_hash) != 64 or not all(char in "0123456789abcdef" for char in self.hypothesis_hash):
            raise RuleViolation("E-08", "hypothesis_hash is 64 lower-case hex characters", "hypothesis_hash")
        if self.observed_status not in CANDIDATE_STATUSES:
            raise RuleViolation("E-16", "observed_status is not in the closed list", "observed_status")
        if self.state not in CANDIDATE_STATES:
            raise RuleViolation("E-17", "state is suggested, accepted or dismissed", "state")
        return self


Entry = Union[HypothesisEntry, OutcomeEntry, CandidateEntry]
_ENTRY_ADAPTER: TypeAdapter[Any] = TypeAdapter(Annotated[Entry, Field(discriminator="kind")])

# Keys that are left out of the stored body when they are null (the examples write them only when they have a value). Every other field is
# written even when null: a null `result` on an approval and the nulls of a tombstone are part of the record.
_OMIT_WHEN_NONE = ("supersedes", "candidate_id", "receipt", "recorded_month")


def parse_entry(raw: Mapping[str, Any]) -> Entry:
    """Validate a stored entry dictionary against its closed model (the `kind` field picks the model)."""
    return _ENTRY_ADAPTER.validate_python(dict(raw))


def entry_to_body(entry: Entry) -> dict[str, Any]:
    """The stored dictionary of an entry: every field except the optional ones that are null."""
    body = entry.model_dump(mode="json")
    for key in _OMIT_WHEN_NONE:
        if key in body and body[key] is None:
            del body[key]
    return body


def compute_entry_hash(prev_hash: str, body: Mapping[str, Any]) -> str:
    """`sha256:` plus the SHA-256 of `prev_hash`, a bar and the canonical JSON of `body` without `entry_hash` and `prev_hash`."""
    payload = {key: value for key, value in body.items() if key not in ("entry_hash", "prev_hash")}
    return HASH_PREFIX + sha256_text_hex(prev_hash + "|" + canonical_json(payload))


def seal(prev_hash: str, seq: int, fields: Mapping[str, Any]) -> dict[str, Any]:
    """Number `fields` as entry `seq`, link it to `prev_hash`, hash it, and return the validated stored dictionary.

    The fields are validated and completed with the model defaults first, so the hash covers exactly the dictionary that is stored.
    """
    draft = {key: value for key, value in fields.items() if key not in ("seq", "prev_hash", "entry_hash")}
    draft.update(seq=seq, prev_hash=prev_hash, entry_hash=ZERO_HASH)
    body = entry_to_body(parse_entry(draft))
    body["entry_hash"] = compute_entry_hash(prev_hash, body)
    return entry_to_body(parse_entry(body))


GENESIS = ZERO_HASH
