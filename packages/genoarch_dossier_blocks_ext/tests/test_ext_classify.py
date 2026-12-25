"""SB12-08: classification of outcome measures. Default none; person labels; a rule only after an accepted gold set (SB12-D8)."""

import pytest
from genoarch_dossier_blocks_ext import DEFAULT_SETTINGS, DefaultSettings
from genoarch_dossier_blocks_ext.classify import GoldItem, Lexicon, PersonLabel, PersonLabelFile, apply_classification, classify_text, evaluate_gold
from genoarch_translation.builders import build_s15b
from genoarch_translation.inputs import CtgovSnapshot
from genoarch_translation.keys import group_key
from pydantic import ValidationError

LEXICON = Lexicon(
    version="SYNTH-lexicon-0",
    best_terms={"monitoring": ["plasma level"], "safety": ["toxicities"], "prognostic": ["annualized change"]},
    coa_terms={"clinician_reported": ["motor score"]},
)
GOLD = [
    GoldItem(text="Number of participants with dose-limiting toxicities", best="safety"),
    GoldItem(text="Plasma level of SYNTH protein", best="monitoring"),
    GoldItem(text="Annualized change in SYNTH motor score", best="prognostic"),
    GoldItem(text="Seizure frequency per month", best="monitoring"),
]


@pytest.fixture()
def block(data, case):
    return build_s15b(case, CtgovSnapshot.model_validate(data.snapshot))


def test_the_default_applies_no_class_and_names_the_decision(block):
    out, summary = apply_classification(block)
    assert out is block and summary.applied == "none" and summary.n_classified == 0
    assert summary.default_assumed[0].decision_id == "SB12-D8" and summary.default_assumed[0].label == "DEFAULT_ASSUMED"
    assert summary.unverified == ["UNVERIFIED:15b:classification_threshold_not_in_spec"]


def test_person_labels_apply_by_group_key_and_only_where_a_label_exists(block):
    labels = PersonLabelFile(labels=[PersonLabel(group_key=group_key("Plasma level of SYNTH protein"), best="monitoring")])
    out, summary = apply_classification(block, DefaultSettings(d8_classification="person_labels"), labels=labels)
    assert summary.applied == "person_labels" and summary.by_classifier["person"] == 2 and summary.by_classifier["none"] == 7
    assert summary.default_assumed[0].label == "OWNER_SETTING"
    assert {r.classification.classified_by for r in out.rows} == {"person", "none"}


def test_a_rule_is_never_applied_without_a_second_authors_gold_set(block):
    settings = DefaultSettings(d8_classification="rule_after_gold", d8_min_agreement=0.75)
    report = evaluate_gold(LEXICON, GOLD, second_author=False, settings=settings)
    assert report.agreement == 0.75 and report.status == "not_accepted_not_second_author"
    assert apply_classification(block, settings, lexicon=LEXICON, gold=report)[1].applied == "none"


def test_a_rule_is_never_applied_when_the_spec_names_no_threshold(block):
    settings = DefaultSettings(d8_classification="rule_after_gold")
    report = evaluate_gold(LEXICON, GOLD, second_author=True, settings=settings)
    assert report.status == "not_accepted_no_threshold" and apply_classification(block, settings, lexicon=LEXICON, gold=report)[1].applied == "none"


def test_a_rule_below_the_threshold_is_not_accepted():
    report = evaluate_gold(LEXICON, GOLD, second_author=True, settings=DefaultSettings(d8_classification="rule_after_gold", d8_min_agreement=0.9))
    assert report.status == "not_accepted_below_threshold"


def test_an_accepted_rule_classifies_rows_and_marks_them_as_rule(block):
    settings = DefaultSettings(d8_classification="rule_after_gold", d8_min_agreement=0.75)
    report = evaluate_gold(LEXICON, GOLD, second_author=True, settings=settings)
    out, summary = apply_classification(block, settings, lexicon=LEXICON, gold=report)
    assert report.status == "accepted" and summary.applied == "rule" and summary.by_classifier["rule"] == 4 and summary.n_classified == 4
    assert {r.classification.best for r in out.rows if r.classification.classified_by == "rule"} == {"safety", "monitoring", "prognostic"}


def test_two_matching_categories_give_no_class_never_a_guess():
    both = Lexicon(version="x", best_terms={"safety": ["toxicities"], "monitoring": ["participants"]})
    assert classify_text("Number of participants with dose-limiting toxicities", both) is None
    assert classify_text("Seizure frequency per month", LEXICON) is None
    assert classify_text("Annualized change in SYNTH motor score", LEXICON).coa == "clinician_reported"


def test_a_lexicon_with_a_class_outside_the_seven_is_rejected():
    with pytest.raises(ValidationError):
        Lexicon(version="x", best_terms={"cure": ["x"]})
    with pytest.raises(ValidationError):
        Lexicon(version="x", best_terms={}, coa_terms={"self": ["x"]})
    assert DEFAULT_SETTINGS.d8_classification == "none_link_out"
