"""VER22-033 (first part): the ethics reference of an attestation has the shape of a reference code, so a sentence of free text is refused and never stored."""

from __future__ import annotations

import pytest
from genoarch_routing_ext import AttestationStore

from ._helpers import INVESTIGATOR
from .test_attestation_store import kwargs

GOOD = ["SYN-ETHICS-001", "IRB-2026-0123", "IRB_2026/045", "A.b-c_d/9", "a" * 64]
BAD = ["this is free text with spaces", "a" * 65, "", None, "-starts-with-a-hyphen", "two words", "semi;colon", "tab\tseparated"]


@pytest.mark.parametrize("ref", GOOD)
def test_a_reference_code_is_accepted_and_stored_as_given(ref):
    store = AttestationStore()
    result = store.write(INVESTIGATOR, **kwargs(ethics_ref=ref))
    assert result["accepted"] is True and store.rows()[0]["ethics_ref"] == ref


@pytest.mark.parametrize("ref", BAD)
def test_free_text_or_a_missing_reference_is_refused_with_a_closed_code_and_nothing_is_written(ref):
    store = AttestationStore()
    result = store.write(INVESTIGATOR, **kwargs(ethics_ref=ref))
    assert result["accepted"] is False and result["refusal"] == "ethics_ref_not_a_reference" and store.rows() == []
    if ref:
        assert ref not in str(result)


def test_an_identifier_shaped_reference_keeps_its_own_refusal_code():
    store = AttestationStore()
    result = store.write(INVESTIGATOR, **kwargs(ethics_ref="person" + chr(64) + "example.invalid"))
    assert result["refusal"] == "identifier_in_field"
