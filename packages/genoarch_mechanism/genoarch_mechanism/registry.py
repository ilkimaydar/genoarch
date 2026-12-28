"""The S06 module registry: licence class, operator-profile gate, share-alike taint, as-of pins and the attribution renderer (backlog task 2, offline parts).

One row per module the package knows (S06 section 3). Classes and notes are the section 3 table's wording; where the table states no class the value is
marked "my pick" and listed as UNVERIFIED. The gate fails closed: a module whose licence for the profile is not recorded does not run. Nothing here accepts
a term, signs or contacts a provider; `register_crosscheck` only compares these rows with the single-row readings of `genoarch_resources`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Optional

from genoarch_resources import LicenceClass, Register, Resource, Status
from genoarch_resources.asof import select_release
from genoarch_resources.errors import NoSnapshotError

from .constants import FAMILIES, OPERATOR_PROFILES
from .models import ModuleBlock

BOTH = ("commercial", "non_commercial_org")
NONCOMMERCIAL_ONLY = ("non_commercial_org",)


@dataclass(frozen=True)
class ModuleSpec:
    """What the package knows about one module before it runs."""

    name: str
    family: str
    resource: str
    licence_class: str
    register_rows: tuple[str, ...]
    kind: str
    profiles: tuple[str, ...]
    block_reason: str
    as_of: str
    taint: Optional[str] = None
    persist_values: bool = True
    display_only: bool = False
    note: str = ""


MODULES: dict[str, ModuleSpec] = {
    m.name: m
    for m in (
        ModuleSpec(
            "gtex",
            "expression",
            "GTEx",
            "D",
            ("L02A-14",),
            "expression dataset",
            BOTH,
            "terms UNVERIFIED",
            "excluded",
            persist_values=False,
            note="Class D: memory only (section 3). Excluded from as-of runs until a human records the publication dates (section 6).",
        ),
        ModuleSpec(
            "hpa",
            "expression",
            "HPA",
            "C",
            ("L02A-15",),
            "expression dataset",
            BOTH,
            "terms UNVERIFIED",
            "releases",
            taint="CC-BY-SA-3.0",
            note="Class C (share-alike taint) pending decision D1 (section 3).",
        ),
        ModuleSpec("string", "network", "STRING", "B", ("L02A-18",), "network resource", BOTH, "terms UNVERIFIED", "pins"),
        ModuleSpec(
            "alliance",
            "organism",
            "Alliance",
            "B",
            ("L02A-21",),
            "model-organism resource",
            BOTH,
            "terms UNVERIFIED",
            "pins",
            note="Register row L02A-21 is MGI; the Alliance's own terms page is UNVERIFIED (section 3).",
        ),
        ModuleSpec("ucsc", "variant_effect", "UCSC", "B", ("L02A-55",), "conservation track", BOTH, "terms UNVERIFIED", "pins"),
        ModuleSpec(
            "spliceai",
            "variant_effect",
            "SpliceAI",
            "D",
            ("L02B-004",),
            "splice predictor",
            NONCOMMERCIAL_ONLY,
            "weights CC BY-NC 4.0",
            "pins",
            note="Class is my pick (section 3 states none). Under non_commercial_org the use still waits for owner decision S06-D1.",
        ),
        ModuleSpec(
            "pangolin",
            "variant_effect",
            "Pangolin",
            "D",
            ("L02B-006",),
            "splice predictor",
            (),
            "weights licence UNVERIFIED (fails closed)",
            "pins",
            note="Code GPL-3.0, weights licence not stated (section 3): blocked for every profile until a person records it.",
        ),
        ModuleSpec(
            "splicevault",
            "variant_effect",
            "SpliceVault",
            "D",
            (),
            "splice predictor",
            (),
            "licence UNVERIFIED (fails closed)",
            "pins",
            note="Licence UNVERIFIED (section 3).",
        ),
        ModuleSpec(
            "alphagenome",
            "variant_effect",
            "AlphaGenome",
            "D",
            ("L02B-007", "L02B-008"),
            "sequence-to-function model",
            NONCOMMERCIAL_ONLY,
            "non-commercial organisations only",
            "pins",
            display_only=True,
            note="Display-only and uncalibrated in v0 (section 4.5); owner decision S06-D1.",
        ),
        ModuleSpec(
            "borzoi",
            "variant_effect",
            "Borzoi",
            "B",
            ("L02B-053",),
            "sequence-to-function model",
            BOTH,
            "terms UNVERIFIED",
            "pins",
            display_only=True,
            note="Weights cc-by-4.0 (section 3); display-only and uncalibrated in v0 (section 4.5). Class is my pick.",
        ),
    )
}

SPLICE_MODULES = tuple(m.name for m in MODULES.values() if m.kind == "splice predictor")
SEQUENCE_MODELS = tuple(m.name for m in MODULES.values() if m.kind == "sequence-to-function model")
GATED_ONLY = ("alphagenome",)
"""Modules this package has no runner for but whose licence gate it still reports (the worked example lists alphagenome among the blocked modules)."""
RUNNABLE = ("gtex", "hpa", "string", "alliance", "ucsc", *SPLICE_MODULES, *GATED_ONLY)
"""Modules the engine resolves a pin for. Borzoi has no runner (the GPU worker is not built), so it is neither resolved nor reported."""

GTEX_DEFAULT_DATASET = "gtex_v8"
"""S06 section 3: the default `datasetId`. Its publication date was not read (section 6), so it carries no release date."""

HPA_RELEASES: tuple[tuple[str, str], ...] = (
    ("24.0", "2024-10-22"),
    ("24.1", "2025-10-09"),
    ("25.0", "2025-11-15"),
    ("25.1", "2026-05-25"),
    ("26.0", "2026-11-11"),
)
"""S06 section 6, read there on 2026-12-23; not re-read in this work."""


def check_tables() -> None:
    """Every module names a known family and every class is A to D; used by the tests."""
    for spec in MODULES.values():
        if spec.family not in FAMILIES or spec.licence_class not in "ABCD" or any(p not in OPERATOR_PROFILES for p in spec.profiles):
            raise ValueError(f"module {spec.name} is outside the vocabularies")


def gate(module: str, profile: str) -> Optional[ModuleBlock]:
    """None when `module` may run under `profile`, else the block with its reason (`<why>; operator_profile=<profile>`, the worked example's form)."""
    spec = MODULES[module]
    if profile not in OPERATOR_PROFILES:
        raise ValueError("unknown operator profile")
    if profile in spec.profiles:
        return None
    return ModuleBlock(module=module, reason=f"{spec.block_reason}; operator_profile={profile}")


def hpa_resources() -> list[Resource]:
    """The HPA releases of section 6 as register rows of one series, for `genoarch_resources` as-of selection."""
    return [
        Resource(
            id=f"S06-HPA-{version}",
            name=f"Human Protein Atlas {version}",
            series="hpa",
            release_or_version=version,
            release_date=date.fromisoformat(day),
            licence_class=LicenceClass.OPEN_SHAREALIKE,
            status=Status.VERIFIED_OPEN,
        )
        for version, day in HPA_RELEASES
    ]


@dataclass(frozen=True)
class PinChoice:
    """The release a module reads from (section 6, stamps L2): version, release date, how it was pinned, days before the as-of date."""

    module: str
    version: str
    release_date: Optional[str]
    pin_kind: str
    snapshot_gap_days: Optional[int] = None


def resolve_pin(module: str, as_of: Optional[date], pins: Mapping[str, Iterable[Mapping[str, str]]]) -> tuple[Optional[PinChoice], Optional[ModuleBlock]]:
    """The pin of one module, or the block that explains why there is none.

    No `as_of`: HPA reads its newest release, other modules the last row of their table. With `as_of` (section 6): GTEx is excluded (`input_out_of_domain`);
    HPA takes the newest release not after the date through `genoarch_resources`; any other module takes the newest table row dated on or before the date;
    a module with none is skipped with `stage_denied` and listed.
    """
    spec = MODULES[module]
    if spec.as_of == "excluded":
        if as_of is not None:
            return None, ModuleBlock(module=module, reason="input_out_of_domain: publication dates not recorded, so no as-of replay (section 6)")
        return PinChoice(module, GTEX_DEFAULT_DATASET, None, "dataset_id"), None
    if spec.as_of == "releases":
        rows = hpa_resources()
        if as_of is None:
            newest = max(rows, key=lambda r: r.release_date)  # type: ignore[arg-type,return-value]
            return PinChoice(module, newest.release_or_version or "", newest.release_date.isoformat() if newest.release_date else None, "release"), None
        try:
            chosen = select_release(rows, as_of)
        except NoSnapshotError:
            return None, ModuleBlock(module=module, reason=f"stage_denied: no release dated on or before {as_of.isoformat()} (section 6)")
        res = chosen.resource
        return PinChoice(
            module, res.release_or_version or "", res.release_date.isoformat() if res.release_date else None, "release", chosen.snapshot_gap_days
        ), None
    table = sorted(pins.get(module, ()), key=lambda row: row["published_at"])
    if as_of is not None:
        table = [row for row in table if row["published_at"] <= as_of.isoformat()]
    if not table:
        reason = "no pin in the table" if as_of is None else f"no pin dated on or before {as_of.isoformat()} (section 6)"
        return None, ModuleBlock(module=module, reason=f"stage_denied: {reason}")
    row = table[-1]
    gap = (as_of - date.fromisoformat(row["published_at"])).days if as_of is not None else None
    return PinChoice(module, row["version"], row["published_at"], row.get("pin_kind", "release"), gap), None


def render_attribution(strings: Mapping[str, str], used: Iterable[str]) -> tuple[dict[str, str], list[str]]:
    """The attribution strings of the resources in `used`, verbatim from `strings` (resource name to text), and the used resources that have none.

    Class B and C resources need attribution (section 3); the strings come from a resource registry the owner fills, so nothing is invented here.
    """
    out: dict[str, str] = {}
    missing: list[str] = []
    for resource in sorted(set(used)):
        spec = next((m for m in MODULES.values() if m.resource == resource), None)
        if resource in strings:
            out[resource] = strings[resource]
        elif spec is not None and spec.licence_class in ("B", "C"):
            missing.append(resource)
    return out, missing


def register_crosscheck(register: Register) -> list[tuple[str, str, str, str]]:
    """Rows where a module's class here differs from the platform letter of its `genoarch_resources` rows: (module, row id, class here, class there).

    The two readings are made from different evidence (S06 section 3 against the single-row verdicts of L02A and L02B), so a difference is a prompt for
    the owner's review (decision D1 for HPA), not an error in either.
    """
    differences: list[tuple[str, str, str, str]] = []
    for spec in MODULES.values():
        for row_id in spec.register_rows:
            row = register.get(row_id)
            if row is None:
                differences.append((spec.name, row_id, spec.licence_class, "no row"))
            elif row.licence_class.platform_class != spec.licence_class:
                differences.append((spec.name, row_id, spec.licence_class, row.licence_class.platform_class))
    return differences
