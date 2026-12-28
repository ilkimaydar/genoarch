"""VER15-27: `render` and `floor_text` raise errors whose text is fixed; they do not repeat the unknown code or the string they were given.

The error types stay as they were (KeyError for an unknown code, ValueError for a value that is not a number), so a caller that catches them still works.
The marker is a SYNTHETIC stand-in for a value a caller typed.
"""
from fractions import Fraction

import pytest
from genoarch_runpolicy import floor_text, render

MARKER = "STANDIN-CODE-0001"


def test_render_with_an_unknown_code_raises_a_key_error_that_does_not_repeat_the_code():
    with pytest.raises(KeyError) as caught:
        render(MARKER)
    assert MARKER not in str(caught.value) and MARKER not in repr(caught.value)


@pytest.mark.parametrize("code", [None, 5, ["a"], ("a",), b"x"])
def test_render_with_a_code_that_is_not_text_is_the_same_key_error(code):
    with pytest.raises(KeyError):
        render(code)


def test_render_with_a_known_code_still_fills_its_slots():
    assert render("TRIED_MANY", n=3) == "3 settings tried on this case version."


def test_floor_text_with_a_string_that_is_not_a_number_raises_a_value_error_that_does_not_repeat_it():
    with pytest.raises(ValueError) as caught:
        floor_text(MARKER)
    assert MARKER not in str(caught.value) and MARKER not in repr(caught.value)
    with pytest.raises(ValueError):
        floor_text(None)


def test_floor_text_still_prints_a_fraction_and_a_numeric_string_as_before():
    assert floor_text(Fraction(1, 13)) == "0.077" and floor_text(Fraction(1, 41)) == "0.024" and floor_text("0.5") == "0.500"
