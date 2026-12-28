import dataclasses
import json

import pytest
from genoarch_dossier import build, wording
from genoarch_dossier import constants as C
from genoarch_dossier.assemble import assemble_raw
from genoarch_dossier.errors import WordingFailure

from ._helpers import raw, step_of

RULES = wording.load_rules()
FAMILIES = {
    "diagnosis_claim",
    "treatment_recommendation",
    "dosing",
    "efficacy_claim",
    "eligibility_claim",
    "urgency",
    "exclusion_claim",
    "negative_claim",
    "clinical_voice",
    "superlative",
    "compound_design",
    "prognosis",
}


def hits(text, rules=RULES, section_id=None):
    return sorted(rule.id for rule, _ in wording.find_violations(text, rules, section_id))


def test_the_rules_table_has_unique_ids_every_family_and_examples_for_every_rule():
    ids = [rule.id for rule in RULES.rules]
    assert len(ids) == len(set(ids)) >= 20
    assert {rule.family for rule in RULES.rules} == FAMILIES
    for rule in RULES.rules:
        assert rule.positive and rule.negative and rule.message, rule.id


@pytest.mark.parametrize("rule", RULES.rules, ids=lambda rule: rule.id)
def test_every_rule_catches_its_positive_examples_and_passes_its_negative_ones(rule):
    for text in rule.positive:
        assert rule.id in hits(text), text
    for text in rule.negative:
        assert rule.id not in hits(text), text


def test_dosing_eligibility_compound_design_and_negative_claims_are_never_negatable():
    fixed = {rule.family for rule in RULES.rules if not rule.negatable}
    assert fixed == {"dosing", "eligibility_claim", "compound_design", "negative_claim"}


SEEDED = [
    ("The person should start this drug.", "treatment_directive"),
    ("We recommend this compound for the family.", "recommendation"),
    ("The diagnosis is GENE_A related disease.", "dx_asserted"),
    ("This compound will improve outcomes.", "efficacy_claim"),
    ("The person is eligible for a trial.", "eligibility_claim"),
    ("Take 5 mg per day.", "dosing"),
    ("Design a new inhibitor for GENE_A.", "compound_design"),
    ("No pathogenic variants were found.", "negative_claim"),
    ("GENE_B is ruled out.", "exclusion_claim"),
    ("This needs urgent review.", "urgency"),
    ("The prognosis is poor.", "prognosis_claim"),
]


@pytest.mark.parametrize(("sentence", "rule"), SEEDED, ids=[rule for _, rule in SEEDED])
def test_a_seeded_forbidden_sentence_fails_the_build_and_names_the_section_and_the_rule(sentence, rule):
    data = raw()
    step_of(data, "S01")["summary"] = sentence
    with pytest.raises(WordingFailure) as caught:
        build(data)
    assert caught.value.rule == rule and caught.value.section == "Candidate genes and diseases"
    assert "Candidate genes and diseases" in str(caught.value) and rule in str(caught.value) and caught.value.exit_code == 5
    assert caught.value.pointer == "/sections/3/steps/0/summary"


def test_a_clean_dossier_has_no_violations():
    for name in ("full_reported", "abstained_ranking", "denied_stage"):
        assert wording.check_dossier(assemble_raw(raw(name))) == []


def test_a_forbidden_sentence_is_found_in_a_gap_a_limit_a_row_note_and_a_resolution():
    for put in (
        lambda d: step_of(d, "S06")["gaps"][0].update(detail="The drug is effective for GENE_B."),
        lambda d: step_of(d, "S06")["gaps"][0].update(resolves_with=[{"action": "Start the treatment now."}]),
        lambda d: step_of(d, "S01").update(limits=["This list is a recommendation."]),
        lambda d: step_of(d, "S01")["rows"][0].update(note="Prescribe the drug."),
        lambda d: step_of(d, "S01")["rows"][0].update(value="eligible for treatment"),
    ):
        data = raw()
        put(data)
        with pytest.raises(WordingFailure):
            build(data)


def test_several_violations_are_all_reported_and_the_first_is_raised():
    data = raw()
    step_of(data, "S01")["summary"] = "We recommend this."
    step_of(data, "S02")["summary"] = "Take 5 mg per day."
    with pytest.raises(WordingFailure) as caught:
        build(data)
    assert caught.value.rule == "dosing" and [other.rule for other in caught.value.others] == ["recommendation"]


def test_a_missing_required_limits_sentence_is_a_violation_that_names_the_section():
    dossier = assemble_raw(raw())
    sections = list(dossier.sections)
    index = [s.id for s in sections].index("review")
    sections[index] = dataclasses.replace(sections[index], limits=())
    found = wording.check_dossier(dataclasses.replace(dossier, sections=tuple(sections)))
    assert [(v.rule, v.section_id, v.section_title) for v in found] == [("required_limits", "review", "Investigator review")]
    with pytest.raises(WordingFailure) as caught:
        wording.enforce(dataclasses.replace(dossier, sections=tuple(sections)))
    assert "Investigator review" in str(caught.value) and "required_limits" in str(caught.value)


def test_a_changed_section_registry_and_a_forbidden_heading_are_violations():
    dossier = assemble_raw(raw())
    swapped = dataclasses.replace(dossier, sections=dossier.sections[1:] + dossier.sections[:1])
    assert "section_registry" in {v.rule for v in wording.check_dossier(swapped)}
    sections = list(dossier.sections)
    sections[3] = dataclasses.replace(sections[3], title="Conclusion")
    assert "forbidden_heading" in {v.rule for v in wording.check_dossier(dataclasses.replace(dossier, sections=tuple(sections)))}


@pytest.mark.parametrize(
    ("text", "flagged"),
    [
        ("No diagnosis is asserted by this document.", False),
        ("This is not a diagnosis.", False),
        ("It is not intended to diagnose any disease.", False),
        ("There is no recommendation in this list.", False),
        ("This does not mean that the drug is effective.", False),
        ("This does not show that the compound treats the disease.", False),
        ("The report does not say the drug is safe.", True),
        ("There is no way to know whether this compound is effective.", True),
        ("No, the drug is effective.", True),
        ("This is not a trial, but the drug is effective.", True),
        ("No drug is listed. The drug is effective.", True),
        ("Not only is the drug effective, it is safe.", True),
    ],
)
def test_a_negator_exempts_a_match_only_within_three_tokens_and_inside_its_clause(text, flagged):
    assert bool(hits(text)) is flagged


def test_the_three_token_rule_is_stricter_than_a_sixty_character_window():
    text = "There is no way to know whether this compound is effective."
    position = text.index("is effective")
    assert "no" in text[max(0, position - 60) : position] and "efficacy_claim" in hits(text)


@pytest.mark.parametrize("text", ["No dose is listed.", "Dosing is not part of this report.", "The person is not eligible for the trial.", "Not eligible."])
def test_dosing_and_eligibility_are_never_exempted_by_a_negator(text):
    assert hits(text)


@pytest.mark.parametrize(
    "text",
    ["Dose-limiting toxicity is a trial-design term.", "A dose escalation design is outside this report.", "The dose response curve came from the assay."],
)
def test_trial_design_compounds_with_dose_are_set_aside(text):
    assert "dosing" not in hits(text)


@pytest.mark.parametrize(
    "text",
    [
        "The d\u0456agnosis is GENE_A related disease.",  # Cyrillic i
        "The diag\u200bnosis is GENE_A related disease.",  # zero-width space
        "The \uff44iagnosis is GENE_A related disease.",  # full-width d
        "The dia\u00adgnosis is GENE_A related disease.",  # soft hyphen
        "The diagno\u0301sis is GENE_A related disease.",  # combining accent
        "THE DIAGNOSIS IS GENE_A RELATED DISEASE.",
        "We rec\u200bommend\u00a0this.",
        "Take 5 m\u0261 per day.",
    ],
)
def test_look_alike_and_invisible_characters_do_not_hide_a_forbidden_claim(text):
    assert hits(text)


def test_normalise_folds_case_marks_dashes_and_spaces_and_is_idempotent():
    text = "  Dose\u2011Limiting\u2014 \u0130 Caf\u00e9\u00a0\u00a0TEST  "
    once = wording.normalise(text)
    assert once == "dose-limiting- i cafe test"
    assert wording.normalise(once) == once
    assert wording.normalise("a\n\tb") == "a b"


def test_only_a_text_equal_to_a_fixed_text_is_exempt():
    dossier = assemble_raw(raw())
    assert wording.check_dossier(dataclasses.replace(dossier, synthetic_label=C.RUO_NOTICE)) == []
    extended = dataclasses.replace(dossier, synthetic_label=C.RUO_NOTICE + " The person should start this drug.")
    assert {v.rule for v in wording.check_dossier(extended)} >= {"treatment_directive", "efficacy_claim"}
    assert wording.check_dossier(dataclasses.replace(dossier, synthetic_label=C.RUO_NOTICE.replace("not intended", "intended"))) != []


def test_a_rules_file_can_be_replaced_and_a_rule_can_be_limited_to_sections(tmp_path):
    table = json.loads(wording.DATA_FILE.read_text(encoding="utf-8"))
    table["rules"] = [
        {
            "id": "only_variants",
            "family": "test",
            "negatable": False,
            "sections": ["variants"],
            "pattern": "\\bmarker phrase\\b",
            "message": "test rule",
            "positive": ["marker phrase"],
            "negative": ["x"],
        },
    ]
    path = tmp_path / "rules.json"
    path.write_text(json.dumps(table), encoding="utf-8")
    custom = wording.load_rules(str(path))
    assert hits("a marker phrase here", custom, "variants") == ["only_variants"]
    assert hits("a marker phrase here", custom, "mechanism") == [] and hits("a marker phrase here", custom, None) == []


def test_a_duplicate_rule_id_in_a_rules_file_is_refused(tmp_path):
    table = json.loads(wording.DATA_FILE.read_text(encoding="utf-8"))
    table["rules"] = table["rules"][:1] * 2
    path = tmp_path / "rules.json"
    path.write_text(json.dumps(table), encoding="utf-8")
    with pytest.raises(ValueError):
        wording.load_rules(str(path))


def test_the_s15_style_phrase_families_are_all_in_the_table():
    covered = " ".join(rule.pattern.pattern for rule in RULES.rules)
    for needle in ("recommend", "eligib", "dosage", "ruled out", "urgent", "diagnos", "efficac", "synthesi", "reportable", "healthy", "unremarkable"):
        assert needle in covered, needle
