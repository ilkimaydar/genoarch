"""Shared helpers for the tests. SYNTHETIC data only."""

from __future__ import annotations

import copy
from typing import Any, Optional

from genoarch_feasibility import PrecedentFixture, RegulatoryTable, ReplayPrecedentSource, S18Request, digest_of_raw, dump, parse_request, run

from . import builders as B


def sources_of(bundle: dict[str, Any]) -> tuple[ReplayPrecedentSource, RegulatoryTable]:
    """A replay source over the bundle's stored fixtures and its regulatory table."""
    source = ReplayPrecedentSource({key: PrecedentFixture.model_validate(value) for key, value in bundle["precedent_fixtures"].items()})
    return source, RegulatoryTable.model_validate(bundle["regulatory_table"])


def run_bundle_parts(bundle: dict[str, Any]):
    """(result, source) for one bundle."""
    source, table = sources_of(bundle)
    return run(parse_request(bundle["request"]), precedent_source=source, regulatory_table=table), source


def notes_by_target(result) -> dict[str, dict[str, Any]]:
    """Notes as plain JSON values, by target id."""
    return {note.target_id: dump(note) for note in result.notes}


def rebind(request: dict[str, Any]) -> dict[str, Any]:
    """Recompute every recorded S09 digest: a legitimate re-run of S09, not a forgery."""
    for item in request["targets"]:
        item["s09"]["sha256"] = digest_of_raw(item["s09"])
        request["run_record"]["s09_sha256"][item["target_id"]] = item["s09"]["sha256"]
    return request


def one_target_request(raw_target: dict[str, Any], base: Optional[dict[str, Any]] = None, **over: Any) -> S18Request:
    """A request that holds one target (digest rebound), built from the example request's header."""
    request = copy.deepcopy(base if base is not None else B.make_example()["request"])
    request["targets"] = [copy.deepcopy(raw_target)]
    request.update(over)
    return parse_request(rebind(request))


def example_target(bundle: dict[str, Any], target_id: str) -> dict[str, Any]:
    """A deep copy of one raw target from the example request."""
    return copy.deepcopy(next(item for item in bundle["request"]["targets"] if item["target_id"] == target_id))


def run_target(bundle: dict[str, Any], raw_target: dict[str, Any], fixture: Optional[dict[str, Any]] = None, *, source: Any = "replay", **over: Any):
    """Run one raw target alone. `fixture` is the stored source result for it; `source` is "replay" (default), None (no source) or a source object.

    Returns (note as JSON, result, source). The example's regulatory table is passed; request fields in `over` replace the example's (asof, egress_ceiling).
    """
    request = one_target_request(raw_target, bundle["request"], **over)
    table = RegulatoryTable.model_validate(bundle["regulatory_table"])
    if source == "replay":
        source = ReplayPrecedentSource({raw_target["target_id"]: PrecedentFixture.model_validate(fixture)} if fixture is not None else {})
    result = run(request, precedent_source=source, regulatory_table=table)
    return dump(result.notes[0]), result, source
