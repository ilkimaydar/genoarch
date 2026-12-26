"""The item-key escape keeps part lists with the same number of parts apart, and the docstrings claim no more than that (VER28D-005, VER14-F21).

The escape (VER14-F21) is applied only when a part holds a pipe, so a list without a pipe keeps the plain join. Two lists with different numbers of parts can
therefore meet: a six-part list whose fourth part ends in one backslash joins to the same string as a five-part list whose fourth part holds a pipe. Whether a
caller gives one stage two part counts is UNVERIFIED. The escape itself is an open owner choice (draft register row OWN05-337); the last test names the limit,
and whoever implements the owner's answer flips it.
"""

import itertools

from genoarch_translation import keys

PIECES = ["", "a", "|", "\\", "a|", "\\|", "|a"]


def test_two_part_lists_with_the_same_number_of_parts_never_share_a_key():
    seen = {}
    for parts in itertools.product(PIECES, repeat=5):
        key = keys.item_key(parts[0], parts[1], parts[2], parts[3], parts[4])
        assert seen.setdefault(key, parts) == parts, (seen[key], parts)
    assert len(seen) == len(PIECES) ** 5


def test_the_same_holds_for_a_list_that_the_recipe_builds_from_a_sequence_of_parts():
    seen = {}
    for parts in itertools.product(PIECES, repeat=4):
        key = keys.item_key("S15", parts[0], parts[1], [parts[2], parts[3]], "src")
        assert seen.setdefault(key, parts) == parts, (seen[key], parts)


def test_the_docstrings_say_for_the_same_number_of_parts():
    for function in (keys._escape_part, keys.item_key):
        assert "for the same number of parts" in " ".join(function.__doc__.split()), function.__name__
    assert "so that two different part lists never join to one string" not in " ".join(keys._escape_part.__doc__.split())  # the unqualified claim


def test_lists_with_different_numbers_of_parts_can_still_meet_when_a_part_ends_in_a_backslash():
    six_parts = keys.item_key("a", "b", "c", ["d\\", "e"], "f")  # a|b|c|d\|e|f, no pipe in any part: the plain join
    five_parts = keys.item_key("a", "b", "c", "d|e", "f")  # a part holds a pipe: every part is escaped, then joined to the same text
    assert six_parts == five_parts  # a stated limit, not a goal: flip this line if the owner marks the escaped form (OWN05-337)
