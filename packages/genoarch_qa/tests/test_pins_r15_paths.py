"""R15 pin for the longest field path of the golden suite (paths.py, MAX_PATH_LENGTH).

The module's own error message states the cap (at most 120 characters); no README line does. Paths here are invented (SYNTHETIC, not a real person).
"""
import pytest
from genoarch_qa.paths import parse_path


def test_a_path_of_120_characters_parses_and_121_is_refused_with_the_stated_cap():
    """PIN15-qa-024: MAX_PATH_LENGTH (120) is the longest field path a golden rule may name; the refusal message repeats the number."""
    assert parse_path("a" * 120) == [("key", "a" * 120)]
    with pytest.raises(ValueError, match="at most 120 characters"):
        parse_path("a" * 121)


def test_the_cap_counts_the_whole_path_including_dots_and_indexes():
    """PIN15-qa-024: dots and bracketed indexes count towards the 120 characters, not only the key names."""
    key = "k" * 58
    path = f"{key}.{key}[0]"  # 58 + 1 + 58 + 3 = 120 characters
    assert len(path) == 120 and parse_path(path)[-1] == ("index", 0)
    with pytest.raises(ValueError, match="at most 120 characters"):
        parse_path(path + "x")
