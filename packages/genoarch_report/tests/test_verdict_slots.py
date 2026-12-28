"""VER27-004 (FIX06-T02): the report's own copy of the gate sentence shows a gene symbol or a disease id bare only when it is one plain token.

genoarch_reconcile lets a value stand bare in its sentence only when it is one token of at most 40 characters from the classes letter, digit, underscore,
dot, colon and hyphen, and shows any other value as labelled quoted data (VER21-011). The report keeps its own copy of that sentence in three templates
(verdict.withheld, verdict.downgrade, verdict.answered). Its input shape is wider (up to 64 characters and the at sign), so a token such as an address
shape used to stand bare there. The expected strings below are what `genoarch_reconcile.reconcile.quote_input` gives for the same values.
"""

from __future__ import annotations

import pytest

from ._helpers import assemble, envelope

LABEL = "disease id from the input"
GENE_LABEL = "gene from the input"
OUTSIDE_THE_PLAIN_SHAPE = ["canary@qz7", "a" * 41, "A" * 64]


def _withheld(raw):
    envelope(raw, "S05")["payload"]["gate"].update({"answered": False, "withheld_because": "below_threshold", "confidence": 0.6})
    for stage in ("S05", "S08"):
        envelope(raw, stage)["status"] = "ABSTAINED"
    envelope(raw, "S08")["payload"]["cascade_status"] = "ABSTAINED"
    envelope(raw, "S08")["payload"]["status"] = "ABSTAINED"


def _downgraded(raw):  # the example's S07 already says contradicted; this states it
    for item in envelope(raw, "S07")["payload"]["candidates"]:
        item["label"] = "contradicted"


def _answered(raw):  # no stage lowers the answer, so the answered sentence is the one built
    for item in envelope(raw, "S07")["payload"]["candidates"]:
        item["label"] = "corroborated"


def _with(disease_id, *steps):
    def mutate(raw):
        for step in steps:
            step(raw)
        envelope(raw, "S05")["payload"]["hypotheses"][0]["disease_id"] = disease_id

    return mutate


def _with_gene(gene_symbol, *steps):
    def mutate(raw):
        for step in steps:
            step(raw)
        envelope(raw, "S05")["payload"]["hypotheses"][0]["gene_symbol"] = gene_symbol

    return mutate


def _message(disease_id, *steps):
    report, refusals = assemble(_with(disease_id, *steps))
    assert report is not None, [(r.code, r.message) for r in refusals]
    return report.verdict.message


def _gene_message(gene_symbol, *steps):
    report, refusals = assemble(_with_gene(gene_symbol, *steps))
    assert report is not None, [(r.code, r.message) for r in refusals]
    return report.verdict.message


# the sentence each case must produce, up to the slot (so that a case cannot pass by building another template)
CASES = [
    pytest.param((_answered,), "leading hypothesis GENE_A (", id="answered"),
    pytest.param((_withheld,), "The leading hypothesis, GENE_A (", id="withheld"),
    pytest.param((_downgraded,), "answered for GENE_A (", id="downgrade"),
]


GENE_LEADS = [  # the text that stands just before the gene slot in each template (the downgrade sentence names the gene a second time)
    pytest.param((_answered,), "leading hypothesis ", id="answered"),
    pytest.param((_withheld,), "The leading hypothesis, ", id="withheld"),
    pytest.param((_downgraded,), "answered for ", id="downgrade"),
]


@pytest.mark.parametrize(("steps", "lead"), CASES)
def test_a_plain_disease_id_stays_bare_in_each_of_the_three_sentences(steps, lead):
    message = _message("SYNTH:0001", *steps)
    assert lead + "SYNTH:0001)" in message and LABEL not in message


@pytest.mark.parametrize(("steps", "lead"), CASES)
@pytest.mark.parametrize("value", OUTSIDE_THE_PLAIN_SHAPE)
def test_a_disease_id_outside_the_plain_shape_is_quoted_as_data_in_each_of_the_three_sentences(value, steps, lead):
    message = _message(value, *steps)
    assert f'{lead}{LABEL}: "{value}")' in message
    assert f"({value})" not in message


@pytest.mark.parametrize(
    ("value", "label", "expected"),
    [
        ("GENE_A", "gene from the input", "GENE_A"),
        ("SYNTH:0001", LABEL, "SYNTH:0001"),
        ("a" * 40, LABEL, "a" * 40),
        ("canary@qz7", LABEL, 'disease id from the input: "canary@qz7"'),
        ("a" * 41, "gene from the input", 'gene from the input: "' + "a" * 41 + '"'),
        ("A" * 64, LABEL, 'disease id from the input: "' + "A" * 64 + '"'),
    ],
)
def test_the_slot_helper_gives_what_the_reconcile_rule_gives(value, label, expected):
    from genoarch_report.compose import sentence_slot

    assert sentence_slot(value, label) == expected


def test_a_value_with_a_quote_or_a_control_character_or_a_long_text_is_cleaned_like_the_reconcile_helper():
    from genoarch_report.compose import sentence_slot

    assert sentence_slot('x"y z', LABEL) == 'disease id from the input: "x\'y z"'
    assert sentence_slot("a\x00b", LABEL) == 'disease id from the input: "a b"'
    assert sentence_slot("w" * 100, LABEL) == 'disease id from the input: "' + "w" * 77 + '..."'


# VER29A-004: the gene slot and the cut of a long value were pinned only through the helper, so a gene slot put back to the raw symbol and a cut that kept a
# space before the three dots both left every test green.
@pytest.mark.parametrize(("steps", "lead"), GENE_LEADS)
def test_a_gene_symbol_of_41_characters_is_quoted_as_data_in_each_of_the_three_sentences(steps, lead):
    gene = "g" * 41  # a gene_symbol is a token of up to 64 characters; one past the 40 of a plain token
    message = _gene_message(gene, *steps)
    assert f'{lead}{GENE_LABEL}: "{gene}" (' in message
    assert gene not in message.replace(f'"{gene}"', "")


def test_a_long_value_cut_at_a_space_ends_in_the_three_dots_without_the_space():
    from genoarch_report.compose import sentence_slot

    value = "w" * 76 + " " + "z" * 10  # 87 characters; the cut after 77 characters ends on the space
    assert sentence_slot(value, LABEL) == 'disease id from the input: "' + "w" * 76 + '..."'
