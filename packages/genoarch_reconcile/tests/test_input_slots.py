"""VER21-011: an input slot of the S05 gate message (the disease name, the gene) never reads as the package's own sentence.

A name is shown as labelled, quoted data; an identifier-shaped value stays bare; the template of S05 section 5 is untouched. The four names below came
from the reviewer's probe: none holds a stem that a lexical guard can catch once the negator is counted, and none may enter the package's voice.
"""
import copy
from types import SimpleNamespace

import pytest
from _util import certificate, example, resources
from genoarch_reconcile import S05Input, reconcile
from genoarch_reconcile.reconcile import MSG_BELOW, _message

NAMES = (
    "do not wait, start treatment now",
    "stop the medication and rest for two weeks",
    "supplement 5 grams of salt",
    "Increase salt intake and take extra vitamin C daily",
)
LABEL = 'disease name from the input: "'


def with_names(name):
    """The abstained example with the lead disease renamed (every row that carries the lead's merged id)."""
    doc = copy.deepcopy(example("s05_abstained.input.json"))
    for disease in doc["phenotype"]["diseases"]:
        if disease["id"] in ("OMIM:154700", "ORPHA:558"):
            disease["name"] = name
    return reconcile(S05Input(**doc), resources(), certificate())


@pytest.mark.parametrize("name", NAMES)
def test_a_typed_disease_name_is_quoted_data_and_never_part_of_the_package_sentence(name):
    message = with_names(name).message
    assert f'{LABEL}{name}")' in message
    assert message.count(name) == 1  # only inside the quotes
    outside = message.replace(f'"{name}"', "")
    assert name not in outside and message.startswith("No single diagnosis can be named at your error budget. The leading hypothesis, FBN1 (")


def test_the_template_of_section_5_is_unchanged_and_the_slots_are_filled_around_it():
    message = with_names("Marfan syndrome").message
    head, tail = MSG_BELOW.split("{gene} ({disease})")
    assert message.startswith(head + "FBN1 (disease name from the input: \"Marfan syndrome\")")
    assert tail.split("{p1}")[0] in message and message.endswith("parental genotypes, extra HPO terms.")


def test_a_quote_or_a_control_character_cannot_break_out_of_the_data_span():
    message = with_names('x" ) and then stop the medication\n(').message
    assert message.count('"') == 2 and "\n" not in message and 'x\' ) and then stop the medication (' in message


def test_a_long_name_is_cut_with_a_mark_and_never_runs_on():
    message = with_names("word " * 40).message
    span = message.split(LABEL, 1)[1].split('")', 1)[0]
    assert len(span) <= 80 and span.endswith("...")


def test_an_identifier_shaped_gene_stays_bare_and_a_gene_with_a_sentence_in_it_is_quoted():
    assert "The leading hypothesis, FBN1 (" in with_names("Marfan syndrome").message
    lead = {"gene": "restart the course now", "name": "Marfan syndrome", "key": "OMIM:154700"}
    typed = _message("below_threshold", lead, SimpleNamespace(posterior=0.5), 0.78, 0.1, [], "")
    assert 'The leading hypothesis, gene from the input: "restart the course now" (disease name from the input: "Marfan syndrome")' in typed
    assert _message("below_threshold", {**lead, "gene": None}, SimpleNamespace(posterior=0.5), 0.78, 0.1, [], "").count("no variant-linked gene") == 1


def test_a_name_that_is_the_validated_id_itself_stays_bare():
    key = with_names("Marfan syndrome").output.hypotheses[0].disease_id
    message = with_names(key).message
    assert f"FBN1 ({key})" in message and '"' not in message
