"""VER21-017: a plan counts as signed only when the sign-off is a record of the plan ledger, with a role token and a day.

Before, `plan_status(plan, ledger, signoff)` returned SIGNED for any `Signoff` object a caller built and passed in, and nothing was recorded. Now the status
reads the ledger alone: the sign-off is a hashed, ordered record (kind `plan_signed`), and the third argument is gone. The `Signoff` form is still built outside
this package. All cases are synthetic.
"""

from __future__ import annotations

import pytest
from genoarch_reconcile_ext import gateplan

PLAN = gateplan.default_plan()
DIGEST = gateplan.plan_digest(PLAN)
DAY = "2026-12-25"


def _signoff(digest: str = DIGEST, role: str = "owner") -> gateplan.Signoff:
    return gateplan.Signoff(plan_digest=digest, role=role, person_attested=True)


def _sealed() -> gateplan.PlanLedger:
    return gateplan.PlanLedger().seal(PLAN)


def test_a_signoff_object_that_is_only_passed_in_signs_nothing():
    sealed = _sealed()
    assert gateplan.plan_status(PLAN, sealed) == "SEALED_UNSIGNED"
    with pytest.raises(TypeError):
        gateplan.plan_status(PLAN, sealed, _signoff())  # type: ignore[call-arg]


def test_a_recorded_signoff_gives_signed_and_the_record_holds_role_day_and_the_chain():
    sealed = _sealed()
    signed = sealed.record_signoff(_signoff(role="lab_lead"), DAY)
    record = signed.records[-1]
    assert (record.seq, record.kind, record.subject, record.subject_digest, record.day) == (2, "plan_signed", "lab_lead", DIGEST, DAY)
    assert record.prev_digest == sealed.records[-1].record_digest
    assert signed.problems() == [] and gateplan.plan_status(PLAN, signed) == "SIGNED"
    assert sealed.records[-1].kind == "plan_sealed" and len(sealed.records) == 1  # append-only: the sealed ledger is unchanged


def test_a_signoff_for_another_digest_is_recorded_and_reported_as_a_mismatch():
    mismatched = _sealed().record_signoff(_signoff(digest="0" * 64), DAY)
    assert mismatched.problems() == []
    assert gateplan.plan_status(PLAN, mismatched) == "SIGNOFF_DIGEST_MISMATCH"


def test_the_latest_signoff_decides_and_a_later_mismatch_fails_closed():
    right, wrong = _signoff(), _signoff(digest="0" * 64)
    assert gateplan.plan_status(PLAN, _sealed().record_signoff(wrong, DAY).record_signoff(right, DAY)) == "SIGNED"
    assert gateplan.plan_status(PLAN, _sealed().record_signoff(right, DAY).record_signoff(wrong, DAY)) == "SIGNOFF_DIGEST_MISMATCH"


def test_no_signoff_can_be_recorded_before_a_plan_is_sealed():
    with pytest.raises(gateplan.PlanError):
        gateplan.PlanLedger().record_signoff(_signoff(), DAY)
    first = gateplan._record(1, "plan_signed", "owner", DIGEST, gateplan.GENESIS, DAY)  # built by hand: the chain is intact, the order is not
    assert any("no plan is sealed" in p for p in gateplan.PlanLedger(records=(first,)).problems())
    sealed_after = gateplan._record(2, "plan_sealed", DIGEST, DIGEST, first.record_digest)
    ledger = gateplan.PlanLedger(records=(first, sealed_after))
    assert any("before the plan" in p for p in ledger.problems()) and gateplan.plan_status(PLAN, ledger) == "LEDGER_PROBLEM"


ARABIC_INDIC = "\u0662\u0660\u0662\u0666-\u0661\u0662-\u0662\u0665"  # a date written with digits of another script
FULLWIDTH = "\uff12\uff10\uff12\uff16-\uff11\uff12-\uff12\uff15"


@pytest.mark.parametrize(
    "day", ["", "yesterday", "2026-1-5", "2026-13-01", "2026-02-30", "2026-12-25T10:00", " 2026-12-25", "2026-12-25\n", ARABIC_INDIC, FULLWIDTH]
)
def test_the_day_must_be_a_calendar_date_and_the_refusal_does_not_repeat_it(day):
    with pytest.raises(gateplan.PlanError) as caught:
        _sealed().record_signoff(_signoff(), day)
    assert "YYYY-MM-DD" in str(caught.value) and (day.strip() == "" or day not in str(caught.value))


def test_an_edited_signoff_record_is_detected():
    signed = _sealed().record_signoff(_signoff(), DAY)
    for change in ({"subject": "someone_else"}, {"day": "2020-01-01"}, {"subject_digest": "1" * 64}):
        forged = gateplan.PlanLedger(records=(signed.records[0], signed.records[1].model_copy(update=change)))
        assert any("record digest" in p for p in forged.problems()), change
        assert gateplan.plan_status(PLAN, forged) == "LEDGER_PROBLEM"


def test_a_day_belongs_on_a_signoff_and_on_nothing_else():
    sealed_with_day = gateplan._record(1, "plan_sealed", DIGEST, DIGEST, gateplan.GENESIS, DAY)
    assert any("a day belongs on a sign-off" in p for p in gateplan.PlanLedger(records=(sealed_with_day,)).problems())
    signed_no_day = gateplan._record(2, "plan_signed", "owner", DIGEST, _sealed().records[0].record_digest)
    assert any("a day belongs on a sign-off" in p for p in gateplan.PlanLedger(records=(_sealed().records[0], signed_no_day)).problems())
    bad_day = gateplan._record(2, "plan_signed", "owner", DIGEST, _sealed().records[0].record_digest, "2026-13-45")
    ledger = gateplan.PlanLedger(records=(_sealed().records[0], bad_day))
    assert any("not a calendar date" in p for p in ledger.problems()) and gateplan.plan_status(PLAN, ledger) == "LEDGER_PROBLEM"


def test_the_digest_of_a_record_without_a_day_is_what_it_was_before_the_sign_off_existed():
    from genoarch_reconcile_ext._base import digest

    sealed = _sealed().records[0]
    body = {"seq": 1, "kind": "plan_sealed", "subject": DIGEST, "subject_digest": DIGEST, "prev_digest": gateplan.GENESIS}
    assert getattr(sealed, "day", None) is None and sealed.record_digest == digest(body)
