"""The leakage gate of SL10 section 8.2: every evaluation record is complete (items 1 to 4), and a case that backs an accuracy claim has a record that
allows one (item 5). The record shape and its computed guard are in `models.LeakageRecord`; this module decides the `EVAL-LEAKAGE` row.

Precedence: a golden case marked `accuracy` whose record is missing or allows no accuracy claim is a FAIL (HOLD: the manifest breaks its own rule); otherwise
any record that is unstratified gives NOT_RUN with LEAKAGE_UNSTRATIFIED (ABSTAINED_NO_DECISION, the exact SL10 message); no record at all is NOT_RUN; else PASS.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Optional

from .engine import Measurement
from .models import GoldenCase, LeakageRecord


@dataclass(frozen=True)
class LeakageGate:
    """The outcome of the leakage gate: PASS, FAIL or NOT_RUN, the reason code of a NOT_RUN, and the problems in words."""

    status: str
    reason_code: Optional[str]
    problems: tuple[str, ...]


def leakage_gate(cases: Sequence[GoldenCase], records: Sequence[LeakageRecord]) -> LeakageGate:
    """Decide the leakage gate for a set of golden cases and the evaluation records that came with them."""
    by_id = {r.record_id: r for r in records}
    violations: list[str] = []
    for case in cases:
        if case.use != "accuracy":
            continue
        record = by_id.get(case.leakage_record_id or "")
        if record is None:
            violations.append(f"case {case.case_id} is use=accuracy but its leakage record is not supplied")
        elif record.guard_result.accuracy_claim_allowed is not True:
            violations.append(f"case {case.case_id} is use=accuracy but record {record.record_id} allows only regression_only")
    if violations:
        return LeakageGate("FAIL", None, tuple(violations))
    if not records:
        return LeakageGate("NOT_RUN", "NOT_RUN", ("no leakage record was supplied",))
    unstratified = [r.record_id for r in records if r.guard_result.status == "LEAKAGE_UNSTRATIFIED"]
    if unstratified:
        return LeakageGate("NOT_RUN", "LEAKAGE_UNSTRATIFIED", tuple(f"record {rid} lacks: " + "; ".join(by_id[rid].missing_items()) for rid in unstratified))
    return LeakageGate("PASS", None, ())


def leakage_measurement(cases: Sequence[GoldenCase], records: Sequence[LeakageRecord], pins: Optional[Mapping[str, str]] = None) -> Measurement:
    """The `EVAL-LEAKAGE` measurement for the engine."""
    gate = leakage_gate(cases, records)
    pins_out = dict(pins) if pins is not None else None
    note = "; ".join(gate.problems)[:290] or None
    if gate.status == "PASS":
        return Measurement(criterion_id="EVAL-LEAKAGE", status="PASS", measured=f"{len(records)} record(s) complete", pins=pins_out)
    if gate.status == "FAIL":
        return Measurement(criterion_id="EVAL-LEAKAGE", status="FAIL", measured=f"{len(gate.problems)} accuracy-use case(s) without an allowing record",
                           note=note, pins=pins_out)
    return Measurement(criterion_id="EVAL-LEAKAGE", status="NOT_RUN", reason_code=gate.reason_code, note=note, pins=pins_out)
