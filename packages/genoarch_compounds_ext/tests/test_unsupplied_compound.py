"""VER22-020: a compound of the working set that has no entry in the exposure input does not stop the stage with its id in an error.

14a answers with a typed record: no basis and a NOT_ASSESSABLE coverage row for each of the four sources, with the fixed gap sentence of the registry.
12a has no coverage rows and no abstention code that names an unsupplied compound, so it refuses with a closed code (the id is never repeated).
"""

import pytest
from genoarch_compounds_ext import contract, exposure, guard, registry, vocab

from .helpers import ON, PINS, exposure_case

MISSING = "SYN-CPD-9999"
ODD = "Pat Smith 1990"


def test_14a_gives_a_typed_gap_record_for_a_compound_that_the_input_does_not_hold():
    inp, compounds, _asof, _lane = exposure_case()
    assert MISSING not in inp.compounds
    out = exposure.build_14a(inp, compounds + [MISSING], pins=PINS, settings=ON)
    rows = {r["compound"]["parent_chembl"]: r for r in out["compounds"]}
    assert set(rows) == set(compounds) | {MISSING}
    gap = rows[MISSING]
    assert gap["status"] == "COMPLETED" and gap["flags"] == []
    assert gap["exposure"]["basis"] == "none" and gap["exposure"]["direction"] == "not_stated"
    assert [c["source"] for c in gap["coverage"]] == list(vocab.COVERAGE_SOURCES)
    for row in gap["coverage"]:
        assert row["status"] == "NOT_ASSESSABLE" and row["reason"] == "compound_not_in_input"
        assert row["message"] == registry.gap_message(row["source"], "compound_not_in_input")
    assert guard.validate_output("14a", out) == []
    contract.Out14a.model_validate(out)


def test_the_other_compounds_of_14a_are_the_same_with_and_without_the_unsupplied_one():
    inp, compounds, _asof, _lane = exposure_case()
    plain = exposure.build_14a(inp, compounds, pins=PINS, settings=ON)
    wider = exposure.build_14a(inp, compounds + [MISSING], pins=PINS, settings=ON)
    kept = [r for r in wider["compounds"] if r["compound"]["parent_chembl"] != MISSING]
    assert kept == plain["compounds"]


def test_the_lay_view_of_an_unsupplied_compound_says_that_no_source_checked_states_it():
    inp, compounds, _asof, _lane = exposure_case()
    out = exposure.build_14a(inp, compounds + [MISSING], pins=PINS, settings=ON)
    text = exposure.lay_view_14a(out)
    assert registry.TEMPLATES["direction_text.not_stated"] in text


def test_12a_refuses_an_unsupplied_compound_with_a_closed_code_and_not_with_its_id():
    inp, compounds, _asof, _lane = exposure_case()
    with pytest.raises(exposure.ExposureError) as err:
        exposure.build_12a(inp, compounds + [MISSING], pins=PINS, settings=ON)
    assert err.value.code == "COMPOUND_NOT_IN_INPUT" and MISSING not in str(err.value) and not isinstance(err.value, KeyError)


def test_an_id_of_the_wrong_shape_is_refused_without_repeating_it():
    inp, compounds, _asof, _lane = exposure_case()
    for build in (exposure.build_14a, exposure.build_12a):
        with pytest.raises((ValueError, exposure.ExposureError)) as err:
            build(inp, compounds + [ODD], pins=PINS, settings=ON)
        assert "Pat" not in str(err.value) and "1990" not in str(err.value) and not isinstance(err.value, KeyError)


def test_the_new_reason_is_a_closed_word_with_one_registered_sentence():
    assert "compound_not_in_input" in vocab.COVERAGE_REASONS
    assert registry.PROVENANCE["gap_reasons.compound_not_in_input"] == registry.PROPOSED  # the wording waits for the review of SB10-D9
