"""Names, places, organisations and relatives; the eponym and gene-symbol guard; and the rule that a name context outranks the guard."""
import pytest

from ._helpers import detections, redacted_at_e0


def only(ctx, text, cls=None):
    return [d for d in detections(ctx, text) if cls is None or d[1] == cls]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Pat Testcase was seen.", ["Pat Testcase"]),
        ("Testcase-Sample came", ["Testcase-Sample"]),
        ("Pat and Quinn arrived", ["Pat", "Quinn"]),
        ("Sample's mother", ["Sample"]),
        ("Dr. Lange said hello", ["Lange"]),
        ("Dr Lange said", ["Lange"]),
        ("Dr. Horner said", ["Horner"]),
        ("Mrs. Fakeman Pat", ["Fakeman Pat"]),
        ("Dr. Smith's notes", ["Smith"]),
        ("Seen by Dr. Vexley Thornquist", ["Vexley Thornquist"]),
        ("Mother: Alex Mockridge.", ["Alex Mockridge"]),
        ("Signed by: Thornquist.", ["Thornquist"]),
        ("mother Marlene came", ["Marlene"]),
        ("the patient Zorg arrived", ["Zorg"]),
        ("His brother Bryn visited.", ["Bryn"]),
    ],
)
def test_names_are_found_by_list_title_label_or_role_word(syn_ctx, text, expected):
    assert [d[0] for d in only(syn_ctx, text, "NAME") if d[2] == "replace"] == expected


@pytest.mark.parametrize(
    ("text", "rule"),
    [("Pat Testcase", "D-NAME"), ("Dr. Lange", "N-TITLE"), ("Mother: Alex", "N-LABEL"), ("mother Marlene", "N-WEAK")],
)
def test_each_name_hit_says_which_rule_found_it(syn_ctx, text, rule):
    assert rule in [d[3] for d in detections(syn_ctx, text)]


@pytest.mark.parametrize("text", ["Mother and father attended", "her sister and brother", "the grandmother and two cousins"])
def test_relatives_stay_as_role_words(syn_ctx, text):
    found = detections(syn_ctx, text)
    assert found and all(d[1] == "FAMILY" and d[2] == "keep" for d in found)
    assert redacted_at_e0(syn_ctx, text) == text


@pytest.mark.parametrize(
    ("text", "cls", "rule"),
    [
        ("Exampleville", "PLACE", "D-PLACE"),
        ("Mockfield Clinic", "ORG", "R-ORG-SUFFIX"),
        ("Notional Pediatric Institute", "ORG", "R-ORG-SUFFIX"),
        ("Example Children's Hospital", "ORG", "R-ORG-SUFFIX"),
    ],
)
def test_places_and_organisations_are_found(syn_ctx, text, cls, rule):
    assert (text, cls, "replace", rule) in detections(syn_ctx, text)


def test_a_place_and_an_organisation_in_one_sentence(syn_ctx):
    found = detections(syn_ctx, "seen at Example Children's Hospital in Exampleville")
    assert [(d[0], d[1]) for d in found] == [("Example Children's Hospital", "ORG"), ("Exampleville", "PLACE")]


def test_a_title_without_a_following_name_finds_nothing(syn_ctx):
    assert only(syn_ctx, "Dr. said so", "NAME") == []


@pytest.mark.parametrize(
    "text", ["Horner syndrome is rare", "Marfan syndrome and Horner syndrome", "Cornelia de Lange syndrome", "features of Cornelia de Lange"],
)
def test_a_disease_name_with_a_surname_is_kept(syn_ctx, text):
    found = only(syn_ctx, text)
    assert found and all(d[2] == "keep" and d[3] == "G-EPONYM" for d in found)
    assert redacted_at_e0(syn_ctx, text) == text


def test_the_whole_multi_word_eponym_is_one_kept_span(syn_ctx):
    assert only(syn_ctx, "features of Cornelia de Lange syndrome") == [("Cornelia de Lange", "NAME", "keep", "G-EPONYM")]


@pytest.mark.parametrize("text", ["SCN1A variant and KMT2D", "a KMT2D variant", "SYNTHGENE1 and MOCKG1"])
def test_gene_symbols_are_kept(syn_ctx, text):
    found = only(syn_ctx, text)
    assert found and all(d[2] == "keep" and d[3] == "G-GENE" for d in found)


def test_a_gene_symbol_in_the_wrong_case_is_not_kept(syn_ctx):
    assert all(d[2] != "keep" for d in only(syn_ctx, "an scn1 variant"))
    assert ("SCN", "UNRESOLVED", "review", "U-UNKNOWN") in only(syn_ctx, "SCN1a")


def test_a_one_word_eponym_without_a_generic_noun_is_not_kept(syn_ctx):
    assert only(syn_ctx, "Horner said", "NAME") == []
    assert ("Horner", "UNRESOLVED", "review", "U-UNKNOWN") in only(syn_ctx, "Horner said")


def test_a_name_context_outranks_the_guard_in_the_synthetic_table(syn_ctx):
    assert only(syn_ctx, "Dr. Horner said") == [("Horner", "NAME", "replace", "N-TITLE")]
    assert redacted_at_e0(syn_ctx, "Dr. Horner said") == "Dr. [NAME_1] said"


def test_the_same_name_gets_the_same_placeholder(syn_ctx):
    text = "Pat Testcase came. Later pat testcase left. Quinn waited."
    assert redacted_at_e0(syn_ctx, text) == "[NAME_1] came. Later [NAME_1] left. [NAME_2] waited."


# --- the repository's own HPO-derived label table (skipped outside a source checkout) ---


def test_cornelia_de_lange_survives_and_dr_lange_does_not(real_ctx):
    kept = redacted_at_e0(real_ctx, "Features overlap Cornelia de Lange syndrome.")
    assert kept == "Features overlap Cornelia de Lange syndrome."
    said = redacted_at_e0(real_ctx, "Dr. Lange said the features overlap.")
    assert said == "Dr. [NAME_1] said the features overlap."


def test_both_in_one_note(real_ctx):
    text = "Dr. Lange said it resembles Cornelia de Lange syndrome."
    assert redacted_at_e0(real_ctx, text) == "Dr. [NAME_1] said it resembles Cornelia de Lange syndrome."


@pytest.mark.parametrize(
    "text",
    ["Williams syndrome", "Dravet syndrome", "Kabuki syndrome", "Prader-Willi syndrome", "Angelman syndrome", "Horner syndrome", "the Babinski sign"],
)
def test_well_known_disease_names_with_surnames_are_kept_by_the_real_table(real_ctx, text):
    found = only(real_ctx, text)
    assert found and all(d[2] == "keep" for d in found)
    assert redacted_at_e0(real_ctx, text) == text


@pytest.mark.parametrize("text", ["Dr. Williams said", "Mr Williams", "Dr. Horner said", "Dr. Lange said"])
def test_a_title_turns_an_eponym_surname_into_a_name(real_ctx, text):
    (hit,) = only(real_ctx, text)
    assert hit[1:] == ("NAME", "replace", "N-TITLE")


@pytest.mark.parametrize("text", ["Lange said hello", "He met Williams", "Smith said hello", "Horner said", "Marfan said"])
def test_a_bare_eponym_surname_with_no_disease_noun_goes_to_review(real_ctx, text):
    found = only(real_ctx, text)
    assert len(found) == 1 and found[0][1:] == ("UNRESOLVED", "review", "U-UNKNOWN")


@pytest.mark.parametrize("text", ["BRCA1 and TP53 and CHD7", "SCN1A variant", "a KMT2D variant"])
def test_gene_symbols_from_the_repository_gene_index_are_kept(real_ctx, text):
    found = only(real_ctx, text)
    assert found and all(d[2:] == ("keep", "G-GENE") for d in found)


def test_an_unknown_gene_like_word_is_flagged(real_ctx):
    assert ("Zxqv", "UNRESOLVED", "review", "U-UNKNOWN") in only(real_ctx, "Zxqv1 gene")


@pytest.mark.parametrize("text", ["Apgar score 9", "CDC guidance", "OMIM 123456", "Down syndrome"])
def test_clinical_words_and_codes_are_not_flagged_by_the_real_table(real_ctx, text):
    assert all(d[1] not in ("NAME", "UNRESOLVED") or d[2] == "keep" for d in only(real_ctx, text))


def test_a_name_inside_a_disease_sentence_is_still_removed(real_ctx):
    text = "Pat Testcase has features of Cornelia de Lange syndrome and a SCN1A variant."
    assert redacted_at_e0(real_ctx, text) == "[NAME_1] has features of Cornelia de Lange syndrome and a SCN1A variant."
