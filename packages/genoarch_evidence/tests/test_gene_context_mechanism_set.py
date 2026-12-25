"""SB4-01 (IMP84 notes): a gene entry that carries the fields of a 4e result is accepted, and the mechanism word list stays closed. All data is SYNTHETIC."""

from __future__ import annotations

import pytest
from genoarch_evidence.models import GeneContext
from pydantic import ValidationError

# the keys that the 4e combiner returns for S04 (SB4 section 2), with SYNTHETIC values
FOUR_E_RESULT = {"moi": "AD", "mechanism": "unknown", "mechanism_set": ["GoF", "LoF"], "pvs1_allowed": True, "pp3_cap": "supporting"}


def test_a_gene_entry_built_from_the_4e_keys_is_accepted():
    ctx = GeneContext(**FOUR_E_RESULT)
    assert ctx.mechanism_set == ("GoF", "LoF")
    assert ctx.mechanism == "unknown" and ctx.pvs1_allowed is True and ctx.pp3_cap == "supporting"


def test_an_empty_set_is_accepted_and_an_entry_without_the_field_keeps_none():
    assert GeneContext(**dict(FOUR_E_RESULT, mechanism_set=[])).mechanism_set == ()
    assert GeneContext(mechanism="LoF").mechanism_set is None


@pytest.mark.parametrize("bad", [["LoF", "unknown"], ["lof"], ["LoF", "Toxic"], "LoF"], ids=["unknown-word", "lower-case", "other-word", "bare-string"])
def test_an_unknown_word_in_the_set_is_refused(bad):
    with pytest.raises(ValidationError):
        GeneContext(**dict(FOUR_E_RESULT, mechanism_set=bad))


def test_the_single_mechanism_word_is_not_widened_by_the_set():
    with pytest.raises(ValidationError):
        GeneContext(**dict(FOUR_E_RESULT, mechanism="Toxic"))
