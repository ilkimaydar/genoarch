"""Closed vocabularies for the resource register.

The first five enumerations are the ones of ``_BRIEF_datasets.md`` (licence_class, cost, commercial_use, status,
reachable_via). ``IntendedUse`` and ``Severity`` belong to the conflict check of this package. All members are
string-valued; ``str(member)`` is the value, on every Python version, so outputs never depend on enum formatting.

Parsing is tolerant about spelling only (case, spaces, hyphens, licence versus license, "non-commercial") and never
about meaning: a value that is not a member after that normalisation is an error that lists the allowed values.
"""

import re
from enum import Enum
from typing import Dict, Optional, Tuple, Type, TypeVar

_E = TypeVar("_E", bound="_StrEnum")

_SEP = re.compile(r"[\s\-/]+")
_MULTI_UNDERSCORE = re.compile(r"_+")


def normalise_token(raw: str) -> str:
    """Upper-case a token and unify separators and spellings: ``Non-commercial only`` -> ``NONCOMMERCIAL_ONLY``."""
    token = _SEP.sub("_", raw.strip().upper())
    token = _MULTI_UNDERSCORE.sub("_", token).strip("_")
    token = token.replace("LICENSE", "LICENCE")
    token = token.replace("NON_COMMERCIAL", "NONCOMMERCIAL").replace("SHARE_ALIKE", "SHAREALIKE")
    return token


class _StrEnum(str, Enum):
    """String enumeration whose ``str()`` is its value (``enum.StrEnum`` needs Python 3.11)."""

    def __str__(self) -> str:
        return str(self.value)

    @classmethod
    def parse(cls: Type[_E], raw: str) -> _E:
        """Return the member for ``raw`` after spelling normalisation or raise ``ValueError`` listing the allowed values."""
        wanted = normalise_token(raw)
        for member in cls:
            if normalise_token(str(member.value)) == wanted:
                return member
        allowed = ", ".join(str(m.value) for m in cls)
        raise ValueError(f"{raw!r} is not one of: {allowed}")


class LicenceClass(_StrEnum):
    """What the terms allow, in the vocabulary of ``_BRIEF_datasets.md``."""

    OPEN_CC0 = "OPEN_CC0"
    OPEN_CC_BY = "OPEN_CC_BY"
    OPEN_ATTRIBUTION_OTHER = "OPEN_ATTRIBUTION_OTHER"
    OPEN_SHAREALIKE = "OPEN_SHAREALIKE"
    NONCOMMERCIAL_ONLY = "NONCOMMERCIAL_ONLY"
    ACADEMIC_ONLY = "ACADEMIC_ONLY"
    RESTRICTED_DUA = "RESTRICTED_DUA"
    PAID = "PAID"
    UNKNOWN = "UNKNOWN"

    @property
    def platform_class(self) -> str:
        """The A10 section 4.1 / SF5 section 4.2 letter: A public domain, B attribution, C share-alike, D restricted, U unresolved."""
        return _PLATFORM_CLASS[self]


_PLATFORM_CLASS: Dict[LicenceClass, str] = {
    LicenceClass.OPEN_CC0: "A",
    LicenceClass.OPEN_CC_BY: "B",
    LicenceClass.OPEN_ATTRIBUTION_OTHER: "B",
    LicenceClass.OPEN_SHAREALIKE: "C",
    LicenceClass.NONCOMMERCIAL_ONLY: "D",
    LicenceClass.ACADEMIC_ONLY: "D",
    LicenceClass.RESTRICTED_DUA: "D",
    LicenceClass.PAID: "D",
    LicenceClass.UNKNOWN: "U",
}

# Licence classes whose terms bind or limit who may use or receive the material.
RESTRICTED_CLASSES = frozenset(
    {LicenceClass.NONCOMMERCIAL_ONLY, LicenceClass.ACADEMIC_ONLY, LicenceClass.RESTRICTED_DUA, LicenceClass.PAID, LicenceClass.UNKNOWN}
)


class Cost(_StrEnum):
    """What it costs the owner to obtain the resource."""

    FREE = "FREE"  # no account
    FREE_REGISTRATION = "FREE_REGISTRATION"  # free after a self-service sign-up
    FREE_ACADEMIC = "FREE_ACADEMIC"  # free for academic use only
    PAID = "PAID"
    UNKNOWN = "UNKNOWN"

    @property
    def rank(self) -> Optional[int]:
        """Order used by ``max_cost``: FREE < FREE_REGISTRATION < FREE_ACADEMIC < PAID. UNKNOWN has no rank."""
        return _COST_RANK.get(self)

    def within(self, ceiling: "Cost") -> bool:
        """True when this cost is known and not above ``ceiling``. An UNKNOWN cost is never within any ceiling."""
        mine, top = self.rank, ceiling.rank
        if mine is None or top is None:
            return False
        return mine <= top


_COST_RANK: Dict[Cost, int] = {Cost.FREE: 0, Cost.FREE_REGISTRATION: 1, Cost.FREE_ACADEMIC: 2, Cost.PAID: 3}


class CommercialUse(_StrEnum):
    """May a service that charges credits use it? The platform may become one, so this column matters."""

    YES = "YES"
    NO = "NO"
    NEEDS_LICENCE = "NEEDS_LICENCE"
    UNKNOWN = "UNKNOWN"


class Status(_StrEnum):
    """Where the row stands in verification."""

    VERIFIED_OPEN = "VERIFIED_OPEN"
    CANDIDATE = "CANDIDATE"
    RESTRICTED_OWNER_ACTION = "RESTRICTED_OWNER_ACTION"
    REJECTED = "REJECTED"


class Kind(_StrEnum):
    """What the row describes."""

    DATA = "data"
    MODEL = "model"
    SERVICE = "service"


class ReachableVia(_StrEnum):
    """Route by which the owner's tools can reach the resource (``_BRIEF_datasets.md``)."""

    HF_HUB = "HF_HUB"
    GITHUB_TOOL = "GITHUB_TOOL"
    COLAB = "COLAB"
    DRIVE = "DRIVE"
    API = "API"
    NONE = "NONE"


class Tri(_StrEnum):
    """YES, NO or UNTESTED (``reachable_from_shell``)."""

    YES = "YES"
    NO = "NO"
    UNTESTED = "UNTESTED"


class DatedReleases(_StrEnum):
    """Does the provider publish dated releases? (``dated_releases``)."""

    YES = "YES"
    NO = "NO"
    UNKNOWN = "UNKNOWN"


class IntendedUse(_StrEnum):
    """What a stage will do with the resources it lists. Used by ``Register.licence_conflicts``."""

    RESEARCH = "RESEARCH"  # the owner's own non-commercial research; no charging, no third-party access
    COMMERCIAL_SERVICE = "COMMERCIAL_SERVICE"  # a hosted service that charges credits or is run by a business
    REDISTRIBUTE = "REDISTRIBUTE"  # mirror, re-serve or publish the material or values derived from it
    THIRD_PARTY_ACCESS = "THIRD_PARTY_ACCESS"  # serve other people through the owner's account, key or hosted copy
    PATIENT_DATA = "PATIENT_DATA"  # send patient-derived content to the resource


class Severity(_StrEnum):
    """How a conflict should be treated by the planner."""

    BLOCK = "BLOCK"  # the use is barred or not cleared: do not run the stage under this use
    OWNER_DECISION = "OWNER_DECISION"  # a person must decide or accept something first
    NOTE = "NOTE"  # a condition to honour; does not stop the stage

    @property
    def order(self) -> int:
        return {"BLOCK": 0, "OWNER_DECISION": 1, "NOTE": 2}[str(self.value)]


class OwnerActionKind(_StrEnum):
    """Why a person has to act. The code lists these; it never performs them."""

    DECIDE_OR_AGREE = "DECIDE_OR_AGREE"
    READ_AND_RECORD_TERMS = "READ_AND_RECORD_TERMS"


def enum_values(enum_cls: Type[_StrEnum]) -> Tuple[str, ...]:
    """All values of an enumeration in declaration order."""
    return tuple(str(m.value) for m in enum_cls)
