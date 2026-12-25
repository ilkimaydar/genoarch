"""Negative tests for the validation rules of the record models: one test per rule, and no model echoes rejected input."""

import copy

import pytest
from genoarch_compounds import ActivityRow, DocumentRef, DrugsFdaRecord, MechanismRow, S09Output, S11Input
from genoarch_compounds.models import CompoundRef, DiseaseRef, GeneRef, ImportedPrediction, ResourcePin
from pydantic import ValidationError

from .helpers import rows_of, s11_doc


def row(**changes):
    base = copy.deepcopy(rows_of(s11_doc())[0])
    base.update(changes)
    return base


def test_the_example_rows_validate():
    for item in rows_of(s11_doc()):
        ActivityRow.model_validate(item)


@pytest.mark.parametrize(
    "changes",
    [
        {"unknown_field": 1},  # extra keys are refused
        {"compound": "aspirin"},  # a compound is a ChEMBL parent id or a plainly synthetic id
        {"relation": "!="},
        {"pchembl": 15.0},
        {"pchembl": -1.0},
        {"standard_type": "Km"},
        {"licence_class": "E"},
        {"year": 1800},
        {"source": "drugbank"},  # DrugBank is not a dependency (S11 section 3)
        {"provenance": "curated"},  # provenance is a BindingDB field; r1 is a ChEMBL row
        {"variant": "has space"},
        {"bao_format": "x" * 100},
        {"ref": ""},
    ],
)
def test_an_activity_row_rule_is_enforced(changes):
    with pytest.raises(ValidationError):
        ActivityRow.model_validate(row(**changes))


def test_a_document_needs_an_identifier_and_each_identifier_has_a_shape():
    with pytest.raises(ValidationError):
        DocumentRef()
    for bad in ({"doi": "not-a-doi"}, {"pmid": "abc"}, {"aid": "x1"}, {"chembl_document": "doc-1"}):
        with pytest.raises(ValidationError):
            DocumentRef.model_validate(bad)


def test_the_messages_of_a_rejected_row_do_not_contain_the_rejected_value():
    odd = "SECRET-LOOKING-VALUE-12345"
    with pytest.raises(ValidationError) as caught:
        ActivityRow.model_validate(row(compound=odd))
    messages = caught.value.errors(include_url=False, include_input=False, include_context=False)
    assert odd not in " ".join(str(item["msg"]) for item in messages)


def test_gene_and_disease_shapes():
    assert GeneRef(ensembl="ENSG_SYN_X", symbol="GENE_X", uniprot="P00000").uniprot == "P00000"
    for bad in ("p0", "lowercase1", "TOO-LONG-ACCESSION-1"):
        with pytest.raises(ValidationError):
            GeneRef(ensembl="ENSG_SYN_X", uniprot=bad)
    for ok in ("MONDO:0000000", "ORPHA:12345", "EFO:0001"):
        assert DiseaseRef(id=ok).id == ok
    for bad in ("OMIM:123456", "MONDO0001", "mondo:1"):
        with pytest.raises(ValidationError):
            DiseaseRef(id=bad)


def test_the_s11_input_rules():
    doc = s11_doc()["input"]
    S11Input.model_validate(doc)
    for edit in (
        lambda d: d.update(as_of="2022-13-40"),
        lambda d: d.update(as_of="22-01-01"),
        lambda d: d.update(alpha=0.0),
        lambda d: d.update(alpha=1.0),
        lambda d: d.update(targets=[]),
        lambda d: d["params"].update(theta=20.0),
        lambda d: d["params"].update(unknown=True),
    ):
        bad = copy.deepcopy(doc)
        edit(bad)
        with pytest.raises(ValidationError):
            S11Input.model_validate(bad)


def test_the_s09_shim_refuses_a_hand_off_that_disagrees_with_its_direction():
    ta = copy.deepcopy(s11_doc()["input"]["targets"][0]["target_assessment"])
    S09Output.model_validate(ta)
    ta["handoff"]["s11"]["direction"] = "increase"
    with pytest.raises(ValidationError):
        S09Output.model_validate(ta)
    ta["decision"] = "maybe"
    with pytest.raises(ValidationError):
        S09Output.model_validate(ta)


def test_mechanism_and_drugs_fda_rules():
    good = dict(compound="SYN-A", action_type="INHIBITOR", max_phase=4, mechanism_refs=["PMID:123"], trial_ids=["NCT00000001"], pin="SYN-CHEMBL-1")
    assert MechanismRow.model_validate(good).licence_class == "C"
    for edit in ({"max_phase": 5}, {"action_type": "inhibitor"}, {"mechanism_refs": ["???"]}, {"trial_ids": ["trial-1"]}, {"licence_class": "Z"}):
        with pytest.raises(ValidationError):
            MechanismRow.model_validate(dict(good, **edit))
    fda = dict(compound="SYN-A", application="NDA000001", first_approval="2005-03-01", pin="SYN-DRUGSFDA-1")
    DrugsFdaRecord.model_validate(fda)
    for edit in ({"application": "XYZ1"}, {"first_approval": "2005-02-30"}, {"first_approval": "March 2005"}):
        with pytest.raises(ValidationError):
            DrugsFdaRecord.model_validate(dict(fda, **edit))


def test_resource_pins_and_compound_references_and_predictions():
    pin = dict(name="chembl", version="SYN-1", released="2021-06-01", endpoint="synthetic:replay/chembl", retrieved_utc="2026-12-25", licence_class="C")
    ResourcePin.model_validate(pin)
    for edit in ({"retrieved_utc": "yesterday"}, {"licence_class": "Q"}, {"endpoint": "has space"}, {"released": "2021-99-01"}):
        with pytest.raises(ValidationError):
            ResourcePin.model_validate(dict(pin, **edit))
    CompoundRef(parent_chembl="CHEMBL25", inchikey="AAAAAAAAAAAAAA-BBBBBBBBBB-C")
    with pytest.raises(ValidationError):
        CompoundRef(parent_chembl="CHEMBL25", inchikey="bad shape")
    with pytest.raises(ValidationError):
        ImportedPrediction(compound="SYN-M", kg_cutoff="June 2021", source_ref="p1", pin="SYN-KG-1")


def test_models_are_immutable():
    ref = CompoundRef(parent_chembl="CHEMBL25")
    with pytest.raises(ValidationError):
        ref.parent_chembl = "CHEMBL26"  # type: ignore[misc]


def test_no_model_has_a_field_for_a_structure_a_dose_a_score_of_a_treatment_or_a_recommendation():
    import genoarch_compounds.models as models
    from genoarch_compounds import vocab
    from pydantic import BaseModel

    forbidden = set(vocab.FORBIDDEN_KEYS)
    for name in dir(models):
        cls = getattr(models, name)
        if isinstance(cls, type) and issubclass(cls, BaseModel) and cls is not BaseModel:
            for field in cls.model_fields:
                words = set(field.lower().split("_"))
                assert not (words & forbidden) or field in ("p_repro", "p_noise"), (name, field)


def test_every_input_row_carries_a_licence_class_and_a_source_pin_with_the_lane_default():
    from genoarch_compounds import ImportedPrediction, PathPath, SignatureHit

    rows = [
        MechanismRow.model_validate(dict(compound="SYN-A", pin="SYN-1")),
        DrugsFdaRecord.model_validate(dict(compound="SYN-A", application="NDA000001", first_approval="2005-03-01", pin="SYN-1")),
        PathPath.model_validate(dict(to_protein="SYN-P", hops=1, sign_agreement="agrees", compound="SYN-A", pin="SYN-1")),
        ImportedPrediction.model_validate(dict(compound="SYN-A", kg_cutoff="2021-06-01", source_ref="p1", pin="SYN-1")),
        SignatureHit.model_validate(dict(compound="SYN-A", permutation_null_exceeded=False, pin="SYN-1")),
    ]
    assert [r.licence_class for r in rows] == ["C", "A", "A", "D", "D"] and all(r.pin == "SYN-1" for r in rows)
    with pytest.raises(ValidationError):
        PathPath.model_validate(dict(to_protein="SYN-P", hops=1, sign_agreement="agrees", compound="SYN-A", pin="SYN-1", licence_class="Z"))
