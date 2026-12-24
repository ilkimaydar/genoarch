"""Structural input guards: one negative test per rule, and a check that no message repeats the rejected value."""

from __future__ import annotations

import pytest
from genoarch_connectors.egress import (
    MAX_PHENOTYPE_TERMS,
    MAX_VEP_VARIANTS,
    looks_like_variant_string,
    require_api_key,
    require_biolink_category,
    require_chembl_id,
    require_choice,
    require_curie,
    require_cursor_mark,
    require_ensembl_gene_id,
    require_gene_symbol,
    require_hpo_ids,
    require_non_negative_int,
    require_page_size,
    require_pmids,
    require_search_text,
    require_uids,
    require_uniprot_accession,
    vep_region_line,
)
from genoarch_connectors.errors import EgressRefusedError, InvalidArgumentError

AT = "@"
EMAIL_LIKE = "someone" + AT + "example.org"
MARKER = "zq9marker"


def refusal_text(call, *args, **kwargs) -> str:
    with pytest.raises((EgressRefusedError, InvalidArgumentError)) as raised:
        call(*args, **kwargs)
    return str(raised.value)


# ----- literature search text ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("text", ['"FBN1" AND SRC:MED', "FBN1 AND aortic", "Marfan syndrome", "HLA-B", "p53 pathway", "BRCA1[gene]"])
def test_ordinary_search_text_is_accepted(text: str) -> None:
    assert require_search_text(text) == text


def test_search_text_is_stripped() -> None:
    assert require_search_text("  FBN1  ") == "FBN1"


@pytest.mark.parametrize(
    ("label", "value"),
    [
        ("not a string", 42),
        ("none", None),
        ("empty", ""),
        ("blank", "   "),
        ("too long", "a" * 201),
        ("too many words", " ".join(["w"] * 31)),
        ("control character", "FBN1\x00 AND aortic"),
        ("newline", "FBN1\nAND aortic"),
        ("email-like", f"{MARKER} {EMAIL_LIKE}"),
        ("url", f"{MARKER} https://example.org/x"),
        ("hpo id", f"{MARKER} HP:0001250"),
        ("hpo id lower case", f"{MARKER} hp:0001250"),
    ],
)
def test_each_search_text_rule_refuses_and_never_repeats_the_value(label: str, value: object) -> None:
    message = refusal_text(require_search_text, value)
    assert MARKER not in message
    assert EMAIL_LIKE not in message


@pytest.mark.parametrize("text", ["BRCA1 c.5266dup", "p.Arg123Cys in FBN1", "rs113993960", "1-230710048-A-G", "chr15:48760301:C:T", "NM_000138.5:c.8038A>G"])
def test_a_variant_string_is_an_e2_egress_and_is_refused_unless_the_gate_flag_is_given(text: str) -> None:
    assert "variant string" in refusal_text(require_search_text, text)
    assert require_search_text(text, allow_variant=True) == text


@pytest.mark.parametrize("text", ["FBN1 aortic", "Marfan", "p53", "rsv infection", "exon 5 deletion", "HLA-B27"])
def test_text_that_only_resembles_a_variant_is_not_refused(text: str) -> None:
    assert not looks_like_variant_string(text)
    assert require_search_text(text) == text


def test_the_variant_allowance_does_not_lift_the_other_rules() -> None:
    assert "email" in refusal_text(require_search_text, EMAIL_LIKE, allow_variant=True)
    assert "HPO" in refusal_text(require_search_text, "c.8038A>G HP:0001250", allow_variant=True)


# ----- identifiers ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("symbol", ["FBN1", "HLA-B", "MT-ND1", "C1orf112", "HIST1H2BC", "TRA@", "GENE_A", "A.B"])
def test_gene_symbols_of_ordinary_shape_are_accepted(symbol: str) -> None:
    assert require_gene_symbol(symbol) == symbol


@pytest.mark.parametrize(
    "value",
    ["", "   ", "FBN1 BRCA2", "a/b", "../etc", "x" * 41, EMAIL_LIKE, "FBN1;DROP", "-FBN1", "TRA@@", "FB N1", "FB\nN1", None, 1234],
    ids=[
        "empty",
        "blank",
        "space",
        "slash",
        "dots",
        "long",
        "email",
        "semicolon",
        "leading-hyphen",
        "double-at",
        "inner-space",
        "inner-newline",
        "none",
        "int",
    ],
)
def test_gene_symbols_of_odd_shape_are_refused(value: object) -> None:
    message = refusal_text(require_gene_symbol, value)
    assert EMAIL_LIKE not in message and "DROP" not in message


def test_surrounding_whitespace_is_stripped_from_a_gene_symbol() -> None:
    assert require_gene_symbol(" FBN1\n") == "FBN1"


@pytest.mark.parametrize("accession", ["P35555", "Q9Y6K9", "A0A024R161", "P05067-2", "O00533"])
def test_uniprot_accessions_are_accepted(accession: str) -> None:
    assert require_uniprot_accession(accession) == accession


@pytest.mark.parametrize("value", ["p35555", "P3555", "123456", "P35555-", "", "P35555/../x", "P35555;", None, 35555, "B35555X"])
def test_uniprot_accessions_of_wrong_shape_are_refused(value: object) -> None:
    refusal_text(require_uniprot_accession, value)


@pytest.mark.parametrize("value", ["ENSG00000166147", "ENSG00000166147.12"])
def test_ensembl_gene_ids_are_accepted(value: str) -> None:
    assert require_ensembl_gene_id(value) == value


@pytest.mark.parametrize("value", ["ENSG123", "ENST00000316623", "ensg00000166147", "ENSG00000166147.1234", "", None, "ENSG00000166147 OR 1=1"])
def test_ensembl_gene_ids_of_wrong_shape_are_refused(value: object) -> None:
    refusal_text(require_ensembl_gene_id, value)


@pytest.mark.parametrize("value", ["CHEMBL203", "CHEMBL1", "CHEMBL1234567890"])
def test_chembl_ids_are_accepted(value: str) -> None:
    assert require_chembl_id(value) == value


@pytest.mark.parametrize("value", ["chembl203", "CHEMBL", "CHEMBL12345678901", "CHEMBL20 3", "", None])
def test_chembl_ids_of_wrong_shape_are_refused(value: object) -> None:
    refusal_text(require_chembl_id, value)


def test_pubmed_ids_are_accepted_as_text_or_numbers() -> None:
    assert require_pmids(["43163207", 43139897]) == ("43163207", "43139897")
    assert require_uids(("5049046",)) == ("5049046",)


@pytest.mark.parametrize("value", ["43163207", [], ["0"], ["abc"], ["-1"], ["1234567890"], ["1.5"], [None], list(map(str, range(1, 202))), None], ids=str)
def test_pubmed_ids_of_wrong_shape_or_count_are_refused(value: object) -> None:
    refusal_text(require_pmids, value)


def test_the_id_count_limit_is_a_parameter() -> None:
    assert len(require_pmids(["1", "2", "3"], max_items=3)) == 3
    refusal_text(require_pmids, ["1", "2", "3", "4"], max_items=3)


def test_hpo_ids_are_normalised_to_upper_case_and_must_be_unique() -> None:
    assert require_hpo_ids(["hp:0001250", "HP:0001263"]) == ("HP:0001250", "HP:0001263")
    refusal_text(require_hpo_ids, ["HP:0001250", "hp:0001250"])


@pytest.mark.parametrize(
    "value", ["HP:0001250", [], ["HP:123"], ["HPO:0001250"], ["HP:00012501"], [None], [f"HP:{i:07d}" for i in range(1, MAX_PHENOTYPE_TERMS + 2)]], ids=str
)
def test_hpo_ids_of_wrong_shape_or_count_are_refused(value: object) -> None:
    refusal_text(require_hpo_ids, value)


def test_curies_are_checked_by_shape_and_optionally_by_prefix() -> None:
    assert require_curie("MONDO:0007947") == "MONDO:0007947"
    assert require_curie("HGNC:3603", prefixes=("HGNC", "MONDO")) == "HGNC:3603"
    for bad in ("MONDO", "MONDO:", ":123", "a b:1", "MONDO:00 07", "", None):
        refusal_text(require_curie, bad)
    refusal_text(require_curie, "ENSEMBL:ENSG00000166147", prefixes=("HGNC", "MONDO"))


def test_biolink_categories_must_look_like_biolink_names() -> None:
    assert require_biolink_category("biolink:DiseaseToPhenotypicFeatureAssociation") == "biolink:DiseaseToPhenotypicFeatureAssociation"
    for bad in ("DiseaseToPhenotypicFeatureAssociation", "biolink:", "biolink:A B", "biolink:Disease_To", "BIOLINK:Disease", "", None):
        refusal_text(require_biolink_category, bad)


# ----- variant keys ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("key", "line"),
    [
        ("1-230710048-A-G", "1 230710048 . A G . . ."),
        ("21-26960070-G-A", "21 26960070 . G A . . ."),
        ("X-5-a-g", "X 5 . A G . . ."),
        ("MT-100-ACG-A", "MT 100 . ACG A . . ."),
    ],
)
def test_variant_keys_become_vep_region_lines(key: str, line: str) -> None:
    assert vep_region_line(key) == line


@pytest.mark.parametrize(
    "key",
    ["chr1-1-A-G", "23-1-A-G", "0-1-A-G", "1-0-A-G", "1-1-A-N", "1-1-A", "1-99999999999-A-G", "1-2147483648-A-G", "1-1-A-G-extra", "1-1-A->", "", None, 5],
)
def test_malformed_variant_keys_are_refused(key: object) -> None:
    refusal_text(vep_region_line, key)


def test_the_vep_batch_limit_matches_the_plan() -> None:
    assert MAX_VEP_VARIANTS == 200


# ----- numbers, choices, tokens ---------------------------------------------------------------------------------------------


def test_page_size_is_a_bounded_integer() -> None:
    assert (require_page_size(1), require_page_size(100), require_page_size(7, low=5, high=9)) == (1, 100, 7)
    for bad in (0, 101, -1, True, "5", 5.0, None):
        with pytest.raises(InvalidArgumentError):
            require_page_size(bad)


def test_non_negative_int_is_bounded() -> None:
    assert require_non_negative_int(0, "retstart") == 0
    for bad in (-1, True, "1", 1.5, 1_000_001, None):
        with pytest.raises(InvalidArgumentError, match="retstart"):
            require_non_negative_int(bad, "retstart")


def test_a_choice_message_lists_the_allowed_names_and_never_the_rejected_value() -> None:
    assert require_choice("pubmed", ("pubmed", "clinvar"), "database") == "pubmed"
    for bad in (MARKER, "", None, 3):
        with pytest.raises(InvalidArgumentError) as raised:
            require_choice(bad, ("pubmed", "clinvar"), "database")
        assert "pubmed, clinvar" in str(raised.value) and MARKER not in str(raised.value)


def test_cursor_marks_are_the_first_page_marker_or_an_opaque_token() -> None:
    assert require_cursor_mark("*") == "*"
    assert require_cursor_mark("AoIIQG17iCg1Njg5NDk0Nw==") == "AoIIQG17iCg1Njg5NDk0Nw=="
    for bad in ("", "a b", "x" * 201, None, "*;", "a&b=c", "abc\n", "*\n"):
        with pytest.raises(InvalidArgumentError):
            require_cursor_mark(bad)


def test_api_key_checks_shape_only_and_never_echoes_the_value() -> None:
    assert require_api_key("abcDEF123_-xyz") == "abcDEF123_-xyz"
    for bad in ("short", "has space in it", "x" * 129, "semi;colon-key", "validkey123\n", None, 12345678):
        with pytest.raises(InvalidArgumentError) as raised:
            require_api_key(bad)
        assert "has space in it" not in str(raised.value) and "semi;colon-key" not in str(raised.value)


def test_error_classes_are_value_errors_for_callers_that_catch_value_error() -> None:
    assert issubclass(EgressRefusedError, ValueError) and issubclass(InvalidArgumentError, ValueError)
