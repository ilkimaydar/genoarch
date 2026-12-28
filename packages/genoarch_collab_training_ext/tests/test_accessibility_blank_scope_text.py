"""VER27-014: a blank scope keeps the sentence it had before VER24-IMP81-004; only a value that is not text gets the new sentence 'as text'.

The finding VER24-IMP81-004 names the wrong types, one-line printable text and the conformance words. It does not name the blank scope, so the refusal that a
blank scope always got stays word for word. A blank tool name was skipped before and is refused now (a named effect of the finding), with the same short form.
"""

import pytest
from genoarch_collab_training_ext import accessibility_claim

TOOLS = ["axe-core 4.10"]


def claim(**over):
    return accessibility_claim(**{"date": "2026-12-25", "tools": TOOLS, "scope": "the static pages", **over})


@pytest.mark.parametrize("scope", ["", " ", "   \t "])
def test_a_blank_scope_says_what_it_said_before(scope):
    with pytest.raises(ValueError, match=r"^an accessibility claim states its scope$"):
        claim(scope=scope)


@pytest.mark.parametrize("scope", [None, 5, ["a"], b"x"])
def test_a_scope_that_is_not_text_gets_the_sentence_that_names_the_type(scope):
    with pytest.raises(ValueError, match=r"^an accessibility claim states its scope as text$"):
        claim(scope=scope)


def test_a_blank_tool_name_and_a_tool_name_that_is_not_text_are_refused_in_the_same_two_forms():
    with pytest.raises(ValueError, match=r"^an accessibility claim states its tool name$"):
        claim(tools=["axe-core", "  "])
    with pytest.raises(ValueError, match=r"^an accessibility claim states its tool name as text$"):
        claim(tools=["axe-core", 5])
