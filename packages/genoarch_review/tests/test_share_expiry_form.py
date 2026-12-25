"""A malformed expiry gives a coded refusal, not an exception (VER15-37): offsets, a date alone, empty and free text all return an Outcome."""

import pytest
from genoarch_review import AuditChain, ShareRegistry

from .test_shares import CANARY, NOW, build, grant


@pytest.mark.parametrize(
    "expiry",
    ["2027-01-10T09:30:00+00:00", "2027-01-10", "", CANARY, "2027-13-45T99:99:99Z", "2027-01-10 09:30:00"],
    ids=["offset", "date-only", "empty", "free-text", "impossible-date", "space-separated"],
)
def test_a_malformed_expiry_is_refused_with_a_code_and_nothing_is_stored(expiry):
    store, version, audit, registry = build()
    out = grant(registry, version, expires_at=expiry)
    assert out.ok is False and out.code == "EXPIRY_OUT_OF_RANGE" and out.record is None
    assert CANARY not in out.message and "UTC" in out.message
    assert registry.grants_for(version.case_id) == () and list(audit.rows) == []


def test_a_malformed_expiry_on_a_link_grant_is_refused_the_same_way():
    audit = AuditChain()
    store, version, audit, registry = build(registry=ShareRegistry(audit=audit, link_sharing=True))
    out = grant(registry, version, expires_at="soon", token="TOKEN-" + "A" * 12)
    assert out.ok is False and out.code == "EXPIRY_OUT_OF_RANGE" and "soon" not in out.message


def test_a_well_formed_expiry_is_still_accepted():
    store, version, audit, registry = build()
    assert grant(registry, version).ok is True and NOW < "2027"
