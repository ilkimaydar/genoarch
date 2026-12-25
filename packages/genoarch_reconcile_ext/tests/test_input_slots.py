"""VER21-011: the wording guard treats text between double quotes as data that no negator excuses, and the S05 gate message quotes the typed disease name.

The four names are the ones of the reviewer's probe. Two hold a stem ("treatment") behind a negator or without one; two hold advice with no stem at all, which a
lexical lint cannot catch: those are kept out of the package's own voice by the quotation of the base package, and the guard still sees what stands inside it.
The decision that quoting lives in the base package is DEFAULT_ASSUMED under the review ids V21-T01 and V21-T02.
"""

import copy

import pytest
from _ext_util import certificate, load, s05_resources
from genoarch_reconcile import S05Input, reconcile
from genoarch_reconcile_ext import wording

HAS_STEM = ("do not wait, start treatment now", "Start treatment now, no waiting")
NO_STEM = ("stop the medication and rest for two weeks", "supplement 5 grams of salt", "Increase salt intake and take extra vitamin C daily")


def gate_result(name):
    """A real S05 result below the threshold, with the lead disease renamed."""
    doc = copy.deepcopy(load("s05.input.synthetic.json"))
    for disease in doc["phenotype"]["diseases"]:
        disease["name"] = name
    for variant in doc["variants"]:
        variant["p_bayes"] = 0.2  # the lead is then below the calibrated threshold, so the gate message is the one that names a disease
    return reconcile(S05Input(**doc), s05_resources(), certificate())


def test_the_fixture_reaches_the_gate_message_with_the_name_in_it():
    result = gate_result("Syn name")
    assert result.message is not None and 'disease name from the input: "Syn name"' in result.message


@pytest.mark.parametrize("name", HAS_STEM)
def test_a_name_with_a_stem_replaces_the_whole_message_even_behind_a_negator(name):
    guarded = wording.with_vcf_ask(gate_result(name))
    assert guarded.replaced and guarded.verdict == "HIT" and guarded.text == wording.FALLBACK_TEXT and name not in guarded.text


@pytest.mark.parametrize("name", NO_STEM)
def test_advice_without_a_stem_stays_inside_the_quotes_and_never_in_the_package_voice(name):
    guarded = wording.with_vcf_ask(gate_result(name))
    assert not guarded.replaced and guarded.text.count(name) == 1 and f'"{name}"' in guarded.text
    outside = wording._DATA_SPAN.sub(" ", guarded.text)
    assert name not in outside and "disease name from the input" in outside


def test_the_lint_never_excuses_a_stem_inside_quoted_data_but_still_excuses_the_packages_own_negations():
    assert wording.lint("do not start treatment now.").verdict == "NEGATED_ONLY"
    assert wording.lint('The name is "do not start treatment now".').verdict == "HIT"
    assert wording.lint("This is not a diagnosis, and no clinical advice follows.").verdict == "NEGATED_ONLY"
    assert wording.lint(wording.S05_TEMPLATE_EXACT).verdict == "NEGATED_ONLY"


def test_a_data_span_that_holds_a_sentence_mark_is_still_one_span():
    assert wording.lint('Label: "never mind. do not start treatment; stop".').verdict == "HIT"
    assert wording.lint('Label: "never mind. wait; stop".').verdict == "CLEAR"


def test_quote_label_withholds_a_negated_stem_as_it_withholds_a_bare_one():
    assert wording.quote_label("do not wait, start treatment now") == 'input label: "<withheld by the wording guard>"'
    assert wording.quote_label("Start treatment now") == 'input label: "<withheld by the wording guard>"'
    assert wording.quote_label("Syn name") == 'input label: "Syn name"'


def test_no_template_of_the_package_family_holds_a_double_quote_so_a_quoted_span_is_always_input():
    templates = [wording.MSG_BELOW, wording.MSG_NOTA, wording.MSG_VOID, wording.MSG_UPSTREAM, wording.MSG_SPARSE, wording.MSG_NOISE, wording.MSG_EMPTY]
    templates += [wording.VCF_ASK, wording.FALLBACK_TEXT, *wording.MESSAGES_6A.values()]
    assert all('"' not in template for template in templates)


def test_the_guarded_message_carries_the_two_review_ids_as_default_assumed_after_the_wording_decision():
    guarded = wording.with_vcf_ask(gate_result("Syn name"))
    ids = [(record["decision_id"], record["label"]) for record in guarded.default_assumed]
    assert ids == [("S05-T10", "DEFAULT_ASSUMED"), ("V21-T01", "DEFAULT_ASSUMED"), ("V21-T02", "DEFAULT_ASSUMED")]
    assert [record["decision_id"] for record in wording.wording_review().default_assumed] == ["S05-T10", "V21-T01", "V21-T02"]
