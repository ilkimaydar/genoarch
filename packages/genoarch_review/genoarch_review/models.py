"""The records of SL08 section 2.2 as frozen pydantic models (extra fields refused, rejected input never echoed in an error).

`S15Item`, `S15Dossier` and `Session` are integration shims: the S15 package does not exist yet, so they model only what SL08 2.2 says L8 reads
from S15 (a keyed item list, a profile, pins, a knowledge date and an assembly time). Replace them with the S15 types when that package lands.

A review record never holds a computed field: a `Note`, a `Decision` or a `ReviewEvent` refers to evidence only by `item_key` and a hash, and the
evidence types (`S15Item`, `DossierVersion`) are frozen and have no field a review record could write into.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, Optional

from genoarch_interop import is_canonical_key
from genoarch_prov import is_iso_date as _is_iso_date
from genoarch_prov import looks_sensitive, parse_utc_timestamp
from genoarch_schema import canonical_json, identifier_shape, sha256_hex
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from .hashing import item_hash, item_key
from .vocab import (
    DECISIONS,
    DESTINATIONS,
    EXPORT_KINDS,
    EXPORT_STATES,
    MOTIVATIONS,
    NOTE_STATUSES,
    ORIGINS,
    PROFILES,
    SCOPES,
    SECOND_READ_VERDICTS,
    SESSION_KINDS,
    TAG_KINDS,
)

__all__ = [
    "Decision",
    "DecisionRevision",
    "DossierVersion",
    "ExportRecord",
    "ManifestEntry",
    "Note",
    "NoteTag",
    "ReviewEvent",
    "ReviewPolicy",
    "S15Dossier",
    "S15Item",
    "SecondRead",
    "Session",
    "ShareGrant",
    "Subject",
    "build_version",
]


def _check_id(value: str) -> str:
    if looks_sensitive(value) or identifier_shape(value) is not None:
        raise ValueError("an id must not look like an address, a credential or a personal identifier")
    return value


def _check_utc(value: str) -> str:
    if parse_utc_timestamp(value) is None:
        raise ValueError("expected a real UTC time written YYYY-MM-DDTHH:MM:SS[.f]Z")
    return value


def _check_date(value: str) -> str:
    if not _is_iso_date(value):
        raise ValueError("expected a real calendar date YYYY-MM-DD")
    return value


def _check_key_text(value: str) -> str:
    if "|" in value or any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("a key field holds no pipe and no control character")
    return value


def _check_text(value: str) -> str:
    if any((ord(char) < 32 and char not in "\n\t") or ord(char) == 127 for char in value):
        raise ValueError("text holds no control character other than newline and tab")
    return value


Id = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$"), AfterValidator(_check_id)]
Hex64 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Token = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
UtcTime = Annotated[str, AfterValidator(_check_utc)]
IsoDate = Annotated[str, AfterValidator(_check_date)]
KeyText = Annotated[str, StringConstraints(min_length=1, max_length=256), AfterValidator(_check_key_text)]
Text = Annotated[str, StringConstraints(min_length=1, max_length=4000), AfterValidator(_check_text)]
GeneSymbol = Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9-]{0,24}$")]  # the shape of a symbol, not a lookup (UNVERIFIED shape)


class _Model(BaseModel):
    """Frozen, no extra fields, and a validation error never repeats the input (a canary in a note body must not travel into a message)."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True, hide_input_in_errors=True)


# ----------------------------------------------------------------------------------------------------------------------------- S15 shim


class S15Item(_Model):
    """One evidence item of a dossier (integration shim for S15). `stage`, `subject`, `predicate`, `object` and `source` make the key (SL08 2.2)."""

    stage: KeyText
    subject: KeyText
    predicate: KeyText
    object_: KeyText = Field(alias="object")
    source: KeyText
    value: Any = None
    label: Optional[Text] = None
    licence_class: Literal["A", "B", "C", "D"] = "A"  # the four classes of A10 section 5; class D is id and link only in an export (SL08 4.4)
    attribution: Optional[Text] = None  # A10: the exact string a class B resource must display (A10 `attribution_req`)
    link: Optional[Text] = None

    @field_validator("value")
    @classmethod
    def _value_is_json(cls, value: Any) -> Any:
        canonical_json(value)  # raises on NaN, sets, bytes, dates and nesting over 64
        return value

    def key(self) -> str:
        """The item key: it keeps through a re-run because it holds no value, pin or label."""
        return item_key(self.stage, self.subject, self.predicate, self.object_, self.source)

    def digest(self) -> str:
        """The item hash: SHA-256 of the canonical item JSON."""
        return item_hash(self)


class S15Dossier(_Model):
    """A finished dossier as L8 reads it (integration shim for S15): items, pins, panel versions, a knowledge date and an assembly time."""

    case_id: Id
    run_id: Id
    profile: Literal["internal", "partner_share"]
    items: tuple[S15Item, ...]
    pins: tuple[dict[str, Any], ...] = ()
    panel_versions: tuple[Id, ...] = ()
    knowledge_asof: Optional[IsoDate] = None
    assembled_at: UtcTime

    @model_validator(mode="after")
    def _unique_keys(self) -> "S15Dossier":
        keys = [item.key() for item in self.items]
        if len(set(keys)) != len(keys):
            raise ValueError("DS-01: two items share an item key")
        canonical_json(list(self.pins))
        return self

    def pins_digest(self) -> str:
        """Order-independent digest of the pins."""
        return sha256_hex(sorted(self.pins, key=canonical_json))

    def content_sha256(self) -> str:
        """The content hash, assembly time excluded (SL08 2.2): items by key, pins digest, profile, panel versions and the knowledge date."""
        items = sorted(((item.key(), item.digest()) for item in self.items))
        body = {
            "items": [list(pair) for pair in items],
            "knowledge_asof": self.knowledge_asof,
            "panel_versions": sorted(self.panel_versions),
            "pins_digest": self.pins_digest(),
            "profile": self.profile,
        }
        return sha256_hex(body)


# --------------------------------------------------------------------------------------------------------------------------- versions


class ManifestEntry(_Model):
    item_key: Hex64
    item_hash: Hex64


class DossierVersion(_Model):
    """An immutable version of a dossier (SL08 2.2). It holds hashes of the evidence, never notes, decisions or sign-offs."""

    version_id: Id
    case_id: Id
    run_id: Id
    parent_id: Optional[Id] = None
    origin: Literal["run", "reanalysis", "asof_replay", "reopen"]
    content_sha256: Hex64
    manifest: tuple[ManifestEntry, ...]
    pins_digest: Hex64
    panel_versions: tuple[Id, ...] = ()
    knowledge_asof: Optional[IsoDate] = None
    assembled_at: UtcTime
    profile: Literal["internal", "partner_share"]

    @model_validator(mode="after")
    def _rules(self) -> "DossierVersion":
        keys = [entry.item_key for entry in self.manifest]
        if keys != sorted(keys) or len(set(keys)) != len(keys):
            raise ValueError("VR-01: the manifest is sorted by item key with no repeated key")
        if self.origin in ("reanalysis", "reopen") and self.parent_id is None:
            raise ValueError("VR-02: a reanalysis or a reopen names its parent")
        if self.origin == "asof_replay" and self.knowledge_asof is None:
            raise ValueError("VR-03: an as-of replay names its knowledge date")
        if self.parent_id == self.version_id:
            raise ValueError("VR-04: a version is not its own parent")
        return self


def build_version(dossier: S15Dossier, *, version_id: str, parent_id: Optional[str] = None, origin: str = "run") -> DossierVersion:
    """Build the immutable version record of a dossier: the manifest holds one key and one hash per item (blobs are stored once by the store)."""
    if origin not in ORIGINS:
        raise ValueError("origin is not one of the four origins")
    manifest = tuple(sorted((ManifestEntry(item_key=item.key(), item_hash=item.digest()) for item in dossier.items), key=lambda entry: entry.item_key))
    return DossierVersion(
        version_id=version_id,
        case_id=dossier.case_id,
        run_id=dossier.run_id,
        parent_id=parent_id,
        origin=origin,
        content_sha256=dossier.content_sha256(),
        manifest=manifest,
        pins_digest=dossier.pins_digest(),
        panel_versions=tuple(sorted(dossier.panel_versions)),
        knowledge_asof=dossier.knowledge_asof,
        assembled_at=dossier.assembled_at,
        profile=dossier.profile,
    )


# ------------------------------------------------------------------------------------------------------------------------- discussion


class NoteTag(_Model):
    kind: Literal["supports", "contradicts", "not_relevant", "needs_followup"]
    evidence_type: Optional[Token] = None  # the spec's example is `segregation` (2.5); its closed list is not given (UNVERIFIED)


class Note(_Model):
    """A note anchored to an `item_key` (SL08 2.2). The text, if any, is screened before it is built (see `genoarch_review.screen`)."""

    note_id: Id
    case_id: Id
    item_key: Hex64
    item_hash_at_note: Hex64
    motivation: Literal["commenting", "tagging", "assessing"]
    scope: Literal["private", "case"]
    body: Optional[Text] = None
    tag: Optional[NoteTag] = None
    reason_code: Optional[Token] = None
    parent_id: Optional[Id] = None
    author: Id
    at: UtcTime
    status: Literal["open", "resolved"] = "open"

    @model_validator(mode="after")
    def _rules(self) -> "Note":
        if self.motivation == "commenting" and (self.body is None or self.tag is not None):
            raise ValueError("NT-01: a comment has a body and no tag")
        if self.motivation in ("tagging", "assessing") and self.tag is None:
            raise ValueError("NT-02: a tag or an assessment carries a tag")
        if self.motivation == "assessing" and self.tag is not None and self.tag.kind in ("contradicts", "not_relevant") and self.reason_code is None:
            raise ValueError("NT-03: an assessment that contradicts or sets aside an item carries a reason code (my pick)")
        if self.parent_id == self.note_id:
            raise ValueError("NT-04: a note is not its own parent")
        return self


class Subject(_Model):
    gene: GeneSymbol
    variant: Optional[str] = None

    @field_validator("variant")
    @classmethod
    def _variant_key(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not is_canonical_key(value):
            raise ValueError("a variant is a canonical key chrom-pos-ref-alt")
        return value


class SecondRead(_Model):
    by: Id
    verdict: Literal["agree", "disagree", "not_assessed"]
    at: UtcTime


class Decision(_Model):
    """A decision about one candidate on one version (SL08 2.2). It is judgement beside the evidence, never an input to a computed stage."""

    version_id: Id
    subject: Subject
    decision: Literal["retain", "reject", "unresolved"]
    reason_code: Optional[Token] = None
    decided_by: Id
    second_read: Optional[SecondRead] = None


class DecisionRevision(_Model):
    """One row of the append-only decision history: the spec's `Decision` plus a sequence number and a time (the spec's record has neither)."""

    seq: Annotated[int, Field(ge=1, strict=True)]
    at: UtcTime
    decision: Decision


class ReviewPolicy(_Model):
    """The review policy bound into a sign-off (the `review_policy` of `bound_sha256`). `single_reader_ok` is footnote 1 of SL08 2.3 (D-SL08-4)."""

    policy_id: Id
    single_reader_ok: bool = False
    reject_needs_reason: bool = True  # my pick (UNVERIFIED): SL08 2.2 makes `reason_code` optional, 2.5 shows a rejection with one

    def digest(self) -> str:
        return sha256_hex(self)


class Session(_Model):
    """Who acted and how (integration shim for SL06's user-session check): an interactive human session, never an API key or automation."""

    session_id: Id
    kind: Literal["interactive_human", "api_key", "automation"]

    @property
    def interactive(self) -> bool:
        return self.kind == "interactive_human"


class ReviewEvent(_Model):
    """One transition of the review state machine (SL08 2.2 and 2.4). `at` is supplied by the caller (the spec says database time)."""

    version_id: Id
    from_state: Optional[str] = Field(default=None, alias="from")
    to_state: str = Field(alias="to")
    actor: Id
    session_id: Id
    at: UtcTime
    reason: Optional[Token] = None
    bound_sha256: Optional[Hex64] = None
    statement_sha256: Optional[Hex64] = None
    single_reader: bool = False
    request_id: Id


# ------------------------------------------------------------------------------------------------------------------ sharing and export


class ShareGrant(_Model):
    """A pinned, read-only grant on one version (SL08 4.1): F2's case grant plus the version, the profile and, for a link, a token hash only."""

    grant_id: Id
    case_id: Id
    kind: Literal["named", "link"]
    grantee: Id
    flags: tuple[Literal["see", "comment"], ...]
    version_id: Id
    profile: Literal["partner_share"]
    granted_by: Id
    granted_at: UtcTime
    expires_at: UtcTime
    attestation_id: Optional[Id] = None
    token_hash: Optional[Hex64] = None
    gate_verdict: Literal["allow", "allow_with_conditions"]

    @model_validator(mode="after")
    def _rules(self) -> "ShareGrant":
        if "see" not in self.flags or len(set(self.flags)) != len(self.flags):
            raise ValueError("SG-01: a share holds `see`, once, and may add `comment`")
        if (self.kind == "link") != (self.token_hash is not None):
            raise ValueError("SG-02: a link grant stores a token hash, a named grant does not")
        return self


class ExportRecord(_Model):
    """The record of an outward step (SL08 2.2). The state only ever moves forward on a human assertion; nothing here sends anything."""

    export_id: Id
    case_id: Id
    version_id: Id
    kind: Literal["md", "bib", "ris", "ipynb", "eln", "review_crate", "node_file"]
    destination: Literal["self", "collaborator", "third_party_node"]
    payload_sha256: Hex64
    audit_seq: Annotated[int, Field(ge=1, strict=True)]
    state: Literal["prepared_not_sent", "user_says_sent", "user_says_withdrawn"]
    user_ref: Optional[Id] = None


# Keep the closed lists in vocab and the Literal types above in step: a test compares them.
VOCAB_PAIRS = (
    (ORIGINS, DossierVersion.model_fields["origin"]),
    (MOTIVATIONS, Note.model_fields["motivation"]),
    (SCOPES, Note.model_fields["scope"]),
    (NOTE_STATUSES, Note.model_fields["status"]),
    (TAG_KINDS, NoteTag.model_fields["kind"]),
    (DECISIONS, Decision.model_fields["decision"]),
    (SECOND_READ_VERDICTS, SecondRead.model_fields["verdict"]),
    (SESSION_KINDS, Session.model_fields["kind"]),
    (PROFILES, S15Dossier.model_fields["profile"]),
    (EXPORT_KINDS, ExportRecord.model_fields["kind"]),
    (DESTINATIONS, ExportRecord.model_fields["destination"]),
    (EXPORT_STATES, ExportRecord.model_fields["state"]),
)
