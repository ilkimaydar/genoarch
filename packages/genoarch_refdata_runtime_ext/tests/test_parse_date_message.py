"""VER20-07: a date that cannot be read is refused with a fixed message; the exception never repeats the text it was given."""

import pytest
from genoarch_refdata_runtime_ext._common import parse_date

CANARY = "CANARYQZ7"


@pytest.mark.parametrize("text", ["take 5 mg daily " + CANARY, CANARY, "2026-13-45 " + CANARY, "20261225" + CANARY, "", "2026-02-30"])
def test_a_text_that_is_not_a_calendar_date_is_refused_without_being_repeated(text):
    with pytest.raises(ValueError) as caught:
        parse_date(text)
    message = str(caught.value)
    assert CANARY not in message and (text == "" or text not in message)
    assert message == "not a calendar date written YYYY-MM-DD"


def test_a_date_is_still_read():
    assert parse_date("2026-12-25").isoformat() == "2026-12-25"
