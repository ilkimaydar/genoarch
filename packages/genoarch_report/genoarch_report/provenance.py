"""Evidence ids and what they resolve to.

An evidence id is `prov_event:<n>` (an event the stage's own record lists), `pin:<n>` (a row of the pin table) or `ledger:S<nn>` (a stage's risk
ledger; `ledger:S17` is this report's own ledger). `ProvenanceIndex.from_input` resolves ids against the input alone, which is the S17 rule: an
unprovenanced number stops assembly (A10 task 26). `ProvenanceIndex.from_chain` is stricter: the ids must also be events of a hash-chained log that
`genoarch_prov.verify_events` accepts. How an audit-store id maps to a log `seq` is an integration decision (UNVERIFIED); here the id must equal the `seq`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional, Sequence

from genoarch_prov import verify_events

from .constants import EVIDENCE_ID_PATTERN, OWN_STAGE, PROFILES
from .errors import ReportRefused, refusal
from .model import EvidenceRecord, S17Input

_ID = re.compile(EVIDENCE_ID_PATTERN)


@dataclass(frozen=True)
class ProvenanceIndex:
    """The ids a report may cite. Build one with `from_input` or `from_chain`."""

    events: Mapping[int, tuple[str, Optional[str]]]  # event id -> (owning stage, digest from a verified log or None)
    pins: Mapping[int, str]  # pin id -> licence class letter
    ledgers: frozenset[str]  # stages that have a risk ledger
    from_log: bool = False
    own_ledger_entries: int = field(default=0, compare=False)

    @classmethod
    def from_input(cls, inp: S17Input) -> "ProvenanceIndex":
        """Resolve against the input's envelopes and pin table."""
        events: dict[int, tuple[str, Optional[str]]] = {}
        order = {stage: i for i, stage in enumerate(PROFILES[inp.profile])}
        for env in sorted(inp.envelopes, key=lambda e: (order.get(e.stage, 99), e.stage)):
            for number in env.prov_events:
                events.setdefault(number, (env.stage, None))
        return cls(events, {p.pin_id: p.licence_class for p in inp.pins}, frozenset({e.stage for e in inp.envelopes} | {OWN_STAGE}))

    @classmethod
    def from_chain(cls, inp: S17Input, log_events: Sequence[Mapping[str, Any]]) -> "ProvenanceIndex":
        """Resolve events against a provenance log: the chain must verify, the run id must match, and every event id the envelopes list must be a `seq`."""
        base = cls.from_input(inp)
        chain = verify_events(list(log_events))
        if not chain.ok:
            raise ReportRefused([refusal("PROVENANCE", "the provenance log does not verify, so no evidence id can be trusted.", "provenance_log")])
        by_seq = {int(e["seq"]): e for e in log_events if e.get("run_id") == inp.run_id}
        missing = sorted(n for n in base.events if n not in by_seq)
        if missing:
            raise ReportRefused(
                [
                    refusal(
                        "PROVENANCE",
                        f"{len(missing)} event ids listed by the stages are not events of run {inp.run_id} in the provenance log.",
                        "provenance_log",
                    )
                ]
            )
        events = {n: (stage, by_seq[n].get("hash")) for n, (stage, _) in base.events.items()}
        return cls(events, base.pins, base.ledgers, from_log=True)

    def with_own_ledger(self, entries: int) -> "ProvenanceIndex":
        """The same index, told how many S17 entries the report's own ledger holds (`ledger:S17` resolves only when there is at least one)."""
        return ProvenanceIndex(self.events, self.pins, self.ledgers, self.from_log, entries)

    def resolve(self, evidence_id: str) -> Optional[EvidenceRecord]:
        """The record an id resolves to, or None when it is malformed or points at nothing."""
        if not isinstance(evidence_id, str) or not _ID.match(evidence_id):
            return None
        kind, _, tail = evidence_id.partition(":")
        if kind == "prov_event":
            hit = self.events.get(int(tail))
            if hit is None:
                return None
            return EvidenceRecord(
                evidence_id=evidence_id, kind="prov_event", stage=hit[0], source="provenance_log" if self.from_log else "input_envelope", digest=hit[1]
            )
        if kind == "pin":
            if int(tail) not in self.pins:
                return None
            return EvidenceRecord(evidence_id=evidence_id, kind="pin", stage=None, source="pin_table", digest=None)
        if tail == OWN_STAGE:
            if self.own_ledger_entries <= 0:
                return None
            return EvidenceRecord(evidence_id=evidence_id, kind="ledger", stage=OWN_STAGE, source="own_ledger", digest=None)
        if tail not in self.ledgers:
            return None
        return EvidenceRecord(evidence_id=evidence_id, kind="ledger", stage=tail, source="stage_ledger", digest=None)

    def licence_class(self, evidence_id: str) -> Optional[str]:
        """The licence class letter of a cited pin, or None for any other id."""
        if isinstance(evidence_id, str) and evidence_id.startswith("pin:") and _ID.match(evidence_id):
            return self.pins.get(int(evidence_id[4:]))
        return None


def evidence_sort_key(evidence_id: str) -> tuple[int, int, str]:
    """A stable order for evidence ids: events, then pins, then ledgers, each by number or stage."""
    kind, _, tail = evidence_id.partition(":")
    rank = {"prov_event": 0, "pin": 1, "ledger": 2}.get(kind, 3)
    return (rank, int(tail) if tail.isdigit() else 0, tail)
