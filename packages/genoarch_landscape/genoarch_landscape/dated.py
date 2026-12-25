"""Dated knowledge (spec section 6): every number in an S21 output carries a source, a version and an as-of date, or the build fails.

`dated_numbers(output)` walks one validated output and returns each number with the resource pin that backs it. A number whose resource is missing from
`resources[]`, or whose pin has no version or no retrieval time, or an output with no `as_of`, raises `UndatedKnowledgeError`. The output models call it
in their validators, so an output that holds an undated number cannot be built; the renderer calls it again, so a text cannot print one either.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Optional, Union

from .vocab import COMPONENT_RESOURCES, SOURCE_ALIASES, THERAPY_SOURCE_NAMES

_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z", re.ASCII)
_ISO_UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z", re.ASCII)
Number = Union[int, float]


class UndatedKnowledgeError(ValueError):
    """A number lacks its source, its version or its as-of date (spec section 6). The build stops."""


def parse_iso_date(text: str) -> date:
    """Parse `YYYY-MM-DD` (ASCII digits, a real calendar date) or raise ValueError. Python 3.11's looser forms are refused."""
    if not isinstance(text, str) or not _ISO_DATE.match(text):
        raise ValueError("a date must be written YYYY-MM-DD")
    return date.fromisoformat(text)


def parse_iso_utc(text: str) -> datetime:
    """Parse `YYYY-MM-DDTHH:MM:SSZ` or raise ValueError."""
    if not isinstance(text, str) or not _ISO_UTC.match(text):
        raise ValueError("a retrieval time must be written YYYY-MM-DDTHH:MM:SSZ")
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class DatedNumber:
    """One number of an output, with where it came from. `text()` is what the renderer prints."""

    label: str
    value: Optional[Number]
    resource: str
    version: str
    retrieved_utc: str
    as_of: str
    qualifier: str = ""

    def text(self) -> str:
        """`640 (pubmed_eutils live, retrieved 2026-12-23T10:00:00Z, as of 2026-12-23)`, with the qualifier after the value when there is one."""
        shown = "none" if self.value is None else (f"{self.value:g}" if isinstance(self.value, float) else str(self.value))
        tail = f"{self.resource} {self.version}, retrieved {self.retrieved_utc}, as of {self.as_of}"
        return f"{shown}{(' ' + self.qualifier) if self.qualifier else ''} ({tail})"


def _pins(output: Any) -> dict[str, Any]:
    pins: dict[str, Any] = {}
    for pin in getattr(output, "resources", []):
        pins[pin.name] = pin
    return pins


def _pin(pins: dict[str, Any], name: str, what: str) -> Any:
    name = SOURCE_ALIASES.get(name, name)
    pin = pins.get(name)
    if pin is None:
        raise UndatedKnowledgeError(f"{what}: no resource '{name}' in resources[], so the number has no source")
    if not str(pin.version).strip():
        raise UndatedKnowledgeError(f"{what}: resource '{name}' has no version")
    if not str(pin.retrieved_utc).strip():
        raise UndatedKnowledgeError(f"{what}: resource '{name}' has no retrieval time")
    return pin


def _number(pins: dict[str, Any], as_of: str, label: str, value: Optional[Number], resource: str, qualifier: str = "") -> DatedNumber:
    pin = _pin(pins, resource, label)
    return DatedNumber(label, value, pin.name, pin.version, pin.retrieved_utc, as_of, qualifier)


def dated_numbers(output: Any) -> list[DatedNumber]:
    """Every number of a landscape or population output with its pin, in a fixed order. Raises `UndatedKnowledgeError` for an undated one."""
    as_of = getattr(output, "as_of", None)
    if not as_of or not str(as_of).strip():
        raise UndatedKnowledgeError("the output has no as_of date")
    pins = _pins(output)
    found: list[DatedNumber] = []
    if getattr(output, "node", "") == "addressable_population":
        counts = output.counts
        for label, value in (("variant observations", counts.n_variant_observations), ("variants in the mechanism group", counts.n_group_variants)):
            if value is not None:
                found.append(_number(pins, as_of, label, value, COMPONENT_RESOURCES["population_counts"], "(lower bound)"))
        for source in counts.sources:
            _pin(pins, source.name, "count source")
        return found
    epi = output.epidemiology
    if epi is not None:
        for row in epi.rows:
            if row.avg_per_100k is not None:
                found.append(_number(pins, as_of, f"epidemiology row {row.type} per 100k", row.avg_per_100k, COMPONENT_RESOURCES["epidemiology"]))
        if epi.band_per_100k is not None:
            found.append(_number(pins, as_of, "prevalence band low per 100k", epi.band_per_100k.low, COMPONENT_RESOURCES["epidemiology"]))
            found.append(
                _number(
                    pins,
                    as_of,
                    "prevalence band high per 100k",
                    epi.band_per_100k.high,
                    COMPONENT_RESOURCES["epidemiology"],
                    "(open-ended)" if epi.band_per_100k.high is None else "",
                )
            )
    lit = output.literature
    if lit is not None:
        if lit.n_pubmed_tiab is not None:
            found.append(_number(pins, as_of, "PubMed title/abstract hits", lit.n_pubmed_tiab, COMPONENT_RESOURCES["literature_pubmed"]))
        if lit.n_open_targets is not None:
            found.append(_number(pins, as_of, "Open Targets literature occurrences", lit.n_open_targets, COMPONENT_RESOURCES["literature_open_targets"]))
    trials = output.trials
    if trials is not None:
        for key in trials.by_key:
            found.append(_number(pins, as_of, f"trials under {key.kind}", key.n_total, COMPONENT_RESOURCES["trials"], "(lower bound)"))
            found.append(_number(pins, as_of, f"interventional trials under {key.kind}", key.n_interventional, COMPONENT_RESOURCES["trials"], "(lower bound)"))
        found.append(_number(pins, as_of, "trials, union by registry id", trials.union_n, COMPONENT_RESOURCES["trials"], "(lower bound)"))
    for side in ("us", "eu"):
        part = getattr(output.designations, side) if output.designations is not None else None
        if part is None or part.status != "ASSESSED":
            continue
        resource = COMPONENT_RESOURCES["designations_us"] if side == "us" else "eu_designations"
        found.append(_number(pins, as_of, f"{side} designations", part.n_designations, resource))
        for level in ("M1", "M2", "M3"):
            found.append(_number(pins, as_of, f"{side} designations at {level}", getattr(part.match_level_counts, level), resource))
        if part.n_with_approved_product is not None:
            found.append(_number(pins, as_of, f"{side} designations with an approved product", part.n_with_approved_product, resource))
    triage = output.therapy_triage
    if triage is not None:
        by_scope = {scope: res for (scope, res, _) in THERAPY_SOURCE_NAMES.values()}
        for source in sorted({row.source for row in triage.rows}):
            count = sum(1 for row in triage.rows if row.source == source)
            found.append(_number(pins, as_of, f"therapy records from {source}", count, by_scope.get(source, source)))
    return found


def render_numbers(output: Any) -> list[str]:
    """One line per number: `label: value (source version, retrieved ..., as of ...)`."""
    return [f"{item.label}: {item.text()}" for item in dated_numbers(output)]
