"""The typed contract objects: the input, the provenance block, the s1c block and the output."""
import hashlib

import pytest
from ext_helpers import INTELLECT, SEIZURE, SHA, make_input
from genoarch_phenotyping_ext import Provenance, S01Input
from genoarch_phenotyping_ext import constants as C
from genoarch_phenotyping_ext.models import S1cOpenWorld, S1cResult, S1cUncertainty
from pydantic import ValidationError

TEXT = "The child has seizures and intellectual disability."


def test_an_input_needs_text_or_terms():
    with pytest.raises(ValidationError):
        S01Input.model_validate({"case_id": "SYNTH-1", "alpha": 0.1, "consent": {"send_text_to_server": False}})
    with pytest.raises(ValidationError):
        S01Input.model_validate({"case_id": "SYNTH-1", "clinical_text": "   ", "alpha": 0.1, "consent": {"send_text_to_server": False}})


def test_text_alone_or_terms_alone_is_enough():
    assert make_input(hpo_terms=[], clinical_text=TEXT).clinical_text == TEXT
    assert make_input().clinical_text is None


@pytest.mark.parametrize("alpha", [0.0, 1.0, -0.1, 1.5, float("nan")])
def test_alpha_must_lie_strictly_between_zero_and_one(alpha):
    with pytest.raises(ValidationError):
        make_input(alpha=alpha)


def test_an_unknown_field_is_refused():
    with pytest.raises(ValidationError):
        make_input(patient_name="x")


def test_a_term_id_must_be_an_hpo_id_and_a_source_must_be_known():
    with pytest.raises(ValidationError):
        make_input(hpo_terms=[{"id": "HP:12"}])
    with pytest.raises(ValidationError):
        make_input(hpo_terms=[{"id": SEIZURE, "source": "guess"}])


def test_config_bounds_follow_the_engine():
    assert make_input(config={"null_samples": 1000}).config.null_samples == 1000
    for bad in ({"null_samples": 1001}, {"null_samples": -1}, {"k_max": 0}, {"universe": "everything"}):
        with pytest.raises(ValidationError):
            make_input(config=bad)


def test_the_text_never_appears_in_a_serialised_form_or_a_repr():
    inp = make_input(hpo_terms=[], clinical_text=TEXT)
    assert "clinical_text" not in inp.to_dict()
    assert TEXT not in repr(inp) and TEXT not in inp.model_dump_json()


def test_the_input_digest_holds_the_hash_of_the_text_not_the_text():
    a, b = make_input(hpo_terms=[], clinical_text=TEXT), make_input(hpo_terms=[], clinical_text=TEXT + " More.")
    assert a.digest() != b.digest() and a.digest() == make_input(hpo_terms=[], clinical_text=TEXT).digest()
    assert len(a.digest()) == 64 and hashlib.sha256(TEXT.encode()).hexdigest() != a.digest()


def test_typed_terms_change_the_digest():
    assert make_input().digest() != make_input(hpo_terms=[{"id": SEIZURE}]).digest()
    assert make_input(hpo_terms=[{"id": SEIZURE}, {"id": INTELLECT}]).digest() == make_input().digest()


def provenance(**changes):
    doc = {"ontology_release": "v2026-01-01", "annotation_release": "2026-01-01", "index_sha256": SHA, "engine": "0.1.0", "calibration_run_id": None,
           "models": {"lexical_matcher": "lexical-rules-1"}, "as_of_date": "2026-02-15", "releases_behind": None}
    doc.update(changes)
    return Provenance.model_validate(doc)


def test_a_provenance_block_has_the_eight_fields_of_the_contract():
    assert list(provenance().to_dict()) == [
        "ontology_release", "annotation_release", "index_sha256", "engine", "calibration_run_id", "models", "as_of_date", "releases_behind"]


@pytest.mark.parametrize("change", [{"index_sha256": "abc"}, {"as_of_date": "15 Feb 2026"}, {"releases_behind": -1}, {"engine": ""}])
def test_a_provenance_block_refuses_a_bad_value(change):
    with pytest.raises(ValidationError):
        provenance(**change)


def s1c(**changes):
    doc = {
        "diseases": [{"id": "OMIM:100002", "name": "Epilepsy B", "posterior": 0.4}], "genes": [{"symbol": "SCN1A", "posterior": 0.4}],
        "uncertainty": S1cUncertainty(top1_posterior=0.4, top1_margin=0.1, entropy_bits=1.0, no_known_gene_mass=0.1),
        "open_world": S1cOpenWorld(z=None, p=None, abstain=False), "rank_stability": 0.9, "next_phenotypes": [], "hypotheses": [],
    }
    doc.update(changes)
    return S1cResult.model_validate(doc)


def test_the_margin_cannot_exceed_the_top_posterior():
    assert s1c().rank_stability == 0.9
    with pytest.raises(ValidationError):
        s1c(uncertainty=S1cUncertainty(top1_posterior=0.2, top1_margin=0.5, entropy_bits=1.0, no_known_gene_mass=0.1))


@pytest.mark.parametrize("value", [-0.01, 1.01])
def test_rank_stability_is_a_probability(value):
    with pytest.raises(ValidationError):
        s1c(rank_stability=value)


def test_the_notice_is_the_research_use_statement():
    assert C.NOTICE.startswith("Research use only.")
