"""Data models: ``Pin``, ``Resource``, ``Conflict`` and ``OwnerAction``.

One ``Resource`` is one row of a register: one release of one data set, model or service, with its licence class, cost,
commercial-use status and evidence. Rows that describe successive releases of the same thing share a ``series`` so that the
as-of selector can choose among them. Models are immutable; every default fails closed (unknown licence, unknown cost,
status CANDIDATE), so a row that says nothing is never mistaken for a cleared one.
"""

import hashlib
import re
from datetime import date
from typing import Dict, Optional, Tuple
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .enums import (
    CommercialUse,
    Cost,
    DatedReleases,
    IntendedUse,
    Kind,
    LicenceClass,
    OwnerActionKind,
    ReachableVia,
    Severity,
    Status,
    Tri,
)

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/+\-]{0,127}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()


def check_url(value: str) -> str:
    """Accept only plain http(s) URLs without embedded credentials or whitespace."""
    if any(ch.isspace() for ch in value):
        raise ValueError("URL must not contain whitespace")
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError("URL must start with http:// or https:// and name a host")
    if parts.username is not None or parts.password is not None:
        raise ValueError("URL must not embed credentials")
    return value


class Pin(BaseModel):
    """A checksum pin: one file of one release, identified by relative path, sha256 and byte size."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    path: str
    sha256: str
    size: int
    url: Optional[str] = None

    @field_validator("path")
    @classmethod
    def _path_is_safe(cls, value: str) -> str:
        if not value:
            raise ValueError("path must not be empty")
        if value.startswith("/") or "\\" in value or any(ord(ch) < 32 for ch in value):
            raise ValueError("path must be relative, with forward slashes and no control characters")
        if any(part in ("", ".", "..") for part in value.split("/")):
            raise ValueError("path must not contain empty, '.' or '..' segments")
        return value

    @field_validator("sha256", mode="before")
    @classmethod
    def _sha256_is_hex(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("sha256 must be a string")
        lowered = value.strip().lower()
        if not _SHA256_RE.match(lowered):
            raise ValueError("sha256 must be 64 hexadecimal characters")
        return lowered

    @field_validator("size", mode="before")
    @classmethod
    def _size_is_count(cls, value: object) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("size must be an integer number of bytes")
        if value < 0:
            raise ValueError("size must not be negative")
        return value

    @field_validator("url")
    @classmethod
    def _url_is_plain(cls, value: Optional[str]) -> Optional[str]:
        return None if value is None else check_url(value)

    @model_validator(mode="after")
    def _empty_file_has_empty_digest(self) -> "Pin":
        if self.size == 0 and self.sha256 != EMPTY_SHA256:
            raise ValueError("a pin of size 0 must carry the sha256 of the empty file")
        return self


class Resource(BaseModel):
    """One register row. See the README for how each source column maps onto these fields."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    id: str
    name: str
    kind: Kind = Kind.DATA
    provider: Optional[str] = None
    component: Optional[str] = None
    series: Optional[str] = None
    release_or_version: Optional[str] = None
    release_date: Optional[date] = None
    description: Optional[str] = None
    stage_fed: Optional[str] = None
    used_by: Optional[str] = None
    size: Optional[str] = None
    licence: str = "UNVERIFIED"
    licence_class: LicenceClass = LicenceClass.UNKNOWN
    cost: Cost = Cost.UNKNOWN
    commercial_use: CommercialUse = CommercialUse.UNKNOWN
    redistribution: Optional[str] = None
    access_route: Optional[str] = None
    landing_url: Optional[str] = None
    evidence_url: Optional[str] = None
    evidence_note: Optional[str] = None
    evidence_grade: Optional[str] = None
    reachable_from_shell: Optional[Tri] = None
    reachable_via: Tuple[ReachableVia, ...] = ()
    dated_releases: Optional[DatedReleases] = None
    known_issues: Optional[str] = None
    status: Status = Status.CANDIDATE
    pins: Tuple[Pin, ...] = ()
    verified_on: Optional[date] = None
    verified_by: Optional[str] = None
    source_file: Optional[str] = None
    source_row: Optional[int] = None
    extra: Dict[str, str] = Field(default_factory=dict)

    @field_validator("id")
    @classmethod
    def _id_is_plain(cls, value: str) -> str:
        if not _ID_RE.match(value):
            raise ValueError("id must start with a letter or digit and use only letters, digits and . _ : / + -")
        return value

    @field_validator("name", "licence")
    @classmethod
    def _not_empty(cls, value: str) -> str:
        if not value:
            raise ValueError("must not be empty (write UNVERIFIED when the licence is not known)")
        return value

    @field_validator("evidence_grade")
    @classmethod
    def _grade_is_abc(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in ("A", "B", "C"):
            raise ValueError("evidence_grade must be A, B or C")
        return value

    @field_validator("landing_url", "evidence_url")
    @classmethod
    def _urls_are_plain(cls, value: Optional[str]) -> Optional[str]:
        return None if value is None else check_url(value)

    @field_validator("source_row")
    @classmethod
    def _row_is_positive(cls, value: Optional[int]) -> Optional[int]:
        if value is not None and value < 1:
            raise ValueError("source_row counts from 1")
        return value

    @field_validator("pins")
    @classmethod
    def _pin_paths_are_unique(cls, value: Tuple[Pin, ...]) -> Tuple[Pin, ...]:
        paths = [p.path for p in value]
        if len(paths) != len(set(paths)):
            raise ValueError("pins must have unique paths")
        return value

    @property
    def platform_class(self) -> str:
        """A10 / SF5 class letter derived from ``licence_class``: A, B, C, D or U."""
        return self.licence_class.platform_class

    @property
    def is_unverified(self) -> bool:
        """True for CANDIDATE rows: terms not read from a primary page, so nothing may rely on them yet."""
        return self.status is Status.CANDIDATE

    @property
    def series_key(self) -> str:
        """Rows with the same series key are releases of one resource; a row without ``series`` is its own series."""
        return self.series or self.id

    def pin_for(self, path: str) -> Optional[Pin]:
        """The pin for a file path, or None."""
        for pin in self.pins:
            if pin.path == path:
                return pin
        return None

    def text_blob(self) -> str:
        """All free text of the row, lower-cased and space-joined: what a curated rule's anchor phrase is searched in."""
        parts = [self.name, self.licence, self.redistribution, self.access_route, self.evidence_note, self.known_issues, self.description]
        parts.extend(self.extra.values())
        return " ".join(" ".join(part.split()) for part in parts if part).lower()


class Conflict(BaseModel):
    """One reason a stage's use of a resource is barred, uncleared or conditional."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    resource_id: str
    source_row: Optional[str]  # the register row the finding comes from; None only for an unregistered id
    rule_id: str  # "FIELD:<code>" for checks derived from row fields, else the id of a curated rule
    severity: Severity
    code: str
    message: str
    intended_use: IntendedUse


class OwnerAction(BaseModel):
    """A row that waits for a person. Listed for the human; the code never accepts terms or contacts anyone."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    resource_id: str
    name: str
    kind: OwnerActionKind
    reason: str
    licence_class: LicenceClass
    landing_url: Optional[str] = None
    evidence_url: Optional[str] = None
    note: Optional[str] = None
