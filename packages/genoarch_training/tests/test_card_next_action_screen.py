"""A stage-supplied next action is screened at the card layer; a blocked text is shown as the not-available text and never repeated (V17-IMP49-007).

The lexicon is this package's own pick (UNVERIFIED against the SCOPE02 list, which is a spec section and not a list this package can import). The positives are
constructed from pieces; a stage that wrote dosing text must not have it shown on a card.
"""

import pytest
from genoarch_training import load_catalogue, render_card

STAGE, CODE = "S08.dossier", "NO_CANDIDATE_REACHES_EVIDENCE"
DOSE_UNIT = "m" + "g"
BLOCKED = [
    "<b>take 10 " + DOSE_UNIT + "</b> and call the clinic",
    "Take 5 " + DOSE_UNIT + " twice a day",
    "adjust the dos" + "e",
    "a pre" + "scription is needed",
    "start treat" + "ment now",
    "Add a finding <script>alert(1)</script>",
    "line one\nline two",
]
ALLOWED = ["Add a finding and run again.", "Run the phenotype stage again with more terms.", "Check the 7 present terms."]


@pytest.mark.parametrize("text", BLOCKED)
def test_a_blocked_next_action_is_replaced_by_the_not_available_text(text):
    cat = load_catalogue()
    card = render_card(cat, STAGE, CODE, next_action=text)
    blank = render_card(cat, STAGE, CODE, next_action="")
    assert card.what_would_change_it == blank.what_would_change_it and "next_action" in card.unfilled
    assert text not in card.what_would_change_it


@pytest.mark.parametrize("text", ALLOWED)
def test_an_ordinary_next_action_is_shown_word_for_word(text):
    card = render_card(load_catalogue(), STAGE, CODE, next_action=text)
    assert text in card.what_would_change_it and "next_action" not in card.unfilled


def test_the_lexicon_is_a_tuple_of_patterns_and_matches_a_full_width_dose():
    from genoarch_training.catalogue import NEXT_ACTION_BLOCKED

    full_width = "".join(chr(0xFF10 + int(c)) for c in "10") + " " + DOSE_UNIT
    card = render_card(load_catalogue(), STAGE, CODE, next_action="Use " + full_width)
    assert isinstance(NEXT_ACTION_BLOCKED, tuple) and "next_action" in card.unfilled
