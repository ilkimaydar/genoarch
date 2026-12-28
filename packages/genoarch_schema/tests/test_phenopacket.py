import copy
import json
import os
from pathlib import Path

import pytest
from genoarch_schema.canonical import canonical_json
from genoarch_schema.case import CaseSpec
from genoarch_schema.phenopacket import (
    DEFAULT_CREATED_BY,
    HP_RESOURCE,
    PHENOPACKET_RULES,
    PROFILE,
    REFUSALS,
    ImportReport,
    ImportResult,
    from_phenopacket,
    to_phenopacket,
)
from genoarch_schema.stage import AbstentionReason
from pydantic import ValidationError

from ._fixtures import AT, FIXTURES, error_types, minimal_case
from ._golden import assert_golden

STORE_DIR = os.environ.get("GENOARCH_PHENOPACKET_STORE_DIR")
CASE_ID = "case_synth00001"


def packet(name: str) -> dict:
    """One of the two tiny synthetic phenopackets in tests/fixtures/phenopackets (each file name says synthetic)."""
    return json.loads((FIXTURES / "phenopackets" / f"phenopacket_{name}.synthetic.json").read_text(encoding="utf-8"))


def imported(doc, **kwargs) -> ImportResult:
    return from_phenopacket(doc, case_id=kwargs.pop("case_id", CASE_ID), created_year=kwargs.pop("created_year", 2026), **kwargs)


def refusal_code(doc) -> str:
    result = imported(doc)
    assert result.case is None and result.report is None and result.refusal is not None
    assert result.refusal.reason is AbstentionReason.INPUT_OUT_OF_DOMAIN
    return result.refusal.code


def hp_terms(doc: dict, *, excluded: bool) -> set:
    return {f["type"]["id"] for f in doc["phenotypicFeatures"] if bool(f.get("excluded")) is excluded}


def spec(**overrides) -> CaseSpec:
    terms = [{"hpo_id": "HP:0001250", "status": "present"}, {"hpo_id": "HP:0001263", "status": "present"}, {"hpo_id": "HP:0001252", "status": "excluded"}]
    data = minimal_case(phenotype_terms=terms, sex="F")
    data.update(overrides)
    return CaseSpec.model_validate(data)


# ---- import: packet A and packet B -----------------------------------------------------------------------------------------


def test_packet_a_gives_present_and_excluded_terms_sex_and_the_hpo_version():
    result = imported(packet("a"))
    assert result.refusal is None and result.case.case_id == CASE_ID
    assert result.case.present_phenotypes == ["HP:0001250", "HP:0001252", "HP:0001263"]
    assert result.case.absent_phenotypes == ["HP:0001627"]
    assert result.case.sex == "F" and result.case.created_year == 2026 and result.case.requested_stages == ["phenotype_rank"]
    assert result.report.hpo_resource_version == "2024-02-27" and result.report.warnings == []
    assert result.report.spec_hash == result.case.spec_hash()
    assert result.report.hpo_terms_checked_against_release is False and result.report.profile == PROFILE


def test_packet_a_drops_exactly_its_ids_and_creator_and_nothing_answer_bearing():
    report = imported(packet("a")).report
    assert report.dropped == {"id": 1, "metaData.createdBy": 1, "subject.id": 1}
    assert report.identifier_class_dropped == ["id", "metaData.createdBy", "subject.id"]
    assert report.answer_bearing_fields_ignored == []


def test_packet_b_reports_what_it_dropped_ignored_and_warned_about():
    result = imported(packet("b"))
    case, report = result.case, result.report
    assert case.present_phenotypes == ["HP:0000252", "HP:0001250"] and case.absent_phenotypes == ["HP:0001627"] and case.sex == "unknown"
    assert {n.code: n.count for n in report.warnings} == {"HPO_VERSION_UNREADABLE": 1, "NON_HPO_FEATURE_DROPPED": 1, "SEX_FOLDED_TO_UNKNOWN": 1}
    assert report.hpo_resource_version is None
    assert report.answer_bearing_fields_ignored == [
        "diseases[].term.id", "diseases[].term.label", "interpretations[].diagnosis.disease.id", "interpretations[].diagnosis.disease.label",
        "interpretations[].progressStatus",
    ]
    assert report.identifier_class_dropped == [
        "biosamples[].id", "files[].uri", "id", "metaData.createdBy", "metaData.externalReferences[].description", "metaData.externalReferences[].id",
        "metaData.submittedBy", "subject.alternateIds[]", "subject.dateOfBirth", "subject.id", "subject.timeAtLastEncounter.age.iso8601duration",
    ]
    assert "phenotypicFeatures[].onset.ontologyClass.id" in report.dropped and "phenotypicFeatures[].modifiers[].id" in report.dropped
    assert not any(path.startswith("metaData.resources") for path in report.dropped)
    assert all(count == 1 for count in report.dropped.values()) and list(report.dropped) == sorted(report.dropped)


@pytest.mark.parametrize("name", ["a", "b"])
def test_nothing_identifying_in_the_file_reaches_the_result(name):
    doc = packet(name)
    text = imported(doc).model_dump_json()
    sentinels = [doc["id"], doc["subject"]["id"], doc["metaData"]["createdBy"], "SYNTHETIC DISEASE B", "SYNTHETIC-ALT-ID-B", "SYNTHETIC-REF-B", "2001-02-03"]
    assert [s for s in sentinels if s in text] == []


def test_the_import_uses_the_callers_pseudonymous_case_id_year_stages_and_refs():
    result = imported(packet("a"), case_id="case_other00002", created_year=2031, requested_stages=["variant_frequency", "phenotype_rank"],
                      knowledge_asof="2026-12-01", f1_case_ref="F1-SYNTH-0002")
    case = result.case
    assert (case.case_id, case.created_year, case.knowledge_asof, case.f1_case_ref) == ("case_other00002", 2031, "2026-12-01", "F1-SYNTH-0002")
    assert case.requested_stages == ["phenotype_rank", "variant_frequency"]


def test_duplicate_features_collapse_and_order_in_the_file_does_not_matter():
    doc = packet("a")
    shuffled = copy.deepcopy(doc)
    shuffled["phenotypicFeatures"] = list(reversed(doc["phenotypicFeatures"])) + doc["phenotypicFeatures"][:2]
    assert imported(shuffled).case.spec_hash() == imported(doc).case.spec_hash()


def test_non_hpo_features_are_dropped_with_a_count_not_refused():
    doc = packet("a")
    doc["phenotypicFeatures"] += [{"type": {"id": "MONDO:0000001"}}, {"type": {"id": "UPHENO:0001001"}, "excluded": True}]
    result = imported(doc)
    assert result.case.present_phenotypes == ["HP:0001250", "HP:0001252", "HP:0001263"]
    assert [(n.code, n.count) for n in result.report.warnings] == [("NON_HPO_FEATURE_DROPPED", 2)]


@pytest.mark.parametrize(
    ("raw", "sex", "warned"),
    [
        ("FEMALE", "F", False), ("MALE", "M", False), ("UNKNOWN_SEX", "unknown", False), (None, "unknown", False), ("OTHER_SEX", "unknown", True),
        ("female", "unknown", True),
    ],
)
def test_sex_is_mapped_and_unknown_values_are_folded_with_a_warning(raw, sex, warned):
    doc = packet("a")
    if raw is None:
        del doc["subject"]["sex"]
    else:
        doc["subject"]["sex"] = raw
    result = imported(doc)
    assert result.case.sex == sex
    assert ("SEX_FOLDED_TO_UNKNOWN" in [n.code for n in result.report.warnings]) is warned


def test_dropped_paths_hide_keys_that_are_not_short_identifiers():
    doc = packet("a")
    doc["subject"]["Jane Q Public"] = 1
    doc["subject"]["x" + AT + "y.invalid"] = 2
    doc["subject"]["k" * 41] = 3
    doc["extra"] = {}
    doc["list"] = []
    report = imported(doc).report
    assert report.dropped["subject.<invalid_key>"] == 3 and report.dropped["extra"] == 1 and report.dropped["list[]"] == 1
    assert all(" " not in path and AT not in path for path in report.dropped)


def test_a_file_with_very_many_paths_is_cut_off_with_a_counted_remainder():
    doc = packet("a")
    doc["bulk"] = {f"key_{i:03d}": i for i in range(300)}
    report = imported(doc).report
    assert len(report.dropped) == 201 and report.dropped["<other_paths>"] == 300 + 3 - 200


def test_very_deep_nesting_is_reported_not_followed():
    doc = packet("a")
    node = doc["extra"] = {}
    for _ in range(100):
        node["n"] = {}
        node = node["n"]
    assert any(path.endswith(".<too_deep>") for path in imported(doc).report.dropped)


def test_report_and_result_round_trip_through_json():
    result = imported(packet("b"))
    assert ImportResult.model_validate_json(result.model_dump_json()) == result
    assert ImportReport.model_validate(result.report.model_dump()) == result.report


# ---- import: refusals ------------------------------------------------------------------------------------------------------


def test_every_refusal_code_has_a_text_and_each_appears_in_a_test_below():
    assert sorted(REFUSALS) == ["E_CASESPEC", "E_COHORT", "E_CONTRADICTION", "E_DOCUMENT", "E_FAMILY", "E_TERM", "E_VERSION"]
    source = Path(__file__).read_text(encoding="utf-8")
    assert all(source.count(f'"{code}"') >= 2 for code in REFUSALS)


@pytest.mark.parametrize("doc", [[], "text", None, 3])
def test_a_document_that_is_not_an_object_is_refused_as_e_document(doc):
    assert refusal_code(doc) == "E_DOCUMENT"


def test_a_features_value_that_is_not_a_list_is_refused_as_e_document():
    doc = packet("a")
    doc["phenotypicFeatures"] = {"type": {"id": "HP:0001250"}}
    assert refusal_code(doc) == "E_DOCUMENT"


def test_a_cohort_is_refused_as_e_cohort():
    assert refusal_code({"id": "c", "members": [packet("a")], "metaData": {"phenopacketSchemaVersion": "2.0"}}) == "E_COHORT"


def test_a_family_is_refused_as_e_family():
    assert refusal_code({"id": "f", "proband": packet("a"), "relatives": [], "metaData": {"phenopacketSchemaVersion": "2.0"}}) == "E_FAMILY"


@pytest.mark.parametrize("version", ["1.0.0", "", None, 2, "v2"])
def test_a_schema_version_that_is_not_2_x_is_refused_as_e_version(version):
    doc = packet("a")
    doc["metaData"]["phenopacketSchemaVersion"] = version
    assert refusal_code(doc) == "E_VERSION"


@pytest.mark.parametrize("meta", [None, {}, [], "x"])
def test_a_missing_or_unreadable_metadata_is_refused_as_e_version(meta):
    doc = packet("a")
    doc["metaData"] = meta
    assert refusal_code(doc) == "E_VERSION"


@pytest.mark.parametrize(
    "feature",
    [
        {}, {"type": None}, {"type": {}}, {"type": {"id": 12}}, "HP:0001250", {"type": {"id": "HP:123"}}, {"type": {"id": "HP:00012500"}},
        {"type": {"id": "HP:0001250 "}}, {"type": {"id": "HP:000125X"}}, {"type": {"id": "HP:0001250"}, "excluded": "true"},
        {"type": {"id": "HP:0001250"}, "excluded": 1},
    ],
)
def test_a_malformed_feature_is_refused_as_e_term_with_its_index_only(feature):
    doc = packet("a")
    doc["phenotypicFeatures"].insert(2, feature)
    refusal = imported(doc).refusal
    assert refusal.code == "E_TERM" and refusal.detail == f"E_TERM: {REFUSALS['E_TERM']} (at phenotypicFeatures[2])"


def test_a_term_that_is_both_present_and_excluded_is_refused_as_e_contradiction():
    doc = packet("a")
    doc["phenotypicFeatures"].append({"type": {"id": "HP:0001250"}, "excluded": True})
    assert refusal_code(doc) == "E_CONTRADICTION"


def test_more_present_terms_than_the_casespec_cap_is_refused_as_e_casespec():
    doc = packet("a")
    doc["phenotypicFeatures"] = [{"type": {"id": f"HP:{n:07d}"}} for n in range(1, 62)]
    result = imported(doc)
    assert result.refusal.code == "E_CASESPEC" and "CS-09" in result.refusal.detail


def test_a_refusal_is_a_valid_abstention_with_the_code_and_no_actions():
    refusal = imported({"members": []}).refusal
    assert refusal.reason is AbstentionReason.INPUT_OUT_OF_DOMAIN and refusal.detail.startswith("E_COHORT: ") and refusal.resolves_with == []


@pytest.mark.parametrize(
    "change",
    [
        {"case_id": "not-a-case-id"}, {"case_id": "case_5551234567"}, {"created_year": 1999}, {"created_year": "2026"}, {"requested_stages": []},
        {"knowledge_asof": "2026-02-30"},
    ],
)
def test_a_bad_caller_argument_raises_instead_of_producing_a_refusal(change):
    with pytest.raises(ValidationError):
        imported(packet("a"), **change)


def test_a_refusal_never_contains_values_from_the_file():
    doc = packet("b")
    doc["phenotypicFeatures"].append({"type": {"id": "HP:SYNTHETIC-BAD-ID"}})
    detail = imported(doc).refusal.detail
    assert "SYNTHETIC" not in detail and "HP:" not in detail


# ---- export ----------------------------------------------------------------------------------------------------------------


def test_the_export_has_the_documented_shape():
    out = to_phenopacket(spec(), hpo_version="2024-02-27")
    assert list(out) == ["id", "subject", "phenotypicFeatures", "metaData"]
    assert out["id"] == CASE_ID and out["subject"] == {"id": CASE_ID, "sex": "FEMALE"}
    assert out["phenotypicFeatures"] == [
        {"type": {"id": "HP:0001250"}}, {"type": {"id": "HP:0001263"}}, {"type": {"id": "HP:0001252"}, "excluded": True},
    ]
    meta = out["metaData"]
    assert meta["created"] == "2026-01-01T00:00:00Z" and meta["createdBy"] == DEFAULT_CREATED_BY and meta["phenopacketSchemaVersion"] == "2.0"
    assert meta["resources"] == [{**HP_RESOURCE, "version": "2024-02-27"}]


def test_export_matches_the_golden_file():
    assert_golden("phenopacket_export.canonical.json", canonical_json(to_phenopacket(spec(), hpo_version="2024-02-27")) + "\n")


def test_export_uses_year_precision_unless_a_timestamp_is_injected():
    assert to_phenopacket(spec(created_year=2031), hpo_version="2024-02-27")["metaData"]["created"] == "2031-01-01T00:00:00Z"
    assert to_phenopacket(spec(), hpo_version="2024-02-27", created="2026-12-23T10:00:00Z")["metaData"]["created"] == "2026-12-23T10:00:00Z"


def test_export_is_deterministic_and_does_not_change_the_case():
    case = spec()
    before = case.spec_hash()
    assert to_phenopacket(case, hpo_version="2024-02-27") == to_phenopacket(case, hpo_version="2024-02-27")
    assert case.spec_hash() == before


@pytest.mark.parametrize(("sex", "expected"), [("F", "FEMALE"), ("M", "MALE"), ("unknown", "UNKNOWN_SEX")])
def test_export_maps_sex(sex, expected):
    assert to_phenopacket(spec(sex=sex), hpo_version="2024-02-27")["subject"]["sex"] == expected


def test_export_ids_default_to_the_case_id_and_can_be_set():
    out = to_phenopacket(spec(), hpo_version="2024-02-27", packet_id="PACKET-1", subject_id="SUBJECT-1", created_by="udp test tool")
    assert (out["id"], out["subject"]["id"], out["metaData"]["createdBy"]) == ("PACKET-1", "SUBJECT-1", "udp test tool")
    assert to_phenopacket(spec(), hpo_version="2024-02-27", packet_id="PACKET-1")["subject"]["id"] == "PACKET-1"


def test_export_of_a_case_without_terms_has_an_empty_feature_list():
    case = CaseSpec.model_validate(minimal_case())
    assert to_phenopacket(case, hpo_version="2024-02-27")["phenotypicFeatures"] == []


def test_the_hpo_version_has_no_default():
    with pytest.raises(TypeError):
        to_phenopacket(spec())  # type: ignore[call-arg]


@pytest.mark.parametrize(
    "change",
    [
        {"hpo_version": ""}, {"hpo_version": "a" + AT + "b.invalid"}, {"hpo_version": "http://example.invalid/hp"}, {"hpo_version": "x" * 65},
        {"created_by": "Jane" + AT + "example.org"}, {"created_by": ""}, {"created_by": "has/slash"}, {"packet_id": "has space"}, {"packet_id": "5551234567"},
        {"subject_id": "MRN12345678"}, {"created": "2026-01-01"}, {"created": "2026-01-01T00:00:00+01:00"}, {"created": "2026-01-01T00:00:00.5Z"},
        {"packet_id": 7}, {"created": 5},
    ],
)
def test_export_parameters_must_be_plain_labels_or_ids_and_a_utc_timestamp(change):
    kwargs = {"hpo_version": "2024-02-27", **change}
    with pytest.raises(ValueError) as caught:
        to_phenopacket(spec(), **kwargs)
    assert not any(str(value) in str(caught.value) for value in change.values() if isinstance(value, str) and len(value) > 3)


# ---- round trips -----------------------------------------------------------------------------------------------------------


def test_export_then_import_keeps_terms_sex_and_the_spec_hash():
    case = spec()
    back = imported(to_phenopacket(case, hpo_version="2024-02-27"))
    assert back.case.spec_hash() == case.spec_hash() and back.case == case
    assert back.report.hpo_resource_version == "2024-02-27" and back.report.warnings == []


def test_import_then_export_keeps_the_hp_features_of_packet_a():
    doc = packet("a")
    out = to_phenopacket(imported(doc).case, hpo_version="2024-02-27")
    assert hp_terms(out, excluded=False) == hp_terms(doc, excluded=False) and hp_terms(out, excluded=True) == hp_terms(doc, excluded=True)
    assert out["subject"]["sex"] == doc["subject"]["sex"]


def test_export_of_an_imported_packet_reports_only_the_dropped_ids_when_read_again():
    report = imported(to_phenopacket(imported(packet("b")).case, hpo_version="2024-02-27")).report
    assert report.dropped == {"id": 1, "metaData.createdBy": 1, "subject.id": 1}


def test_an_import_result_needs_exactly_one_of_case_and_refusal_as_ph_01():
    ok = imported(packet("a"))
    bad = imported({"members": []})
    for kwargs in ({}, {"case": ok.case, "report": ok.report, "refusal": bad.refusal}, {"case": ok.case}, {"refusal": bad.refusal, "report": ok.report}):
        with pytest.raises(ValidationError) as caught:
            ImportResult.model_validate(kwargs)
        assert error_types(caught.value) == ["PH-01"]
    assert sorted(PHENOPACKET_RULES) == ["PH-01"]


# ---- Phenopacket Store sample (optional) -----------------------------------------------------------------------------------


@pytest.mark.skipif(not STORE_DIR, reason="set GENOARCH_PHENOPACKET_STORE_DIR to a Phenopacket Store release folder to check a sample of real files")
def test_a_sample_of_phenopacket_store_files_imports_and_round_trips():
    files = sorted(Path(STORE_DIR).glob("*/*.json"))
    sample = files[::100]
    assert len(sample) >= 5, "the folder holds too few files for a sample"
    refused = []
    for number, path in enumerate(sample):
        doc = json.loads(path.read_text(encoding="utf-8"))
        result = from_phenopacket(doc, case_id=f"case_synth{number:08d}", created_year=2024)
        if result.refusal is not None:
            refused.append(result.refusal.code)
            continue
        features = doc["phenotypicFeatures"]
        assert set(result.case.present_phenotypes) == {f["type"]["id"] for f in features if not f.get("excluded") and f["type"]["id"].startswith("HP:")}
        assert set(result.case.absent_phenotypes) == {f["type"]["id"] for f in features if f.get("excluded") and f["type"]["id"].startswith("HP:")}
        version = result.report.hpo_resource_version
        assert version is not None
        back = from_phenopacket(to_phenopacket(result.case, hpo_version=version), case_id=result.case.case_id, created_year=2024)
        assert back.case.spec_hash() == result.case.spec_hash()
        text = result.model_dump_json()
        identifying = [doc.get("id"), doc.get("subject", {}).get("id"), doc.get("metaData", {}).get("createdBy")]
        assert not any(isinstance(v, str) and len(v) >= 6 and v in text for v in identifying)
    assert set(refused) <= {"E_CASESPEC"}
