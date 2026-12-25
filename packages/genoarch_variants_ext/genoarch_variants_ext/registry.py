"""SB1 sub-step 2a, task SB1-06: the pipeline registry and its matcher, links only (decision D170 = SB1-D5; flag LICENCE).

SB1 section 4 (2a): "a static, hash-pinned registry of at most 10 open-licence community pipelines ..., matched on platform, build and entry point, never
ranked by accuracy, never run or bundled". Default built here (label `DEFAULT_ASSUMED:D170`): at most 10 entries, links only.

LICENCE: no licence is read in this package. An entry is `open` only when the fixture says so, and the shipped fixture marks every real pipeline name taken
from SB1 section 3 as `unread` with no platform, build or entry point (the spec records none), so such a row never matches. A person who has read a licence
passes a record (`licence_reads`: id -> evidence reference) to turn a row to `open`; the package never creates one.

The recommendation records are those of the SYNTHETIC expected example: `registry_id` and `match_codes` (`PLATFORM_MATCH`, `BUILD_MATCH`). `ENTRY_MATCH` is this
package's name for the entry-point match the spec names without a code (UNVERIFIED). Only the platform filters; build and entry point add codes, as the
expected example shows (a file with no known build still gets the platform matches). Order is by registry id, never by a score.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_variants import PipelineFingerprint

from ._common import IngestError, require_marker
from .assumptions import DEFAULTS, Assumptions, label

COLUMNS = ("registry_id", "name", "platforms", "builds", "entry_points", "licence_class", "link", "releases", "date_read")
PLATFORMS = ("short_read", "long_read")
BUILDS = ("GRCh37", "GRCh38", "T2T_CHM13")
ENTRY_POINTS = ("FASTQ", "CRAM_OR_BAM", "VCF", "GVCF")  # the pointer kinds of SB1 section 2a
LICENCE_CLASSES = ("open", "unread")
REGISTRY_LABEL = label("D170")


@dataclass(frozen=True)
class RegistryEntry:
    registry_id: str
    name: str
    platforms: tuple[str, ...]
    builds: tuple[str, ...]
    entry_points: tuple[str, ...]
    licence_class: str
    link: str
    releases: tuple[tuple[str, str], ...]  # (tag, ISO date), oldest first
    date_read: str


@dataclass(frozen=True)
class Registry:
    entries: tuple[RegistryEntry, ...]
    sha256: str = ""  # of the pinned file, set by the loader that pinned it

    def get(self, registry_id: str) -> Optional[RegistryEntry]:
        return next((e for e in self.entries if e.registry_id == registry_id), None)


def _list(cell: str, allowed: tuple[str, ...], what: str) -> tuple[str, ...]:
    if cell.strip() in ("", "-"):
        return ()
    items = tuple(part.strip() for part in cell.split(","))
    if not set(items) <= set(allowed):
        raise IngestError("REGISTRY_VALUE_NOT_ALLOWED", f"{what} holds a value outside the closed list")
    return items


def load_registry(text: str, *, settings: Assumptions = DEFAULTS, licence_reads: Optional[Mapping[str, str]] = None, sha256: str = "") -> Registry:
    """Read a registry file (SYNTHETIC line first, then a header row of `COLUMNS` and one row per pipeline).

    D170: more rows than `settings.registry_max_entries` is refused (REGISTRY_TOO_LARGE). `licence_reads` maps a registry id to a recorded licence read: such
    a row becomes `open`; a row that says `open` without being read stays as the fixture says (the fixture is the record).
    """
    require_marker(text)
    rows = [ln.split("\t") for ln in text.splitlines() if ln.strip() and not ln.startswith("SYNTHETIC") and not ln.startswith("#")]
    if not rows or tuple(rows[0]) != COLUMNS:
        raise IngestError("REGISTRY_HEADER", "the header row must name the registry columns")
    body = rows[1:]
    if len(body) > settings.registry_max_entries:
        raise IngestError("REGISTRY_TOO_LARGE", "a registry holds at most the number of entries the settings allow")
    reads = dict(licence_reads or {})
    entries: list[RegistryEntry] = []
    for row in body:
        if len(row) != len(COLUMNS):
            raise IngestError("REGISTRY_ROW_SHAPE", "a registry row has nine cells")
        rid, name, platforms, builds, entry_points, licence_class, link, releases, date_read = row
        if rid in {e.registry_id for e in entries}:
            raise IngestError("REGISTRY_DUPLICATE_ID", "a registry id appears once")
        if licence_class not in LICENCE_CLASSES:
            raise IngestError("REGISTRY_VALUE_NOT_ALLOWED", "licence_class is open or unread")
        if rid in reads and reads[rid]:
            licence_class = "open"
        pairs = tuple(tuple(part.split("|", 1)) for part in releases.split(";") if part and part != "-")
        if any(len(p) != 2 for p in pairs):
            raise IngestError("REGISTRY_RELEASE_SHAPE", "a release is `tag|date`")
        entries.append(
            RegistryEntry(
                rid,
                name,
                _list(platforms, PLATFORMS, "platforms"),
                _list(builds, BUILDS, "builds"),
                _list(entry_points, ENTRY_POINTS, "entry_points"),
                licence_class,
                link,
                tuple(sorted(pairs, key=lambda p: p[1])),  # type: ignore[arg-type]
                date_read,
            )
        )
    return Registry(tuple(entries), sha256)


def recommend(registry: Registry, *, platform: str, build: Optional[str] = None, entry_point: Optional[str] = None) -> list[dict[str, Any]]:
    """Matches as `{registry_id, match_codes}`, ordered by registry id. An unknown platform gives none; an `unread` entry is never recommended."""
    if platform not in PLATFORMS:
        return []
    out: list[dict[str, Any]] = []
    for entry in sorted(registry.entries, key=lambda e: e.registry_id):
        if entry.licence_class != "open" or platform not in entry.platforms:
            continue
        codes = ["PLATFORM_MATCH"]
        if build and build in entry.builds:
            codes.append("BUILD_MATCH")
        if entry_point and entry_point in entry.entry_points:
            codes.append("ENTRY_MATCH")
        out.append({"match_codes": codes, "registry_id": entry.registry_id})
    return out


def attach_recommendations(
    fingerprint: PipelineFingerprint, registry: Registry, *, build: Optional[str] = None, entry_point: Optional[str] = None
) -> PipelineFingerprint:
    """A copy of the fingerprint with `recommendations` filled from the registry (platform from the fingerprint; build as declared or determined)."""
    matches = recommend(registry, platform=fingerprint.platform["value"], build=build, entry_point=entry_point)
    return fingerprint.model_copy(update={"recommendations": matches})


def link_of(registry: Registry, registry_id: str, settings: Assumptions = DEFAULTS) -> Optional[str]:
    """The link of an entry (links only: nothing is fetched, run or bundled). None for an unknown id."""
    if not settings.registry_links_only:
        raise IngestError("LINKS_ONLY_IS_THE_DEFAULT", "this package only ever hands out links")
    entry = registry.get(registry_id)
    return entry.link if entry else None


def release_as_of(entry: RegistryEntry, as_of: str) -> Optional[tuple[str, str]]:
    """SB1 section 6 (2a): as of D, the newest release at or before D (dates are ISO text, so they compare as text). None when none is that old."""
    older = [r for r in entry.releases if r[1] <= as_of]
    return older[-1] if older else None


__all__ = [
    "COLUMNS",
    "ENTRY_POINTS",
    "REGISTRY_LABEL",
    "Registry",
    "RegistryEntry",
    "attach_recommendations",
    "link_of",
    "load_registry",
    "recommend",
    "release_as_of",
]
