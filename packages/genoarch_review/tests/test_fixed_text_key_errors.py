"""An unknown action, role or decision raises a KeyError whose text does not repeat the caller's value (VER15-29)."""

import pytest
from genoarch_review.permissions import allowed, cell, metadata_only, needs_footnote
from genoarch_review.phenopacket_map import interpretation_status

CANARY = "CANARY-OTTER-" + "7731"


def text_of(error):
    return str(error.value) + repr(error.value) + "".join(str(arg) for arg in error.value.args)


@pytest.mark.parametrize(
    "call",
    [
        lambda: cell(CANARY, "owner"),
        lambda: cell("view_version", CANARY),
        lambda: allowed(CANARY, "owner"),
        lambda: allowed("view_version", CANARY),
        lambda: metadata_only(CANARY, "owner"),
        lambda: needs_footnote("view_version", CANARY),
        lambda: interpretation_status(CANARY),
    ],
    ids=["cell-action", "cell-role", "allowed-action", "allowed-role", "metadata-action", "footnote-role", "interpretation-status"],
)
def test_an_unknown_value_is_a_key_error_that_does_not_repeat_it(call):
    with pytest.raises(KeyError) as error:
        call()
    assert CANARY not in text_of(error) and text_of(error).strip()


def test_known_values_still_resolve():
    assert cell("view_version", "owner") == "Y" and allowed("view_version", "owner") is True and interpretation_status("retain") == "CANDIDATE"
