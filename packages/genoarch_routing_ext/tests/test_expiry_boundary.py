"""VER22-004: an expiry on the day of the attestation is refused and the next day is accepted (the boundary of `expires_at > attested_at`)."""

from __future__ import annotations

from datetime import timedelta

from genoarch_routing_ext import AttestationStore

from ._helpers import INVESTIGATOR, NOW
from .test_attestation_store import kwargs


def test_an_expiry_on_the_day_of_the_attestation_is_refused_and_one_day_later_is_accepted():
    store = AttestationStore()
    day = NOW.date()
    same = store.write(INVESTIGATOR, **kwargs(expires_at=day))
    assert same["accepted"] is False and same["refusal"] == "expiry_not_after_attestation" and store.rows() == []
    before = store.write(INVESTIGATOR, **kwargs(expires_at=day - timedelta(days=1)))
    assert before["refusal"] == "expiry_not_after_attestation" and store.rows() == []
    after = store.write(INVESTIGATOR, **kwargs(expires_at=day + timedelta(days=1)))
    assert after["accepted"] is True and len(store.rows()) == 1
