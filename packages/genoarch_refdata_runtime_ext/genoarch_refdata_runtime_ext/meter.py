"""SF6 4.4 meter events and outcome charges (task F6-06; OWNER D-SF6-2 under its default (a), label DEFAULT_ASSUMED).

SL06 owns the append-only ledger and the charge table (SL06 4.6 as SF6 4.4 reads it: abstention charges the work done; denial, failure and platform-side stops
charge 0). This module is the F6 side: one `MeterEvent` per stage run (an `integration shim` named after SL06's `usage_event`: SL06 has no package yet), the
charge
rule per outcome and a balance check of a run record's ledger. Under D-SF6-2 (a) credits are quota units at R1 and R2 and there is no purchase rail, so no event
carries a price or a payment field. No account, user or case identifier is read or written: an event names the run, the stage and the attempt group only.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Optional

from ._common import Issue

CHARGE_RULES = {
    "SUCCEEDED": "settle the measured use, never more than the hold",
    "ABSTAINED": "settle the work done; a propagated abstention charges 0",
    "DENIED": "charge 0; nothing was sent",
    "FAILED": "charge 0; the hold is refunded in full",
    "CANCELLED": "settle the measured use so far when the user cancelled; 0 for a platform-side stop",
    "SKIPPED": "charge 0",
    "BLOCKED": "charge 0",
}


def charge_for(status: str, measured: int, reserved: int, *, platform_side_stop: bool = False, propagated_abstention: bool = False) -> int:
    """Credits to settle for one stage run. Never negative, never above the reservation (a hold is a ceiling for the stage)."""
    if measured < 0 or reserved < 0:
        raise ValueError("credits are non-negative integers")
    if status in ("SUCCEEDED",):
        return min(measured, reserved)
    if status == "ABSTAINED":
        return 0 if propagated_abstention else min(measured, reserved)
    if status == "CANCELLED":
        return 0 if platform_side_stop else min(measured, reserved)
    if status in ("DENIED", "FAILED", "SKIPPED", "BLOCKED"):
        return 0
    raise ValueError(f"no charge rule for status {status!r}")


@dataclass(frozen=True)
class MeterEvent:
    """One usage event for one stage run (SL06 `usage_event` shim). `credits_reserved` and `credits_settled` mirror the record's `credits` block."""

    run_id: str
    stage: str
    attempt_group: str
    status: str
    placement: Optional[str]
    credits_reserved: int
    credits_settled: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "stage": self.stage,
            "attempt_group": self.attempt_group,
            "status": self.status,
            "placement": self.placement,
            "credits_reserved": self.credits_reserved,
            "credits_settled": self.credits_settled,
        }


def events_from_record(record: Mapping[str, Any]) -> list[MeterEvent]:
    """One event per stage run of a `genoarch_dag` run record dictionary, in record order."""
    out: list[MeterEvent] = []
    for stage_run in record.get("stage_runs", []):
        credits = stage_run.get("credits", {})
        out.append(
            MeterEvent(
                str(record["run_id"]),
                str(stage_run["stage"]),
                str(stage_run.get("attempt_group", "")),
                str(stage_run["status"]),
                stage_run.get("placement"),
                int(credits.get("reserved", 0)),
                int(credits.get("settled", 0)),
            )
        )
    return out


def balance_issues(record: Mapping[str, Any], events: Optional[Iterable[MeterEvent]] = None) -> list[Issue]:
    """AT-6: the ledger balances after success, failure, abstention, denial and cancel.

    Checks: the settled credits of the events equal the ledger's `spent`; no hold stays open (`held` is 0); a DENIED, FAILED, SKIPPED or BLOCKED stage settled
    0;
    no stage settled more than it reserved; the run did not spend past its ceiling."""
    rows = list(events) if events is not None else events_from_record(record)
    out: list[Issue] = []
    ledger = record.get("ledger", {})
    if sum(e.credits_settled for e in rows) != ledger.get("spent"):
        out.append(Issue("METER_SPENT_MISMATCH", "$.ledger.spent", "the settled credits of the events differ from the ledger's spent total"))
    if ledger.get("held", 0) != 0:
        out.append(Issue("METER_HOLD_OPEN", "$.ledger.held", "a hold is still open after the run ended"))
    if isinstance(ledger.get("ceiling"), int) and ledger.get("spent", 0) > ledger["ceiling"]:
        out.append(Issue("METER_OVER_CEILING", "$.ledger.spent", "the run spent past its ceiling"))
    for event in rows:
        if event.status in ("DENIED", "FAILED", "SKIPPED", "BLOCKED") and event.credits_settled != 0:
            out.append(Issue("METER_CHARGED_NON_RESULT", f"$.stage_runs[{event.stage}]", f"a {event.status} stage settled credits"))
        if event.credits_settled > event.credits_reserved:
            out.append(Issue("METER_OVER_RESERVED", f"$.stage_runs[{event.stage}]", "settled more than reserved"))
    return out
