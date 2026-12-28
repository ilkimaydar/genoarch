"""The README labels the two length limits of the shape check as package picks and says that the owner row OWN05-345 holds the open question about them
(VER30B-007; VER34F-013).

VER13-009 gave `S08Input.case_id` and the gene symbols of the routing state a shape check: a gene symbol of at most 31 characters and a case token of at
most 64. S08 gives no length, so both numbers are this package's own picks, UNVERIFIED. The README says so in the item that states the limit, and the two
numbers it states are the lengths the two patterns of `contract.py` allow, so a change to a pattern or to the README alone fails here. No number changes.
The row is open in the owner registers (default taken: all stand as picked, labelled UNVERIFIED), so the README says that it holds the open question and the
default taken, and refuses 'holds the decision', which a reader can take as a made decision.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from genoarch_routing import contract

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")


def longest_allowed(pattern: str) -> int:
    """The longest run of one letter that the pattern accepts (the first character class and the rest both take a letter)."""
    length = 0
    while re.fullmatch(pattern, "A" * (length + 1)):
        length += 1
    return length


def limits_item() -> str:
    """The numbered item of the README that states the case token limit (the text from its number to the next numbered item)."""
    items = [item for item in re.split(r"(?m)^(?=\d+\. )", README) if "at most 64" in item]
    assert len(items) == 1, len(items)
    return items[0]


def test_the_two_limits_the_readme_states_are_the_lengths_the_patterns_allow():
    assert longest_allowed(contract.GENE_SYMBOL_PATTERN) == 31 and longest_allowed(contract.CASE_TOKEN_PATTERN) == 64
    item = limits_item()
    assert f"at most {longest_allowed(contract.CASE_TOKEN_PATTERN)}" in item
    assert f"gene symbol at most {longest_allowed(contract.GENE_SYMBOL_PATTERN)}" in item


@pytest.mark.parametrize("label", ["UNVERIFIED", "OWN05-345", "picks", "OWN05-345 holds the open question about them and the default taken"])
def test_the_item_that_states_the_limits_labels_both_as_unverified_picks_held_by_the_register_row(label):
    assert label in limits_item(), label


def test_the_item_does_not_say_that_the_register_row_holds_the_decision():
    assert "holds the decision" not in limits_item()
