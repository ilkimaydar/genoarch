"""The cohort's credit book: holds, settles and releases with idempotent keys (SX2 section 4, F6b steps 3 and 4).

Integration shim ``SL06LedgerRow``: SL06 owns the account ledger (``ledger_entry``, a ``credit_head`` lock, price versions) and no package for it exists
yet, so this module keeps a small local model of the three row kinds that SX2 needs. A hold is placed when a child run starts and released when it
ends (OWNER decision SX2-D3, option b, recommended and undecided); each stage settles once. Amounts follow the SX2 reference model: a hold and a settle
are negative, a release is positive and returns the whole hold, so hold plus release is zero for a finished case and the charge is the settle rows.

Keys come from ``genoarch_dag.idempotency_key`` (SHA-256 of ``stage_run_id|attempt_group``): the settle key binds cohort, case, stage and attempt group;
the hold and release keys bind cohort and case (SX2 section 4, F6b step 4). A second call with a key already seen changes nothing and returns False,
which is what makes a resume safe. Rows carry the digest as ``idem_digest``, never as a field named like a key or a secret.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Set

from genoarch_dag import idempotency_key

HOLD, SETTLE, RELEASE = "hold", "settle", "release"
KINDS = (HOLD, SETTLE, RELEASE)


class InsufficientCredits(Exception):
    """A hold that does not fit in what is left; nothing was written."""

    def __init__(self, wanted: int, available: int) -> None:
        super().__init__(f"hold of {wanted} does not fit in {available}")
        self.wanted = wanted
        self.available = available


def hold_digest(cohort_id: str, case_ref: str) -> str:
    return idempotency_key(f"{cohort_id}:{case_ref}", "hold")


def release_digest(cohort_id: str, case_ref: str) -> str:
    return idempotency_key(f"{cohort_id}:{case_ref}", "release")


def settle_digest(cohort_id: str, case_ref: str, stage: str, attempt_group: str) -> str:
    return idempotency_key(f"{cohort_id}:{case_ref}:{stage}", attempt_group)


@dataclass(frozen=True)
class SL06LedgerRow:
    """One ledger row (integration shim for SL06's ledger_entry): kind, case reference, stage (empty for a hold or release), signed amount, digest."""

    seq: int
    kind: str
    case_ref: str
    stage: str
    amount: int
    idem_digest: str

    def to_dict(self) -> Dict[str, Any]:
        return {"seq": self.seq, "kind": self.kind, "case_ref": self.case_ref, "stage": self.stage, "amount": self.amount, "idem_digest": self.idem_digest}


class CohortLedger:
    """Append-only rows over a starting balance ``available`` (credits the account can still spend)."""

    def __init__(self, available: int) -> None:
        if isinstance(available, bool) or not isinstance(available, int) or available < 0:
            raise ValueError("available must be a non-negative integer number of credits")
        self._start = available
        self._topped_up = 0
        self.rows: List[SL06LedgerRow] = []
        self._seen: Set[str] = set()
        self._open: Dict[str, int] = {}
        self._settled = 0

    @property
    def settled_total(self) -> int:
        """Credits charged so far (the sum of the settle rows)."""
        return self._settled

    @property
    def held_total(self) -> int:
        """Credits in holds that are not yet released."""
        return sum(self._open.values())

    @property
    def available_now(self) -> int:
        """What a new hold may still take: the balance, plus top-ups, less charges and open holds."""
        return self._start + self._topped_up - self._settled - self.held_total

    def top_up(self, credits: int) -> None:
        """Add credits (a person topped the account up; the SX2 resume path after a PARTIAL cohort)."""
        if isinstance(credits, bool) or not isinstance(credits, int) or credits <= 0:
            raise ValueError("a top-up is a positive integer number of credits")
        self._topped_up += credits

    def _append(self, kind: str, case_ref: str, stage: str, amount: int, digest: str) -> None:
        self.rows.append(SL06LedgerRow(len(self.rows) + 1, kind, case_ref, stage, amount, digest))
        self._seen.add(digest)

    def hold(self, case_ref: str, amount: int, digest: str) -> bool:
        """Place the hold of one child run. False (and no row) when the digest was seen; raises InsufficientCredits when it does not fit."""
        if digest in self._seen:
            return False
        if amount > self.available_now:
            raise InsufficientCredits(amount, self.available_now)
        self._open[case_ref] = amount
        self._append(HOLD, case_ref, "", -amount, digest)
        return True

    def settle(self, case_ref: str, stage: str, amount: int, digest: str) -> bool:
        """Charge one stage once; never more than what is still held for the case. False when the digest was seen."""
        if digest in self._seen:
            return False
        if amount < 0 or amount > self._open.get(case_ref, 0):
            raise ValueError("a settle is between zero and what the case still holds")
        self._open[case_ref] -= amount
        self._settled += amount
        self._append(SETTLE, case_ref, stage, -amount, digest)
        return True

    def release(self, case_ref: str, held_amount: int, digest: str) -> bool:
        """Return the hold of a finished child run (positive row of the original hold amount). False when the digest was seen."""
        if digest in self._seen:
            return False
        self._open.pop(case_ref, None)
        self._append(RELEASE, case_ref, "", held_amount, digest)
        return True

    def to_dicts(self) -> List[Dict[str, Any]]:
        return [row.to_dict() for row in self.rows]
