"""Shared builders for the SX3 tests: an in-memory ledger with invented hypotheses, and a fixed clock."""

from datetime import datetime, timezone

from genoarch_casebook import Ledger, Pin

DOSSIER = "sha256:" + "ab" * 32


def clock():
    """A fixed clock (2026-12-25 UTC); nothing here reads the machine's time."""
    return datetime(2026, 12, 25, tzinfo=timezone.utc)


def new_ledger() -> Ledger:
    """An empty ledger that checks no dossier store (a replay without the store)."""
    return Ledger(None, ledger_pin=Pin(resource_id="synthetic_ledger", release_id="r0", released_at="2026-12-25", date_quality="observed"))


def parts(n: int) -> dict:
    """Five invented public key fields."""
    return {"stage": "S11", "subject": f"SYNGENE_{n}", "predicate": "retrieval:candidate", "object": f"SYN-COMPOUND-{n:02d}", "source": "synthetic_registry"}


def add_hypothesis(ledger: Ledger, n: int, case_ref: str) -> dict:
    """Record invented hypothesis number `n` for `case_ref`."""
    result = ledger.record_hypothesis(
        entry_id=f"h{n}", case_ref=case_ref, dossier_sha256=DOSSIER, key_parts=parts(n), asof="2025-06-01", tier="T2", recorded_at="2025-06-02"
    )
    assert result.entry is not None
    return result.entry
