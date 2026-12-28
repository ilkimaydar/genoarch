"""R15 pins for the input loader (model.py): the two length caps, MAX_TEXT and MAX_ID.

Each test says what a constant decides and whether a source states it. A value that no source states is pinned as it is now: a change is an
owner or spec decision, not a bug. Every input is a copy of the package's own synthetic example (SYNTHETIC, not a real person).
"""

import pytest
from genoarch_dossier.errors import InputError
from genoarch_dossier.model import parse_input

from ._helpers import raw, step_of


def _refusal(data):
    with pytest.raises(InputError) as caught:
        parse_input(data)
    return caught.value


# ---- PIN15-dossier-001: MAX_TEXT -------------------------------------------------------------------------------------------------------------
def test_a_prose_text_of_exactly_2000_characters_is_accepted_and_one_more_is_refused():
    """PIN15-dossier-001: MAX_TEXT (2000) is the longest text a field may hold.

    README rule V11 says "over-long" without a number, so this pins the current cap.
    """
    data = raw()
    step_of(data, "S01")["summary"] = "x" * 2000
    assert parse_input(data).steps[0].summary == "x" * 2000
    step_of(data, "S01")["summary"] = "x" * 2001
    error = _refusal(data)
    assert (error.rule, error.pointer, error.message) == ("V11", "/steps/0/summary", "the text is too long")


# ---- PIN15-dossier-002: MAX_ID ---------------------------------------------------------------------------------------------------------------
IDENT_AND_LABEL_FIELDS = [
    ("case id", lambda d: d["run"], "case_id", "/run/case_id"),
    ("run id", lambda d: d["run"], "run_id", "/run/run_id"),
    ("review variant id", lambda d: d["reviews"][0], "variant_id", "/reviews/0/variant_id"),
    ("pin resource", lambda d: d["pins"][0], "resource", "/pins/0/resource"),
    ("pin version label", lambda d: d["pins"][0], "version_label", "/pins/0/version_label"),
    ("pin digest", lambda d: d["pins"][0], "digest", "/pins/0/digest"),
    ("row unit", lambda d: step_of(d, "S01")["rows"][0], "unit", "/steps/0/rows/0/unit"),
    ("row source", lambda d: step_of(d, "S01")["rows"][0], "source", "/steps/0/rows/0/source"),
    ("step model version", lambda d: step_of(d, "S01"), "model_version", "/steps/0/model_version"),
    ("coverage source", lambda d: d["coverage"][0], "source", "/coverage/0/source"),
    ("reviewer label", lambda d: d["reviews"][0], "reviewer", "/reviews/0/reviewer"),
]


@pytest.mark.parametrize(("name", "holder", "key", "pointer"), IDENT_AND_LABEL_FIELDS, ids=[item[0] for item in IDENT_AND_LABEL_FIELDS])
def test_an_identifier_or_short_label_of_128_characters_is_accepted_and_129_is_refused_as_too_long(name, holder, key, pointer):
    """PIN15-dossier-002: MAX_ID (128) caps identifiers and the short labels (unit, source, model version, digest, reviewer).

    The 129th character is refused as too long.

    The identifier pattern also stops at 128 characters, so the message "too long" (not the character-set message) is what shows the cap itself.
    README rule V11 names the identifier characters but no length, so this pins the current cap.
    """
    data = raw()
    holder(data)[key] = "a" * 128
    parse_input(data)
    holder(data)[key] = "a" * 129
    error = _refusal(data)
    assert (error.rule, error.pointer, error.message) == ("V11", pointer, "the text is too long")
