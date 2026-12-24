"""The structured-field policy: rows per payload, the cleaned copy, ids from an injected source, age ranges, the scored view and the identifier count."""
import json

import pytest
from genoarch_privacy.fields import (
    HPO_ID,
    PAYLOAD_FLAGS,
    SAFE_CODE,
    apply_fields,
    plan_fields,
    text_has_variant_string,
)
from genoarch_privacy.keys import CASE_ID_ALPHABET, CASE_ID_LENGTH

from ._helpers import AT, deep, phenopacket_fields

PP = {
    "id": "PP-X",
    "unknownTop": 1,
    "subject": {
        "id": "S-1", "alternateIds": ["a"], "dateOfBirth": "2019-01-01T00:00:00Z", "timeAtLastEncounter": {"age": {"iso8601duration": "P7Y"}},
        "sex": "FEMALE", "karyotypicSex": "XX", "vitalStatus": {"status": "ALIVE"}, "taxonomy": {"id": "NCBITaxon:9606"}, "name": "Pat Testcase",
    },
    "phenotypicFeatures": [
        {"type": {"id": "HP:0001250", "label": "Seizure"}, "description": "free text"},
        {"type": {"id": "HP:0001263"}, "excluded": True},
        {"type": {"id": "BAD"}},
    ],
    "interpretations": [
        {"diagnosis": {"genomicInterpretations": [{"variantInterpretation": {"variationDescriptor": {
            "geneContext": {"symbol": "SCN1A"}, "expressions": [{"value": "NM_000001.3:c.100del"}]}}}]}},
    ],
    "metaData": {
        "created": "2026-03-14T10:00:00Z", "createdBy": "x", "submittedBy": "y",
        "resources": [{"id": "hp", "name": "human phenotype ontology", "version": "2026-12-09"}],
        "phenopacketSchemaVersion": "2.0", "externalReferences": [{"id": "z"}], "other": 1,
    },
    "files": [], "biosamples": [{"id": "b"}], "measurements": [{"x": 1}],
}
FIELDS = {"phenopacket": PP, "extra": {"a": 1}}
CASESPEC = {
    "casespec": {
        "case_id": "c1", "f1_case_ref": "x", "knowledge_asof": "2026-03-01", "created_year": 2026, "assembly": "GRCh38", "schema_version": "2.0",
        "phenotype_terms": [{"hpo_id": "HP:0001250", "status": "present", "note": "free text"}, {"hpo_id": "HP:0001263", "status": "excluded"}],
        "onset_hpo": "HP:0003577", "sex": "M", "variants": [{"key": "k1", "calls": {"P": "het"}}], "pedigree": {}, "prior_tests": [], "zzz": 1,
    },
    "variants": [{"gene": "KMT2D", "hgvs": "c.1A>G", "zygosity": "het", "other": 1}],
}


def rows(fields, payload):
    return {r.path: (r.action, r.rule) for r in plan_fields(fields, payload).rows}


def ids_in_order():
    source = iter(f"case_{chr(97 + i) * 12}" for i in range(20))
    return lambda: next(source)


@pytest.mark.parametrize(
    ("path", "action"),
    [
        ("/phenopacket/id", "replace"), ("/phenopacket/subject/id", "replace"), ("/phenopacket/subject/alternateIds", "drop"),
        ("/phenopacket/subject/dateOfBirth", "drop"), ("/phenopacket/subject/timeAtLastEncounter", "generalise"), ("/phenopacket/subject/sex", "keep"),
        ("/phenopacket/subject/karyotypicSex", "drop"), ("/phenopacket/subject/vitalStatus", "drop"), ("/phenopacket/subject/<unlisted_field_1>", "drop"),
        ("/phenopacket/phenotypicFeatures", "keep"), ("/phenopacket/interpretations", "drop"), ("/phenopacket/metaData/created", "generalise"),
        ("/phenopacket/metaData/createdBy", "drop"), ("/phenopacket/metaData/submittedBy", "drop"), ("/phenopacket/metaData/externalReferences", "drop"),
        ("/phenopacket/metaData/<unlisted_field_1>", "drop"), ("/phenopacket/files", "drop"), ("/phenopacket/biosamples", "drop"),
        ("/phenopacket/measurements", "drop"),
        ("/phenopacket/<unlisted_field_1>", "drop"), ("/<unlisted_field_1>", "drop"),
    ],
)
def test_the_hpo_payload_rows_of_a_phenopacket(path, action):
    assert rows(FIELDS, "hpo")[path][0] == action


def test_the_gene_payload_keeps_gene_symbols_only():
    assert rows(FIELDS, "hpo+gene")["/phenopacket/interpretations"] == ("generalise", "gene symbols only (section 4.6)")
    assert plan_fields(FIELDS, "hpo+gene").view.genes == ("SCN1A",)
    assert plan_fields(FIELDS, "hpo").view.genes == ()


def test_the_variants_payload_keeps_variant_strings_only_and_no_terms():
    table = rows(FIELDS, "variants")
    assert table["/phenopacket/interpretations"][0] == "generalise"
    assert table["/phenopacket/phenotypicFeatures"][0] == "drop"
    assert table["/phenopacket/subject/sex"][0] == "drop"
    assert plan_fields(FIELDS, "variants").view.terms == ()


def test_the_text_payload_carries_no_structured_field_but_ids():
    table = rows(FIELDS, "text")
    kept = {path for path, (action, _rule) in table.items() if action in ("keep", "generalise")}
    assert kept == set()
    assert {path for path, (action, _rule) in table.items() if action == "replace"} == {"/phenopacket/id", "/phenopacket/subject/id"}


def test_the_export_payload_carries_the_view_and_genes_but_the_rows_say_so():
    table = rows(FIELDS, "export")
    assert table["/phenopacket/phenotypicFeatures"][0] == "keep" and table["/phenopacket/interpretations"][0] == "generalise"


def test_every_payload_has_flags_and_a_note():
    assert set(PAYLOAD_FLAGS) == {"text", "hpo", "hpo+gene", "variants", "export"}
    for payload in PAYLOAD_FLAGS:
        plan_fields(FIELDS, payload)


def test_the_age_is_released_only_as_a_range_and_only_where_the_payload_carries_it():
    assert rows(FIELDS, "hpo")["/phenopacket/subject/timeAtLastEncounter"] == ("generalise", "age band 5-9 y as an age range")
    assert rows(FIELDS, "text")["/phenopacket/subject/timeAtLastEncounter"][0] == "drop"
    cleaned = apply_fields(FIELDS, "hpo", ids_in_order())
    assert cleaned["phenopacket"]["subject"]["timeAtLastEncounter"] == {"ageRange": {"start": {"iso8601duration": "P5Y"}, "end": {"iso8601duration": "P9Y"}}}


@pytest.mark.parametrize(
    ("element", "band"),
    [
        ({"age": {"iso8601duration": "P7Y"}}, ("P5Y", "P9Y")),
        ({"age": {"iso8601duration": "P18M"}}, ("P0Y", "P4Y")),
        ({"age": {"iso8601duration": "P1Y6M"}}, ("P0Y", "P4Y")),
        ({"age": {"iso8601duration": "P95Y"}}, ("P90Y", "P120Y")),
        ({"ageRange": {"start": {"iso8601duration": "P3Y"}, "end": {"iso8601duration": "P11Y"}}}, ("P0Y", "P14Y")),
        ({"age": {"iso8601duration": "garbage"}}, None),
        ({"age": {"iso8601duration": "P"}}, None),
        ({"ageRange": {"start": {"iso8601duration": "P3Y"}}}, None),
        ({"gestationalAge": {"weeks": 30}}, None),
        ("P7Y", None),
    ],
)
def test_age_elements_become_the_band_that_holds_them(element, band):
    fields = {"phenopacket": {"subject": {"timeAtLastEncounter": element}}}
    cleaned = apply_fields(fields, "hpo", ids_in_order())["phenopacket"]["subject"]
    if band is None:
        assert "timeAtLastEncounter" not in cleaned
    else:
        got = cleaned["timeAtLastEncounter"]["ageRange"]
        assert (got["start"]["iso8601duration"], got["end"]["iso8601duration"]) == band


def test_an_exact_date_of_birth_never_survives_in_any_payload():
    for payload in PAYLOAD_FLAGS:
        assert "2019" not in json.dumps(apply_fields(FIELDS, payload, ids_in_order()))


def test_ids_come_from_the_injected_source_in_a_fixed_order():
    cleaned = apply_fields(FIELDS, "hpo", ids_in_order())
    assert cleaned["phenopacket"]["id"] == "case_aaaaaaaaaaaa"
    assert cleaned["phenopacket"]["subject"]["id"] == "case_bbbbbbbbbbbb"


def test_a_real_id_has_the_documented_shape_and_differs_between_calls():
    first = apply_fields(FIELDS, "hpo")["phenopacket"]["id"]
    second = apply_fields(FIELDS, "hpo")["phenopacket"]["id"]
    assert first != second
    for ident in (first, second):
        assert ident.startswith("case_") and len(ident) == 5 + CASE_ID_LENGTH and set(ident[5:]) <= set(CASE_ID_ALPHABET)


def test_the_original_identifiers_do_not_survive_in_any_payload():
    for payload in PAYLOAD_FLAGS:
        text = json.dumps(apply_fields(FIELDS, payload, ids_in_order()))
        for secret in ("PP-X", "S-1", "Pat Testcase", "free text", '"x"', "ALIVE", "XX"):
            assert secret not in text, (payload, secret)


def test_excluded_terms_and_free_text_labels_are_dropped_from_the_copy():
    cleaned = apply_fields(FIELDS, "hpo", ids_in_order())["phenopacket"]
    assert cleaned["phenotypicFeatures"] == [{"type": {"id": "HP:0001250"}}]
    assert plan_fields(FIELDS, "hpo").view.terms == ("HP:0001250",)


def test_a_feature_whose_id_is_not_an_hpo_id_is_left_out_and_noticed():
    fields = {"phenopacket": {"phenotypicFeatures": [{"type": {"id": "Pat Testcase seen at the clinic"}}, {"type": {"id": "HP:0001250"}}]}}
    assert apply_fields(fields, "hpo", ids_in_order())["phenopacket"]["phenotypicFeatures"] == [{"type": {"id": "HP:0001250"}}]
    assert plan_fields(fields, "hpo").notices == ("1 phenotypic feature without a valid HPO id was left out of the payload",)
    assert plan_fields(fields, "text").notices == ()


def test_the_notice_counts_several_features():
    fields = {"phenopacket": {"phenotypicFeatures": [{"type": {"id": "a b"}}, {"type": {"id": "c d"}}, {"type": 5}]}}
    assert plan_fields(fields, "hpo").notices == ("3 phenotypic features without a valid HPO id were left out of the payload",)


def test_the_gene_symbols_come_from_the_interpretations_and_the_cleaned_copy_holds_symbols_only():
    cleaned = apply_fields(FIELDS, "hpo+gene", ids_in_order())["phenopacket"]
    assert cleaned["interpretations"] == [{"gene": {"symbol": "SCN1A"}}]
    assert "c.100del" not in json.dumps(cleaned)


def test_the_year_of_creation_is_all_that_is_left_of_the_timestamp():
    assert apply_fields(FIELDS, "hpo", ids_in_order())["phenopacket"]["metaData"]["created"] == "2026"


def test_resource_descriptors_pass_but_other_values_in_them_do_not():
    cleaned = apply_fields(FIELDS, "hpo", ids_in_order())["phenopacket"]["metaData"]
    assert cleaned["resources"] == [{"id": "hp", "name": "human phenotype ontology", "version": "2026-12-09"}]
    odd = deep(FIELDS)
    odd["phenopacket"]["metaData"]["resources"] = [{"id": "hp", "name": "Pat Testcase" + AT + "example.org", "note": "free text"}]
    cleaned = apply_fields(odd, "hpo", ids_in_order())["phenopacket"]["metaData"]
    assert cleaned["resources"] == [{"id": "hp"}]
    assert rows(odd, "hpo")["/phenopacket/metaData/resources"][0] == "generalise"
    assert "/phenopacket/metaData/resources" not in rows(FIELDS, "hpo")
    assert rows(FIELDS, "text")["/phenopacket/metaData/resources"][0] == "drop"


def test_a_schema_version_that_is_not_a_short_code_is_dropped():
    odd = {"phenopacket": {"metaData": {"phenopacketSchemaVersion": "see the notes for Pat Testcase"}}}
    assert "phenopacketSchemaVersion" not in apply_fields(odd, "hpo", ids_in_order())["phenopacket"]["metaData"]
    assert rows(odd, "hpo")["/phenopacket/metaData/phenopacketSchemaVersion"] == ("drop", "value is not a short code")


def test_the_casespec_rows_and_cleaned_copy():
    table = rows(CASESPEC, "hpo+gene")
    assert table["/casespec/case_id"][0] == "replace" and table["/casespec/f1_case_ref"][0] == "drop"
    assert table["/casespec/knowledge_asof"][0] == "generalise" and table["/casespec/phenotype_terms"][0] == "keep"
    assert table["/casespec/onset_hpo"][0] == "drop" and table["/casespec/pedigree"][0] == "drop" and table["/casespec/<unlisted_field_1>"][0] == "drop"
    cleaned = apply_fields(CASESPEC, "hpo+gene", ids_in_order())["casespec"]
    assert cleaned == {
        "case_id": "case_aaaaaaaaaaaa", "schema_version": "2.0", "created_year": 2026, "assembly": "GRCh38", "knowledge_asof": "2026",
        "phenotype_terms": [{"hpo_id": "HP:0001250", "status": "present"}], "sex": "M",
    }


def test_the_casespec_term_list_keeps_only_the_identifier_and_the_status():
    assert "free text" not in json.dumps(apply_fields(CASESPEC, "hpo", ids_in_order()))


def test_a_casespec_value_that_is_not_a_short_code_is_dropped_with_a_row():
    odd = {"casespec": {"engine_mode": "blended", "universe": ["OMIM", "Pat Testcase's clinic"], "assembly": {"a": 1}}}
    cleaned = apply_fields(odd, "hpo", ids_in_order())["casespec"]
    assert cleaned == {"engine_mode": "blended"}
    table = rows(odd, "hpo")
    assert table["/casespec/universe"] == ("drop", "value is not a short code")
    assert table["/casespec/assembly"] == ("drop", "value is not a short code")
    assert "/casespec/engine_mode" not in table


def test_the_casespec_variants_keep_their_keys_only_when_the_payload_carries_variants():
    assert apply_fields(CASESPEC, "variants", ids_in_order())["casespec"]["variants"] == [{"key": "k1"}]
    assert "variants" not in apply_fields(CASESPEC, "hpo+gene", ids_in_order())["casespec"]
    assert rows(CASESPEC, "variants")["/casespec/variants"][0] == "generalise"


def test_a_variant_list_row_per_key_and_the_cleaned_copy():
    table = rows(CASESPEC, "hpo+gene")
    assert table["/variants/0/gene"][0] == "keep" and table["/variants/0/hgvs"][0] == "drop"
    assert table["/variants/0/zygosity"][0] == "drop" and table["/variants/0/<unlisted_field_1>"][0] == "drop"
    assert apply_fields(CASESPEC, "hpo+gene", ids_in_order())["variants"] == [{"gene": "KMT2D"}]
    assert apply_fields(CASESPEC, "variants", ids_in_order())["variants"] == [{"hgvs": "c.1A>G"}]


def test_a_value_of_the_wrong_kind_is_dropped_whole():
    table = rows({"phenopacket": 5, "casespec": "x", "variants": 3}, "hpo")
    assert table == {"/phenopacket": ("drop", "L0 allow-list (section 4.3)"), "/casespec": ("drop", "L0 allow-list (section 4.3)"),
                     "/variants": ("drop", "L0 allow-list (section 4.3)")}
    assert apply_fields({"phenopacket": 5, "casespec": "x", "variants": 3}, "hpo", ids_in_order()) == {}


def test_no_fields_means_no_rows_no_view_and_an_empty_copy():
    plan = plan_fields(None, "hpo")
    assert plan.rows == () and plan.view.terms == () and plan.identifier_fields == 0 and plan.genomic is False
    assert apply_fields(None, "hpo") == {}
    assert plan_fields({}, "hpo") == plan


def test_the_scored_view_reads_terms_sex_and_genes():
    plan = plan_fields(phenopacket_fields(genes=("SCN1A",)), "hpo+gene")
    assert plan.view.terms == ("HP:0000252", "HP:0001250", "HP:0001263")
    assert plan.view.genes == ("SCN1A",) and plan.view.sex == "F" and plan.view.age_released is True
    assert plan_fields(phenopacket_fields(), "text").view.terms == ()


@pytest.mark.parametrize(
    ("value", "letter"), [("FEMALE", "F"), ("MALE", "M"), ("female", "F"), ("F", "F"), ("m", None), ("OTHER_SEX", None), ("UNKNOWN_SEX", None), (5, None)],
)
def test_sex_is_read_as_a_letter_or_not_at_all(value, letter):
    fields = {"phenopacket": {"subject": {"sex": value}}}
    assert plan_fields(fields, "hpo").view.sex == letter


def test_the_casespec_sex_is_used_before_the_phenopacket_sex():
    fields = {"casespec": {"sex": "M"}, "phenopacket": {"subject": {"sex": "FEMALE"}}}
    assert plan_fields(fields, "hpo").view.sex == "M"


def test_the_identifier_fields_are_counted():
    assert plan_fields(FIELDS, "hpo").identifier_fields == 6
    assert plan_fields(phenopacket_fields(), "hpo").identifier_fields == 0
    assert plan_fields({"phenopacket": {"subject": {"alternateIds": ["x"]}}}, "hpo").identifier_fields == 1


def test_a_variant_string_makes_the_case_genomic():
    assert plan_fields(FIELDS, "hpo").genomic is True
    assert plan_fields({"variants": [{"gene": "KMT2D", "hgvs": "c.1A>G"}]}, "hpo").genomic is True
    assert plan_fields({"variants": [{"gene": "KMT2D"}]}, "hpo").genomic is False
    assert plan_fields(phenopacket_fields(genes=("SCN1A",)), "hpo").genomic is False


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("NM_000001.3:c.100del", True), ("variant c.123A>G here", True), ("p.Arg41Ter alone", False), ("c.1_2insAT", True),
        ("ENST00000123456.1:c.5G>A", True), ("plain text with no variant", False), ("HP:0001250", False),
    ],
)
def test_variant_strings_in_text_are_recognised(text, found):
    assert text_has_variant_string(text) is found


def test_hpo_ids_and_safe_codes_have_their_shapes():
    assert HPO_ID.match("HP:0001250") and not HPO_ID.match("HP:123") and not HPO_ID.match("hp:0001250") and not HPO_ID.match("HP:00012501")
    assert SAFE_CODE.match("GRCh38") and SAFE_CODE.match("2.0")
    assert not SAFE_CODE.match("two words") and not SAFE_CODE.match("a" * 49) and not SAFE_CODE.match("")


def test_rows_come_in_a_fixed_order_whatever_the_order_of_the_keys():
    reordered = {"extra": FIELDS["extra"], "phenopacket": {k: PP[k] for k in reversed(list(PP))}}
    assert plan_fields(reordered, "hpo").rows == plan_fields(FIELDS, "hpo").rows
    assert plan_fields(FIELDS, "hpo").rows == plan_fields(deep(FIELDS), "hpo").rows


def test_planning_and_applying_do_not_change_the_input():
    before = json.dumps(FIELDS, sort_keys=True)
    plan_fields(FIELDS, "hpo+gene")
    apply_fields(FIELDS, "hpo+gene", ids_in_order())
    assert json.dumps(FIELDS, sort_keys=True) == before


# --- values that pass into a payload by shape only ---


@pytest.mark.parametrize("value", ["Jane Smith", "female patient", "x" * 40, 5, None, ["F"], {"a": 1}, "f", "Female"])
def test_a_sex_value_that_is_not_a_code_is_left_out_with_a_row(value):
    fields = {"phenopacket": {"subject": {"sex": value}}, "casespec": {"sex": value}}
    cleaned = apply_fields(fields, "hpo", ids_in_order())
    assert "sex" not in cleaned["phenopacket"]["subject"] and "sex" not in cleaned["casespec"]
    table = rows(fields, "hpo")
    assert table["/phenopacket/subject/sex"] == ("drop", "value is not a sex code")
    assert table["/casespec/sex"] == ("drop", "value is not a sex code")


@pytest.mark.parametrize("value", ["F", "M", "unknown", "FEMALE", "MALE", "OTHER_SEX", "UNKNOWN_SEX"])
def test_a_sex_code_passes(value):
    fields = {"phenopacket": {"subject": {"sex": value}}, "casespec": {"sex": value}}
    cleaned = apply_fields(fields, "hpo", ids_in_order())
    assert cleaned["phenopacket"]["subject"]["sex"] == value and cleaned["casespec"]["sex"] == value
    assert rows(fields, "hpo")["/casespec/sex"][0] == "keep"


def test_the_taxonomy_keeps_its_taxon_id_and_nothing_else():
    fields = {"phenopacket": {"subject": {"taxonomy": {"id": "NCBITaxon:9606", "label": "Pat Testcase lives in Exampleville"}}}}
    assert apply_fields(fields, "hpo", ids_in_order())["phenopacket"]["subject"]["taxonomy"] == {"id": "NCBITaxon:9606"}
    assert rows(fields, "hpo")["/phenopacket/subject/taxonomy"] == ("generalise", "only the taxon id is kept")


@pytest.mark.parametrize("value", [{"label": "Homo sapiens"}, {"id": "Pat Testcase"}, "NCBITaxon:9606", {"id": "NCBITaxon:abc"}, 7])
def test_a_taxonomy_without_a_taxon_id_is_left_out(value):
    fields = {"phenopacket": {"subject": {"taxonomy": value}}}
    assert "taxonomy" not in apply_fields(fields, "hpo", ids_in_order())["phenopacket"]["subject"]
    assert rows(fields, "hpo")["/phenopacket/subject/taxonomy"] == ("drop", "value is not a taxon id")


@pytest.mark.parametrize("value", ["Pat Testcase", 2026, "", None, "26-03"])
def test_a_knowledge_date_that_is_not_a_date_is_left_out(value):
    fields = {"casespec": {"knowledge_asof": value}}
    assert "knowledge_asof" not in apply_fields(fields, "hpo", ids_in_order())["casespec"]
    assert rows(fields, "hpo")["/casespec/knowledge_asof"] == ("drop", "value is not a date")


def test_a_knowledge_date_is_cut_to_its_year():
    fields = {"casespec": {"knowledge_asof": "2026-03-01"}}
    assert apply_fields(fields, "hpo", ids_in_order())["casespec"]["knowledge_asof"] == "2026"


@pytest.mark.parametrize("symbol", ["Pat Testcase", "Smith and Jones", "", "9ABC", "A" * 30, "SCN1A, KMT2D", 5, None])
def test_a_gene_symbol_that_is_not_shaped_like_one_is_left_out(symbol):
    fields = {"variants": [{"gene": symbol}], "phenopacket": {"interpretations": [{"diagnosis": {"genomicInterpretations": [{"gene": {"symbol": symbol}}]}}]}}
    cleaned = apply_fields(fields, "hpo+gene", ids_in_order())
    assert "variants" not in cleaned and cleaned["phenopacket"]["interpretations"] == []
    plan = plan_fields(fields, "hpo+gene")
    assert plan.view.genes == ()
    assert rows(fields, "hpo+gene")["/variants/0/gene"] == ("drop", "value is not shaped like a gene symbol")


def test_gene_symbols_of_the_usual_shapes_pass_and_the_left_out_ones_are_counted_in_a_notice():
    fields = {"variants": [{"gene": "SCN1A"}, {"gene": "C9orf72"}, {"gene": "HLA-A"}, {"gene": "Pat Testcase"}, {"gene": "MT-ND1"}]}
    plan = plan_fields(fields, "hpo+gene")
    assert plan.view.genes == ("C9orf72", "HLA-A", "MT-ND1", "SCN1A")
    assert plan.notices == ("1 gene symbol not shaped like a gene symbol was left out of the payload",)
    two = plan_fields({"variants": [{"gene": "a b"}, {"gene": "c d"}]}, "hpo+gene")
    assert two.notices == ("2 gene symbols not shaped like a gene symbol were left out of the payload",)


@pytest.mark.parametrize("value", ["Pat Testcase", "c.1A>G and Pat Testcase", "NM_000001.1:c.Pat Testcase", "see chart", "", 5, None])
def test_a_variant_string_that_is_not_shaped_like_one_is_left_out(value):
    fields = {"variants": [{"gene": "KMT2D", "hgvs": value}]}
    assert "variants" not in apply_fields(fields, "variants", ids_in_order())
    assert rows(fields, "variants")["/variants/0/hgvs"] == ("drop", "value is not shaped like a variant string")


@pytest.mark.parametrize(
    "value", ["c.1A>G", "NM_000001.3:c.100del", "NC_000001.11:g.123456A>T", "ENST00000123456.1:c.5G>A", "c.1_2insAT", "NP_000001.1:p.(Arg41Ter)"],
)
def test_a_variant_string_of_the_usual_shapes_passes(value):
    assert apply_fields({"variants": [{"hgvs": value}]}, "variants", ids_in_order())["variants"] == [{"hgvs": value}]


@pytest.mark.parametrize("key", ["Pat Testcase", "", 5, None, "x" * 60])
def test_a_casespec_variant_key_that_is_not_a_short_code_is_left_out(key):
    cleaned = apply_fields({"casespec": {"variants": [{"key": key}, {"key": "k1"}]}}, "variants", ids_in_order())
    assert cleaned["casespec"]["variants"] == [{"key": "k1"}]
    assert "variants" not in apply_fields({"casespec": {"variants": [{"key": key}]}}, "variants", ids_in_order())["casespec"]


# --- keys that are not on the allow-list are never written into a report ---


def test_an_unlisted_key_is_numbered_in_key_order_and_its_text_is_not_in_any_row():
    fields = {
        "zeta": 1, "alpha mrn 4455667": 2, "phenopacket": {"Jane Smith": 1, "id": "x", "q": 2, "subject": {"jane" + AT + "example.org": 1, "id": "y"}},
        "variants": [{"gene": "SCN1A", "patient name": "x", "a": 1}],
    }
    plan = plan_fields(fields, "hpo")
    paths = [r.path for r in plan.rows]
    assert paths.count("/<unlisted_field_1>") == 1 and paths.count("/<unlisted_field_2>") == 1
    assert "/phenopacket/<unlisted_field_1>" in paths and "/phenopacket/<unlisted_field_2>" in paths
    assert "/phenopacket/subject/<unlisted_field_1>" in paths and "/variants/0/<unlisted_field_2>" in paths
    blob = json.dumps([[r.path, r.action, r.rule] for r in plan.rows])
    for text in ("zeta", "mrn", "Jane", "example.org", "patient name"):
        assert text not in blob
    assert len(paths) == len(set(paths))


def test_the_numbering_follows_the_sorted_key_order_so_the_rows_do_not_depend_on_insertion_order():
    forward = {"b": 1, "a": 2, "c": 3}
    assert plan_fields(forward, "hpo").rows == plan_fields(dict(reversed(list(forward.items()))), "hpo").rows


def test_a_key_that_is_a_path_does_not_make_a_path():
    plan = plan_fields({"phenopacket": {"../casespec/sex": 1, "subject/id": 2}}, "hpo")
    assert all("casespec" not in r.path and "subject/id" not in r.path for r in plan.rows)
