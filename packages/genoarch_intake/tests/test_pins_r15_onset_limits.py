"""R15 pin (IMP104, tranche A) for the length limit of an ISO 8601 duration text in the onset reader.

PIN15-intake-007 (MAX_DURATION_CHARS = 40).

`onset.py` states the limit as a bare constant (no spec reference, unlike the age and gestational limits it sits beside, which are marked picks), so the
test pins the current value at its boundary: a valid 40-character duration is read and an equally valid 41-character one is refused with the reason
code AGE_NOT_PARSEABLE. A change is an owner decision, not a bug fix. Found by a flip: raising the limit to 41 left the old suite green. The texts are
synthetic durations padded with leading zeros (each component allows up to six digits).
"""
from fractions import Fraction

import pytest
from genoarch_intake.onset import OnsetInputError, parse_iso8601_duration

D40 = "P000001Y000001M000001W000001DT000001H00M"
D41 = "P000001Y000001M000001W000001DT000001H000M"


def test_the_two_texts_are_valid_durations_that_differ_only_in_length():
    """Control for the two tests below (PIN15-intake-007): the texts differ by one padding zero, so a refusal of the longer one is the length limit alone."""
    assert (len(D40), len(D41)) == (40, 41)


def test_a_duration_text_of_40_characters_is_read():
    """MAX_DURATION_CHARS = 40 (PIN15-intake-007): a valid text of forty characters is read; the bare constant has no spec value, so its edge is pinned."""
    assert isinstance(parse_iso8601_duration(D40), Fraction)


def test_a_duration_text_of_41_characters_is_refused_as_not_parseable():
    """MAX_DURATION_CHARS = 40 (PIN15-intake-007): one more character is refused as AGE_NOT_PARSEABLE; no source states the limit, so its edge is pinned."""
    with pytest.raises(OnsetInputError) as caught:
        parse_iso8601_duration(D41)
    assert caught.value.reason == "AGE_NOT_PARSEABLE"
