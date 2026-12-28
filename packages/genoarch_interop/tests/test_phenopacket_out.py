"""The level-1 exporter: structure, sidecar, loss manifest, notice, hash, and the round trip through the importer."""

import json

import pytest
from genoarch_interop import (
    PROFILE_OUT,
    RUO_NOTICE,
    ExportRefused,
    export_id,
    export_level1,
    import_phenopacket,
    lost_fields,
)
from genoarch_interop import abstention as ab
from genoarch_schema import CaseSpec, canonical_json, sha256_hex

from .helpers import fixture_json, genomic_interpretation, phenopacket, trio_family, vcf_record

HPO = "2026-12-09"


def case_from(doc, case_id="case_synth00001", **kw):
    result = import_phenopacket(doc, case_id=case_id, created_year=2026, **kw)
    assert result.case is not None, result.refusal
    return result.case


def measured_loss(original: CaseSpec, again: CaseSpec) -> set:
    a, b = original.question_view(), again.question_view()
    return {k for k in a if a[k] != b[k]}


PLAIN = phenopacket(present=("HP:0001250", "HP:0001263"), excluded=("HP:0001252",))
FAMILY = trio_family(phenopacket(variants=[genomic_interpretation(vcf=vcf_record())]), consanguinity=True)


def test_level1_artefact_holds_terms_sex_and_metadata_only():
    out = export_level1(case_from(PLAIN), hpo_version=HPO)
    a = out.artefact
    assert set(a) == {"id", "subject", "phenotypicFeatures", "metaData", "interpretations"}
    assert a["subject"] == {"id": a["id"], "sex": "FEMALE"}
    assert [(f["type"]["id"], f.get("excluded", False)) for f in a["phenotypicFeatures"]] == [
        ("HP:0001250", False),
        ("HP:0001263", False),
        ("HP:0001252", True),
    ]
    assert a["metaData"]["phenopacketSchemaVersion"] == "2.0" and a["metaData"]["resources"][0]["version"] == HPO


def test_no_diagnosis_and_the_one_interpretation_is_unsolved():
    out = export_level1(case_from(FAMILY), hpo_version=HPO)
    text = json.dumps(out.artefact)
    assert out.artefact["interpretations"] == [{"id": "interp-1", "progressStatus": "UNSOLVED"}]
    for word in ('"diagnosis"', "genomicInterpretations", "variationDescriptor", "vcfRecord", "CAUSATIVE"):
        assert word not in text
    assert '"SOLVED"' not in text and text.count("SOLVED") == 1


def test_the_research_use_notice_is_in_the_file_the_sidecar_and_the_result():
    out = export_level1(case_from(PLAIN), hpo_version=HPO)
    refs = out.artefact["metaData"]["externalReferences"]
    assert refs == [{"id": "udp:ruo-notice", "description": RUO_NOTICE}] and out.ruo_notice == RUO_NOTICE and out.sidecar["ruo"] is True
    assert "Research use only" in RUO_NOTICE and "not a diagnosis" in RUO_NOTICE.lower()


def test_the_export_id_is_derived_never_the_callers_id_and_not_a_function_of_it():
    a = export_level1(case_from(PLAIN, case_id="case_synth00001"), hpo_version=HPO)
    b = export_level1(case_from(PLAIN, case_id="case_synth00002"), hpo_version=HPO)
    assert a.artefact["id"].startswith("exp_") and len(a.artefact["id"]) == 20
    assert a.artefact["id"] == b.artefact["id"] == export_id(case_from(PLAIN))
    assert "case_synth00001" not in json.dumps(a.to_dict())
    other = export_level1(case_from(phenopacket(present=("HP:0001250",))), hpo_version=HPO)
    assert other.artefact["id"] != a.artefact["id"]


def test_the_sidecar_names_what_did_not_travel_and_holds_no_values():
    case = case_from(FAMILY)
    out = export_level1(case, hpo_version=HPO)
    assert out.sidecar["profile"] == PROFILE_OUT == "phenopacket-v2/out/1" and out.sidecar["level"] == 1
    assert out.sidecar["spec_hash"] == case.spec_hash() and out.sidecar["hpo_resource_version"] == HPO and out.sidecar["schema_version"] == "2.0"
    assert out.sidecar["not_exported"] == ["assembly", "pedigree", "variants"]
    assert out.sidecar["run_options"] == {"requested_stages": ["phenotype_rank"], "engine_mode": "blended", "universe": ["DECIPHER", "OMIM", "ORPHA"]}
    shown = json.dumps(out.to_dict())
    for value in ("7-100000100-C-T", "GRCh38", "SYN-P", "SYN-F", '"father"', '"affected"'):
        assert value not in shown


def test_the_loss_manifest_lists_each_field_that_held_data_with_a_reason():
    out = export_level1(case_from(FAMILY), hpo_version=HPO)
    assert out.loss_manifest == [{"field": f, "reason": "no_slot_at_level_1"} for f in ("assembly", "pedigree", "variants")]
    assert export_level1(case_from(PLAIN), hpo_version=HPO).loss_manifest == []


@pytest.mark.parametrize(("doc", "expected"), [(PLAIN, set()), (FAMILY, {"assembly", "pedigree", "variants"}), (trio_family(), {"pedigree"})])
def test_the_manifest_equals_the_loss_measured_by_a_round_trip(doc, expected):
    case = case_from(doc)
    out = export_level1(case, hpo_version=HPO)
    again = case_from(out.artefact, case_id="case_synth00003")
    assert {m["field"] for m in out.loss_manifest} == measured_loss(case, again) == expected == set(lost_fields(case))


def test_the_round_trip_keeps_term_sets_and_the_question_view_hash_for_a_phenotype_only_case():
    case = case_from(PLAIN)
    again = case_from(export_level1(case, hpo_version=HPO).artefact, case_id="case_synth00009")
    assert again.spec_hash() == case.spec_hash() and sha256_hex(again.question_view()) == sha256_hex(case.question_view())
    assert [(t.hpo_id, t.status) for t in again.phenotype_terms] == [(t.hpo_id, t.status) for t in case.phenotype_terms]


def test_consanguinity_from_a_family_travels_as_a_term_and_comes_back_as_a_term():
    case = case_from(trio_family(consanguinity=True))
    exported = export_level1(case, hpo_version=HPO).artefact
    assert "HP:0025820" in [f["type"]["id"] for f in exported["phenotypicFeatures"]]
    assert "HP:0025820" in [t.hpo_id for t in case_from(exported).phenotype_terms]


def test_the_importer_reads_its_own_export_and_lists_only_our_fields_as_dropped():
    exported = export_level1(case_from(PLAIN), hpo_version=HPO).artefact
    result = import_phenopacket(exported, case_id="case_synth00004", created_year=2026)
    assert result.refusal is None and result.report["refusals"] == []
    assert set(result.report["dropped"]) <= {
        "id",
        "subject.id",
        "interpretations[].id",
        "interpretations[].progressStatus",
        "metaData.createdBy",
        "metaData.externalReferences[].id",
        "metaData.externalReferences[].description",
    }


def test_the_export_is_byte_identical_twice_and_the_hash_covers_all_four_parts():
    case = case_from(FAMILY)
    a, b = export_level1(case, hpo_version=HPO), export_level1(case, hpo_version=HPO)
    assert a.to_json() == b.to_json() and a.to_json() == canonical_json(a.to_dict())
    body = {"artefact": a.artefact, "sidecar": a.sidecar, "loss_manifest": a.loss_manifest, "ruo_notice": a.ruo_notice}
    assert a.content_sha256 == sha256_hex(body) and len(a.content_sha256) == 64
    assert export_level1(case, hpo_version="2026-11-01").content_sha256 != a.content_sha256


def test_level_two_and_other_levels_are_refused_with_a_code():
    for level in (2, 0, 3):
        with pytest.raises(ExportRefused) as info:
            export_level1(case_from(PLAIN), hpo_version=HPO, level=level)
        assert info.value.code == "E_LEVEL_NOT_BUILT" and "S08" in str(info.value)


def test_the_created_date_is_year_precision_and_the_creator_is_not_a_person():
    out = export_level1(case_from(PLAIN), hpo_version=HPO)
    assert out.artefact["metaData"]["created"] == "2026-01-01T00:00:00Z" and out.artefact["metaData"]["createdBy"].startswith("genoarch_interop ")


@pytest.mark.parametrize(("sex", "word"), [("FEMALE", "FEMALE"), ("MALE", "MALE"), ("UNKNOWN_SEX", "UNKNOWN_SEX")])
def test_sex_words(sex, word):
    assert export_level1(case_from(phenopacket(sex=sex)), hpo_version=HPO).artefact["subject"]["sex"] == word


def test_stage_entries_travel_in_the_sidecar_and_obey_the_cascade():
    stages = [
        {"stage": "phenotype_rank", "status": "SUCCEEDED", "output_hash": "a" * 64, "ledger": {"guarantee": "stratum", "n_cal": 100}},
        {"stage": "pathogenicity", "status": "ABSTAINED", "abstention": {"code": "NO_EVIDENCE", "message": "no usable evidence", "resolves_with": []}},
        {"stage": "routing", "status": "SKIPPED"},
    ]
    out = export_level1(case_from(PLAIN), hpo_version=HPO, stages=stages)
    assert ab.check_cascade(stages, out.sidecar["stages"]) == []
    by = {e["stage"]: e for e in out.sidecar["stages"]}
    assert (
        by["pathogenicity"]["abstention"]["code"] == "NO_EVIDENCE"
        and "result_ref" not in by["pathogenicity"]
        and by["phenotype_rank"]["ledger"]["n_cal"] == 100
    )
    assert "stages" not in export_level1(case_from(PLAIN), hpo_version=HPO).sidecar


def test_a_stage_that_cannot_be_exported_honestly_stops_the_export():
    with pytest.raises(ab.ConversionError):
        export_level1(case_from(PLAIN), hpo_version=HPO, stages=[{"stage": "pathogenicity", "status": "ABSTAINED"}])


def test_lost_fields_names_only_fields_that_hold_something():
    base = case_from(PLAIN)
    assert lost_fields(base) == []
    data = base.model_dump(mode="json")
    data.update(inheritance_models=["AD"], onset_hpo="HP:0003593", modifier_hpo=["HP:0012825"])
    assert lost_fields(CaseSpec.model_validate(data)) == ["inheritance_models", "modifier_hpo", "onset_hpo"]


def test_strict_protobuf_parse_when_the_phenopackets_package_is_installed():
    pytest.importorskip("phenopackets", reason="the optional `strict` extra (phenopackets) is not installed")
    from google.protobuf import json_format
    from phenopackets import Phenopacket

    out = export_level1(case_from(FAMILY), hpo_version=HPO)
    json_format.Parse(json.dumps(out.artefact), Phenopacket())


def test_the_planted_family_exports_without_any_planted_value():
    case = case_from(fixture_json("phenopackets", "family_planted.synthetic.json"))
    shown = export_level1(case, hpo_version=HPO).to_json()
    for seed in ("SYN-I16", "ZQX", "1970", "SYN-ALT", "SYN-CURATOR", "placeholder disease", "MONDO"):
        assert seed not in shown
