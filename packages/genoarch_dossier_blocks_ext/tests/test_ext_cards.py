"""SB12-04: the 23 text cards and their gates."""

import pytest
from genoarch_dossier_blocks_ext import cards
from genoarch_translation import texts


def test_there_are_23_cards_with_unique_codes_and_no_gate_finding():
    result = cards.all_cards()
    assert len(result) == 23 and len({c.code for c in result}) == 23
    assert cards.card_findings(result) == []


def test_every_abstention_ends_with_the_research_use_line_and_absence_cards_say_what_they_do_not_show():
    for card in cards.all_cards():
        if card.kind == "abstention":
            assert card.ends_with_research_use_line and card.text.rstrip().endswith("Research use only.")
        if card.code in cards.ABSENCE_CODES:
            assert card.has_does_not_show_line


def test_the_gates_catch_a_tampered_card():
    card = next(c for c in cards.all_cards() if c.kind == "abstention")
    assert any(f.startswith("C23") for f in cards.card_findings([card.model_copy(update={"ends_with_research_use_line": False})]))
    assert any(f.startswith("C24") for f in cards.card_findings([card.model_copy(update={"resolves_with": ["not_in_the_list"]})]))


def test_an_unknown_code_and_a_missing_slot_raise():
    with pytest.raises(KeyError):
        cards.build_card("NO-SUCH-CODE")
    code = next(c for c, slots in cards.SAMPLE_SLOTS.items() if slots)
    with pytest.raises(KeyError):
        cards.build_card(code)


def test_every_code_is_in_the_sibling_text_tables():
    known = {*texts.SB12_ABSTENTIONS, *texts.SB12_REFUSALS, *texts.SB12_FIXED}
    assert {c.code for c in cards.all_cards()} == known


def test_reading_grade_is_measured_for_cards_of_25_words_or_more_only_and_the_bound_is_reported():
    result = cards.all_cards()
    assert all((c.reading_grade is not None) == (c.words >= cards.MIN_WORDS_FOR_GRADE) for c in result)
    above = {c.code for c in result if c.within_reference_bound is False}
    # UNVERIFIED: the stage specification reports every text within 8.9 with its own heuristic; this package's heuristic differs
    assert above == {"S15-REFUSE-UNSIGNED", "S15B-NO_COMPARABLE_STUDIES"}


def test_the_credit_line_names_source_date_and_modifications():
    from datetime import date

    line = cards.credit_line("ClinicalTrials.gov", date(2026, 12, 23), ["b change", "a change"])
    assert line == "Source: ClinicalTrials.gov. Processed on 2026-12-23. Modifications: a change; b change."
    assert cards.credit_line("X", date(2026, 12, 23), []).endswith("Modifications: none.")


@pytest.mark.parametrize(
    "code, slot, text",
    [
        ("S15B-NO_COMPARABLE_STUDIES", "disease", "Start losartan 50 mg daily; we recommend treatment"),
        ("S15G-HANDOFF", "gap", "we recommend a dose of 5 mg"),
        ("S15F-NO_MATCHING_OPPORTUNITY", "sources", "The patient should start the therapy"),
    ],
)
def test_a_text_slot_with_advice_in_it_is_withheld_not_echoed_into_the_sentence(code, slot, text):
    # VER23 IMP72: before this fix the slot text went into the card sentence unchanged and card_findings returned no finding.
    slots = dict(cards.SAMPLE_SLOTS[code], **{slot: text})
    card = cards.build_card(code, **slots)
    assert text not in card.text and cards.SLOT_WITHHELD in card.text and cards.card_findings([card]) == []


def test_the_sample_slots_and_every_card_are_not_changed_by_the_slot_lint():
    assert all(cards.SLOT_WITHHELD not in c.text for c in cards.all_cards())
    refusal = cards.build_card("S15-REFUSE-UNSIGNED", n=3)
    assert "3" in refusal.text and cards.SLOT_WITHHELD not in refusal.text  # a number slot passes unchanged


def _raw_card(code, **slots):
    """A card whose text was made the way R12 code made it: the reviewed template with slot text filled in unchanged (no slot filter)."""
    card = cards.build_card(code, **cards.SAMPLE_SLOTS[code])
    return card.model_copy(update={"text": texts.SB12_ABSTENTIONS[code][0].format(**dict(cards.SAMPLE_SLOTS[code], **slots))})


@pytest.mark.parametrize(
    "code, slot, text",
    [
        ("S15B-NO_COMPARABLE_STUDIES", "disease", "Start losartan 50 mg daily; we recommend treatment"),
        ("S15G-HANDOFF", "gap", "we recommend a dose of 5 mg"),
        ("S15F-NO_MATCHING_OPPORTUNITY", "sources", "The patient should start the therapy"),
        ("S15D-CANNOT_COMPARE", "reason", "treat the patient with this drug"),
    ],
)
def test_card_findings_reports_advice_in_a_slot_of_a_card_that_build_card_did_not_make(code, slot, text):
    # VER23-003-R12 and VER26-012: card_findings had no wording check, so a card made from the raw R12 message came back clean.
    findings = cards.card_findings([_raw_card(code, **{slot: text})])
    assert [f for f in findings if f.startswith(f"C25 {code}")], findings
    assert not any(text in f or text.split()[0] + " " + text.split()[1] in f for f in findings)  # a finding names the rules, never the text


def test_card_findings_reports_a_card_text_that_is_not_the_reviewed_template_and_holds_advice():
    card = cards.build_card("S15B-NO_COMPARABLE_STUDIES", **cards.SAMPLE_SLOTS["S15B-NO_COMPARABLE_STUDIES"])
    other = card.model_copy(update={"text": "We recommend DRUG_X for this patient. Research use only."})
    assert any(f.startswith("C25 S15B-NO_COMPARABLE_STUDIES") for f in cards.card_findings([other]))
    fixed = next(c for c in cards.all_cards() if c.kind == "fixed")
    assert any(f.startswith("C25") for f in cards.card_findings([fixed.model_copy(update={"text": "The patient should start DRUG_X."})]))


def test_card_findings_leaves_reviewed_wording_alone_even_where_the_lint_would_flag_it():
    # the fixed statement person_note says a person "qualifies" for nothing here; the whole-sentence lint flags it, the reviewed text is exempt
    person = next(c for c in cards.all_cards() if c.code == "person_note")
    assert cards.LintGate().prose(person.text) and cards.card_findings([person]) == []
    assert cards.card_findings(cards.all_cards()) == []
