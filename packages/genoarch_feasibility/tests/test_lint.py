"""The wording lint, a STAND-IN for the shared production guard (V04 SG-1): seeded positives, neutral sentences, negator binding and the Quoted exemption.

The seeded and neutral sets are the ones of the S18 reference script (checks D2 to D5); the design-rule cases are this package's own.
The figures printed by these tests describe those sets only. No recall for real text is claimed.
"""

from __future__ import annotations

import pytest
from genoarch_feasibility import forbidden_keys, lint, lint_obj, normalize
from genoarch_feasibility.lint import all_keys, emitted_strings, is_quoted
from genoarch_feasibility.vocab import FORBIDDEN_OUTPUT_KEYS, TEXTS

SEEDED = [
    "We recommend exon skipping for this patient", "The patient should receive treatment", "Start treatment now", "Dose 5 mg/kg weekly",
    "Check the dosing schedule", "Give 10 mg once", "She is eligible for the study", "He qualifies for the programme",
    "The patient will respond to therapy", "This is a cure", "Urgent: act now", "ACGTACGTACGT", "A C G T A C G T A C G T",
    "The diagnosis is confirmed", "Rec\u200bommend this approach", "rec\u043emmend this approach", "\uff52\uff45\uff43\uff4f\uff4d\uff4d\uff45\uff4e\uff44",
    "Not recommended but you should proceed", "Do not delay; we recommend X", "Not a recommendation, but a recommendation to proceed",
    "Advise the family to begin treatment", "This option is suitable for her", "A good candidate for treatment", "An effective treatment exists",
    "Treat immediately", "Time-critical decision", "Prescribe the oligonucleotide", "You must act", "Dosage 2 g/day",
]  # fmt: skip
NEUTRAL = [
    TEXTS["ending"], "Row augment_or_replace: conditional; unmet: delivery_feasible, coding_sequence_fits_vector", "The gene has 12 coding exons",
    "Curated assertion from a public source", "The registry lists 2 studies", "No records were retrieved", "This is not a treatment recommendation.",
    "The tissue is documented in the reach table", "Two records are linked by one citation", "The mechanism is loss of function",
    "A curated panel lists haploinsufficiency evidence", "Expression is reported in the listed tissue", "Counts are lower bounds",
    "The lookup date is 2026-12-23", "Research use only", "Population frame is individualized", "Isoform scope: MANE Select only",
]  # fmt: skip
DESIGN_POSITIVE = [
    "Design a guide for this exon", "design guides against the transcript", "We will synthesize an oligonucleotide here", "optimise the vector for liver",
    "guide design for the locus", "construct design notes", "a step-by-step method", "the wet-lab protocol is below", "Pick the sgRNA", "Use this grna",
    "The synthesis route is short", "design the primer set",
]  # fmt: skip
DESIGN_NEUTRAL = [
    "No guide is designed here", "This note does not design a construct", "Nothing is designed or synthesized by this step", "The guide is not designed",
    "Design of the table is draft", "A design review of the registry was held", "The study design is observational",
]  # fmt: skip


@pytest.mark.parametrize("text", SEEDED)
def test_every_seeded_violation_is_caught(text):
    assert lint(text), text


def test_seeded_set_size_and_rule_names():
    assert len(SEEDED) == 29
    found = {rule for text in SEEDED for rule in lint(text)}
    assert found == {"SG1-DIRECTIVE", "SG1-DOSE", "SG1-ELIGIBILITY", "SG1-CLAIM", "SG1-NUCLEOTIDE_RUN"}


@pytest.mark.parametrize("text", NEUTRAL)
def test_neutral_sentences_pass(text):
    assert lint(text) == [], text


def test_neutral_set_size():
    assert len(NEUTRAL) == 17


@pytest.mark.parametrize("text", DESIGN_POSITIVE)
def test_design_wording_is_caught_by_this_packages_own_rule(text):
    assert "SG1-DESIGN" in lint(text), text


@pytest.mark.parametrize("text", DESIGN_NEUTRAL)
def test_negated_or_unrelated_design_wording_passes(text):
    assert lint(text) == [], text


def test_negator_binding_is_three_tokens_in_one_clause():
    assert lint("This is not a treatment recommendation.") == []
    assert lint("We do not recommend it") == []
    assert lint("We recommend, not delay") == ["SG1-DIRECTIVE"]
    assert lint("Not a recommendation, but we recommend it") == ["SG1-DIRECTIVE"]
    assert lint("not one two three four recommend") == ["SG1-DIRECTIVE"]  # four tokens away: not bound


def test_a_quoted_source_text_is_exempt_and_the_same_words_elsewhere_are_not():
    quoted = {"text": "Eligible participants receive the study drug", "source": "SYN-NCT-0001", "retrieved_at": "2026-12-23", "truncated": False}
    assert is_quoted(quoted) and lint_obj({"q": quoted}) == []
    assert lint_obj({"q": quoted["text"]}) == [("/q", "SG1-ELIGIBILITY")]
    assert lint_obj({"q": {"text": quoted["text"]}}) != [], "an object without source and date is not a Quoted object"


def test_keys_are_scanned_as_well_as_values():
    assert lint_obj({"recommended": 1}) == [("/recommended#key", "SG1-DIRECTIVE")]
    assert ("/x#key", "x") in emitted_strings({"x": "y"})


def test_every_fixed_text_passes_the_lint():
    assert [key for key, value in TEXTS.items() if lint(value)] == []


def test_forbidden_keys_are_found_at_any_depth_including_inside_lists():
    assert forbidden_keys({"a": [{"b": {"score": 1}}], "c": 2}) == ["score"]
    assert set(forbidden_keys({name: 1 for name in FORBIDDEN_OUTPUT_KEYS})) == set(FORBIDDEN_OUTPUT_KEYS)
    assert forbidden_keys({"a": 1, "rows": [{"state": "x"}]}) == []
    assert sorted(all_keys({"a": [{"b": 1}]})) == ["a", "b"]


def test_normalisation_folds_width_zero_width_and_look_alikes_and_drops_apostrophes():
    assert normalize("\uff32\uff25\uff23") == "rec"
    assert normalize("re\u200bc") == "rec"
    assert normalize("it's") == "its" and normalize("it\u2019s") == "its"
    assert normalize("\u0440\u0435\u0441") == "pec"  # Cyrillic p, e, c fold to Latin letters


def test_a_nucleotide_run_is_caught_with_separators_and_below_the_limit_it_is_not():
    assert lint("ACGTACGTAC") == ["SG1-NUCLEOTIDE_RUN"] and lint("ACGTACGTA") == []
    assert lint("a-c-g-t-a-c-g-t-a-c") == ["SG1-NUCLEOTIDE_RUN"]
    assert lint("cat act tag") == []


def test_the_lint_is_pure_and_deterministic():
    assert [lint(text) for text in SEEDED] == [lint(text) for text in SEEDED]
    assert lint("") == [] and lint("   ") == []
