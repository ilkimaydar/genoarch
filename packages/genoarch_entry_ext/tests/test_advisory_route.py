"""SX2-08 / SX2-D1: the seal-lookup route and the operator entry."""

from genoarch_entry.consent import Actor
from genoarch_entry_ext import advisory_route as R
from genoarch_entry_ext.registry import UnifiedAuditLog
from genoarch_replay import SealRegister

from ._data import AT

H1, H2 = "a" * 64, "b" * 64
OPERATOR = Actor(type="human_session", aal=2, caps=("operator",))


def reg(**kw):
    register = SealRegister(**kw)
    register.register(H1, "2026-12-01")
    return register


def test_an_issued_hash_answers_200_with_the_date_and_no_hash_back():
    out = R.seal_lookup_route(reg(), H1, "acct_1", 1000)
    assert out["http"] == 200 and out["body"] == {"issued_on": "2026-12-01", "advisory": None} and out["labels"] == ["DEFAULT_ASSUMED SX2-D1(b)"]


def test_an_unissued_hash_is_404_and_a_bad_request_never_touches_the_limiter():
    register = reg(lookups_per_hour=1)
    assert R.seal_lookup_route(register, "xyz", "acct_1", 1)["http"] == 400
    assert R.seal_lookup_route(register, H1, "", 1)["http"] == 401
    assert R.seal_lookup_route(register, H2, "acct_1", 1)["body"] == {"code": "NOT_ISSUED"}  # this one used the single lookup of the hour


def test_the_limit_is_429_with_the_retry_delay_and_another_limit_changes_the_answer():
    register = reg(lookups_per_hour=2)
    codes = [R.seal_lookup_route(register, H1, "acct_1", 100 + i)["http"] for i in range(3)]
    assert codes == [200, 200, 429]
    refused = R.seal_lookup_route(register, H1, "acct_1", 103)
    assert refused["body"]["code"] == "LOOKUP_LIMIT" and refused["body"]["limit"] == 2 and refused["body"]["retry_after_s"] == 3600 - 3
    assert R.seal_lookup_route(register, H1, "acct_1", 100 + 3600)["http"] == 200  # the window moved on
    assert R.seal_lookup_route(reg(lookups_per_hour=5), H1, "acct_2", 1)["http"] == 200


def test_an_unreachable_register_says_the_issuer_was_not_checked():
    class Down(SealRegister):
        def lookup(self, record_hash, account, now_s):
            from genoarch_replay.register import RegisterUnreachable

            raise RegisterUnreachable()

    out = R.seal_lookup_route(Down(), H1, "acct_1", 1)
    assert out["http"] == 503 and out["body"] == {"code": "ISSUER_NOT_CHECKED"}


def test_only_an_operator_in_a_human_session_publishes_and_the_answer_then_carries_the_advisory_token():
    register, log = reg(), UnifiedAuditLog()
    for actor, code in (
        (Actor(type="service", aal=2, caps=("operator",)), "needs_human_session"),
        (Actor(type="human_session", aal=1, caps=("operator",)), "needs_operator"),
        (Actor(type="human_session", aal=2, caps=()), "needs_operator"),
    ):
        assert R.publish_advisory(register, log, actor, H1, "withdrawn", "adv_synth_01", "2026-12-20", at=AT)["code"] == code
    assert log.rows == ()
    done = R.publish_advisory(register, log, OPERATOR, H1, "withdrawn", "adv_synth_01", "2026-12-20", at=AT)
    assert (
        done["ok"]
        and len(log.rows) == 1
        and log.rows[0]["action"] == "advisory.publish"
        and log.rows[0]["detail"] == {"token": "adv_synth_01"}
        and log.verify() == []
    )
    body = R.seal_lookup_route(register, H1, "acct_1", 1)["body"]
    assert body["advisory"] == {"status": "withdrawn", "text_token": "adv_synth_01", "dated": "2026-12-20"}


def test_an_unissued_record_or_a_bad_token_is_refused_and_writes_no_row():
    register, log = reg(), UnifiedAuditLog()
    assert R.publish_advisory(register, log, OPERATOR, H2, "withdrawn", "adv_1", "2026-12-20", at=AT)["code"] == "ADVISORY_REFUSED"
    assert R.publish_advisory(register, log, OPERATOR, H1, "with drawn", "adv_1", "2026-12-20", at=AT)["code"] == "ADVISORY_REFUSED"
    assert log.rows == ()
