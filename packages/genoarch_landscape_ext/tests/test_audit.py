"""B13: the query audit, the stricter stand-in lint, the label guard and the scope scan."""

import pytest
from genoarch_landscape import templates
from genoarch_landscape_ext import audit
from genoarch_landscape_ext.audit import audit_requests, lint_strict, safe_label, scan_emitted


def _entry(**changes):
    entry = {"method": "GET", "host": "eutils.ncbi.nlm.nih.gov", "params": [("db", "clinvar"), ("term", "GENE_B[gene]"), ("retmax", "200")], "has_body": False}
    entry.update(changes)
    return entry


def test_a_clean_log_has_no_findings():
    assert audit_requests([_entry(), _entry(params=[("db", "clinvar"), ("id", "7000000,7000001")])], ["SYNTH-VAR-1", "SYNTH-CASE-0001"]) == []


@pytest.mark.parametrize(
    "entry,code",
    [
        (_entry(host="example.org"), "host_not_allowed"),
        (_entry(method="POST"), "body_or_method"),
        (_entry(has_body=True), "body_or_method"),
        (_entry(params=[("term", "c.123A>G")]), "term_shape"),
        (_entry(params=[("term", "GENE_B[gene] AND x")]), "term_shape"),
        (_entry(params=[("id", "12,ab")]), "id_shape"),
        (_entry(params=[("term", "SYNTH-VAR-1[gene]"), ("db", "clinvar")]), "local_value_in_request"),
    ],
)
def test_each_way_out_of_the_closed_key_list_is_found(entry, code):
    assert code in audit_requests([entry], ["synth-var-1"])


def test_findings_carry_no_request_text():
    findings = audit_requests([_entry(params=[("term", "SYNTH-VAR-1[gene]")])], ["SYNTH-VAR-1"])
    assert findings and all("SYNTH" not in f for f in findings)


CLEAN_LABELS = ["Synthetic vitamin-responsive disorder A", "Synthetic channelopathy B", "Cardiac complication of synthetic channelopathy B"]
BAD_LABELS = [
    "take 50 mg daily and start treatment",
    "do\u200bse of 5 mg",  # zero-width character inside a word
    "５０ ｍｇ twice daily",  # full-width digits and letters
    "give 2 tablets",
    "see https://example.org/x",
    "write to someone" + "@" + "example" + ".org",  # built at run time: no address is written into a file
    "a cure for it",
]


@pytest.mark.parametrize("label", CLEAN_LABELS)
def test_ordinary_labels_pass(label):
    assert lint_strict(label) == [] and safe_label(label, "SYNTH:DIS_X") == (label, False)


@pytest.mark.parametrize("label", BAD_LABELS)
def test_advice_like_labels_are_flagged_and_replaced_by_the_identifier(label):
    assert lint_strict(label)
    assert safe_label(label, "SYNTH:DIS_X") == ("SYNTH:DIS_X", True)


def test_the_strict_lint_catches_forms_that_the_r12_lint_misses():
    for text in ("５０ ｍｇ twice daily", "give 2 tablets", "twice weekly"):  # full-width characters, a unit word, a schedule word
        assert templates.lint(text) == [] and lint_strict(text)
    assert "dose_digits" in lint_strict("do\u200bsage of 5 mg per day") and "schedule_word" in lint_strict("twice weekly")


def test_missing_or_long_labels_use_the_identifier():
    assert safe_label(None, "SYNTH:DIS_X") == ("SYNTH:DIS_X", True)
    assert safe_label("a" * 161, "SYNTH:DIS_X") == ("SYNTH:DIS_X", True)


def test_the_scan_names_the_scope_words_and_ignores_the_research_use_only_sentence():
    assert scan_emitted(["A clinical diagnosis of treatment at a safe dose, patient-ready"]) == [
        "clinical",
        "diagnosis",
        "dose",
        "patient-ready",
        "safe",
        "treatment",
    ]
    assert scan_emitted(["Counts are lower bounds. " + "Research use only; not a treatment recommendation."]) == []
    assert scan_emitted(["the treatable seed and the safety note"]) == []


def test_the_echo_guard_label_names_the_open_question_without_inventing_a_decision_id():
    assert audit.ECHO_GUARD_LABEL["label"] == "DEFAULT_ASSUMED" and "VER16-05" in audit.ECHO_GUARD_LABEL["decision_id"]
