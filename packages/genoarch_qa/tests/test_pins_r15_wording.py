"""R15 pin for the window around a rounded headline figure (wording.py, ROUNDED_CONTEXT_WINDOW).

The docstring of `check_headline_pair` states the window (150 characters). The texts are invented (SYNTHETIC, not a real person); they hold no strict figure.
"""
from genoarch_qa.wording import check_headline_pair

CONTEXT = "disease top-1"  # 13 characters; the context words of the disease metric
ROUNDED = "0.61"  # the rounded form of the disease headline; it counts only beside the context words


def _codes(text):
    return [(finding.code, finding.match) for finding in check_headline_pair(text)]


def test_context_words_before_the_figure_count_up_to_150_characters_away():
    """PIN15-qa-025: ROUNDED_CONTEXT_WINDOW (150) is how far before a rounded figure the metric's context words may stand and still count."""
    # The window starts 150 characters before the figure; the context phrase (13 characters) must lie inside it, so 137 filler characters are the most.
    assert _codes(CONTEXT + "x" * 137 + ROUNDED) == [("HEADLINE_WITHOUT_STRICT", ROUNDED)]
    assert _codes(CONTEXT + "x" * 138 + ROUNDED) == []


def test_context_words_after_the_figure_count_up_to_150_characters_away():
    """PIN15-qa-025: the same window reaches 150 characters after the figure."""
    assert _codes(ROUNDED + "x" * 137 + CONTEXT) == [("HEADLINE_WITHOUT_STRICT", ROUNDED)]
    assert _codes(ROUNDED + "x" * 138 + CONTEXT) == []
