"""Predictor licence register and the run-mode gate (S04 section 3.1, backlog S4-04, test A3).

Class letters follow A10 section 4.1: A open, B attribution, C share-alike, D restricted or unverified (request-scoped). A run has one licence mode:
`open_only` (only classes A and B), `academic_nc` (non-commercial, uncharged run: adds the class D predictors that the specification lists for that
mode) and `byo` (the person brings their own licensed scores: any registered predictor, with the person's own licence; this meaning of `byo` is
UNVERIFIED, the specification only says "BYO"). The gate fails closed: an unknown predictor, an unknown mode, or a version that cannot be dated in a
dated run is refused.

The licence texts are the ones S04 section 3.1 records as read on 2026-12-23. This package opened none of the licence pages (no network), so they are
UNVERIFIED here and the register is data to be refreshed from the resource register of `genoarch_resources`, not a legal reading. Accepting a licence is
a person's act; nothing in this module accepts one.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Optional

MODES = ("open_only", "academic_nc", "byo")
OPEN_CLASSES = ("A", "B")


@dataclass(frozen=True)
class Version:
    """One version of a predictor's score resource: label, publication date (None when undatable), licence class and licence text as read."""

    label: str
    published: Optional[str]
    licence: str
    licence_class: str


@dataclass(frozen=True)
class Predictor:
    """One predictor of S04 section 3.1."""

    name: str
    display: str
    modes: tuple[str, ...]
    versions: tuple[Version, ...]
    calibrated: bool  # a band table is encoded for it in `tables`
    points_allowed: bool  # False for predictors that the specification keeps at zero points until calibrated (Pangolin, AlphaGenome)


_ALL = MODES
_NC = ("academic_nc", "byo")
_BYO = ("byo",)

REGISTER: Mapping[str, Predictor] = {
    "alphamissense": Predictor(
        "alphamissense",
        "AlphaMissense",
        _ALL,
        (Version("v1 (Zenodo 8208688)", "2023-09-19", "CC BY-NC-SA 4.0", "D"), Version("v3 (Zenodo 10813168)", None, "CC BY 4.0", "B")),
        True,
        True,
    ),
    "esm1b": Predictor(
        "esm1b",
        "ESM1b",
        _ALL,
        (Version("biohub/esm1b_t33_650M_UR50S", None, "MIT (repository declaration; portal-score licence UNVERIFIED)", "A"),),
        True,
        True,
    ),
    "revel": Predictor(
        "revel",
        "REVEL",
        _NC,
        (Version("v1.3 (Zenodo 7072866)", None, "free for non-commercial use (downloads page); Zenodo labels it ODbL v1.0", "D"),),
        True,
        True,
    ),
    "cadd": Predictor("cadd", "CADD", _NC, (Version("v1.7", None, "free for non-commercial use", "D"),), False, False),
    "spliceai": Predictor("spliceai", "SpliceAI", _NC, (Version("precomputed scores", None, "academic and not-for-profit use", "D"),), False, True),
    "pangolin": Predictor("pangolin", "Pangolin", _ALL, (Version("tkzeng/Pangolin", None, "GPL-3.0 (repository declaration)", "A"),), False, False),
    "alphagenome": Predictor("alphagenome", "AlphaGenome", _BYO, (Version("hosted API", None, "non-commercial", "D"),), False, False),
    "bayesdel": Predictor("bayesdel", "BayesDel", _BYO, (Version("download", None, "UNVERIFIED", "D"),), True, True),
    "mutpred2": Predictor("mutpred2", "MutPred2", _BYO, (Version("download", None, "UNVERIFIED", "D"),), True, True),
    "vest4": Predictor("vest4", "VEST4", _BYO, (Version("download", None, "UNVERIFIED", "D"),), True, True),
    "varity_r": Predictor("varity_r", "VARITY_R", _BYO, (Version("download", None, "UNVERIFIED", "D"),), True, True),
}


@dataclass(frozen=True)
class GateDecision:
    """Whether a predictor may be used in a run, with the version it resolved to and the reason code when it may not."""

    predictor: str
    allowed: bool
    reason: str  # "ok", "UNKNOWN_PREDICTOR", "UNKNOWN_MODE", "MODE_FORBIDS", "NOT_DATABLE", "NO_VERSION_BY_ASOF"
    licence_class: Optional[str] = None
    licence: Optional[str] = None
    version: Optional[str] = None


def resolve_version(predictor: Predictor, as_of: Optional[str]) -> Optional[Version]:
    """The version a run uses. Undated run: the newest listed version. Dated run (A10 rule): the newest version published on or before the date; a version
    with no known date is refused, so a replay never silently uses a version whose date nobody read."""
    if as_of is None:
        return predictor.versions[-1]
    dated = [v for v in predictor.versions if v.published is not None and v.published <= as_of]
    return max(dated, key=lambda v: v.published or "") if dated else None


def gate(name: str, mode: str, as_of: Optional[str] = None) -> GateDecision:
    """The licence gate: may predictor `name` be used in a run of this mode and date? Fails closed."""
    if mode not in MODES:
        return GateDecision(name, False, "UNKNOWN_MODE")
    predictor = REGISTER.get(name)
    if predictor is None:
        return GateDecision(name, False, "UNKNOWN_PREDICTOR")
    version = resolve_version(predictor, as_of)
    if version is None:
        return GateDecision(name, False, "NO_VERSION_BY_ASOF" if as_of is not None else "NOT_DATABLE")
    base = {"licence_class": version.licence_class, "licence": version.licence, "version": version.label}
    if mode == "byo":
        return GateDecision(name, True, "ok", **base)
    if version.licence_class in OPEN_CLASSES and mode in predictor.modes:
        return GateDecision(name, True, "ok", **base)
    if mode == "academic_nc" and mode in predictor.modes:
        return GateDecision(name, True, "ok", **base)
    return GateDecision(name, False, "MODE_FORBIDS", **base)
