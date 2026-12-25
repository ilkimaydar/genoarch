"""Pedigree records for Step 16 (S16 section 2 and 4.1): one internal pedigree that both parsers fill and every check reads.

A person has a pseudonymous id, optional father and mother ids, a sex (M, F or U for unknown), an affected status (A, N or ? for unknown; unknown is
not unaffected), a liability class (the age band that picks a penetrance row) and an optional monozygotic co-twin. There is no slot for a name, a birth
date or free text (S16 section 2, G03-063). Research use only; every example family is synthetic.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

SEXES = ("M", "F", "U")
STATUSES = ("A", "N", "?")
GENOTYPE_CODES = ("ref", "het", "hom", "hemi", "nocall")  # S16 section 2; the CaseSpec v2 call vocabulary of SF4
INHERITANCE_MODES = ("AD", "AR", "XL")  # S16 section 2: candidate.inheritance
DEFAULT_CLASS = "adult"  # the liability class of the default penetrance table (reference default, "my pick" in S16 section 4.2)
SEVERITIES = ("error", "warn", "info")

ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$")  # package pick: a short token, never a name or a date (S16 section 12)
TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_+.-]{0,23}$")  # package pick: age band and liability class labels are short tokens, not free text
DATE_SHAPE = re.compile(r"^(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.]\d{1,2}[/.]\d{2,4}|\d{8})$")


@dataclass(frozen=True)
class Person:
    """One person of a pedigree. `father` and `mother` are ids or None (founder or parent not in the dataset)."""

    id: str
    father: Optional[str] = None
    mother: Optional[str] = None
    sex: str = "U"
    status: str = "?"
    liability_class: str = DEFAULT_CLASS
    mz_twin_of: Optional[str] = None


@dataclass(frozen=True)
class Pedigree:
    """One family: its persons in input order, the proband id and the consanguinity flag the family block declared (None when it said nothing)."""

    family_id: str
    persons: tuple[Person, ...]
    proband: Optional[str] = None
    declared_consanguinity: Optional[bool] = None

    def by_id(self) -> dict[str, Person]:
        """Persons by id (the last row wins when an id repeats; a repeated id is a validation error anyway)."""
        return {p.id: p for p in self.persons}

    def ids(self) -> list[str]:
        """Ids in input order."""
        return [p.id for p in self.persons]


@dataclass(frozen=True)
class Check:
    """One finding of a validator: a code, a severity (error, warn or info), the ids it concerns, a fixed message and a repair hint (S16-03)."""

    code: str
    severity: str
    ids: tuple[str, ...]
    message: str
    hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        """The shape of `pedigree.checks` in S16 section 2 (code, severity, ids) plus the message and the repair hint."""
        return {"code": self.code, "severity": self.severity, "ids": list(self.ids), "message": self.message, "hint": self.hint}


class PedigreeParseError(ValueError):
    """A family block that cannot be read at all: `code` is a stable code, `detail` says where (a line number or a key path), never a value."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class S16InputError(ValueError):
    """A request that is not an S16 request (wrong type, missing block): the caller's bug, not an abstention. `code` and `path` never hold a value."""

    def __init__(self, code: str, path: str = ""):
        super().__init__(f"{code}: {path}" if path else code)
        self.code = code
        self.path = path


class EngineLimitError(RuntimeError):
    """The likelihood engine refuses a pedigree whose exact elimination would be too wide for this in-process engine (S16-08 is the worker fallback)."""


@dataclass
class ParsedFamily:
    """What a parser returns: the pedigree and what it had to fold or drop, as counts (never values)."""

    pedigree: Pedigree
    folded: dict[str, int] = field(default_factory=dict)
    dropped_paths: tuple[str, ...] = ()
