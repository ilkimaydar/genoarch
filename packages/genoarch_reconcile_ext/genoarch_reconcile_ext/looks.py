"""SB5-15: the looks policy and the ledger fields for re-runs (decision SB5-D7).

S05's gate gives one guarantee per run (S05 section 5, SB5 "Conflicts with neighbours" item 2); every re-run after suggested evidence is another look
at the same gate
(SB5 section 12, 5b). The recommended default of D7 is to count re-runs in the ledger and warn; alpha-spending waits until the calculus it needs is
sourced (A7), so none
is built and nothing here changes a threshold, a posterior or an answer. With `looks_policy="off"` nothing is counted and no warning is made (the
second value, tested).

Order is the run sequence the caller supplies (a label), never a clock. A run is recorded by what the gate said (answered or not and a digest of its
numbers), and by the kinds
of evidence added since the run before. The count feeds S08's look budget (`RoutingState.looks_used`) in `handoff.route_to_s08`.
"""

from __future__ import annotations

from typing import Any, Literal, Optional, Sequence

from genoarch_reconcile.models_s05 import Gate

from ._base import Id, Short, Strict, digest, dump
from .defaults import DEFAULT_SETTINGS, ExtSettings, assumed

LEDGER_FIELDS = (
    "run_label",
    "gate_answered",
    "gate_digest",
    "new_evidence_kinds",
)  # the per-run fields this package proposes for the S19 ledger (SB5-15; names UNVERIFIED)
WARNING = (
    "This case has been run {n} times. The error guarantee of S05 holds for one run, not across runs. The count is recorded; no correction for "
    "repeated looks is applied."
)


class RerunRecord(Strict):
    run_label: Id
    gate_answered: bool
    gate_digest: str
    new_evidence_kinds: list[Id]


class LooksLedger(Strict):
    case_id: Id
    policy: Literal["count_and_warn", "off"]
    runs: tuple[RerunRecord, ...] = ()

    @property
    def n_looks(self) -> int:
        """Runs counted so far (each run is a look at the gate)."""
        return len(self.runs)

    @property
    def n_reruns(self) -> int:
        return max(0, len(self.runs) - 1)


def new_ledger(case_id: str, settings: ExtSettings = DEFAULT_SETTINGS) -> LooksLedger:
    return LooksLedger(case_id=case_id, policy=settings.looks_policy)


def record_run(ledger: LooksLedger, gate: Gate, run_label: str, new_evidence_kinds: Sequence[str] = ()) -> LooksLedger:
    """A new ledger with this run appended (the old one is unchanged). Under the `off` policy the ledger is returned as it was."""
    if ledger.policy == "off":
        return ledger
    if any(r.run_label == run_label for r in ledger.runs):
        raise ValueError("this run label is already in the ledger")
    record = RerunRecord(run_label=run_label, gate_answered=gate.answered, gate_digest=digest(dump(gate)), new_evidence_kinds=sorted(set(new_evidence_kinds)))
    return LooksLedger(case_id=ledger.case_id, policy=ledger.policy, runs=(*ledger.runs, record))


class LooksReport(Strict):
    n_looks: int
    n_reruns: int
    warning: Optional[Short] = None
    guarantee_scope: Literal["per_run"] = "per_run"
    alpha_spending: Literal["not_built"] = "not_built"
    default_assumed: list[dict[str, Any]]


def looks_report(ledger: LooksLedger, settings: ExtSettings = DEFAULT_SETTINGS) -> LooksReport:
    """The count and, from the second run on and under `count_and_warn`, the warning text."""
    warn = WARNING.format(n=ledger.n_looks) if ledger.policy == "count_and_warn" and ledger.n_reruns >= 1 else None
    return LooksReport(n_looks=ledger.n_looks, n_reruns=ledger.n_reruns, warning=warn, default_assumed=assumed("SB5-D7", settings))


__all__ = ["LEDGER_FIELDS", "LooksLedger", "LooksReport", "RerunRecord", "WARNING", "looks_report", "new_ledger", "record_run"]
