"""VER24-IMP81-004: the accessibility sentence takes only one-line printable text for its tools and scope, refuses the words of a conformance or certification
claim in them, and raises ValueError (never TypeError) for a value of the wrong type. A refusal never repeats what it refused."""

import pytest
from genoarch_collab_training_ext import accessibility_claim

CANARY = "CANARYQZ7"
GOOD = {"date": "2026-12-25", "tools": ["axe-core 4.10", "keyboard walk-through"], "scope": "the static pages, R1 (home, pedigree)"}


def claim(**over):
    return accessibility_claim(**{**GOOD, **over})


def test_a_plain_claim_is_unchanged():
    assert claim() == (
        "Tested against WCAG 2.2 AA on 2026-12-25 with axe-core 4.10, keyboard walk-through. Scope: the static pages, R1 (home, pedigree). "
        "Automated checks find only part of the issues."
    )
    short = accessibility_claim(date="2026-12-25", tools=["a tool name"], scope="the static pages")
    assert short.startswith("Tested against WCAG 2.2 AA on 2026-12-25 with a tool name.")


@pytest.mark.parametrize(
    "over",
    [
        {"tools": ["<img src=x onerror=alert(1)>"]},
        {"tools": ["axe-core", "a\nb"]},
        {"scope": "a\nb"},
        {"scope": "a | c"},
        {"scope": "a `b`"},
        {"scope": "<b>all</b>"},
        {"scope": "a\x00b"},
        {"tools": ["x" * 121]},
        {"scope": "y" * 121},
    ],
)
def test_markup_newlines_pipes_control_characters_and_long_text_are_refused(over):
    with pytest.raises(ValueError):
        claim(**over)


@pytest.mark.parametrize(
    "over",
    [
        {"scope": "whole site, fully conformant and certified accessible"},
        {"scope": "conformance level AA reached"},
        {"scope": "we conform to the standard"},
        {"scope": "certified by a body"},
        {"scope": "certification pending"},
        {"scope": "pages that are fully accessible"},
        {"tools": ["certified checker"]},
        {"tools": ["Fully   Accessible kit"]},
    ],
)
def test_the_words_of_a_conformance_or_certification_claim_are_refused_in_the_scope_and_the_tools(over):
    with pytest.raises(ValueError):
        claim(**over)


@pytest.mark.parametrize(
    "over",
    [
        {"tools": "axe"},
        {"tools": None},
        {"tools": 5},
        {"tools": [5]},
        {"tools": [None, "axe"]},
        {"scope": None},
        {"scope": 5},
        {"date": None},
        {"date": 20261225},
    ],
)
def test_a_value_of_the_wrong_type_is_a_value_error_and_a_bare_string_is_not_split_into_letters(over):
    with pytest.raises(ValueError):
        claim(**over)


@pytest.mark.parametrize(
    "over", [{"tools": [CANARY + "<x>"]}, {"scope": CANARY + " certified"}, {"date": CANARY}, {"scope": CANARY + "\nx"}]
)
def test_a_refusal_does_not_repeat_the_value(over):
    with pytest.raises(ValueError) as caught:
        claim(**over)
    assert CANARY not in str(caught.value)
