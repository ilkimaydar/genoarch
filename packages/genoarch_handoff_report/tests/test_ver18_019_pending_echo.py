"""VER18-019: `decision` repeats the caller's id in the refusal only when it is an open row.

The README promises a fixed message that never repeats the input. `PendingDecision` is a subclass of `HandoffRefusal` that names the open row, which is the
point of the class; for an id that is not an open row nothing is repeated, and the attribute `row_id` is None. The one other raise (the report model choice,
row IF02-067) passes a constant and is covered by its own test.
"""

from __future__ import annotations

import pytest
from genoarch_handoff_report.pending import BY_ROW, PendingDecision, decision

CANARY = "CANARYNAME_Zq7"


def raised(call):
    with pytest.raises(PendingDecision) as caught:
        call()
    return caught.value


@pytest.mark.parametrize("chosen", [None, {}, {CANARY: "x"}], ids=["none", "empty", "recorded-but-not-open"])
def test_an_id_that_is_not_an_open_row_is_not_repeated(chosen):
    error = raised(lambda: decision(CANARY, chosen))
    assert CANARY not in str(error) and CANARY not in repr(error.args)
    assert error.code == "HR-PENDING" and error.row_id is None and error.detail_code is None and error.rows


def test_an_open_row_is_named_in_the_message_and_the_attribute():
    row_id = next(iter(BY_ROW))
    error = raised(lambda: decision(row_id))
    assert error.row_id == row_id and error.detail_code == row_id and f"[{row_id}]" in str(error)


def test_a_recorded_choice_for_an_open_row_is_returned():
    row_id = next(iter(BY_ROW))
    assert decision(row_id, {row_id: "carry_none"}) == "carry_none"
