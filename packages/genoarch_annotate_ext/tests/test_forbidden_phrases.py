"""VER20-28: the three phrases that SL11 section 4 keeps out of every card are listed by value here, and no card carries them in any letter case."""

import json

import genoarch_annotate_ext.consumer as cs

PHRASES = ("ruled" + " out", "heal" + "thy", "negative" + " result")  # split so that this file does not hold the words whole


def test_the_module_lists_exactly_the_three_phrases_of_sl11():
    assert tuple(sorted(cs.FORBIDDEN_IN_CARDS)) == tuple(sorted(PHRASES))


def test_no_card_carries_any_of_the_phrases():
    cards = cs.sl11_cards()
    assert len(cards) == 29
    for card in cards:
        blob = json.dumps(card).lower()
        assert [phrase for phrase in PHRASES if phrase in blob] == [], card["key"]
