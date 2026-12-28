"""An empty page is a failed reading gate, not a page with grade 0.0 that passes (VER15-32)."""

import pytest
from genoarch_casebook import reading_gate, render_limits_view
from genoarch_casebook.worked_example import load_17f


@pytest.mark.parametrize("text", ["", " ", "\n\t \n"], ids=["empty", "space", "whitespace"])
def test_an_empty_or_blank_page_fails_the_gate_and_names_the_page(text):
    gate = reading_gate(text, load_17f().cards)
    assert gate["passed"] is False and gate["failing"] == ["page"] and gate["page_grade"] == 0.0


def test_an_empty_page_fails_even_with_no_cards():
    assert reading_gate("", [])["passed"] is False


def test_the_built_example_page_still_passes_the_gate():
    inp = load_17f()
    page = render_limits_view(inp)["view"]["text"]
    assert page.strip() and reading_gate(page, inp.cards) == {"passed": True, "page_grade": reading_gate(page, inp.cards)["page_grade"], "failing": []}
