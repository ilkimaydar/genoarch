"""Licence class, taint and the consumer check (backlog task 12), research use only.

Classes come from the sources the output used: the structure archive is public domain (class A), the model database and the reference sequence
record are open with attribution (class B), a bring-your-own structure is always class D (spec section 2). The letters are read from
`genoarch_resources.LicenceClass.platform_class`, not copied. The class of an output is the most restrictive class among the sources it used
(package pick: the reconciliation rule of SF5 section 4.2 was not read here, UNVERIFIED).

Taints (spec section 3): an AlphaFold Server upload carries `no_docking_screening`; an AF3-weights upload also carries `no_healthcare_decisions`.
The taint travels in `Provenance.use_restrictions`. S10 itself shows the structure with its confidence; the downstream step refuses with
`licence_forbids` through `consumer_denial` before any request leaves. Class D is never persisted or cached (`may_persist`).
"""

from genoarch_resources import LicenceClass
from genoarch_schema import ResolveWith
from genoarch_schema.runs import Denial

from .config import LICENCE_ORDER, ORIGIN_TAINTS, TAINT_FORBIDS

SOURCE_CLASS = {
    "pdb": LicenceClass.OPEN_CC0.platform_class,
    "afdb": LicenceClass.OPEN_CC_BY.platform_class,
    "uniprot": LicenceClass.OPEN_CC_BY.platform_class,
    "user_upload": "D",  # spec section 2: user structures are always class D
}
SITE_BASIS_SOURCE = {"observed_ligand": "pdb", "uniprot_curated": "uniprot"}


def combine(classes: list[str]) -> str:
    """The most restrictive of the classes A to D; B (the reference record's class) when nothing was used."""
    return max(classes, key=lambda c: LICENCE_ORDER[c]) if classes else SOURCE_CLASS["uniprot"]


def taints_for(origin: str) -> list[str]:
    """The use restrictions named in the spec for an upload origin; other origins carry none the spec names."""
    return list(ORIGIN_TAINTS.get(origin, ()))


def may_persist(licence_class: str) -> bool:
    """Class D is never cached or stored (spec section 3 and A10 section 4.1)."""
    return licence_class != "D"


def consumer_denial(use_restrictions: list[str], step: str) -> Denial | None:
    """The denial a downstream step (for example `docking` or `s12_screening`) must return when a taint forbids it; None when nothing forbids it."""
    hits = [t for t in use_restrictions if step in TAINT_FORBIDS.get(t, ())]
    if not hits:
        return None
    return Denial(
        code="licence_forbids",
        detail=f"use restriction {', '.join(hits)} forbids step {step}; no request was sent",
        resolves_with=[ResolveWith(action="supply_own_structure")],
    )
