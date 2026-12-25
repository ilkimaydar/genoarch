"""R15 pins (IMP103) for limits of genoarch_privacy that no other test names: the size and depth of `fields`, and the thresholds of the language gate.

Every text and request here is SYNTHETIC, not a real person. Each docstring says what the value means and whether a source states it. None of these
limits is stated by the README; the specification text was not read for this wave, so each test only pins the current value: a change of the value
is an owner or specification decision, not a bug (PLAN15 tranche A, rule 6d).
"""
import pytest
from genoarch_privacy.detect import language_problem
from genoarch_privacy.models import PrivacyRequest
from pydantic import ValidationError

from ._helpers import request


def _nested(levels: int) -> dict:
    node = 1
    for _ in range(levels):
        node = {"a": node}
    return node


def test_fields_may_nest_32_levels_and_not_33():
    """MAX_FIELDS_DEPTH = 32 (PIN15-privacy-013): the depth limit of the plain-JSON check, rule PR-04. Pins the current value; no source states it."""
    PrivacyRequest.model_validate(request("x", fields=_nested(32)))
    with pytest.raises(ValidationError, match="PR-04"):
        PrivacyRequest.model_validate(request("x", fields=_nested(33)))


def test_fields_may_hold_50000_nodes_and_not_50001():
    """MAX_FIELDS_NODES = 50_000 (PIN15-privacy-014): the node budget of the plain-JSON check, PR-04; the mapping is one node. Pins the current value."""
    PrivacyRequest.model_validate(request("x", fields={f"k{i}": 1 for i in range(49_999)}))
    with pytest.raises(ValidationError, match="PR-04"):
        PrivacyRequest.model_validate(request("x", fields={f"k{i}": 1 for i in range(50_000)}))


def test_the_function_word_check_starts_at_30_words():
    """MIN_TOKENS_FOR_RATIO = 30 (PIN15-privacy-015): 30 words with no English function word are not English for the detectors; 29 words are too few to say."""
    assert language_problem(" ".join(["zorb"] * 30), None) == "language_ratio"
    assert language_problem(" ".join(["zorb"] * 29), None) is None


def test_the_noise_limit_is_ten_percent_of_the_characters():
    """MAX_NOISE_RATIO = 0.10 (PIN15-privacy-016): from 100 characters, over 10 percent of odd characters (not letters, digits, spaces or marks) is noise."""
    assert language_problem("`" * 10 + "a" * 90, None) is None
    assert language_problem("`" * 11 + "a" * 89, None) == "noise"


def test_the_script_limit_is_thirty_percent_non_latin_letters():
    """MAX_NON_LATIN_RATIO = 0.30 (PIN15-privacy-017): with 30 letters or more, over 30 percent beyond Latin Extended-B letters means another script."""
    assert language_problem("\u044f" * 30 + "a" * 70, None) is None
    assert language_problem("\u044f" * 31 + "a" * 69, None) == "script"
