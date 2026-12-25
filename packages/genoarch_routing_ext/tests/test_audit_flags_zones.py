"""VER22-035: `audit_flags` over stored rows that mix timestamps with and without a zone. A time with no zone is read as UTC (as `gov_export_decision` does)."""

from __future__ import annotations

from datetime import date, datetime, timezone

from genoarch_routing_ext import AttestationStore
from genoarch_routing_ext.attestation_store import audit_flags

from ._helpers import INVESTIGATOR, WORDING

ACCOUNT = "usr_synth00001"


def deposit_row(attested_at: str, account: str = ACCOUNT) -> dict:
    return {"kind": "attestation", "scope": "repository_deposit", "attested_by": account, "attested_at": attested_at}


def test_rows_with_and_without_a_zone_do_not_stop_the_review_flag():
    rows = [deposit_row("2026-12-23T10:00:00"), deposit_row("2026-12-23T11:00:00+00:00"), deposit_row("2026-12-23T12:00:00+00:00")]
    assert audit_flags(rows) == [ACCOUNT]
    assert audit_flags(list(reversed(rows))) == [ACCOUNT]


def test_a_time_without_a_zone_is_read_as_utc_at_the_edge_of_the_window():
    middle = deposit_row("2026-12-23T08:00:00+00:00")
    exactly_a_day = [deposit_row("2026-12-23T00:30:00"), middle, deposit_row("2026-12-24T00:30:00+00:00")]
    assert audit_flags(exactly_a_day) == []  # 24 hours apart is not inside a 24-hour window
    one_minute_less = [deposit_row("2026-12-23T00:30:00"), middle, deposit_row("2026-12-24T00:29:00+00:00")]
    assert audit_flags(one_minute_less) == [ACCOUNT]


def test_an_offset_other_than_utc_is_converted_before_the_comparison():
    rows = [deposit_row("2026-12-23T19:00:00-05:00"), deposit_row("2026-12-24T00:30:00+00:00"), deposit_row("2026-12-24T01:00:00+00:00")]
    assert audit_flags(rows) == [ACCOUNT]  # the first row is 00:00 UTC on 24 December, so all three lie within half an hour


def test_a_store_written_with_and_without_a_zone_gives_the_flag():
    store = AttestationStore()
    for hour, zone in ((6, None), (7, timezone.utc), (8, timezone.utc)):
        result = store.write(
            INVESTIGATOR,
            scope="repository_deposit",
            consent_basis="explicit_consent",
            jurisdiction="US",
            ethics_ref="SYN-ETHICS-001",
            attested_at=datetime(2026, 12, 1, hour, 0, 0, tzinfo=zone),
            expires_at=date(2027, 6, 30),
            wording_text=WORDING,
        )
        assert result["accepted"] is True
    assert audit_flags(store.rows()) == [INVESTIGATOR.account_id]
