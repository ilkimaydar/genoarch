"""Credit ledger for one run: reserve, then settle or refund, against a ceiling (SF6 sections 2, 5; A10 section 7.1; SL06 4.6).

Credits are integers. ``reserve`` refuses a hold that would pass the ceiling (SF6 AT-6: a run over its ceiling is refused at dispatch).
A hold can be settled once for at most its amount (the hold is a hard cap on the charge) or refunded once in full (failures, denials and
platform-side stops charge 0). The entries list is append-only and carries no wall-clock time, so it is byte-stable.

This is the per-run reservation book that F6 needs. SL06 owns the account-level ledger, caps and tiers; nothing here touches them.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .errors import HoldClosed, InsufficientCredits, LedgerError, UnknownHold


@dataclass
class _Hold:
    hold_id: str
    stage: str
    amount: int
    state: str = "open"  # open | settled | refunded
    used: int = 0


def _credits(name: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise LedgerError(f"{name} must be a non-negative integer number of credits")
    return value


class CreditLedger:
    """Reserve-then-settle book with a hard ceiling."""

    def __init__(self, ceiling: int) -> None:
        self.ceiling = _credits("ceiling", ceiling)
        self._holds: dict[str, _Hold] = {}
        self._entries: list[dict[str, Any]] = []
        self._spent = 0
        self._refunded = 0

    @property
    def spent(self) -> int:
        """Credits settled so far."""
        return self._spent

    @property
    def held(self) -> int:
        """Credits in open holds."""
        return sum(h.amount for h in self._holds.values() if h.state == "open")

    @property
    def available(self) -> int:
        """Credits that a new hold could still take."""
        return self.ceiling - self._spent - self.held

    @property
    def refunded(self) -> int:
        """Credits returned by full refunds (the unused part of a settled hold is released, not counted here)."""
        return self._refunded

    def _log(self, op: str, hold: _Hold, **extra: Any) -> None:
        entry: dict[str, Any] = {"seq": len(self._entries) + 1, "op": op, "hold": hold.hold_id, "stage": hold.stage, "amount": hold.amount}
        entry.update(extra)
        entry["spent_after"] = self._spent
        entry["held_after"] = self.held
        self._entries.append(entry)

    def reserve(self, stage: str, amount: int) -> str:
        """Open a hold of ``amount`` credits and return its id; raise InsufficientCredits if the ceiling would be passed."""
        amount = _credits("amount", amount)
        if amount > self.available:
            raise InsufficientCredits(amount, self._spent, self.held, self.ceiling)
        hold = _Hold(f"h{len(self._holds) + 1}", stage, amount)
        self._holds[hold.hold_id] = hold
        self._log("reserve", hold)
        return hold.hold_id

    def _open_hold(self, hold_id: str) -> _Hold:
        hold = self._holds.get(hold_id)
        if hold is None:
            raise UnknownHold(f"no hold {hold_id!r} in this ledger")
        if hold.state != "open":
            raise HoldClosed(f"hold {hold_id} is already {hold.state}")
        return hold

    def settle(self, hold_id: str, used: int) -> None:
        """Charge ``used`` credits against the hold (0 to ``amount``) and release the rest."""
        hold = self._open_hold(hold_id)
        used = _credits("used", used)
        if used > hold.amount:
            raise LedgerError(f"cannot settle {used} credits against a hold of {hold.amount}")
        hold.state, hold.used = "settled", used
        self._spent += used
        self._log("settle", hold, used=used, released=hold.amount - used)

    def refund(self, hold_id: str, reason: str) -> None:
        """Return the whole hold; ``reason`` is a short code such as ``infrastructure``."""
        hold = self._open_hold(hold_id)
        hold.state = "refunded"
        self._refunded += hold.amount
        self._log("refund", hold, reason=reason)

    def open_holds(self) -> list[str]:
        """Ids of holds that are neither settled nor refunded (empty when a run has ended cleanly)."""
        return sorted(h.hold_id for h in self._holds.values() if h.state == "open")

    def snapshot(self) -> dict[str, Any]:
        """Plain-data view for the run record."""
        return {"ceiling": self.ceiling, "spent": self._spent, "held": self.held, "available": self.available, "refunded": self._refunded,
                "entries": [dict(e) for e in self._entries]}
