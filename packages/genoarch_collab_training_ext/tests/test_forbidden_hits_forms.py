"""`forbidden_hits` sees a forbidden word through format characters and combining marks, and the accessibility claim refuses letters of another script.

Finding VER24-IMP81-008. Every positive is built from pieces, so no source file of this package holds a forbidden word. The scanner does not claim to see a
look-alike letter, a hyphen or a space inside a word: the claim inputs refuse non-ASCII letters for that reason, and these tests pin that refusal.
"""

import pytest
from genoarch_collab_training_ext import (
    accessibility_claim,
    forbidden_hits,
)

CANARY = "CANARYQZ7"
WORD = "dia" + "gnosis"
RLM, LRM, ZWSP, SHY, COMBINING_ACUTE, COMBINING_TILDE = "\u200f", "\u200e", "\u200b", "\u00ad", "\u0301", "\u0303"
GOOD = {"date": "2026-12-25", "tools": ["axe-core 4.10"], "scope": "the static pages"}


def claim(**over):
    return accessibility_claim(**{**GOOD, **over})


@pytest.mark.parametrize(
    "text",
    [
        WORD,
        WORD.upper(),
        "dia" + ZWSP + "gnosis",
        "dia" + SHY + "gnosis",
        "".join(chr(ord(c) + 0xFEE0) for c in "cu" + "re"),
        "dia" + RLM + "gnosis",
        "dia" + LRM + "gnosis",
        "dia" + RLM + ZWSP + "gnosis",
        "dia" + COMBINING_ACUTE + "gnosis",
        "d" + COMBINING_TILDE + "iagnosis",
        "tre" + RLM + "atment",
        "sa" + COMBINING_ACUTE + "fe",
        "pat" + RLM + "ient-ready",
        "do" + COMBINING_TILDE + "se",
    ],
)
def test_a_forbidden_word_is_found_through_hidden_and_combining_characters(text):
    assert forbidden_hits(f"a sentence with {text} in it"), text


@pytest.mark.parametrize(
    "text",
    ["a plain sentence about a pedigree", "caf\u00e9 menu and a r\u00e9sum\u00e9", "line one" + RLM + " and " + COMBINING_ACUTE + "more", "x" + ZWSP + "y"],
)
def test_text_without_a_forbidden_word_stays_clean_with_hidden_characters_in_it(text):
    assert forbidden_hits(text) == []


@pytest.mark.parametrize(
    "scope",
    [
        "the d\u0456a" + "gnosis pages",  # a Cyrillic letter in the middle of a word
        "the caf\u00e9 pages",  # an accented letter
        "pages " + "\u0430\u0431\u0432",  # letters of another script
        "static" + RLM + " pages",
        "static" + ZWSP + " pages",
        "static" + COMBINING_ACUTE + " pages",
        "static pages" + SHY,
    ],
)
def test_the_claim_inputs_refuse_letters_of_another_script_and_hidden_characters(scope):
    with pytest.raises(ValueError) as caught:
        claim(scope=scope)
    assert CANARY not in str(caught.value) and scope not in str(caught.value)
    with pytest.raises(ValueError):
        claim(tools=[scope])


def test_a_forbidden_word_split_by_a_right_to_left_mark_in_a_claim_is_refused():
    with pytest.raises(ValueError):
        claim(scope="the " + "dia" + RLM + "gnosis" + " pages")


def test_plain_text_and_non_letter_marks_are_still_accepted_in_a_claim():
    out = claim(scope="static pages \u2013 home and pedigree, 100\u00b0 view", tools=["axe-core 4.10", "keyboard walk-through"])
    assert out.startswith("Tested against WCAG 2.2 AA on 2026-12-25 with axe-core 4.10, keyboard walk-through.")
    assert "static pages \u2013 home and pedigree" in out
