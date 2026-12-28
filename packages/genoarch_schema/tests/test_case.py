import json

import pytest
from genoarch_schema.canonical import canonical_json
from genoarch_schema.case import (
    ADMINISTRATIVE_FIELDS,
    CASE_SPEC_RULES,
    CaseSpec,
    Member,
    PriorTest,
    VariantEntry,
    find_identifier_keys,
    identifier_shape,
)
from pydantic import ValidationError

from ._fixtures import AT, error_types, minimal_case
from ._golden import assert_golden
from ._triage_cases import BASE_CASE, T01

KEY = b"0123456789abcdef-test-key-not-secret"
TERMS = [{"hpo_id": "HP:0001250", "status": "present"}, {"hpo_id": "HP:0001263", "status": "present"}, {"hpo_id": "HP:0001252", "status": "excluded"}]


def test_minimal_case_gets_the_documented_defaults():
    case = CaseSpec.model_validate(minimal_case())
    assert case.schema_version == "2.0"
    assert case.inheritance_models == ["unknown"]
    assert case.universe == ["DECIPHER", "OMIM", "ORPHA"]
    assert (case.engine_mode, case.sex, case.assembly, case.f1_case_ref, case.knowledge_asof) == ("blended", "unknown", None, None, None)
    assert case.prior_tests_status == "UNKNOWN" and case.prior_tests == [] and case.pedigree == [] and case.variants == []


def test_terms_are_sorted_distinct_and_exposed_as_present_and_absent_views():
    shuffled = [TERMS[2], TERMS[1], TERMS[0], TERMS[0]]
    case = CaseSpec.model_validate(minimal_case(phenotype_terms=shuffled))
    assert [t.hpo_id for t in case.phenotype_terms] == ["HP:0001250", "HP:0001252", "HP:0001263"]
    assert case.present_phenotypes == ["HP:0001250", "HP:0001263"]
    assert case.absent_phenotypes == ["HP:0001252"]


def test_a_term_both_present_and_excluded_is_rejected_as_cs_01():
    bad = [{"hpo_id": "HP:0001250", "status": "present"}, {"hpo_id": "HP:0001250", "status": "excluded"}]
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(minimal_case(phenotype_terms=bad))
    assert error_types(caught.value) == ["CS-01"]


@pytest.mark.parametrize("term", ["HP:123", "HP:00012500", "hp:0001250", "HP:000125A", "HP:0001250\n", "HP:٠٠٠١٢٥٠", "0001250", ""])
def test_hpo_id_pattern_rejects_malformed_ids(term):
    with pytest.raises(ValidationError):
        CaseSpec.model_validate(minimal_case(phenotype_terms=[{"hpo_id": term, "status": "present"}]))


def test_term_status_must_be_present_or_excluded():
    with pytest.raises(ValidationError):
        CaseSpec.model_validate(minimal_case(phenotype_terms=[{"hpo_id": "HP:0001250", "status": "absent"}]))


def test_term_count_caps_are_enforced_as_cs_09():
    many = [{"hpo_id": f"HP:{n:07d}", "status": "present"} for n in range(61)]
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(minimal_case(phenotype_terms=many))
    assert error_types(caught.value) == ["CS-09"]
    assert len(CaseSpec.model_validate(minimal_case(phenotype_terms=many[:60])).present_phenotypes) == 60


def test_onset_and_modifier_hpo_are_checked_and_normalised():
    case = CaseSpec.model_validate(minimal_case(onset_hpo="HP:0003593", modifier_hpo=["HP:0012825", "HP:0003593", "HP:0012825"]))
    assert case.modifier_hpo == ["HP:0003593", "HP:0012825"]
    with pytest.raises(ValidationError):
        CaseSpec.model_validate(minimal_case(onset_hpo="onset"))
    with pytest.raises(ValidationError):
        CaseSpec.model_validate(minimal_case(modifier_hpo=["not-an-id"]))


@pytest.mark.parametrize("value", [20260101, 1999, 2101, "twenty", None])
def test_created_year_is_a_bounded_year_not_a_date(value):
    with pytest.raises(ValidationError):
        CaseSpec.model_validate(minimal_case(created_year=value))


def test_a_full_date_string_is_not_accepted_as_the_year():
    with pytest.raises(ValidationError):
        CaseSpec.model_validate(minimal_case(created_year="2026-12-23"))


@pytest.mark.parametrize("value", ["2026-02-30", "2026/12/23", "23-12-2026", "2026-12-23T00:00:00Z", "yesterday"])
def test_knowledge_asof_must_be_a_real_iso_date(value):
    with pytest.raises(ValidationError):
        CaseSpec.model_validate(minimal_case(knowledge_asof=value))


def test_knowledge_asof_accepts_an_iso_date():
    assert CaseSpec.model_validate(minimal_case(knowledge_asof="2026-12-23")).knowledge_asof == "2026-12-23"


# ---- identifier screen ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("case_id", ["case_5551234567", "case_123456789012", "case_000000000001234"])
def test_case_id_that_carries_a_long_number_is_rejected_as_cs_11(case_id):
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(minimal_case(case_id=case_id))
    assert error_types(caught.value) == ["CS-11"]


@pytest.mark.parametrize("ref", ["5551234567", "000-00-0000", "NHS-0000000000", "MRN_12345678", "555-123-4567", "SSN_000000000"])
def test_f1_case_ref_that_looks_like_a_phone_or_government_or_record_number_is_rejected_as_cs_11(ref):
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(minimal_case(f1_case_ref=ref))
    assert error_types(caught.value) == ["CS-11"]


@pytest.mark.parametrize(
    "case_id", ["case_jane.doe" + AT + "example.invalid", "CASE_ABCDEFGH", "case_short", "patient-name", "case_with space", "case_ünïcode12"]
)
def test_case_id_must_match_the_pseudonym_pattern(case_id):
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(minimal_case(case_id=case_id))
    assert error_types(caught.value) == ["string_pattern_mismatch"]


def test_f1_case_ref_accepts_an_opaque_reference_and_rejects_spaces():
    assert CaseSpec.model_validate(minimal_case(f1_case_ref="gov_synth00001")).f1_case_ref == "gov_synth00001"
    with pytest.raises(ValidationError):
        CaseSpec.model_validate(minimal_case(f1_case_ref="has spaces in it"))


@pytest.mark.parametrize(
    "key", ["name", "patient_name", "FirstName", "surname", "email", "e-mail", "phone", "mobile", "address", "date_of_birth", "dob", "ssn", "mrn", "nhs_number"]
)
def test_identifier_like_field_names_are_rejected_as_cs_12(key):
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(minimal_case(**{key: "x"}))
    assert error_types(caught.value) == ["CS-12"]


def test_identifier_like_field_names_are_found_at_any_depth():
    nested = minimal_case(phenotype_terms=[{"hpo_id": "HP:0001250", "status": "present", "patient_name": "x"}])
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(nested)
    assert error_types(caught.value) == ["CS-12"]
    assert find_identifier_keys({"a": [{"b": {"home_phone": 1}}]}) == ["phone"]


def test_an_unknown_but_harmless_field_is_still_rejected_as_extra():
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(minimal_case(colour="red"))
    assert error_types(caught.value) == ["extra_forbidden"]


def test_error_text_never_contains_the_submitted_values():
    secret_id, secret_key = "case_5551234567", "jane_secret_name"
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(minimal_case(case_id=secret_id, f1_case_ref="has spaces and Jane Doe"))
    text = str(caught.value) + json.dumps(caught.value.errors(include_input=False, include_url=False), default=str)
    assert secret_id not in text and "Jane" not in text
    with pytest.raises(ValidationError) as caught2:
        CaseSpec.model_validate(minimal_case(**{secret_key: "x"}))
    assert "secret" not in str(caught2.value).replace("identifier", "")


@pytest.mark.parametrize(
    ("text", "kind"),
    [("jane" + AT + "example.org", "email"), ("000-00-0000", "government_id"), ("NHS 0000000000", "government_id"), ("MRN12345", "record_number"),
     ("+44 20 7946 0958", "phone"), ("555-123-4567", "phone"), ("case_abcdef123456", None), ("HP:0001250", None), ("SYNTH-BASE-0001", None)],
)
def test_identifier_shape_classifies_without_returning_the_text(text, kind):
    assert identifier_shape(text) == kind


# ---- variants, pedigree, prior tests ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("key", ["1-100000001-A-G", "X-5-C-T", "MT-100-A-G", "22-1234567890-ACGT-A", "7-100000100-CA-C"])
def test_valid_variant_keys(key):
    assert VariantEntry(key=key).calls == {"P": "nocall"}


@pytest.mark.parametrize(
    "key", ["chr7-100-C-T", "7-100-C-*", "7-0100-C-T", "7-100-c-t", "23-100-C-T", "7-100-C-", "7-100-" + "A" * 51 + "-T", "M-100-A-G", "7:100:C:T"]
)
def test_invalid_variant_keys(key):
    with pytest.raises(ValidationError):
        VariantEntry(key=key)


def test_variants_are_sorted_and_assembly_is_not_a_validation_rule():
    v = [{"key": "2-5-A-C", "calls": {"P": "het"}}, {"key": "1-5-A-C", "calls": {"P": "hom"}}]
    case = CaseSpec.model_validate(minimal_case(variants=v))
    assert [x.key for x in case.variants] == ["1-5-A-C", "2-5-A-C"]
    assert case.assembly is None


def test_duplicate_variant_keys_are_rejected_as_cs_06():
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(minimal_case(assembly="GRCh38", variants=[{"key": "1-5-A-C"}, {"key": "1-5-A-C"}]))
    assert error_types(caught.value) == ["CS-06"]


def test_more_than_25_variants_are_rejected():
    many = [{"key": f"1-{n}-A-C"} for n in range(1, 27)]
    with pytest.raises(ValidationError):
        CaseSpec.model_validate(minimal_case(assembly="GRCh38", variants=many))


def test_every_variant_needs_a_proband_call_as_cs_04():
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(minimal_case(assembly="GRCh38", variants=[{"key": "1-5-A-C", "calls": {"F": "het"}}]))
    assert error_types(caught.value) == ["CS-04"]


TRIO = [{"id": "P", "father": "F", "mother": "M", "affected": "affected"}, {"id": "F"}, {"id": "M"}]


def test_a_trio_pedigree_is_accepted_sorted_and_calls_may_name_members():
    ped = [TRIO[2], TRIO[0], TRIO[1]]
    case = CaseSpec.model_validate(minimal_case(assembly="GRCh38", pedigree=ped, variants=[{"key": "1-5-A-C", "calls": {"P": "het", "F": "ref", "M": "het"}}]))
    assert [m.id for m in case.pedigree] == ["F", "M", "P"]


@pytest.mark.parametrize(
    ("rule", "overrides"),
    [
        ("CS-02", {"pedigree": [{"id": "F"}, {"id": "M"}]}),
        ("CS-03", {"pedigree": [{"id": "P", "father": "F"}]}),
        ("CS-05", {"assembly": "GRCh38", "pedigree": TRIO, "variants": [{"key": "1-5-A-C", "calls": {"P": "het", "S1": "het"}}]}),
        ("CS-10", {"pedigree": [{"id": "P"}, {"id": "P"}]}),
    ],
)
def test_pedigree_rules(rule, overrides):
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(minimal_case(**overrides))
    assert error_types(caught.value) == [rule]


@pytest.mark.parametrize("member_id", ["SMITH", "JANE", "p", "S0", "S100", "P1", "B1", ""])
def test_pedigree_member_ids_follow_the_importer_scheme_only(member_id):
    with pytest.raises(ValidationError):
        Member(id=member_id)


def test_more_than_12_pedigree_members_are_rejected():
    members = [{"id": "P"}] + [{"id": f"S{n}"} for n in range(1, 13)]
    with pytest.raises(ValidationError):
        CaseSpec.model_validate(minimal_case(pedigree=members))


def test_prior_testing_ledger_round_trips_and_sorts_data_kinds():
    row = dict(T01, data_available=["VCF", "REPORT_ON_FILE"])
    case = CaseSpec.model_validate(minimal_case(prior_tests_status="LISTED", prior_tests=[row]))
    assert case.prior_tests[0].data_available == ["REPORT_ON_FILE", "VCF"]
    assert case.prior_tests[0].test_id == "T01"


def test_prior_tests_status_must_agree_with_the_list_as_cs_07():
    disagreeing = (
        {"prior_tests_status": "LISTED"},
        {"prior_tests_status": "NONE_DONE", "prior_tests": [T01]},
        {"prior_tests_status": "UNKNOWN", "prior_tests": [T01]},
    )
    for overrides in disagreeing:
        with pytest.raises(ValidationError) as caught:
            CaseSpec.model_validate(minimal_case(**overrides))
        assert error_types(caught.value) == ["CS-07"]


def test_duplicate_prior_test_ids_are_rejected_as_cs_08():
    with pytest.raises(ValidationError) as caught:
        CaseSpec.model_validate(minimal_case(prior_tests_status="LISTED", prior_tests=[T01, dict(T01)]))
    assert error_types(caught.value) == ["CS-08"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("test_id", "T1"), ("test_id", "X01"), ("method", "Whole genome at the local hospital"), ("analysis_scope", "ALL"), ("gene_count", "MANY"),
        ("setting", "HOME"), ("report_year", 1989), ("report_year", 20240101), ("result", "POSITIVE"), ("genome_build", "hg19"), ("design", "QUARTET"),
        ("reanalysis", "MAYBE"), ("coverage", "GOOD"), ("data_available", ["VCF", "VCF"]), ("data_available", ["SCREENSHOT"]), ("data_available", ["VCF"] * 8),
    ],
)
def test_prior_test_vocabulary_is_closed(field, value):
    with pytest.raises(ValidationError):
        PriorTest.model_validate(dict(T01, **{field: value}))


def test_prior_test_method_vocabulary_is_the_sixteen_s19_values():
    methods = PriorTest.model_json_schema()["properties"]["method"]["enum"]
    assert len(methods) == 16 and "EXOME" in methods and "GENOME_LONG_READ" in methods and methods[-1] == "UNKNOWN"


def test_schema_version_one_is_not_accepted():
    with pytest.raises(ValidationError):
        CaseSpec.model_validate(minimal_case(schema_version="1.0"))


def test_case_is_frozen():
    case = CaseSpec.model_validate(minimal_case())
    with pytest.raises(ValidationError):
        case.sex = "F"


def test_requested_stages_are_tokens_sorted_and_at_least_one():
    case = CaseSpec.model_validate(minimal_case(requested_stages=["variant_frequency", "phenotype_rank", "phenotype_rank"]))
    assert case.requested_stages == ["phenotype_rank", "variant_frequency"]
    for bad in ([], ["Phenotype Rank"], ["x"], ["a-b"]):
        with pytest.raises(ValidationError):
            CaseSpec.model_validate(minimal_case(requested_stages=bad))


def test_json_round_trip_is_lossless():
    case = CaseSpec.model_validate(BASE_CASE)
    assert CaseSpec.model_validate_json(case.model_dump_json()) == case
    assert CaseSpec.model_validate(json.loads(case.model_dump_json())).spec_hash() == case.spec_hash()


# ---- hashing ----------------------------------------------------------------------------------------------------------------


def test_spec_hash_ignores_order_and_duplicates():
    a = CaseSpec.model_validate(minimal_case(phenotype_terms=TERMS))
    b = CaseSpec.model_validate(minimal_case(phenotype_terms=[TERMS[2], TERMS[1], TERMS[0], TERMS[1]]))
    assert a.spec_hash() == b.spec_hash()


@pytest.mark.parametrize(
    "overrides", [{"case_id": "case_synth00002"}, {"created_year": 2027}, {"knowledge_asof": "2026-01-01"}, {"f1_case_ref": "gov_synth00002"}]
)
def test_spec_hash_excludes_the_administrative_fields(overrides):
    base = CaseSpec.model_validate(minimal_case(phenotype_terms=TERMS))
    changed = CaseSpec.model_validate(minimal_case(phenotype_terms=TERMS, **overrides))
    assert changed.spec_hash() == base.spec_hash()
    assert set(overrides) <= set(ADMINISTRATIVE_FIELDS)
    assert not set(ADMINISTRATIVE_FIELDS) & set(base.question_view())


@pytest.mark.parametrize(
    "overrides",
    [{"sex": "F"}, {"onset_hpo": "HP:0003593"}, {"engine_mode": "symmetric"}, {"requested_stages": ["variant_frequency"]}, {"inheritance_models": ["AD"]},
     {"phenotype_terms": TERMS[:2]}, {"prior_tests_status": "NONE_DONE"}, {"universe": ["OMIM"]}],
)
def test_spec_hash_changes_with_the_question(overrides):
    base = CaseSpec.model_validate(minimal_case(phenotype_terms=TERMS))
    assert CaseSpec.model_validate(minimal_case(**{"phenotype_terms": TERMS, **overrides})).spec_hash() != base.spec_hash()


def test_spec_hash_and_hmac_forms():
    case = CaseSpec.model_validate(BASE_CASE)
    assert case.spec_hash().startswith("sha256:") and len(case.spec_hash()) == 71
    assert case.spec_hmac(KEY).startswith("hmac-sha256:") and len(case.spec_hmac(KEY)) == 76
    assert case.spec_hmac(KEY) != case.spec_hmac(KEY + b"2")
    assert case.spec_hmac(KEY).split(":")[1] != case.spec_hash().split(":")[1]
    with pytest.raises(ValueError):
        case.spec_hmac(b"short")


def test_spec_hash_golden():
    case = CaseSpec.model_validate(BASE_CASE)
    assert_golden("casespec_base.question_view.json", canonical_json(case.question_view()) + "\n")
    assert_golden("casespec_base.spec_hash.txt", case.spec_hash() + "\n")


def test_every_rule_id_has_a_negative_test_in_this_module():
    """Guard: adding a rule to CASE_SPEC_RULES without a test that names it fails here."""
    source = open(__file__, encoding="utf-8").read()
    for rule in CASE_SPEC_RULES:
        assert f'"{rule}"' in source or f"{rule.lower().replace('-', '_')}" in source, rule
