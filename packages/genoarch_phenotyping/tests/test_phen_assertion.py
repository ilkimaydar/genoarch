"""Rule file and assertion tests: negation, uncertainty, hypothetical and family cues, scope windows and terminators (mini fixture terms)."""
import json

import pytest
from genoarch_phenotyping.rules import PRE_POST_CLASSES, load_rules

SEIZURE, MYOPIA, ARACHNO = "HP:0001250", "HP:0000545", "HP:0001166"


def terms(proposer, text):
    return {t.id: t for t in proposer.propose(text).terms}


def test_rules_file_loads_with_six_windows_and_no_phrase_in_two_classes():
    rules = load_rules()
    assert set(rules.windows) == set(PRE_POST_CLASSES)
    assert rules.version >= 2 and rules.max_len >= 3
    assert len(rules.triggers) > 150


def test_a_phrase_in_two_classes_is_refused(tmp_path):
    doc = json.loads((load_rules.__globals__["RULES_PATH"]).read_text(encoding="utf-8"))
    doc["classes"]["unc_pre"].append("denies")
    bad = tmp_path / "rules.json"
    bad.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError, match="both"):
        load_rules(bad)


def test_wrong_format_is_refused(tmp_path):
    bad = tmp_path / "rules.json"
    bad.write_text(json.dumps({"format": "other"}), encoding="utf-8")
    with pytest.raises(ValueError, match="not an assertion rule file"):
        load_rules(bad)


@pytest.mark.parametrize("text", ["No myopia.", "Denies myopia.", "Without myopia.", "Absence of myopia was noted.", "Myopia was absent.", "Myopia-free."])
def test_negation_cues_exclude_and_hold_for_review(mini_proposer, text):
    term = terms(mini_proposer, text)[MYOPIA]
    assert term.assertion == "excluded" and term.needs_review and term.review_reasons == ["negation"]


@pytest.mark.parametrize("text,reason", [
    ("Possible myopia.", "uncertain"), ("Suspected myopia.", "uncertain"), ("Myopia cannot be excluded.", "uncertain"),
    ("Monitor for myopia.", "hypothetical"), ("If myopia develops, refer.", "hypothetical"),
    ("Mother has myopia.", "family"), ("There is a family history of myopia.", "family"),
])
def test_other_cues_are_present_but_held(mini_proposer, text, reason):
    term = terms(mini_proposer, text)[MYOPIA]
    assert term.assertion == "present" and term.needs_review and reason in term.review_reasons


def test_a_finding_without_a_cue_is_present_and_not_held(mini_proposer):
    term = terms(mini_proposer, "She has myopia and arachnodactyly.")[MYOPIA]
    assert term.assertion == "present" and not term.needs_review


def test_a_terminator_ends_the_scope_of_a_negation(mini_proposer):
    found = terms(mini_proposer, "No myopia but arachnodactyly.")
    assert found[MYOPIA].assertion == "excluded" and found[ARACHNO].assertion == "present" and not found[ARACHNO].needs_review


def test_a_semicolon_ends_the_scope_of_a_negation(mini_proposer):
    found = terms(mini_proposer, "Denies myopia; reports arachnodactyly.")
    assert found[ARACHNO].assertion == "present" and not found[ARACHNO].needs_review


def test_a_negation_covers_a_list(mini_proposer):
    found = terms(mini_proposer, "No myopia or arachnodactyly.")
    assert found[MYOPIA].assertion == "excluded" and found[ARACHNO].assertion == "excluded"


def test_pseudo_negation_does_not_negate(mini_proposer):
    assert terms(mini_proposer, "No change in myopia.")[MYOPIA].assertion == "present"


def test_negation_scope_has_a_width_limit(mini_proposer):
    near = terms(mini_proposer, "No foo bar baz qux quux corge grault myopia.")[MYOPIA]  # seven words between
    far = terms(mini_proposer, "No foo bar baz qux quux corge grault garply waldo myopia.")[MYOPIA]
    assert near.assertion == "excluded" and far.assertion == "present"


def test_a_glued_question_mark_marks_uncertainty(mini_proposer):
    term = terms(mini_proposer, "Myopia? Check again.")[MYOPIA]
    assert term.needs_review and "uncertain" in term.review_reasons


def test_family_cue_beats_nothing_else_but_keeps_the_negation_visible(mini_proposer):
    term = terms(mini_proposer, "No family history of myopia.")[MYOPIA]
    assert "family" in term.review_reasons
