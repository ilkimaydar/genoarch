"""The time on an inbox message and on a draft-log line must be a real UTC time, as it already must be on a panel row and a match row.

Finding VER24-IMP81-007. Before the fix `Inbox.post` and `prepare_mailto` stored markup or a line break as the time.
"""

import pytest
from genoarch_collab_training_ext import DraftLog, DraftLogEntry, Inbox, InboxMessage, prepare_mailto

from ._helpers import T, canary_address

HOLDERS = {"acct_owner"}
BAD_TIMES = ["<b>x</b>", "2026-12-25T09:00:00Z\n", "2026-12-25T09:00:00Z\nsecond line", "2026-12-25", "2026-12-25T09:00:00+00:00", "", "not a time", 5, None]
GOOD_TIMES = [T, "2026-12-25T09:00:00.5Z", "2026-01-31T23:59:59Z"]


@pytest.mark.parametrize("bad", BAD_TIMES)
def test_a_message_with_a_time_that_is_not_a_utc_time_is_refused_and_not_stored(bad):
    inbox = Inbox()
    out = inbox.post("nudge", recipient="acct_owner", ref="ref_case_1", at=bad, holders=HOLDERS)  # type: ignore[arg-type]
    assert (out.ok, out.code) == (False, "BAD_MESSAGE")
    assert inbox.for_recipient("acct_owner") == ()
    assert "time" in out.message and "<b>" not in out.message and "second line" not in out.message


@pytest.mark.parametrize("bad", BAD_TIMES)
def test_a_draft_with_a_time_that_is_not_a_utc_time_is_refused_and_not_logged(bad):
    log = DraftLog()
    out = prepare_mailto("nudge", to=canary_address(), ref="ref_case_1", at=bad, log=log)  # type: ignore[arg-type]
    assert (out.ok, out.code) == (False, "BAD_MESSAGE")
    assert log.entries() == () and out.record is None


@pytest.mark.parametrize("good", GOOD_TIMES)
def test_a_real_utc_time_is_still_accepted(good):
    inbox = Inbox()
    out = inbox.post("nudge", recipient="acct_owner", ref="ref_case_1", at=good, holders=HOLDERS)
    assert out.ok and out.record.at == good
    log = DraftLog()
    assert prepare_mailto("invitation", to=canary_address(), ref="ref_case_1", at=good, log=log).ok
    assert [e.at for e in log.entries()] == [good]


def test_the_two_models_refuse_the_time_themselves():
    with pytest.raises(ValueError):
        InboxMessage(message_id="msg_0001", recipient="acct_owner", kind="nudge", ref="ref_1", at="<b>x</b>", body="b")
    with pytest.raises(ValueError):
        DraftLogEntry(draft_id="draft_0001", kind="nudge", ref="ref_1", at="line one\nline two")
