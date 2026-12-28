"""VER11-026: an `S20Input` built directly with a sex that is not an `S02Sex` record is refused when it is built, with the field named, instead of crashing
with an AttributeError deep inside `analyse`. `from_dict` is unchanged: a missing or null sex reads as unresolved. Every record here is SYNTHETIC."""

from __future__ import annotations

import copy
from dataclasses import replace

import pytest
from genoarch_svcnv import InputError, S02Sex, S20Input, analyse

from ._helpers import bundle


@pytest.mark.parametrize("sex", [None, "F", {"declared": "F", "inferred": None, "state": "consistent"}])
def test_a_sex_that_is_not_a_record_is_an_input_error_naming_the_field(sex):
    with pytest.raises(InputError) as caught:
        replace(bundle().inp, sex=sex)
    assert "sex" in str(caught.value) and "AttributeError" not in type(caught.value).__name__


def test_a_record_is_accepted_and_the_run_is_unchanged():
    b = bundle()
    inp = replace(b.inp, sex=S02Sex("F", None, "consistent"))
    out = analyse(inp, b.files, genes=b.genes, dosage=b.dosage, frequency=b.frequency, recurrent=b.recurrent)
    assert out["events"] and out["verdict"] in ("partial", "complete")


@pytest.mark.parametrize("raw_sex", [None, {}])
def test_from_dict_still_reads_a_missing_or_null_sex_as_unresolved(raw_sex):
    b = bundle()
    raw = copy.deepcopy(b.raw_input)
    raw["sex"] = raw_sex
    inp = S20Input.from_dict(raw)
    assert inp.sex == S02Sex(None, None, "unresolved") and inp.sex.resolved() is None
    out = analyse(inp, b.files, genes=b.genes, dosage=b.dosage, frequency=b.frequency, recurrent=b.recurrent)
    assert out["events"]
