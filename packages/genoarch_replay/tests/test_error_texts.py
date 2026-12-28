"""VER15-28: `make_event` and `render` raise errors whose text is fixed; they name the registry and never print the value they were given.

`make_event` used to print the whole action object (a dict was printed in full) and an unregistered detail key; `render` repeated an unknown code. The error
types and the words the earlier tests match (`unregistered action`, `outcome`) stay. The marker is a SYNTHETIC stand-in for a value a caller typed.
"""
import pytest
from genoarch_replay import AuditRejected, make_event, render

MARKER = "STANDIN-ACTION-0001"


@pytest.mark.parametrize("action", [MARKER, {"k": MARKER}, [MARKER], (MARKER,), None, 5])
def test_an_unregistered_action_is_refused_without_printing_it(action):
    with pytest.raises(AuditRejected, match="unregistered action") as caught:
        make_event(action, "allowed")
    assert MARKER not in str(caught.value) and MARKER not in repr(caught.value)


def test_an_unregistered_outcome_an_unregistered_key_and_a_bad_value_are_refused_without_printing_them():
    with pytest.raises(AuditRejected, match="outcome") as caught:
        make_event("cohort.create", MARKER)
    assert MARKER not in str(caught.value)
    with pytest.raises(AuditRejected) as caught:
        make_event("cohort.create", "denied", **{MARKER: "x"})
    assert MARKER not in str(caught.value)
    with pytest.raises(AuditRejected) as caught:
        make_event("cohort.create", "denied", code=MARKER + " two words")
    assert MARKER not in str(caught.value)


def test_a_valid_event_is_still_built():
    event = make_event("cohort.create", "denied", code="COHORT_CASE_NOT_ALLOWED")
    assert event.action == "cohort.create" and event.detail == {"code": "COHORT_CASE_NOT_ALLOWED"}


@pytest.mark.parametrize("code", [MARKER, None, 5, ["a"]])
def test_render_with_an_unknown_code_raises_a_key_error_that_does_not_repeat_the_code(code):
    with pytest.raises(KeyError) as caught:
        render(code)
    assert MARKER not in str(caught.value) and MARKER not in repr(caught.value)
