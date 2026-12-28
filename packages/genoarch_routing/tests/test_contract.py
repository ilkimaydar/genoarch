"""The S08 contract models against the specification's own SYNTHETIC examples (S08 task 1)."""

from __future__ import annotations

import copy

import pytest
from genoarch_routing import ConsentAttestation, PinRecord, S08Input, S08Output, to_schema_pinref
from genoarch_schema import PinRef
from pydantic import ValidationError

from ._helpers import S08, SB7, load_clean


def test_the_example_input_validates_and_a_label_is_not_part_of_it():
    S08Input.model_validate(load_clean(S08, "example_r0.input.json"))
    with pytest.raises(ValidationError):
        S08Input.model_validate(dict(load_clean(S08, "example_r0.input.json"), _label="x"))


@pytest.mark.parametrize("name", ["example_r0.output.json", "example_r1.output.json", "example_abstained.output.json", "example_denied.output.json"])
def test_the_example_outputs_validate(name):
    out = S08Output.model_validate(load_clean(S08, name))
    assert out.status in ("ANSWERED", "ABSTAINED", "DENIED", "SKIPPED")


def _attestation(**changes):
    base = load_clean(SB7, "8d_input.synthetic.json")["consent"]
    base = dict(base, scope="level2_phenotype_variant")
    base.update(changes)
    return base


def test_a_level_two_share_without_a_live_attestation_fails_validation():
    inp = load_clean(S08, "example_r0.input.json")
    for share in (
        {"mode": "export_only", "scope": "level2_phenotype_variant"},
        {"mode": "export_only", "scope": "level2_phenotype_variant", "consent": _attestation(scope="level1_terms")},
        {"mode": "export_only", "scope": "level2_phenotype_variant", "consent": _attestation(revoked_at="2026-12-10T09:30:00Z")},
    ):
        with pytest.raises(ValidationError):
            S08Input.model_validate(dict(inp, share=share))
    ok = S08Input.model_validate(dict(inp, share={"mode": "export_only", "scope": "level2_phenotype_variant", "consent": _attestation()}))
    assert ok.share.consent.scope == "level2_phenotype_variant"


def test_level_one_needs_no_attestation_and_none_mode_needs_nothing():
    inp = load_clean(S08, "example_r0.input.json")
    assert S08Input.model_validate(inp).share.consent is None
    assert S08Input.model_validate(dict(inp, share={"mode": "none"})).share.mode == "none"


def test_attestation_shape_rules():
    for bad in (
        _attestation(jurisdiction="usa"),
        _attestation(statement_sha256="sha256:abc"),
        _attestation(scope="everything"),
        _attestation(consent_basis="because"),
        _attestation(extra_field=1),
        _attestation(ethics_ref="12.34.56.78.90"),  # looks like a record number
    ):
        with pytest.raises(ValidationError):
            ConsentAttestation.model_validate(bad)
    assert ConsentAttestation.model_validate(_attestation(scope="repository_deposit")).scope == "repository_deposit"


def test_models_are_frozen_and_reject_unknown_fields():
    pin = PinRecord(pin_id=1, resource="hpo", version_label="v1", published_at="2026-09-03", date_quality="release")
    with pytest.raises(ValidationError):
        pin.pin_id = 2
    with pytest.raises(ValidationError):
        PinRecord.model_validate(dict(pin.model_dump(), surprise=1))
    with pytest.raises(ValidationError):
        PinRecord.model_validate(dict(pin.model_dump(), date_quality="guess"))


def test_candidates_with_a_bad_hgvs_string_are_refused():
    inp = copy.deepcopy(load_clean(S08, "example_r0.input.json"))
    inp["candidates"][0]["variants"] = ["not a variant"]
    with pytest.raises(ValidationError):
        S08Input.model_validate(inp)


def test_the_pin_converts_to_the_schema_package_pin():
    pin = PinRecord(pin_id=44, resource="hpo", version_label="v2026-09-01", published_at="2026-09-03", date_quality="release")
    converted = to_schema_pinref(pin)
    assert isinstance(converted, PinRef)
    assert (converted.pin_id, converted.resource_id, converted.published_at, converted.date_quality) == (44, "hpo", "2026-09-03", "release")
