"""Affected-set mapping (section 4.1): organ table, information-content weights, override, onset stage."""

from __future__ import annotations

from genoarch_mechanism import load_bundle
from genoarch_mechanism.affected import map_affected, stage_of
from genoarch_mechanism.models import PhenotypeIn, TissueOverride
from mech_helpers import EXAMPLES

BUNDLE = load_bundle(EXAMPLES / "reference" / "reference.synthetic.json")


def pheno(present=(), onset=()):
    return PhenotypeIn(present=tuple(present), onset=tuple(onset))


def test_scenario_1_maps_to_the_nervous_system_at_the_neonatal_stage():
    aff = map_affected(pheno(["HP:0001290", "HP:0001263", "HP:0001250", "HP:0000252"], ["HP:0003623"]), None, BUNDLE)
    assert aff.tissues and aff.stage == "neonatal_onset" and aff.stratum == "nervous_system"
    assert aff.covered and aff.absence_blocked
    assert 0.0 <= aff.coverage["GTEx"] <= 1.0


def test_childhood_onset_allows_absence():
    aff = map_affected(pheno(["HP:0001252"], ["HP:0011463"]), None, BUNDLE)
    assert aff.stage == "childhood_onset" and not aff.absence_blocked and aff.stratum == "musculoskeletal"


def test_unknown_terms_are_listed_and_the_set_can_be_empty():
    aff = map_affected(pheno(["HP:9999999"]), None, BUNDLE)
    assert aff.unmapped_terms == ("HP:9999999",) or list(aff.unmapped_terms) == ["HP:9999999"]
    assert not aff.covered
    assert stage_of((), BUNDLE, None) == "unknown_onset"


def test_override_replaces_the_computed_set():
    aff = map_affected(pheno(["HP:0001250"], ["HP:0003623"]), TissueOverride(uberon=("SYNTH:TISSUE_X",), stage="adult_onset"), BUNDLE)
    assert aff.tissues == ("SYNTH:TISSUE_X",) or list(aff.tissues) == ["SYNTH:TISSUE_X"]
    assert aff.stage == "adult_onset"
    assert not aff.covered  # no dataset measures the invented tissue


def test_to_model_round_trips_the_fields():
    aff = map_affected(pheno(["HP:0001250"], ["HP:0003623"]), None, BUNDLE)
    model = aff.to_model()
    assert list(model.tissues) == list(aff.tissues) and model.stage == aff.stage
