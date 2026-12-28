"""S05 task T2: pin and hash the HPO, GenCC and MONDO files, resolve them as of a date, and build the MONDO crosswalk that merges OMIM and Orphanet ids.

Built under the default `S05-T2` (flag LICENCE: the HPO conditions are UNVERIFIED and OMIM content is excluded). The bytes of a file are passed in by the
caller (a fixture in the tests); nothing is downloaded, no terms are read, `licence_status` stays UNVERIFIED, and only identifiers leave the crosswalk
builder (OMIM and Orphanet names and text are never read, S05 section 12 "Privacy and licence").

The as-of rule is the repository's own (`genoarch_resources.asof`): the newest release dated on or before D, nothing substituted, a release without a
pin or a date is not eligible. Which resources are class U in SF5 is UNVERIFIED (SF5 was not read); the mode is exact when the release is dated D,
approximate when it is older, refused when none qualifies.
"""

from __future__ import annotations

import hashlib
from datetime import date
from typing import Any, Literal, Mapping, Optional, Sequence

from genoarch_reconcile import S05Resources
from genoarch_reconcile.models_s05 import GeneDiseaseLink
from genoarch_resources import ON_OR_BEFORE, NoSnapshotError, Pin, Resource, select_release
from pydantic import Field

from ._base import Short, Strict, safe_id
from .defaults import assumed

RESOURCES = ("hpo", "gencc", "mondo")  # S05 sections 3 and 6
PIN_KEYS = {"hpo": "hpo_release", "gencc": "gencc_download", "mondo": "mondo_release"}  # the keys genoarch_reconcile's certificate check compares
_PREFIX = {"OMIM": "OMIM", "Orphanet": "ORPHA", "ORPHA": "ORPHA"}  # S05 section 3 (OLS returns Orphanet:558) and section 2 (Step 1 writes ORPHA:558)


class PinError(ValueError):
    """A pin problem. The text names the file path and the check, never file content."""


class PinnedFile(Strict):
    """Integration shim for the S01 and S05 pin record. One pinned file: resource, release label, release date and a `genoarch_resources.Pin` (path,
    sha256, size). Licence status is never read here."""

    resource: Literal["hpo", "gencc", "mondo"]
    release: Short  # HPO release tag, GenCC download date, MONDO release (S05 section 6)
    release_date: date
    pin: Pin
    licence_status: Literal["UNVERIFIED"] = "UNVERIFIED"


def pin_bytes(resource: str, release: str, release_date: date, path: str, data: bytes) -> PinnedFile:
    """Hash `data` and record the pin. The caller supplies the bytes; this function opens no file and no connection."""
    return PinnedFile(
        resource=resource, release=release, release_date=release_date, pin=Pin(path=path, sha256=hashlib.sha256(data).hexdigest(), size=len(data))
    )


def verify_pin(pinned: PinnedFile, data: bytes) -> None:
    """Raise `PinError` unless the bytes match the pin (size first, then digest). The error never repeats content."""
    if len(data) != pinned.pin.size:
        raise PinError(f"{pinned.pin.path}: size differs from the pin")
    if hashlib.sha256(data).hexdigest() != pinned.pin.sha256:
        raise PinError(f"{pinned.pin.path}: sha256 differs from the pin")


class AsofChoice(Strict):
    resource: Literal["hpo", "gencc", "mondo"]
    mode: Literal["exact", "approximate", "refused"]
    release: Optional[str] = None
    sha256: Optional[str] = None
    snapshot_gap_days: Optional[int] = None
    reason: Optional[Short] = None
    default_assumed: list[dict[str, Any]] = Field(default_factory=lambda: assumed("S05-T2"))


def _as_resource(p: PinnedFile) -> Resource:
    return Resource(
        id=f"{p.resource}-{p.release}", name=p.resource, series=p.resource, release_or_version=p.release, release_date=p.release_date, pins=(p.pin,)
    )


def resolve_asof(pins: Sequence[PinnedFile], asof: date, rule: str = ON_OR_BEFORE) -> dict[str, AsofChoice]:
    """For each of the three resources the newest pinned release not after `asof`; a resource with none is `refused` with the reason, never replaced."""
    out: dict[str, AsofChoice] = {}
    for name in RESOURCES:
        rows = [p for p in pins if p.resource == name]
        if not rows:
            out[name] = AsofChoice(resource=name, mode="refused", reason="no pinned release of this resource")
            continue
        try:
            sel = select_release([_as_resource(p) for p in rows], asof, rule, require_pins=True, label=name)
        except NoSnapshotError:
            out[name] = AsofChoice(resource=name, mode="refused", reason="no pinned release is dated on or before the as-of date")
            continue
        chosen = next(p for p in rows if p.release == sel.resource.release_or_version)
        out[name] = AsofChoice(
            resource=name,
            mode="exact" if sel.snapshot_gap_days == 0 else "approximate",
            release=chosen.release,
            sha256=chosen.pin.sha256,
            snapshot_gap_days=sel.snapshot_gap_days,
        )
    return out


def resource_pins(choices: Mapping[str, AsofChoice]) -> dict[str, str]:
    """The `pins` mapping of `S05Resources` (the keys the certificate check compares); a refused resource is left out, so a certificate that needs it
    fails closed."""
    return {PIN_KEYS[name]: c.release for name, c in choices.items() if c.release is not None}


# ---------------------------------------------------------------------------------------------------------------- MONDO crosswalk
class Crosswalk(Strict):
    """Integration shim for the MONDO merge table of S01. Disease id -> MONDO id for OMIM and Orphanet ids, and the ids claimed by more than one MONDO
    term (kept apart, flagged `ambiguous_mapping`)."""

    mapping: dict[str, str]
    ambiguous: dict[str, list[str]]
    flags: list[str]
    default_assumed: list[dict[str, Any]]


def _ascii_digits(text: str) -> bool:
    """True for a non-empty run of the ten ASCII digits; str.isdigit() alone also accepts superscripts and digits of other scripts (review VER21-026)."""
    return text.isascii() and text.isdigit()


def _normalise_xref(xref: str) -> Optional[str]:
    prefix, _, local = xref.partition(":")
    mapped = _PREFIX.get(prefix)
    return f"{mapped}:{local}" if mapped and _ascii_digits(local) else None


def build_crosswalk(terms: Sequence[Mapping[str, Any]]) -> Crosswalk:
    """From records `{mondo_id, xrefs}` (only these two fields are read; names and text are ignored) to the crosswalk.

    An OMIM or Orphanet id listed under exactly one MONDO id maps to it; one listed under two or more is ambiguous and is not merged. The record shape is the
    caller's (the MONDO bulk file format and the OLS response shape are UNVERIFIED here)."""
    claims: dict[str, set[str]] = {}
    for term in terms:
        mondo = str(term.get("mondo_id", ""))
        if not mondo.startswith("MONDO:") or not _ascii_digits(mondo[6:]):
            continue
        for xref in term.get("xrefs", []) or []:
            norm = _normalise_xref(str(xref))
            if norm is not None:
                claims.setdefault(norm, set()).add(mondo)
    mapping = {x: next(iter(m)) for x, m in sorted(claims.items()) if len(m) == 1}
    ambiguous = {x: sorted(m) for x, m in sorted(claims.items()) if len(m) > 1}
    flags = [f"ambiguous_mapping:{safe_id(x)}" for x in ambiguous]
    return Crosswalk(mapping=mapping, ambiguous=ambiguous, flags=flags, default_assumed=assumed("S05-T2"))


def s05_resources(crosswalk: Crosswalk, choices: Mapping[str, AsofChoice], gene_disease: Sequence[GeneDiseaseLink] = ()) -> S05Resources:
    """The resources object `genoarch_reconcile.reconcile` reads: crosswalk, pins in force, and the gene-to-disease rows the caller supplies."""
    return S05Resources(gene_disease=list(gene_disease), mondo_crosswalk=dict(crosswalk.mapping), pins=resource_pins(choices))


__all__ = [
    "AsofChoice",
    "Crosswalk",
    "PIN_KEYS",
    "PinError",
    "PinnedFile",
    "RESOURCES",
    "build_crosswalk",
    "pin_bytes",
    "resolve_asof",
    "resource_pins",
    "s05_resources",
    "verify_pin",
]
