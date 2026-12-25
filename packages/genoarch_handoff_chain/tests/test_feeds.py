"""Intake and S02 facts as the inputs of S01, S03 and S16. Decision TH17 is DEFAULT_ASSUMED; another value must change the output."""
from __future__ import annotations

import pytest
from genoarch_handoff_chain import (
    HandoffRefused,
    PermitPolicy,
    ancestry_for_s03,
    permit_allows,
    permit_gate,
    s01_universe,
)
from genoarch_schema import CaseSpec


def test_universe_words_round_trip_from_the_case_model():
    default = CaseSpec.model_validate({"case_id": "case_abcdefgh", "created_year": 2026, "requested_stages": ["phenotype_rank"], "schema_version": "2.0"})
    assert s01_universe(default.universe) == "all"
    assert s01_universe(["OMIM"]) == "omim"


@pytest.mark.parametrize("universe", [["ORPHA"], ["OMIM", "ORPHA"], [], ["OMIM", "OMIM"], "OMIM", None])
def test_other_universes_are_refused_never_widened(universe):
    with pytest.raises(HandoffRefused) as error:
        s01_universe(universe)
    assert error.value.code == "UNIVERSE_NOT_SUPPORTED"


def test_ancestry_status_words():
    assert ancestry_for_s03("DECLARED_SELF", weights={"b": 0.25, "a": 0.75}) == {"source": "self", "weights": {"a": 0.75, "b": 0.25}}
    assert ancestry_for_s03("NOT_DECLARED") == {"source": "unknown", "weights": {}}
    assert ancestry_for_s03("DECLINED", weights={"a": 1.0}) == {"source": "unknown", "weights": {}}  # a declined status never carries weights
    inferred = ancestry_for_s03("NOT_DECLARED", proximity={"close_x": 0.6, "close_y": 0.4}, proximity_groups={"close_x": "grp1", "close_y": "grp1"})
    assert inferred["source"] == "inferred" and inferred["weights"] == {"grp1": 1.0}


@pytest.mark.parametrize("call,code", [
    ({"status": "DECLARED_FROM_LAB"}, "ANCESTRY_STATUS_OWNER_DECISION"),
    ({"status": "SOMETHING_ELSE"}, "ANCESTRY_STATUS_OWNER_DECISION"),
    ({"status": "NOT_DECLARED", "proximity": {"x": 1.0}}, "ANCESTRY_GROUPS_NOT_SUPPLIED"),
    ({"status": "DECLARED_SELF", "weights": {"a": 1.5}}, "ANCESTRY_GROUPS_NOT_SUPPLIED"),
    ({"status": "NOT_DECLARED", "proximity": {"x": 1.0}, "proximity_groups": {"y": "g"}}, "ANCESTRY_GROUPS_NOT_SUPPLIED"),
])
def test_ancestry_that_has_no_word_or_no_table_is_refused(call, code):
    with pytest.raises(HandoffRefused) as error:
        ancestry_for_s03(**call)
    assert error.value.code == code


MODELS = {
    "de_novo": [{"gene": "G1"}], "ar_hom": [{"gene": "G2"}], "ar_comp_het": [{"gene": "G3"}], "mt": [{"gene": "G4"}],
    "ad_inherited": [{"gene": "G5"}], "xl": [],
}
# the permits of the S02 example for a case without parents
SINGLETON = {"singleton": True, "recessive": True, "denovo": "n/a", "segregation": "n/a", "mito": "n/a"}


def test_permit_gate_drops_families_whose_permit_is_not_granted_and_says_which():
    result = permit_gate(MODELS, SINGLETON)
    assert sorted(result.models) == ["ad_inherited", "ar_comp_het", "ar_hom", "xl"]
    assert result.dropped == (("de_novo", "denovo"), ("mt", "mito"))
    assert result.notes == ()


def test_the_default_is_a_setting_and_false_only_changes_the_output():
    literal = permit_gate(MODELS, SINGLETON, PermitPolicy(drop_when="false_only"))
    assert sorted(literal.models) == sorted(MODELS) and literal.dropped == ()
    assert permit_gate(MODELS, {**SINGLETON, "denovo": False}, PermitPolicy(drop_when="false_only")).dropped == (("de_novo", "denovo"),)
    assert permit_allows(SINGLETON, "segregation") is False and permit_allows(SINGLETON, "segregation", PermitPolicy(drop_when="false_only")) is True


def test_a_missing_permit_key_is_not_a_grant_and_is_noted():
    result = permit_gate(MODELS, {"singleton": True})
    assert sorted(result.models) == ["ad_inherited", "xl"] and result.notes == ("PERMIT_MISSING",)
    assert result.dropped == (("ar_comp_het", "recessive"), ("ar_hom", "recessive"), ("de_novo", "denovo"), ("mt", "mito"))
    assert permit_allows({}, "segregation") is False


def test_when_missing_keep_is_a_setting_and_changes_the_output():
    keep = PermitPolicy(when_missing="keep")
    result = permit_gate(MODELS, {"singleton": True}, keep)
    assert sorted(result.models) == sorted(MODELS) and result.dropped == () and result.notes == ("PERMIT_MISSING",)
    assert permit_allows({}, "segregation", keep) is True


@pytest.mark.parametrize("permits", [None, "yes", {"denovo": "maybe"}, {"denovo": 1}, [True]])
def test_a_malformed_permit_object_is_refused(permits):
    with pytest.raises(HandoffRefused) as error:
        permit_gate(MODELS, permits)
    assert error.value.code == "PERMIT_TABLE_INVALID"
