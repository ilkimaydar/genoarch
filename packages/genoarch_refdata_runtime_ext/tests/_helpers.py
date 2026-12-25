"""Shared helpers for the tests: fixture loading and a small builder for synthetic registries."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Optional

from genoarch_refdata_runtime_ext import AsOfRequest, Registry, record_decision

TESTS_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = TESTS_DIR.parent
FIXTURES = TESTS_DIR / "fixtures"
EXAMPLES = PACKAGE_DIR / "examples"


def load_json(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def seed_dict() -> dict[str, Any]:
    return copy.deepcopy(load_json("registry_seed.synthetic.json"))


def seed_registry() -> Registry:
    return Registry.from_dict(seed_dict(), require_notice=True)


def decided_registry() -> Registry:
    """The seed with the UCSC chain decided class D (the DEFAULT_ASSUMED reading of D-SF5-1 option a), as the spec's own example does."""
    return record_decision(
        seed_registry(),
        "ucsc.chain.hg19ToHg38",
        "D",
        "D-SF5-1",
        "a",
        recorded_by="SYNTHETIC ASSUMPTION",
        on="2026-12-25",
        evidence="synthetic assumption, not an owner decision",
    )


def digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def resource_dict(
    rid: str = "synthetic.res",
    history: str = "archived_release",
    releases: tuple[tuple[str, Optional[str]], ...] = (("v1", "2024-01-01"),),
    quality: str = "release",
    classes: tuple[str, ...] = ("A",),
    retirement: Optional[dict[str, Any]] = None,
    row_date_admitted: bool = False,
    archive_hold: Optional[bool] = None,
) -> dict[str, Any]:
    cls = classes[0] if len(set(classes)) == 1 else "U"
    out: dict[str, Any] = {
        "resource_id": rid,
        "kind": "database",
        "history": history,
        "releases": [
            {
                "release_id": rel,
                "released_at": when,
                "date_quality": quality if when else "none",
                "sha256": digest(f"{rid}:{rel}"),
                "source_url": f"https://example.invalid/{rid}/{rel}",
            }
            for rel, when in releases
        ],
        "licence": {"reported": [{"source": f"synthetic source {i}", "class": c, "reading": "synthetic"} for i, c in enumerate(classes)], "class": cls},
    }
    if retirement is not None:
        out["retirement"] = retirement
    if row_date_admitted:
        out["row_date_asof"] = {"admitted": True}
    if archive_hold is not None:
        out["archive_hold"] = archive_hold
    return out


def registry_of(*resources: dict[str, Any]) -> Registry:
    return Registry.from_dict({"resources": list(resources)})


def request_of(asof: Optional[str], *items: Any, rule: str = "on_or_before", run_id: str = "run_test") -> AsOfRequest:
    lines = [{"resource_id": i} if isinstance(i, str) else i for i in items]
    return AsOfRequest.from_dict({"run_id": run_id, "knowledge_asof": asof, "rule": rule, "resources": lines})
