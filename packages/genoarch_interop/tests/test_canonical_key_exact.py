"""VER29B-001: `is_canonical_key` tests for exactly a canonical key.

`KEY_PATTERN` ends in a dollar sign, which `re.match` also lets stand before one final line feed, so the canonical key plus a line feed used to pass the check
(and `parse_key` then returned the line feed inside the alt allele). `fullmatch` refuses it. Synthetic keys only; nothing reads a file or the network.
"""

import pytest
from genoarch_interop import format_key, is_canonical_key, parse_key

KEY = "1-100-A-T"


def test_the_canonical_key_is_accepted():
    assert is_canonical_key(KEY) is True
    parsed = parse_key(KEY)
    assert parsed.ok and parsed.key == KEY and parsed.alt == "T"


@pytest.mark.parametrize("tail", ["\n", " "], ids=["final line feed", "trailing space"])
def test_the_canonical_key_plus_a_tail_is_refused(tail):
    assert is_canonical_key(KEY + tail) is False
    assert parse_key(KEY + tail).code == "E_KEY_SYNTAX"


def test_parts_that_would_make_a_key_with_a_final_line_feed_are_refused():
    with pytest.raises(ValueError):
        format_key("1", 100, "A", "T\n")
