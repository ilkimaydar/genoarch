"""Seal register and advisory table (SX2-06 register part, SX2-08): the only thing that separates an issued record from a recomputed forgery.

SX2 section 3: ``GET /v1/seals/{record_hash}``, hash only, signed-in account, 60 lookups an hour (the spec's own pick). The route is not built; this module
is the in-memory model behind it. A lookup returns the issue date and an operator-written, dated advisory token and nothing else (no case metadata, no
run id). An advisory is ``{status, text_token, dated}``; the spec lists the three fields without the allowed status values, so each is a plain token
(letters, digits, ``_.:-``, at most 64) and the status vocabulary is the operator's (UNVERIFIED). A lookup over the limit raises ``LookupLimitReached``;
the spec gives no code or text for it, so none is invented here.

The register head is a hash chain over the registrations in order, a stand-in for "the register head joins SF2's daily anchor" (SX2 section 4, F6c step
1); how SF2 anchors is not known here (UNVERIFIED).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, List, Optional

from .audit import TOKEN, AuditEvent, make_event
from .canon import HEX64, digest
from .decisions import SEAL_LOOKUPS_PER_HOUR

GENESIS = "0" * 64
WINDOW_SECONDS = 3600


class RegisterError(ValueError):
    """A register call with a malformed argument."""


class RegisterUnreachable(Exception):
    """Raised by a register client that cannot reach the register; a verifier then reports that the issuer was not checked (SX2 section 7)."""


class LookupLimitReached(Exception):
    """The account used its lookups for this hour. ``retry_after_s`` is the wait until the oldest counted lookup leaves the window."""

    def __init__(self, limit: int, retry_after_s: int) -> None:
        super().__init__(f"{limit} lookups an hour")
        self.limit = limit
        self.retry_after_s = retry_after_s


@dataclass(frozen=True)
class Advisory:
    """An operator-written, dated advisory about a record: tokens only, no free text."""

    status: str
    text_token: str
    dated: str

    def to_dict(self) -> Dict[str, str]:
        return {"status": self.status, "text_token": self.text_token, "dated": self.dated}


@dataclass(frozen=True)
class RegisterEntry:
    """What a lookup returns: the record hash, the day it was issued and any advisory."""

    record_hash: str
    issued_on: str
    advisory: Optional[Advisory] = None

    def to_dict(self) -> Dict[str, Any]:
        return {"record_hash": self.record_hash, "issued_on": self.issued_on, "advisory": self.advisory.to_dict() if self.advisory else None}


def _day(value: str, name: str) -> str:
    try:
        if not isinstance(value, str) or len(value) != 10:
            raise ValueError
        date.fromisoformat(value)
    except ValueError:
        raise RegisterError(f"{name} must be a calendar date written YYYY-MM-DD") from None
    return value


class SealRegister:
    """In-memory register of issued record hashes with advisories and a per-account lookup limit."""

    def __init__(self, *, lookups_per_hour: int = SEAL_LOOKUPS_PER_HOUR) -> None:
        if isinstance(lookups_per_hour, bool) or not isinstance(lookups_per_hour, int) or lookups_per_hour < 1:
            raise ValueError("lookups_per_hour is a positive integer")
        self.limit = lookups_per_hour
        self._issued: Dict[str, str] = {}
        self._advisory: Dict[str, Advisory] = {}
        self._chain: List[str] = [GENESIS]
        self._lookups: Dict[str, List[int]] = {}

    def register(self, record_hash: str, issued_on: str) -> bool:
        """Register a sealed record's hash with its issue day. The first registration wins; a repeat changes nothing and returns False."""
        if not isinstance(record_hash, str) or not HEX64.fullmatch(record_hash):
            raise RegisterError("record_hash must be 64 lower-case hex characters")
        issued_on = _day(issued_on, "issued_on")
        if record_hash in self._issued:
            return False
        self._issued[record_hash] = issued_on
        self._chain.append(digest({"prev": self._chain[-1], "record_hash": record_hash, "issued_on": issued_on}))
        return True

    def publish_advisory(self, record_hash: str, status: str, text_token: str, dated: str) -> AuditEvent:
        """Operator entry (SX2-08): attach a dated advisory to an issued record, replacing an older one. Returns the ``advisory.publish`` audit event."""
        if record_hash not in self._issued:
            raise RegisterError("only an issued record can carry an advisory")
        for name, value in (("status", status), ("text_token", text_token)):
            if not isinstance(value, str) or not TOKEN.fullmatch(value):
                raise RegisterError(f"{name} must be a plain token")
        self._advisory[record_hash] = Advisory(status, text_token, _day(dated, "dated"))
        return make_event("advisory.publish", "allowed", token=text_token)

    def lookup(self, record_hash: str, account: str, now_s: int) -> Optional[RegisterEntry]:
        """The entry for ``record_hash`` or None when the platform never issued it. Counts one lookup for ``account``; raises LookupLimitReached over the limit.

        ``now_s`` is a whole number of seconds supplied by the caller (this module reads no clock). A refused lookup is not counted.
        """
        if not isinstance(account, str) or not account:
            raise RegisterError("a lookup needs a signed-in account")
        recent = [t for t in self._lookups.get(account, []) if now_s - t < WINDOW_SECONDS]
        if len(recent) >= self.limit:
            raise LookupLimitReached(self.limit, WINDOW_SECONDS - (now_s - min(recent)))
        recent.append(now_s)
        self._lookups[account] = recent
        issued = self._issued.get(record_hash)
        if issued is None:
            return None
        return RegisterEntry(record_hash, issued, self._advisory.get(record_hash))

    def head(self) -> str:
        """The hash-chain head over all registrations so far (GENESIS when empty)."""
        return self._chain[-1]

    def __len__(self) -> int:
        return len(self._issued)
