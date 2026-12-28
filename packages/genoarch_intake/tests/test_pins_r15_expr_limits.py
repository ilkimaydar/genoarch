"""R15 pins (IMP104, tranche A) for the three size limits of the rule expression language.

PIN15-intake-003 (MAX_SOURCE_CHARS = 2000), -004 (MAX_NODES = 400) and -005 (MAX_STEPS = 200000).

The limits are guards of the package's own (module `expr.py` states them as constants without a spec reference; the S19 text I could read does not
give them), so each test pins the current value at its boundary: one input that is allowed and one that is refused, with the package's own refusal
text. A change is an owner or spec decision, not a bug fix. Found by a flip: raising each limit by one left the old suite green.
"""
import pytest
from genoarch_intake.expr import ExprError, evaluate, parse


def test_an_expression_of_2000_characters_parses_and_one_of_2001_is_refused():
    """MAX_SOURCE_CHARS = 2000 (PIN15-intake-003): the longest expression text that is read; a bare constant, no spec gives it, so its boundary is pinned."""
    parse("1" + " " * 1999)
    with pytest.raises(ExprError, match="limited to 2000 characters"):
        parse("1" + " " * 2000)


def test_a_list_literal_of_399_items_is_400_nodes_and_parses_and_one_of_400_items_is_refused():
    """A list literal is one node plus one node per item, so 399 items is exactly the node limit."""
    parse("[" + ", ".join(["1"] * 399) + "]")
    with pytest.raises(ExprError, match="limited to 400 nodes"):
        parse("[" + ", ".join(["1"] * 400) + "]")


def test_evaluation_allows_200000_steps_and_stops_at_the_next_one():
    """`count(items, x, true)` costs two steps plus one per item (measured on the evaluator), so 199998 items is exactly 200000 steps."""
    node = parse("count(items, x, true)")
    assert evaluate(node, {"items": list(range(199_998))}) == 199_998
    with pytest.raises(ExprError, match="stopped after 200000 steps"):
        evaluate(node, {"items": list(range(199_999))})
