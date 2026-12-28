"""R15 pin (IMP104, tranche A) for the order of review reasons that the assertion rules report.

PIN15-phenotyping-034 (REASON_ORDER).

The module text of `assertion.py` says the reasons come "in REASON_ORDER" (negation, uncertain, hypothetical, family) but states no reason for the order,
and no spec lists it, so the test pins the current order: a change reorders the `review_reasons` of every mention that carries two reasons, which is an
owner decision about output, not a bug fix. Found by a flip: swapping the middle two left the old suite green, since no existing test gives one mention
both an uncertain and a hypothetical cue. Pure functions, no engine, synthetic words.
"""
from genoarch_phenotyping.assertion import REASON_ORDER, assert_mention, find_cues
from genoarch_phenotyping.rules import load_rules


def reasons(words, first, text, start_char, end_char):
    rules = load_rules()
    blocked = [index >= first for index in range(len(words))]
    cues = find_cues(words, blocked, rules)
    return assert_mention(first, first, cues, rules, text=text, start_char=start_char, end_char=end_char, sentence=(0, len(text))).reasons


def test_an_uncertain_and_a_hypothetical_cue_report_uncertain_first():
    """REASON_ORDER (PIN15-phenotyping-034): uncertain is reported before hypothetical when a mention has both cues; no source states the order."""
    assert reasons(["if", "possible", "myopia"], 2, "if possible myopia", 12, 18) == ("uncertain", "hypothetical")


def test_a_negation_and_a_family_cue_report_negation_first():
    """REASON_ORDER (PIN15-phenotyping-034): negation is reported before family when a mention has both cues; no source states the order."""
    assert reasons(["mother", "no", "myopia"], 2, "mother no myopia", 10, 16) == ("negation", "family")


def test_all_four_reasons_come_in_the_pinned_order_whatever_the_order_of_the_cues():
    """REASON_ORDER (PIN15-phenotyping-034): with all four cues the reasons keep the pinned order, whatever the order of the cues; no source states it."""
    assert reasons(["mother", "if", "possible", "no", "myopia"], 4, "mother if possible no myopia", 22, 28) == (
        "negation", "uncertain", "hypothetical", "family",
    )


def test_the_order_constant_is_the_current_one():
    """Value pin of REASON_ORDER (negation, uncertain, hypothetical, family): a change reorders `review_reasons`; no source states the order."""
    assert REASON_ORDER == ("negation", "uncertain", "hypothetical", "family")
