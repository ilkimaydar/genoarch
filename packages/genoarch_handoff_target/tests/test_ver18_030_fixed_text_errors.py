"""VER18-030: the two programming-error paths of the package raise a KeyError of fixed text that never repeats the argument.

A refusal never repeats caller-typed text (README); the KeyError of an unknown refusal code or an unknown stage is not a refusal, but it travels the same way
to a log, so it keeps the same rule. The chained traceback is checked too, because a `raise ... from` of the raw lookup error would print the argument.
"""

from __future__ import annotations

import traceback
from datetime import date

import pytest
from genoarch_handoff_target.errors import refuse
from genoarch_handoff_target.vocab import asof_value

CANARY = "CANARYNAME_Zq7"


def shown(error: BaseException) -> str:
    return str(error) + repr(error.args) + "".join(traceback.format_exception(error))


def test_an_unknown_refusal_code_raises_a_key_error_that_does_not_repeat_the_code():
    with pytest.raises(KeyError) as caught:
        refuse(CANARY, "a detail")
    assert CANARY not in shown(caught.value)


def test_an_unknown_stage_raises_a_key_error_that_does_not_repeat_the_stage():
    with pytest.raises(KeyError) as caught:
        asof_value(CANARY, date(2026, 12, 25))
    assert CANARY not in shown(caught.value)


def test_a_known_code_and_a_known_stage_still_work():
    assert refuse("HO_BAD_SHAPE", "a detail").refusal.code == "HO_BAD_SHAPE"
    assert asof_value("S09", date(2026, 12, 25))[0]
