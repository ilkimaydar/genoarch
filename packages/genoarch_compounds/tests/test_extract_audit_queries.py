"""Units for the deterministic extractor, the audit gate and the E1 query rules (SB10 section 4; backlog SB10-05, SB10-06, SB10-08)."""

import pytest
from genoarch_compounds import vocab
from genoarch_compounds.treatment_reports import (
    ExtractionAudit,
    QueryRefused,
    ReportsCase,
    audit_from_counts,
    build_queries,
    extract_record,
    field_gate,
    size_band,
    wilson_lower,
)
from genoarch_compounds.treatment_reports.extract import classify_design, drop_dose_sentences, extract_n, extract_outcome, split_sentences
from genoarch_compounds.treatment_reports.queries import build_query_texts, validate_with_connectors
from pydantic import ValidationError

NAMES = {"synthamide": "SYN-CPD-0001"}
LEXICON = {"diet_or_supplement": ["ketogenic diet"]}


def test_sentences_keep_their_offsets_into_the_original_text():
    text = "First one.  Second one? Third"
    for start, end, body in split_sentences(text):
        assert text[start:end] == body


def test_a_sentence_with_a_dose_frequency_or_regimen_is_dropped_before_anything_is_read():
    sentences = split_sentences("A child was treated with synthamide. The dose was 5 mg/kg/day. It was given twice daily. The regimen was long. Seizures fell.")
    kept, dropped = drop_dose_sentences(sentences)
    assert [s[2] for s in kept] == ["A child was treated with synthamide.", "Seizures fell."] and dropped == 3


@pytest.mark.parametrize("n,band", [(1, "n1"), (2, "n2_9"), (9, "n2_9"), (10, "n10_49"), (49, "n10_49"), (50, "n50_plus"), (None, "not_stated")])
def test_size_bands(n, band):
    assert size_band(n) == band


def test_a_size_below_one_is_refused():
    with pytest.raises(ValueError):
        size_band(0)


@pytest.mark.parametrize(
    "text,value",
    [
        ("Cohort of 14 patients.", 14),
        ("n = 31 participants were enrolled.", 31),
        ("Six children were treated.", 6),
        ("A 6-year-old girl was seen.", 1),
        ("A single patient was treated.", 1),
    ],
)
def test_size_patterns(text, value):
    found = extract_n(split_sentences(text))
    assert found is not None and found["value"] == value and text[found["offset"][0] : found["offset"][1]]


def test_no_size_is_stated_when_none_is_found():
    assert extract_n(split_sentences("Treatment was tried.")) is None


@pytest.mark.parametrize(
    "tags,text,n,design",
    [
        (["Randomized Controlled Trial"], "", None, "randomized_trial"),
        ([], "a randomised study", None, "randomized_trial"),
        (["Clinical Trial"], "", None, "nonrandomized_trial"),
        ([], "an open-label study", 12, "nonrandomized_trial"),
        ([], "an n-of-1 study", 1, "n_of_1_trial"),
        (["Case Reports"], "", 1, "case_report"),
        ([], "a retrospective series", 9, "cohort_or_series"),
        ([], "", 3, "cohort_or_series"),
        ([], "", 1, "case_report"),
        ([], "", None, "unclassified"),
    ],
)
def test_design_comes_from_tags_then_phrases_and_never_from_the_outcome(tags, text, n, design):
    assert classify_design(tags, text, n) == design
    assert classify_design(tags, text + " The patients improved greatly.", n) == design


@pytest.mark.parametrize(
    "sentence,category",
    [
        ("Seizure frequency decreased.", "improvement_reported"),
        ("There was no improvement.", "no_improvement_reported"),
        ("Symptoms did not improve.", "no_improvement_reported"),
        ("Symptoms worsened.", "worsening_reported"),
        ("Four had fewer seizures, three had no change and two had worse seizures.", "mixed"),
    ],
)
def test_outcome_categories_are_what_the_authors_state(sentence, category):
    found = extract_outcome(split_sentences(sentence), 1)
    assert found is not None and found["category"] == category


def test_a_negator_within_three_tokens_removes_the_improvement_reading():
    found = extract_outcome(split_sentences("Seizures were not improved."), 1)
    assert found is None or found["category"] != "improvement_reported"


def test_outcome_attribution_is_single_unclear_or_not_separable_and_harm_is_read():
    one = extract_record("A 6-year-old girl was treated with synthamide. Seizures decreased.", ["Case Reports"], NAMES, LEXICON)
    assert one.outcome["attribution"] == "single" and one.outcome["harm_reported"] is False
    two = extract_record("A 6-year-old girl was treated with synthamide and a ketogenic diet. Seizures decreased.", [], NAMES, LEXICON)
    assert two.outcome["attribution"] == "unclear" and [i["label"] for i in two.interventions] == ["synthamide", "ketogenic diet"]
    combo = extract_record("A 6-year-old girl was treated with synthamide. Other antiseizure medicines were continued. Seizures decreased.", [], NAMES, LEXICON)
    assert combo.outcome["attribution"] == "not_separable"
    harm = extract_record("Cohort of 9 patients treated with synthamide. Somnolence occurred. Seizures decreased.", [], NAMES, LEXICON)
    assert harm.outcome["harm_reported"] is True


def test_interventions_come_from_the_same_run_names_and_the_class_lexicon_only():
    found = extract_record("A child received aspirin and a ketogenic diet.", [], NAMES, LEXICON)
    assert [i["label"] for i in found.interventions] == ["ketogenic diet"]  # a name that is not in the run's S11 result is not read
    assert found.interventions[0]["class"] == "diet_or_supplement" and "parent_chembl" not in found.interventions[0]


def test_trial_pointers_are_read_as_opaque_text_only():
    found = extract_record("A 2-year-old boy was treated (registered as SYN-NCT-0001).", [], NAMES, LEXICON)
    assert found.trial_ids == ["SYN-NCT-0001"]


def test_the_wilson_lower_bound():
    assert wilson_lower(0, 0) == 0.0
    assert wilson_lower(200, 200) == pytest.approx(0.9812, abs=1e-3)
    assert wilson_lower(190, 200) == pytest.approx(0.9100, abs=2e-3)
    assert wilson_lower(100, 100) < wilson_lower(200, 200) < 1.0  # more records, a tighter bound
    with pytest.raises(ValueError):
        wilson_lower(5, 4)


def test_the_gate_passes_a_field_only_when_the_bound_reaches_the_minimum():
    audit = audit_from_counts(200, {"design": 198, "interventions": 150, "n_reported": 199, "outcome": 190})
    gate = field_gate(audit)
    assert gate.passed == {"design": True, "interventions": False, "n_reported": True, "outcome": True}
    assert gate.n == 200 and gate.min_lower_bound == vocab.MIN_LOWER_BOUND


def test_a_field_with_no_count_fails_and_no_audit_fails_every_field():
    assert field_gate(audit_from_counts(200, {"design": 200})).passed["outcome"] is False
    none = field_gate(None)
    assert not any(none.passed.values()) and none.n == 0


def test_the_audit_model_refuses_impossible_counts():
    for bad in ({"n": 10, "k": {"design": 11}}, {"n": 10, "k": {"colour": 5}}, {"n": 0, "k": {}}):
        with pytest.raises(ValidationError):
            ExtractionAudit.model_validate(bad)


def case(**changes):
    base = dict(gene="GENE_X", aliases=[], disease="SYN-DIS-0001", disease_terms=[], now="2026-12-23", asof="2024-06-30")
    base.update(changes)
    return ReportsCase.model_validate(base)


def test_queries_carry_the_gene_and_the_disease_term_and_nothing_else():
    texts = build_query_texts(case())
    assert [(t["source"], t["kind"]) for t in texts] == [("europepmc", "tag"), ("europepmc", "text"), ("pubmed", "tag"), ("pubmed", "text")]
    for item in texts:
        assert "GENE_X" in item["text"] and "SYN-DIS-0001" in item["text"]
    assert len(build_queries(case(), ["synthamide"])) == 4


def test_a_query_term_that_names_a_compound_of_the_run_is_refused():
    with pytest.raises(QueryRefused):
        build_queries(case(disease_terms=["synthamide responsive epilepsy"]), ["synthamide"])
    with pytest.raises(QueryRefused):
        build_queries(case(aliases=["hazardex"]), ["synthamide", "hazardex"])


def test_a_query_term_with_the_shape_of_a_case_id_is_refused():
    with pytest.raises(QueryRefused):
        build_queries(case(disease_terms=["case_8f3a21"]), [])


@pytest.mark.parametrize(
    "term",
    [
        "NM_000000.1:c.100A>G",  # a variant string (the connectors screen refuses it)
        "HP:0001250",  # an HPO id
        "https://example.invalid/x",  # a URL
        "someone" + "@" + "example.invalid",  # an address-like string, built from pieces
    ],
)
def test_the_connectors_screen_refuses_what_must_never_leave(term):
    with pytest.raises(QueryRefused):
        validate_with_connectors("europepmc", f"GENE_X AND {term}")
    with pytest.raises(QueryRefused):
        validate_with_connectors("pubmed", f"GENE_X AND {term}")


def test_queries_are_hashed_and_not_stored_as_text():
    records = build_queries(case(), [])
    assert all(len(r.text_sha256) == 64 and not hasattr(r, "text") for r in records)
