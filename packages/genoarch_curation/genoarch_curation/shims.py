"""INTEGRATION SHIMS: small local input models for the stages that feed SB4 and have no package yet (S02, S03, S16, S20, SB3 4d).

Each model reads only the fields that SB4 section 2 (`S4fIn`) and the reference script of SB4_examples name; other upstream fields are ignored. A value
outside its closed list raises `ContractError`, which names the field path and the code and never repeats the value. When the stage packages exist,
replace these models with theirs; the constructors take plain dictionaries so the swap is one call site.

Spec conflicts met here (listed in the README and the report): SB4 section 2 gives `s02: { permits, state }`, S02 section 2 has no top-level `state`
(it has `verdict` and `abstentions[].code`); SB4 section 4 says S16 `origin` is a value, S16 section 2 puts it at `origin.proband_origin`.
Both shapes are accepted here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping, Optional, Tuple

from .vocab import LOCATION_CLASSES, PERMIT_KEYS, S02_STATES

TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")
_BUILDS = ("GRCh37", "GRCh38")
_CLASSES = ("P", "LP", "VUS", "LB", "B")


class ContractError(ValueError):
    """An input broke its contract. `path` is the field path and `code` a short reason; the submitted value is never echoed."""

    def __init__(self, code: str, path: str) -> None:
        super().__init__(f"{code} at {path}")
        self.code = code
        self.path = path


def _mapping(value: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ContractError("NOT_AN_OBJECT", path)
    return value


def _token(value: Any, path: str) -> str:
    if not isinstance(value, str) or not TOKEN.match(value):
        raise ContractError("NOT_A_TOKEN", path)
    return value


def _opt_token(value: Any, path: str) -> Optional[str]:
    return None if value is None else _token(value, path)


def _one_of(value: Any, allowed: Tuple[str, ...], path: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ContractError("NOT_IN_LIST", path)
    return value


def _count(value: Any, path: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ContractError("NOT_A_COUNT", path)
    return value


def _number(value: Any, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or value in (float("inf"), float("-inf")):
        raise ContractError("NOT_A_NUMBER", path)
    return value


@dataclass(frozen=True)
class S03Variant:
    """integration shim for S03's shortlisted variant: the canonical key, the gene, the VEP location class on the MANE Select transcript and the build."""

    id: str
    gene: Optional[str]
    location_class: str
    mane_transcript: str
    build: str

    @classmethod
    def from_dict(cls, data: Any, path: str = "variant") -> "S03Variant":
        from genoarch_interop import is_canonical_key  # a sibling package; imported late so the shim module stays importable on its own

        d = _mapping(data, path)
        vid = d.get("id")
        if not is_canonical_key(vid):
            raise ContractError("NOT_A_VARIANT_KEY", path + ".id")
        return cls(
            id=vid,
            gene=_opt_token(d.get("gene"), path + ".gene"),
            location_class=_one_of(d.get("location_class"), LOCATION_CLASSES, path + ".location_class"),
            mane_transcript=_token(d.get("mane_transcript"), path + ".mane_transcript"),
            build=_one_of(d.get("build"), _BUILDS, path + ".build"),
        )


@dataclass(frozen=True)
class S02Gate:
    """integration shim for the part of S02's report that 4f reads: the QC state and `permits` (true, false or "n/a" for five criteria)."""

    state: str
    permits: Mapping[str, Any]

    def permit(self, name: str) -> Any:
        """The permit value for one criterion; a missing key reads as "n/a", which never passes a gate."""
        return self.permits.get(name, "n/a")

    @classmethod
    def from_dict(cls, data: Any, path: str = "s02") -> "S02Gate":
        d = _mapping(data, path)
        if "state" in d:
            state = _one_of(d["state"], S02_STATES, path + ".state")
        else:  # S02's own shape: the state is carried by the abstention codes
            codes = {a.get("code") for a in d.get("abstentions", ()) if isinstance(a, Mapping)}
            state = "CONTAMINATION" if "CONTAMINATION" in codes else "IDENTITY_FAILURE" if "IDENTITY_FAILURE" in codes else "OK"
        permits = dict(_mapping(d.get("permits", {}), path + ".permits"))
        for key, value in permits.items():
            if key not in PERMIT_KEYS:
                raise ContractError("UNKNOWN_KEY", f"{path}.permits")
            if value is not True and value is not False and value != "n/a":
                raise ContractError("NOT_IN_LIST", f"{path}.permits.{key}")
        return cls(state=state, permits=permits)


@dataclass(frozen=True)
class S03Model:
    """integration shim for one S03 inheritance model entry. `second_allele_class` is the P/LP/VUS/LB/B class of the other variant of a compound-
    heterozygous pair (from S04 or S20; S03 itself does not carry it, so the field name follows the SB4 fixtures)."""

    model: str
    phase: Optional[str] = None
    second_allele_class: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Any, path: str = "s03") -> "S03Model":
        d = _mapping(data, path)
        phase = d.get("phase")
        if phase is not None:
            _one_of(phase, ("trans_confirmed", "cis", "unknown"), path + ".phase")
        klass = d.get("second_allele_class")
        if klass is not None:
            _one_of(klass, _CLASSES, path + ".second_allele_class")
        return cls(model=_token(d.get("model"), path + ".model"), phase=phase, second_allele_class=klass)


@dataclass(frozen=True)
class S16Segregation:
    """integration shim for S16's segregation block; `points` and the S16 fields pass through 4f unchanged."""

    status: str
    criterion: Optional[str] = None
    points: Optional[float] = None
    ruleset: Optional[str] = None
    pp4_coupled: Optional[bool] = None
    human_confirmation_required: Optional[bool] = None
    strength: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Any, path: str = "s16.segregation") -> "S16Segregation":
        d = _mapping(data, path)
        status = _one_of(d.get("status"), ("OK", "NOT_APPLICABLE"), path + ".status")
        if status != "OK":
            return cls(status=status)
        for flag in ("pp4_coupled", "human_confirmation_required"):
            if not isinstance(d.get(flag), bool):
                raise ContractError("NOT_A_FLAG", f"{path}.{flag}")
        strength = d.get("strength_tavtigian")
        return cls(
            status=status,
            criterion=_one_of(d.get("criterion"), ("PP1", "BS4", "none"), path + ".criterion"),
            points=_number(d.get("points"), path + ".points"),
            ruleset=_token(d.get("ruleset"), path + ".ruleset"),
            pp4_coupled=d["pp4_coupled"],
            human_confirmation_required=d["human_confirmation_required"],
            strength=None if strength is None else _token(strength, path + ".strength_tavtigian"),
        )


_ORIGIN = re.compile(r"^(de_novo_candidate|possible_de_novo|undetermined|inherited_[a-z]+)$")


@dataclass(frozen=True)
class S16Evidence:
    """integration shim for S16's output as 4f reads it: the proband origin and the segregation block."""

    origin: Optional[str] = None
    segregation: Optional[S16Segregation] = None

    @classmethod
    def from_dict(cls, data: Any, path: str = "s16") -> "S16Evidence":
        d = _mapping(data, path)
        origin = d.get("origin")
        if isinstance(origin, Mapping):  # S16's own shape: origin: { proband_origin }
            origin = origin.get("proband_origin")
        if origin is not None and (not isinstance(origin, str) or not _ORIGIN.match(origin)):
            raise ContractError("NOT_IN_LIST", path + ".origin")
        seg = d.get("segregation")
        return cls(origin=origin, segregation=None if seg is None else S16Segregation.from_dict(seg, path + ".segregation"))


@dataclass(frozen=True)
class S20Evidence:
    """integration shim for the one S20 field 4f reads: the class of a structural variant that is the second allele of a compound-heterozygous pair.
    The shape of S20's `suggested_evidence` is not given in S20 section 2 (UNVERIFIED), so no other field is read."""

    second_allele_class: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Any, path: str = "s20") -> "S20Evidence":
        d = _mapping(data, path)
        klass = d.get("second_allele_class")
        if klass is not None:
            _one_of(klass, _CLASSES, path + ".second_allele_class")
        return cls(second_allele_class=klass)


@dataclass(frozen=True)
class D4Count:
    """integration shim for one SB3 4d case count from the literature list. Counts stay `unconfirmed` until a person confirms them in 4g."""

    group: str
    count: int
    status: str

    @classmethod
    def from_dict(cls, data: Any, path: str = "d4") -> "D4Count":
        d = _mapping(data, path)
        return cls(
            group=_token(d.get("group"), path + ".group"),
            count=_count(d.get("count"), path + ".count"),
            status=_one_of(d.get("status"), ("unconfirmed", "confirmed"), path + ".status"),
        )


@dataclass(frozen=True)
class Person:
    """What a person has stated for the case: a phenotype-match level (a label from the caller's point table) and an in-trans count.
    Both are coded values; free text has no slot (SB4 section 12, G2)."""

    phenotype_level: Optional[str] = None
    n_trans: Optional[int] = None

    @classmethod
    def from_dict(cls, data: Any, path: str = "person") -> "Person":
        d = _mapping(data, path)
        n = d.get("n_trans")
        return cls(
            phenotype_level=_opt_token(d.get("phenotype_level"), path + ".phenotype_level"),
            n_trans=None if n is None else _count(n, path + ".n_trans", minimum=1),
        )
