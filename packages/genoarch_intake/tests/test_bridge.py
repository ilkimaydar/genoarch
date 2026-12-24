"""Tests for the bridge from the IMP06 case file to the shipped IMP01 contracts. Every input is SYNTHETIC."""
import copy
import json

import pytest
from genoarch_intake import bridge
from genoarch_intake._models import safe_error_paths
from genoarch_intake.bridge import (
    DEFAULT_REQUESTED_STAGES,
    MAX_FILE_CHARS,
    MOVED_KEYS,
    REFUSAL_MESSAGES,
    BridgeRefusal,
    BridgeResult,
    SourceIntake,
    SourceSpec,
    convert,
    convert_text,
    derive_case_id,
    hgvs_g_to_key,
    triage_file,
)
from genoarch_intake.engine import RuleEngine
from genoarch_schema import CaseIntake, CaseSpec, TriageConfig, canonical_json, completeness_triage
from genoarch_schema import triage_raw as schema_triage_raw
from genoarch_schema._types import safe_error_paths as schema_safe_error_paths
from pydantic import ValidationError

from ._fixtures import envelope, example, pair

SECRET = "SYNTH SECRET MARKER 7431"


def set_path(doc, path, value):
    """Set a dotted path in nested dicts and lists (`case_intake.prior_tests.0.method`)."""
    parts = path.split(".")
    node = doc
    for part in parts[:-1]:
        node = node[int(part)] if isinstance(node, list) else node[part]
    if isinstance(node, list):
        node[int(parts[-1])] = value
    else:
        node[parts[-1]] = value
    return doc


def delete_path(doc, path):
    parts = path.split(".")
    node = doc
    for part in parts[:-1]:
        node = node[int(part)] if isinstance(node, list) else node[part]
    del node[parts[-1]]
    return doc


def refused(doc, code, **kwargs):
    result = convert(doc, **kwargs)
    assert not result.ok and result.case is None and result.intake is None
    assert result.refusal is not None and result.refusal.code == code, result.refusal
    return result.refusal


# ---- shapes of the result --------------------------------------------------------------------------------------------------------
def test_example_complete_converts():
    result = convert(pair("complete"))
    assert result.ok and result.refusal is None
    assert isinstance(result.case, CaseSpec) and isinstance(result.intake, CaseIntake)
    assert result.shape == "pair" and result.label is None


def test_conversion_maps_every_field():
    result = convert(pair("complete"))
    case, intake = result.case, result.intake
    assert case.schema_version == "2.0" and case.created_year == 2026 == intake.intake_year
    assert case.f1_case_ref == "SYNTH-BASE-0001"
    assert case.present_phenotypes == sorted(["HP:0001250", "HP:0001263", "HP:0001252", "HP:0000252", "HP:0001249"])
    assert case.absent_phenotypes == sorted(["HP:0001627", "HP:0000365"])
    assert [v.key for v in case.variants] == ["1-100000001-A-G"]
    assert case.variants[0].calls == {"P": "nocall"}
    assert case.assembly == "GRCh38" and case.sex == "F" and case.onset_hpo == "HP:0003593"
    assert case.inheritance_models == ["unknown"]
    assert case.prior_tests_status == "LISTED" and [t.test_id for t in case.prior_tests] == ["T01", "T02"]
    assert case.requested_stages == ["case_intake"]
    assert intake.f1_gate == "OPEN" and intake.prior_variants_status == "NONE_REPORTED" and intake.ancestry_status


def test_notes_say_what_was_chosen():
    assert convert(pair("complete")).notes == [
        "PRIOR_TESTS_MOVED_TO_CASE_SPEC", "CREATED_YEAR_FROM_INTAKE_YEAR", "INHERITANCE_WRAPPED_IN_LIST", "VARIANT_CALLS_SET_NOCALL", "CASE_ID_DERIVED",
        "REQUESTED_STAGES_DEFAULTED",
    ]


def test_notes_without_variants_have_no_call_note():
    doc = pair("complete")
    doc["case_spec"]["variants"] = []
    assert "VARIANT_CALLS_SET_NOCALL" not in convert(doc).notes


def test_notes_for_supplied_arguments():
    notes = convert(pair("complete"), case_id="case_abcdefgh", requested_stages=["s01", "s03"]).notes
    assert "CASE_ID_SUPPLIED" in notes and "REQUESTED_STAGES_SUPPLIED" in notes
    assert "CASE_ID_DERIVED" not in notes and "REQUESTED_STAGES_DEFAULTED" not in notes


@pytest.mark.parametrize("name", ["complete", "incomplete", "hold"])
def test_every_accepted_example_converts_and_triages(name):
    result = convert(example(name))
    assert result.ok, result.refusal
    assert result.label is not None and result.label.startswith("SYNTHETIC - ")
    triaged = RuleEngine().triage(result.case, result.intake)
    assert triaged.verdict == {"complete": "READY", "incomplete": "READY_WITH_LIMITS", "hold": "HOLD"}[name]


def test_schema_violation_example_is_refused_with_the_s19_paths():
    refusal = refused(example("schema_violation"), "INTAKE_SHAPE_INVALID")
    assert refusal.paths == ["case_intake.patient_name", "case_intake.prior_tests.0.method"]


def test_example_with_label_is_not_an_envelope():
    result = convert(example("complete"))
    assert result.shape == "pair"
    assert result.label == "SYNTHETIC - not real patient data"


def test_page_envelope_converts_and_keeps_the_label():
    result = convert(envelope("incomplete"))
    assert result.ok and result.shape == "envelope"
    assert result.label == "SYNTHETIC - not real patient data"
    assert result.case.f1_case_ref == "SYNTH-INCOMPLETE-0002"


def test_envelope_and_pair_give_the_same_objects():
    assert convert(envelope("complete")).case == convert(pair("complete")).case
    assert convert(envelope("complete")).intake == convert(pair("complete")).intake


def test_converted_objects_equal_a_hand_built_pair():
    """The bridge result equals the CaseSpec and CaseIntake one would write by hand for the same case."""
    source = pair("complete")
    intake_raw = {k: v for k, v in source["case_intake"].items() if k not in MOVED_KEYS}
    spec = source["case_spec"]
    by_hand = CaseSpec.model_validate(
        {
            "case_id": derive_case_id("SYNTH-BASE-0001"), "created_year": 2026, "f1_case_ref": "SYNTH-BASE-0001",
            "phenotype_terms": [{"hpo_id": h, "status": "present"} for h in spec["present_phenotypes"]]
            + [{"hpo_id": h, "status": "excluded"} for h in spec["absent_phenotypes"]],
            "onset_hpo": spec["onset_hpo"], "sex": spec["sex"], "assembly": spec["assembly"], "inheritance_models": ["unknown"],
            "variants": [{"key": "1-100000001-A-G", "calls": {"P": "nocall"}}], "prior_tests_status": "LISTED",
            "prior_tests": source["case_intake"]["prior_tests"], "requested_stages": ["case_intake"],
        }
    )
    result = convert(source)
    assert result.case == by_hand
    assert canonical_json(result.intake) == canonical_json(CaseIntake.model_validate(intake_raw))


def test_triage_of_the_converted_pair_matches_the_shipped_triage():
    result = convert(pair("incomplete"))
    assert canonical_json(RuleEngine().triage(result.case, result.intake)) == canonical_json(completeness_triage(result.case, result.intake))


def test_shipped_triage_raw_rejects_the_same_file():
    """The reason for the bridge: the shipped triage_raw answers HOLD_SCHEMA for the page's shape."""
    doc = pair("complete")
    shipped = schema_triage_raw(doc["case_spec"], doc["case_intake"])
    assert shipped.abstention is not None and shipped.abstention.code == "HOLD_SCHEMA"
    assert convert(doc).ok


def test_result_needs_exactly_one_outcome():
    with pytest.raises(ValidationError):
        BridgeResult()
    ok = convert(pair("complete"))
    with pytest.raises(ValidationError):
        BridgeResult(case=ok.case, intake=ok.intake, refusal=BridgeRefusal(code="NOT_AN_OBJECT", message="x", paths=["<model>"]))


def test_results_are_frozen():
    result = convert(pair("complete"))
    with pytest.raises(ValidationError):
        result.notes = []  # type: ignore[misc]


# ---- the two source models ------------------------------------------------------------------------------------------------------
def test_source_intake_is_the_shipped_intake_plus_the_moved_keys():
    assert set(SourceIntake.model_fields) == set(CaseIntake.model_fields) | set(MOVED_KEYS)
    assert not set(MOVED_KEYS) & set(CaseIntake.model_fields)


def test_source_spec_has_the_s19_reference_keys():
    assert list(SourceSpec.model_fields) == [
        "schema_version", "present_phenotypes", "absent_phenotypes", "variants", "assembly", "inheritance", "sex", "onset_hpo",
    ]


def test_moved_keys_exist_on_the_shipped_case_spec():
    assert set(MOVED_KEYS) <= set(CaseSpec.model_fields)


def test_safe_paths_agree_with_the_shipped_helper():
    for bad in ({"sex": "Q", "extra key": 1}, {"present_phenotypes": ["x"], "variants": [3]}, []):
        with pytest.raises(ValidationError) as caught:
            SourceSpec.model_validate(bad)
        assert safe_error_paths(caught.value) == schema_safe_error_paths(caught.value)


# ---- not a case file ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("value", [[], "text", 5, None, 1.5, True])
def test_not_an_object(value):
    assert refused(value, "NOT_AN_OBJECT").paths == ["<model>"]


@pytest.mark.parametrize("value", [{}, {"x": 1}, {"provenance": {}}])
def test_not_a_case_file(value):
    assert refused(value, "NOT_A_CASE_FILE").paths == ["<model>"]


@pytest.mark.parametrize("missing", ["case_spec", "case_intake"])
def test_part_missing(missing):
    doc = envelope()
    del doc[missing]
    assert refused(doc, "PART_MISSING").paths == [missing]


def test_both_parts_missing_with_a_file_type():
    assert refused({"file_type": "genoarch.case_intake"}, "PART_MISSING").paths == ["case_intake", "case_spec"]


# ---- the envelope ---------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "edit, path",
    [
        (("file_type", "genoarch.other"), "file_type"),
        (("file_version", "2.0"), "file_version"),
        (("file_version", 1.0), "file_version"),
        (("research_use_only", "x" * 301), "research_use_only"),
        (("research_use_only", 5), "research_use_only"),
        (("_label", "not synthetic"), "_label"),
        (("_label", "SYNTHETIC - " + "x" * 81), "_label"),
        (("_label", 7), "_label"),
        (("provenance", "text"), "provenance"),
        (("provenance", {"tool": "ok", "extra": "x"}), "provenance.extra"),
        (("provenance", {"tool": ""}), "provenance.tool"),
        (("provenance", {"tool": "bad/tool"}), "provenance.tool"),
        (("provenance", {"tool": "ok", "hpo_ontology_version": 3}), "provenance.hpo_ontology_version"),
        (("surprise", 1), "surprise"),
    ],
)
def test_envelope_problems(edit, path):
    doc = envelope()
    doc[edit[0]] = edit[1]
    refusal = refused(doc, "ENVELOPE_INVALID")
    assert path in refusal.paths


def test_envelope_with_a_trailing_newline_label_is_refused():
    doc = envelope()
    doc["_label"] = "SYNTHETIC - not real patient data\n"
    refused(doc, "ENVELOPE_INVALID")


def test_envelope_key_that_is_not_a_token_is_not_echoed():
    doc = envelope()
    doc["a key with spaces and " + SECRET] = 1
    refusal = refused(doc, "ENVELOPE_INVALID")
    assert refusal.paths == ["<invalid_key>"]
    assert SECRET not in refusal.model_dump_json()


def test_pair_needs_no_envelope_keys():
    assert convert(pair("complete")).ok


# ---- the spec half --------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "path, value, expected",
    [
        ("case_spec.sex", "Q", "case_spec.sex"),
        ("case_spec.inheritance", "UNKNOWN", "case_spec.inheritance"),
        ("case_spec.assembly", "hg19", "case_spec.assembly"),
        ("case_spec.schema_version", "0.9", "case_spec.schema_version"),
        ("case_spec.onset_hpo", "infantile", "case_spec.onset_hpo"),
        ("case_spec.present_phenotypes", ["HP:0001250", "HP:123"], "case_spec.present_phenotypes.1"),
        ("case_spec.absent_phenotypes", ["hp:0001627"], "case_spec.absent_phenotypes.0"),
        ("case_spec.variants", ["chr1:g.100000001A>G", "chr1 100000001 A G"], "case_spec.variants.1"),
        ("case_spec.present_phenotypes", ["HP:%07d" % n for n in range(61)], "case_spec.present_phenotypes"),
        ("case_spec.variants", ["chr1:g.%dA>G" % (100 + n) for n in range(26)], "case_spec.variants"),
        ("case_spec.notes", "free text", "case_spec.notes"),
        ("case_spec.present_phenotypes", "HP:0001250", "case_spec.present_phenotypes"),
        ("case_spec.variants", [5], "case_spec.variants.0"),
    ],
)
def test_spec_shape_problems(path, value, expected):
    doc = set_path(pair(), path, value)
    refusal = refused(doc, "SPEC_SHAPE_INVALID")
    assert expected in refusal.paths


@pytest.mark.parametrize("value", [[], "text", 5, None])
def test_spec_that_is_not_an_object(value):
    doc = pair()
    doc["case_spec"] = value
    assert refused(doc, "SPEC_SHAPE_INVALID").paths == ["case_spec"]


@pytest.mark.parametrize("value", [[], "text", 5, None])
def test_intake_that_is_not_an_object(value):
    doc = pair()
    doc["case_intake"] = value
    assert refused(doc, "INTAKE_SHAPE_INVALID").paths == ["case_intake"]


def test_spec_defaults_when_keys_are_left_out():
    doc = pair()
    doc["case_spec"] = {"present_phenotypes": ["HP:0001250"]}
    result = convert(doc)
    assert result.ok
    assert result.case.inheritance_models == ["unknown"] and result.case.sex == "unknown" and result.case.assembly is None and result.case.variants == []


def test_lists_in_the_spec_may_repeat_a_term_only_across_nothing():
    doc = pair()
    doc["case_spec"]["present_phenotypes"] = ["HP:0001250", "HP:0001250"]
    refusal = refused(doc, "DUPLICATE_TERM")
    assert refusal.paths == ["case_spec.present_phenotypes"]


def test_duplicate_absent_term():
    doc = pair()
    doc["case_spec"]["absent_phenotypes"] = ["HP:0001627", "HP:0001627"]
    assert refused(doc, "DUPLICATE_TERM").paths == ["case_spec.absent_phenotypes"]


def test_both_lists_repeat_a_term():
    doc = pair()
    doc["case_spec"]["present_phenotypes"] = ["HP:0001250", "HP:0001250"]
    doc["case_spec"]["absent_phenotypes"] = ["HP:0001627", "HP:0001627"]
    assert refused(doc, "DUPLICATE_TERM").paths == ["case_spec.absent_phenotypes", "case_spec.present_phenotypes"]


def test_term_present_and_absent_is_the_shipped_rule_cs01():
    doc = pair()
    doc["case_spec"]["absent_phenotypes"] = ["HP:0001250"]
    refusal = refused(doc, "CASE_SPEC_RULE_VIOLATION")
    assert refusal.rules == ["CS-01"]
    assert refusal.paths == ["case_spec.absent_phenotypes", "case_spec.present_phenotypes"]


# ---- variants -------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text, key",
    [
        ("chr1:g.100000001A>G", "1-100000001-A-G"),
        ("1:g.5A>G", "1-5-A-G"),
        ("chrX:g.5000A>T", "X-5000-A-T"),
        ("chrY:g.7C>G", "Y-7-C-G"),
        ("chrM:g.100A>G", "MT-100-A-G"),
        ("M:g.100A>G", "MT-100-A-G"),
        ("chr22:g.9999999999T>A", "22-9999999999-T-A"),
        ("chr7:g.55AC>GT", "7-55-AC-GT"),
        ("chr7:g.55" + "A" * 50 + ">G", "7-55-" + "A" * 50 + "-G"),
    ],
)
def test_hgvs_to_key(text, key):
    assert hgvs_g_to_key(text) == key


@pytest.mark.parametrize(
    "text",
    [
        "chr23:g.5A>G", "chr0:g.5A>G", "chr1X:g.5A>G", "chrMT:g.5A>G", "chr1:g.0A>G", "chr1:g.05A>G", "chr1:g.12345678901A>G", "chr1:g.5" + "A" * 51 + ">G",
        "chr1:g.5A>G" + "A" * 51, "chr01:g.5A>G", "chr1:g.5a>g", "chr1:g.5A>G\n", "", "chr1:5A>G", "chr1:c.5A>G", "chr1:g.5A>-",
    ],
)
def test_hgvs_not_representable(text):
    assert hgvs_g_to_key(text) is None


@pytest.mark.parametrize("variant", ["chr23:g.5A>G", "chr0:g.5A>G", "chr1:g.05A>G", "chr1:g.12345678901A>G", "chr01:g.5A>G"])
def test_spec_variant_that_has_no_key_is_refused(variant):
    doc = pair()
    doc["case_spec"]["variants"] = ["chr1:g.100000001A>G", variant]
    assert refused(doc, "VARIANT_NOT_REPRESENTABLE").paths == ["case_spec.variants.1"]


def test_two_spellings_of_one_variant_are_refused():
    doc = pair()
    doc["case_spec"]["variants"] = ["chr1:g.100000001A>G", "1:g.100000001A>G"]
    refusal = refused(doc, "VARIANT_DUPLICATE")
    assert refusal.rules == ["CS-06"] and refusal.paths == ["case_spec.variants"]


def test_exact_duplicate_variant_is_refused():
    doc = pair()
    doc["case_spec"]["variants"] = ["chr1:g.100000001A>G"] * 2
    refused(doc, "VARIANT_DUPLICATE")


def test_many_variants_convert_and_are_sorted_by_key():
    doc = pair()
    doc["case_spec"]["variants"] = ["chrX:g.9A>C", "chr2:g.5A>C", "chr1:g.7A>C"]
    assert [v.key for v in convert(doc).case.variants] == ["1-7-A-C", "2-5-A-C", "X-9-A-C"]


# ---- the intake half ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "path, value, expected",
    [
        ("case_intake.f1_gate", "open", "case_intake.f1_gate"),
        ("case_intake.f1_case_ref", "short", "case_intake.f1_case_ref"),
        ("case_intake.f1_case_ref", "has space in it", "case_intake.f1_case_ref"),
        ("case_intake.f1_case_ref", 12345678, "case_intake.f1_case_ref"),
        ("case_intake.intake_year", 1999, "case_intake.intake_year"),
        ("case_intake.intake_year", 2026.5, "case_intake.intake_year"),
        ("case_intake.intake_year", 2026.0, "case_intake.intake_year"),
        ("case_intake.intake_year", True, "case_intake.intake_year"),
        ("case_intake.intake_year", "2026", "case_intake.intake_year"),
        ("case_intake.prior_tests.0.method", "free text", "case_intake.prior_tests.0.method"),
        ("case_intake.prior_tests.0.report_year", 1989, "case_intake.prior_tests.0.report_year"),
        ("case_intake.family.pedigree", "PARTIAL", "case_intake.family.pedigree"),
        ("case_intake.samples.proband_dna", True, "case_intake.samples.proband_dna"),
        ("case_intake.phenotyping", None, "case_intake.phenotyping"),
        ("case_intake.ancestry_status", "SELF", "case_intake.ancestry_status"),
        ("case_intake.schema_version", "2.0", "case_intake.schema_version"),
        ("case_intake.patient_name", "x", "case_intake.patient_name"),
        ("case_intake.prior_tests", {"T01": {}}, "case_intake.prior_tests"),
        ("case_intake.prior_tests", None, "case_intake.prior_tests"),
        ("case_intake.prior_tests", ["T01"], "case_intake.prior_tests.0"),
        ("case_intake.prior_tests_status", "SOME", "case_intake.prior_tests_status"),
    ],
)
def test_intake_shape_problems(path, value, expected):
    refusal = refused(set_path(pair(), path, value), "INTAKE_SHAPE_INVALID")
    assert expected in refusal.paths


@pytest.mark.parametrize("path", ["case_intake.family", "case_intake.samples.parent_dna", "case_intake.prior_tests.1.report_year", "case_intake.f1_case_ref"])
def test_missing_intake_fields(path):
    refusal = refused(delete_path(pair(), path), "INTAKE_SHAPE_INVALID")
    assert path in refusal.paths


def test_thirty_one_tests_are_refused():
    doc = pair()
    base = doc["case_intake"]["prior_tests"][1]
    doc["case_intake"]["prior_tests"] = [dict(base, test_id="T%02d" % n) for n in range(1, 32)]
    assert "case_intake.prior_tests" in refused(doc, "INTAKE_SHAPE_INVALID").paths


def test_thirty_tests_convert():
    doc = pair()
    base = doc["case_intake"]["prior_tests"][1]
    doc["case_intake"]["prior_tests"] = [dict(base, test_id="T%02d" % n) for n in range(1, 31)]
    assert len(convert(doc).case.prior_tests) == 30


def test_listed_without_tests_is_cs07():
    doc = pair()
    doc["case_intake"]["prior_tests"] = []
    refusal = refused(doc, "CASE_SPEC_RULE_VIOLATION")
    assert refusal.rules == ["CS-07"]
    assert refusal.paths == ["case_intake.prior_tests", "case_intake.prior_tests_status"]


def test_tests_without_listed_status_is_cs07():
    doc = pair()
    doc["case_intake"]["prior_tests_status"] = "NONE_DONE"
    assert refused(doc, "CASE_SPEC_RULE_VIOLATION").rules == ["CS-07"]


def test_duplicate_test_id_is_cs08():
    doc = pair()
    doc["case_intake"]["prior_tests"][1]["test_id"] = "T01"
    refusal = refused(doc, "CASE_SPEC_RULE_VIOLATION")
    assert refusal.rules == ["CS-08"] and refusal.paths == ["case_intake.prior_tests"]


@pytest.mark.parametrize("ref", ["NHS_1234567890", "123456789012", "MRN-12345678", "ssn_123456789"])
def test_identifier_shaped_case_ref_is_cs11(ref):
    doc = pair()
    doc["case_intake"]["f1_case_ref"] = ref
    refusal = refused(doc, "CASE_SPEC_RULE_VIOLATION")
    assert refusal.rules == ["CS-11"] and refusal.paths == ["case_intake.f1_case_ref"]
    assert ref not in refusal.model_dump_json()


def test_prior_variants_status_without_list_is_in02():
    doc = pair("incomplete")
    doc["case_intake"]["prior_variants_status"] = "NONE_REPORTED"
    refusal = refused(doc, "INTAKE_SHAPE_INVALID")
    assert refusal.rules == ["IN-02"]


def test_duplicate_variant_id_is_in03():
    doc = pair("incomplete")
    variants = doc["case_intake"]["prior_variants"]
    doc["case_intake"]["prior_variants"] = [variants[0], copy.deepcopy(variants[0])]
    refusal = refused(doc, "INTAKE_SHAPE_INVALID")
    assert refusal.rules == ["IN-03"] and refusal.paths == ["case_intake.prior_variants"]


def test_prior_variant_without_any_identifier_is_in01():
    doc = pair("incomplete")
    doc["case_intake"]["prior_variants"][0].update(gene=None, hgvs_c=None, hgvs_g=None)
    refusal = refused(doc, "INTAKE_SHAPE_INVALID")
    assert refusal.rules == ["IN-01"] and refusal.paths == ["case_intake.prior_variants.0"]


def test_prior_variant_naming_an_unlisted_test_converts_and_the_engine_holds_it():
    doc = pair("incomplete")
    doc["case_intake"]["prior_variants"][0]["test_id"] = "T09"
    result = convert(doc)
    assert result.ok
    triaged = RuleEngine().triage(result.case, result.intake)
    assert triaged.abstention is not None and triaged.abstention.code == "HOLD_SCHEMA"


def test_both_halves_invalid_lists_both():
    doc = pair()
    doc["case_spec"]["sex"] = "Q"
    doc["case_intake"]["f1_gate"] = "MAYBE"
    refusal = refused(doc, "BOTH_SHAPES_INVALID")
    assert refusal.paths == ["case_intake.f1_gate", "case_spec.sex"]


def test_paths_are_sorted_unique_and_capped():
    doc = pair()
    for n in range(40):
        doc["case_intake"]["extra_%02d" % n] = n
    refusal = refused(doc, "INTAKE_SHAPE_INVALID")
    assert len(refusal.paths) == 20 == len(set(refusal.paths))
    assert refusal.paths == sorted(refusal.paths)


# ---- values are never echoed ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "path",
    [
        "case_spec.sex", "case_spec.onset_hpo", "case_intake.f1_gate", "case_intake.f1_case_ref", "case_intake.prior_tests.0.method",
        "case_intake.family.pedigree",
    ],
)
def test_a_bad_value_is_never_echoed(path):
    result = convert(set_path(pair(), path, SECRET))
    assert not result.ok
    assert SECRET not in result.model_dump_json()
    assert SECRET not in triage_file(set_path(pair(), path, SECRET)).model_dump_json()


def test_a_bad_key_is_never_echoed():
    doc = pair()
    doc["case_intake"]["family"][SECRET + " with spaces"] = 1
    result = convert(doc)
    assert not result.ok
    assert SECRET not in result.model_dump_json()
    assert result.refusal.paths == ["case_intake.family.<invalid_key>"]


# ---- arguments ------------------------------------------------------------------------------------------------------------------
def test_case_id_override_is_used():
    assert convert(pair(), case_id="case_zzzzzzzz").case.case_id == "case_zzzzzzzz"


@pytest.mark.parametrize("value", ["case_short", "CASE_ABCDEFGH", "abcdefgh", "case_" + "a" * 27, "case_123456789012", "case_ abcdefgh", 5, ""])
def test_case_id_override_is_checked(value):
    assert refused(pair(), "CASE_ID_INVALID", case_id=value).paths == ["case_id"]


def test_requested_stages_override_is_used():
    assert convert(pair(), requested_stages=["s03", "s01", "s03"]).case.requested_stages == ["s01", "s03"]


@pytest.mark.parametrize("stages", [[], [""], ["S01"], ["1abc"], ["has space"], [5], ["a"], ["s" * 49]])
def test_requested_stages_are_checked(stages):
    assert refused(pair(), "REQUESTED_STAGES_INVALID", requested_stages=stages).paths == ["requested_stages"]


def test_default_requested_stages():
    assert DEFAULT_REQUESTED_STAGES == ("case_intake",)


# ---- case id --------------------------------------------------------------------------------------------------------------------
def test_derived_case_id_is_stable_and_well_formed():
    first = derive_case_id("SYNTH-BASE-0001")
    assert first == derive_case_id("SYNTH-BASE-0001")
    assert first.startswith("case_") and len(first) == 21 and first[5:].isalpha() and first[5:].islower()
    assert first != derive_case_id("SYNTH-BASE-0002")


def test_derived_case_ids_never_trip_the_identifier_screen():
    for n in range(300):
        CaseSpec.model_validate(
            {"case_id": derive_case_id("SYNTH-REF-%05d" % n), "created_year": 2026, "requested_stages": ["case_intake"]}
        )


def test_derived_case_id_follows_the_reference_only():
    assert convert(pair("complete")).case.case_id != convert(pair("incomplete")).case.case_id
    other = pair("complete")
    other["case_spec"]["sex"] = "M"
    assert convert(other).case.case_id == convert(pair("complete")).case.case_id


# ---- text -----------------------------------------------------------------------------------------------------------------------
def test_convert_text_round_trip():
    doc = envelope()
    result = convert_text(json.dumps(doc))
    assert result.ok
    assert canonical_json(result) == canonical_json(convert(doc))


@pytest.mark.parametrize("value", [None, b"{}", 5, ["{}"]])
def test_text_must_be_text(value):
    assert convert_text(value).refusal.code == "NOT_TEXT"


def test_text_size_limit():
    assert convert_text(" " * (MAX_FILE_CHARS + 1)).refusal.code == "TOO_LARGE"
    assert convert_text(" " * MAX_FILE_CHARS).refusal.code == "NOT_JSON"


@pytest.mark.parametrize("text", ["", "{", "not json", "{'a': 1}", '{"a": NaN}', '{"a": Infinity}', '{"a": -Infinity}', "[" * 50000, '{"a": 1}}'])
def test_text_must_be_json(text):
    assert convert_text(text).refusal.code == "NOT_JSON"


@pytest.mark.parametrize("text", ["[]", "5", '"x"', "null", "true"])
def test_text_must_be_an_object(text):
    assert convert_text(text).refusal.code == "NOT_AN_OBJECT"


def test_text_without_case_keys():
    assert convert_text("{}").refusal.code == "NOT_A_CASE_FILE"


def test_text_float_year_is_refused_as_in_the_corpus():
    text = json.dumps(pair()).replace('"intake_year": 2026', '"intake_year": 2026.0')
    assert convert_text(text).refusal.paths == ["case_intake.intake_year"]


# ---- triage_file ----------------------------------------------------------------------------------------------------------------
def test_triage_file_on_a_good_file():
    out = triage_file(pair("complete"))
    assert out.verdict == "READY" and out.abstention is None and out.f1_case_ref == "SYNTH-BASE-0001"
    result = convert(pair("complete"))
    assert canonical_json(out) == canonical_json(RuleEngine().triage(result.case, result.intake))


def test_triage_file_applies_the_config():
    out = triage_file(pair("complete"), config=TriageConfig(min_present_terms=6))
    assert any(i.rule == "R04" and i.status == "MISSING" for i in out.checklist)


def test_triage_file_on_a_refused_file_is_hold_schema_with_paths():
    doc = set_path(pair(), "case_spec.sex", "Q")
    out = triage_file(doc)
    assert out.verdict == "HOLD" and out.abstention.code == "HOLD_SCHEMA" and out.abstention.fields == ["case_spec.sex"]
    assert out.intake_supplied is True and out.case_id is None and out.checklist == []


def test_triage_file_on_a_non_object_is_hold_schema():
    out = triage_file("text")
    assert out.abstention.code == "HOLD_SCHEMA" and out.abstention.fields == ["<model>"] and out.intake_supplied is False


def test_triage_file_passes_case_id_and_stages():
    out = triage_file(pair(), case_id="case_qqqqqqqq")
    assert out.case_id == "case_qqqqqqqq"


def test_triage_file_with_a_bad_argument_is_hold_schema():
    assert triage_file(pair(), case_id="nope").abstention.fields == ["case_id"]


def test_refusal_messages_cover_every_code_and_are_plain():
    from typing import get_args

    assert set(REFUSAL_MESSAGES) == set(get_args(bridge.RefusalCode))
    for text in REFUSAL_MESSAGES.values():
        assert text.endswith(".") and "@" not in text and "http" not in text and len(text) < 160


def test_notes_are_a_closed_set():
    from typing import get_args

    assert set(get_args(bridge.Note)) >= set(convert(pair()).notes)


def test_result_json_is_stable():
    first = canonical_json(convert(envelope("incomplete")))
    for _ in range(3):
        assert canonical_json(convert(envelope("incomplete"))) == first


def test_input_is_not_modified():
    for doc in (envelope("incomplete"), set_path(envelope("incomplete"), "case_spec.sex", "Q")):
        before = copy.deepcopy(doc)
        convert(doc)
        assert doc == before
