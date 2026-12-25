"""VER18-011: the TH17 pairing of S03 model families with S02 permits (PermitPolicy.family_permit) is a setting; another value must change the output.

The pairing is a DEFAULT_ASSUMED pick and stays UNVERIFIED (no file read states it). These tests pin what the default is and that the field is read, so that
a later owner choice is a one-line change of the setting and a silent edit of the table or of the code that reads it cannot pass.
"""
from __future__ import annotations

import pytest
from genoarch_handoff_chain import DEFAULT_PERMIT_POLICY, PermitPolicy, permit_gate

DEFAULT_PAIRS = (("de_novo", "denovo"), ("ar_hom", "recessive"), ("ar_comp_het", "recessive"), ("mt", "mito"))
MODELS = {
    "de_novo": [{"gene": "G1"}], "ar_hom": [{"gene": "G2"}], "ar_comp_het": [{"gene": "G3"}], "mt": [{"gene": "G4"}], "ad_inherited": [{"gene": "G5"}],
    "xl": [{"gene": "G6"}],
}
ALL_TRUE = {"singleton": True, "recessive": True, "denovo": True, "segregation": True, "mito": True}


def test_the_default_pairing_is_the_documented_one():
    assert PermitPolicy().family_permit == DEFAULT_PAIRS and DEFAULT_PERMIT_POLICY.family_permit == DEFAULT_PAIRS


@pytest.mark.parametrize("refused,expected", [
    ("denovo", (("de_novo", "denovo"),)),
    ("recessive", (("ar_comp_het", "recessive"), ("ar_hom", "recessive"))),
    ("mito", (("mt", "mito"),)),
    ("segregation", ()),
    ("singleton", ()),
])
def test_each_refused_permit_drops_exactly_the_families_that_the_default_pairs_with_it(refused, expected):
    result = permit_gate(MODELS, {**ALL_TRUE, refused: False})
    assert result.dropped == expected
    assert set(MODELS) - set(result.models) == {family for family, _ in expected}


def test_a_family_without_a_pair_is_never_gated():
    result = permit_gate(MODELS, {name: False for name in ALL_TRUE})
    assert sorted(result.models) == ["ad_inherited", "xl"] and result.notes == ()


def test_another_pairing_changes_the_output():
    other = PermitPolicy(family_permit=(("de_novo", "recessive"), ("xl", "mito")))
    permits = {**ALL_TRUE, "recessive": False, "mito": False}
    changed = permit_gate(MODELS, permits, other)
    assert changed.dropped == (("de_novo", "recessive"), ("xl", "mito"))
    assert sorted(changed.models) == ["ad_inherited", "ar_comp_het", "ar_hom", "mt"]  # a family that the new table does not pair is kept
    default = permit_gate(MODELS, permits)
    assert default.dropped == (("ar_comp_het", "recessive"), ("ar_hom", "recessive"), ("mt", "mito")) and default.dropped != changed.dropped


def test_an_empty_pairing_gates_nothing():
    result = permit_gate(MODELS, {name: False for name in ALL_TRUE}, PermitPolicy(family_permit=()))
    assert sorted(result.models) == sorted(MODELS) and result.dropped == ()
