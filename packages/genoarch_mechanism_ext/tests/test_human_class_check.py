"""VER21-023: a human-recorded class that is not a platform letter is a refusal with a rule code, never a KeyError, and the refusal does not repeat the value."""

from datetime import date

import pytest
from genoarch_mechanism_ext import ResourceRefused, check_reference, registry_class
from genoarch_mechanism_ext.s07_metabolite import non_rna_reference

AS_OF = date(2026, 12, 23)
REFERENCE = non_rna_reference("public", 60, "SYNTHETIC", "D", "synthetic_tissue")
NOT_LETTERS = ["Z", "E", "", "a", "AB", "ZZZ-typed-value", 3, ["D"]]


@pytest.mark.parametrize("letter", NOT_LETTERS, ids=[repr(v) for v in NOT_LETTERS])
def test_a_class_that_is_not_a_platform_letter_is_refused_by_the_gate_and_by_the_lookup(letter):
    with pytest.raises(ResourceRefused) as gate:
        check_reference("reactome", REFERENCE, AS_OF, human_class=letter)
    with pytest.raises(ResourceRefused) as lookup:
        registry_class("reactome", human_class=letter)
    for err in (gate, lookup):
        assert err.value.code == "HUMAN_CLASS_INVALID"
        assert "typed-value" not in str(err.value)


@pytest.mark.parametrize("letter", ["A", "B", "C", "D"])
def test_each_platform_letter_is_still_taken_as_the_class_a_human_recorded(letter):
    found = registry_class("reactome", human_class=letter)
    assert (found.licence_class, found.class_source, found.blocked) == (letter, "human_read", None)
