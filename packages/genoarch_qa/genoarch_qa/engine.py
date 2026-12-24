"""The verdict engine: registry criteria plus measurements plus a golden diff give a `GateVerdict` (SL10 section 2).

The decision itself is `rules.decide`; this module builds the rows. A criterion with no measurement is NOT_RUN; a measurement taken on other pins than
the candidate's is NOT_RUN with PIN_DRIFT (a pin change voids it, SL10 section 4.4); a gating row measured against an UNSET threshold is NOT_RUN with
OWNER_INPUT_MISSING, because nothing can be passed against a number nobody has set. A criterion with no acceptance test (`test_exists` false) accepts no
measurement at all.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Optional

from pydantic import ValidationError

from . import rules
from ._base import Ident, Measured, ShortText, StrictModel
from .models import GateRow, GateVerdict, GoldenDiff, ReasonName, StatusName
from .registry import Criterion, RegistryFile, criteria_for


class MeasurementError(ValueError):
    """A measurement that cannot be a row: unknown or duplicate criterion, a test that does not exist, or a status the class does not allow."""


class Measurement(StrictModel):
    """What a test run reports for one criterion, with the pins it was measured on (the full pin set of the candidate at run time)."""

    criterion_id: Ident
    status: StatusName
    measured: Measured = None
    reason_code: Optional[ReasonName] = None
    note: Optional[ShortText] = None
    pins: Optional[dict[ShortText, ShortText]] = None


def pin_differences(measured: Optional[Mapping[str, str]], candidate: Mapping[str, str]) -> list[str]:
    """Resources whose pin differs, or is present on one side only, between a measurement and the candidate. Empty means the same pins."""
    left, right = dict(measured or {}), dict(candidate)
    return sorted(k for k in set(left) | set(right) if left.get(k) != right.get(k))


def _short(value: Optional[str]) -> str:
    if value is None:
        return "(absent)"
    return value if len(value) <= 24 else value[:12] + "..."


def _drift_note(measured: Optional[Mapping[str, str]], candidate: Mapping[str, str], differing: Sequence[str]) -> str:
    parts = [f"{k}: measured {_short((measured or {}).get(k))}, candidate {_short(candidate.get(k))}" for k in differing[:3]]
    note = "measured on other pins; " + "; ".join(parts) + (" and more" if len(differing) > 3 else "")
    return note[:300]


def _row(criterion: Criterion, status: str, measured: Measured, reason: Optional[str], note: Optional[str]) -> GateRow:
    try:
        return GateRow(criterion_id=criterion.criterion_id, **{"class": criterion.class_}, alpha=criterion.alpha, measured=measured,
                       threshold_ref=criterion.threshold_ref, status=status, reason_code=reason, note=note)
    except ValidationError as exc:
        kinds = ", ".join(sorted({str(e["type"]) for e in exc.errors()}))
        raise MeasurementError(f"{criterion.criterion_id}: the measurement does not fit the row ({kinds})") from None


def row_for(criterion: Criterion, measurement: Optional[Measurement], candidate_pins: Mapping[str, str]) -> GateRow:
    """The gate row of one criterion on a candidate."""
    if not criterion.test_exists:
        if measurement is not None:
            raise MeasurementError(f"{criterion.criterion_id}: the registry records no acceptance test for this criterion, so it takes no measurement")
        return _row(criterion, "NOT_RUN", None, "NOT_RUN", "no acceptance test exists yet (registry: test_exists false)")
    if measurement is None:
        return _row(criterion, "NOT_RUN", None, "NOT_RUN", "no measurement supplied")
    if measurement.status == "NOT_RUN":
        return _row(criterion, "NOT_RUN", None, measurement.reason_code or "NOT_RUN", measurement.note)
    differing = pin_differences(measurement.pins, candidate_pins)
    if differing:
        return _row(criterion, "NOT_RUN", None, "PIN_DRIFT", _drift_note(measurement.pins, candidate_pins, differing))
    judged = measurement.status in ("PASS", "FAIL", "FALLBACK")
    if judged and criterion.threshold_status == "UNSET" and criterion.class_ in rules.GATING_CLASSES:
        return _row(criterion, "NOT_RUN", None, "OWNER_INPUT_MISSING", "the threshold is UNSET in the registry, so the measured value is not judged")
    return _row(criterion, measurement.status, measurement.measured, measurement.reason_code, measurement.note)


def assemble_rows(criteria: Sequence[Criterion], measurements: Iterable[Measurement], candidate_pins: Mapping[str, str],
                  known_ids: Optional[Iterable[str]] = None) -> list[GateRow]:
    """One row per criterion, in the order given. A measurement for an id outside `known_ids` (default: `criteria`), or a second one for an id, is an error."""
    by_id: dict[str, Measurement] = {}
    for m in measurements:
        if m.criterion_id in by_id:
            raise MeasurementError(f"{m.criterion_id}: two measurements for one criterion")
        by_id[m.criterion_id] = m
    known = set(known_ids) if known_ids is not None else {c.criterion_id for c in criteria}
    unknown = sorted(set(by_id) - known)
    if unknown:
        raise MeasurementError("measurements for criteria that are not in the registry: " + ", ".join(unknown[:5]))
    return [row_for(c, by_id.get(c.criterion_id), candidate_pins) for c in criteria]


def build_verdict(release_id: str, target: str, pins: Mapping[str, str], rows: Sequence[GateRow], golden_diff: GoldenDiff) -> GateVerdict:
    """Apply the SL10 rules to finished rows. The ABSTAINED_NO_DECISION message names the first abstaining row in row order."""
    tuples = [r.as_tuple() for r in rows]
    verdict = rules.decide((t[1:] for t in tuples), golden_diff.changed_unattributed)
    message: Optional[str] = None
    resolved: Optional[str] = None
    if verdict == "ABSTAINED_NO_DECISION":
        first = rules.first_abstaining(tuples)
        assert first is not None  # decide() gave ABSTAINED_NO_DECISION, so a row abstains
        reason = first[3] or "NOT_RUN"
        message, resolved = rules.abstention_message(first[0], reason), rules.resolved_by(first[0], reason)
    return GateVerdict(release_id=release_id, target=target, pins=dict(pins), rows=list(rows), golden_diff=golden_diff, verdict=verdict,
                       message=message, resolved_by=resolved)


def evaluate(registry: RegistryFile, target: str, release_id: str, pins: Mapping[str, str], measurements: Iterable[Measurement],
             golden_diff: Optional[GoldenDiff] = None) -> GateVerdict:
    """Registry criteria for `target`, measurements and a golden diff to a verdict."""
    rows = assemble_rows(criteria_for(registry, target), measurements, pins, known_ids=(c.criterion_id for c in registry.criteria))
    return build_verdict(release_id, target, pins, rows, golden_diff or GoldenDiff(identical=0, changed_attributed=0, changed_unattributed=0))


def blocking_rows(verdict: GateVerdict) -> list[tuple[str, str]]:
    """(criterion_id, why) for every row that stops a release, plus an entry for unattributed golden changes. Empty for RELEASE."""
    out: list[tuple[str, str]] = []
    for row in verdict.rows:
        level = rules.row_level(row.class_, row.status, row.reason_code)
        if level == rules.LEVEL_HOLD:
            out.append((row.criterion_id, f"HOLD: {row.class_} {row.status}"))
        elif level == rules.LEVEL_ABSTAIN:
            out.append((row.criterion_id, f"ABSTAIN: {row.class_} {row.status} ({row.reason_code})"))
    if verdict.golden_diff.changed_unattributed:
        out.append(("golden_diff", f"HOLD: {verdict.golden_diff.changed_unattributed} unattributed golden change(s)"))
    return out


def gate_refusals(changed_thresholds: Sequence[str], code_under_test_changed: bool, store_tags: Mapping[str, Sequence[str]]) -> list[str]:
    """Reasons the gate refuses to decide (SL10 section 7): a threshold edited with the code under test, or two tags of one resource in one evaluation."""
    reasons: list[str] = []
    if changed_thresholds and code_under_test_changed:
        reasons.append("threshold changed in the same change as the code under test: " + ", ".join(sorted(changed_thresholds)[:10]))
    for resource, tags in sorted(store_tags.items()):
        if len(set(tags)) > 1:
            reasons.append(f"two tags of {resource} in one evaluation: " + ", ".join(sorted(set(tags))))
    return reasons
