"""The item-key escape keeps part lists with the same number of parts apart, and the docstrings claim no more than that (VER28D-005, VER14-F21).

The copy in genoarch_translation_ext follows the recipe of genoarch_translation. The escape is applied only when a part holds a pipe, so a list without a pipe
keeps the plain join, and lists with different numbers of parts can meet when a part ends in one backslash. Whether a caller gives one stage two part counts is
UNVERIFIED. The escape itself is an open owner choice (draft register row OWN05-337); the last test names the limit, and whoever implements the owner's answer
flips it.
"""

import itertools

from genoarch_translation_ext import shared

PIECES = ["", "a", "|", "\\", "a|", "\\|", "|a"]


def test_two_part_lists_with_the_same_number_of_parts_never_share_a_key():
    seen = {}
    for parts in itertools.product(PIECES, repeat=5):
        key = shared.item_key(parts[0], parts[1], parts[2], parts[3], parts[4])
        assert seen.setdefault(key, parts) == parts, (seen[key], parts)
    assert len(seen) == len(PIECES) ** 5


def test_the_docstrings_say_for_the_same_number_of_parts():
    for function in (shared._escape_part, shared.item_key):
        assert "for the same number of parts" in " ".join(function.__doc__.split()), function.__name__
    assert "so that two different part lists never join to one string" not in " ".join(shared._escape_part.__doc__.split())  # the unqualified claim


def test_lists_with_different_numbers_of_parts_can_still_meet_when_a_part_ends_in_a_backslash():
    six_parts = shared.item_key("a", "b", "c", ["d\\", "e"], "f")
    five_parts = shared.item_key("a", "b", "c", "d|e", "f")
    assert six_parts == five_parts  # a stated limit, not a goal: flip this line if the owner marks the escaped form (OWN05-337)
