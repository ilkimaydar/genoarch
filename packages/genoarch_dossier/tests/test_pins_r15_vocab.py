"""R15 pins for the closed vocabularies of constants.py that the input loader reads.

They are the calibrating guarantees, version kinds, withheld licence classes, coverage states and review states.

Each test says what a constant decides and whether a source states it. A value that no source states is pinned as it is now: a change is an
owner or spec decision, not a bug. Every input is a copy of the package's own synthetic example (SYNTHETIC, not a real person).
"""

import pytest
from genoarch_dossier import build
from genoarch_dossier.errors import InputError
from genoarch_dossier.model import parse_input

from ._helpers import raw, step_of


def _refusal(data):
    with pytest.raises(InputError) as caught:
        parse_input(data)
    return caught.value


# ---- PIN15-dossier-009: CALIBRATING_GUARANTEES -----------------------------------------------------------------------------------------------
def _calibrated_step(data, guarantee, basis):
    step = step_of(data, "S05")
    step["rows"][0]["basis"] = basis
    step["guarantee"] = guarantee
    return data


@pytest.mark.parametrize("basis", ["calibrated_stratum", "calibrated_marginal"])
@pytest.mark.parametrize("guarantee", ["stratum", "marginal", "class_conditional", "gate"])
def test_each_named_guarantee_allows_a_calibrated_label(guarantee, basis):
    """PIN15-dossier-009: CALIBRATING_GUARANTEES is the set of stage guarantees that may carry a calibrated label. README rule V10 states these four names."""
    parse_input(_calibrated_step(raw(), guarantee, basis))


@pytest.mark.parametrize("guarantee", ["none", "conditional", "Stratum", "approximate"])
def test_any_other_guarantee_refuses_a_calibrated_label(guarantee):
    """PIN15-dossier-009: a guarantee outside the four names is refused with V10 when a row carries a calibrated label."""
    error = _refusal(_calibrated_step(raw(), guarantee, "calibrated_stratum"))
    assert error.rule == "V10" and error.pointer.endswith("/basis")


# ---- PIN15-dossier-010: VERSION_KINDS --------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", ["declared", "etag", "digest", "observed_date"])
def test_each_version_kind_is_accepted_for_a_pin(kind):
    """PIN15-dossier-010: VERSION_KINDS is how a pin's version label was obtained (A10 section 3.3 names the pin; the four words are this package's list)."""
    data = raw()
    data["pins"][0]["version_kind"] = kind
    parsed = parse_input(data)
    assert next(pin for pin in parsed.pins if pin.pin_id == data["pins"][0]["pin_id"]).version_kind == kind


@pytest.mark.parametrize("kind", ["guess", "Etag", "tag", ""])
def test_a_version_kind_outside_the_list_is_refused(kind):
    """PIN15-dossier-010: any other version kind is refused with V17 at the pin."""
    data = raw()
    data["pins"][0]["version_kind"] = kind
    error = _refusal(data)
    assert error.rule == "V17" and error.pointer == "/pins/0/version_kind"


# ---- PIN15-dossier-011: WITHHELD_LICENCE_CLASSES ---------------------------------------------------------------------------------------------
def _row_citing_a_pin_of_class(licence_class):
    data = raw()
    next(item for item in data["pins"] if item["pin_id"] == "pin-gtex")["licence_class"] = licence_class
    step_of(data, "S03")["rows"][1]["pin"] = "pin-gtex"
    return data


@pytest.mark.parametrize("licence_class", ["D", "U"])
def test_a_row_may_not_cite_a_pin_of_licence_class_d_or_u(licence_class):
    """PIN15-dossier-011: WITHHELD_LICENCE_CLASSES are the classes that may be listed in the pin table only. README rule V12 states "licence class D or U"."""
    error = _refusal(_row_citing_a_pin_of_class(licence_class))
    assert error.rule == "V12" and error.pointer.endswith("/pin")


@pytest.mark.parametrize("licence_class", ["A", "B", "C"])
def test_a_row_may_cite_a_pin_of_licence_class_a_b_or_c(licence_class):
    """PIN15-dossier-011: the other three classes back content, so the same row is accepted."""
    parse_input(_row_citing_a_pin_of_class(licence_class))


# ---- PIN15-dossier-012: COVERAGE_STATES ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("state", ["assessed_adequately", "assessed_with_gaps", "not_assessed", "coverage_unknown"])
def test_each_coverage_state_is_accepted_and_has_its_sentence_in_the_dossier(state):
    """PIN15-dossier-012: COVERAGE_STATES are the four states of a coverage row.

    Each has a template sentence (the S17 coverage texts, constants.COVERAGE_TEXT).
    """
    data = raw()
    data["coverage"][0]["state"] = state
    data["coverage"][0]["detail"] = "the first coding exon has low read depth"
    assert next(row for row in parse_input(data).coverage if row.gene == "GENE_D").state == state
    coverage = next(section for section in build(data).sections if section.id == "coverage")
    markers = {
        "assessed_adequately": "Coverage was assessed as adequate",
        "assessed_with_gaps": "Coverage had gaps",
        "not_assessed": "was not assessed",
        "coverage_unknown": "No coverage evidence was supplied",
    }
    assert any(markers[state] in row.value for row in coverage.rows if row.label == "GENE_D")


@pytest.mark.parametrize("state", ["fine", "coverage unknown", "Assessed_adequately"])
def test_a_coverage_state_outside_the_list_is_refused(state):
    """PIN15-dossier-012: any other coverage state is refused with V17."""
    data = raw()
    data["coverage"][0]["state"] = state
    error = _refusal(data)
    assert error.rule == "V17" and error.pointer == "/coverage/0/state"


# ---- PIN15-dossier-013: REVIEW_STATES --------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("state", ["live", "stale", "not_reviewed", "needs_second_review"])
def test_each_review_state_is_accepted(state):
    """PIN15-dossier-013: REVIEW_STATES are the four states of a recorded investigator decision (the liveness of a sign-off).

    The words are this package's list.
    """
    data = raw()
    data["reviews"][0]["state"] = state
    assert parse_input(data).reviews[0].state == state


@pytest.mark.parametrize("state", ["expired", "Live", "needs second review"])
def test_a_review_state_outside_the_list_is_refused(state):
    """PIN15-dossier-013: any other review state is refused with V17."""
    data = raw()
    data["reviews"][0]["state"] = state
    error = _refusal(data)
    assert error.rule == "V17" and error.pointer == "/reviews/0/state"
