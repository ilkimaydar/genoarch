"""Identifier-shaped and probability-shaped stage fields (VER14-F05 and VER14-F06).

A gene symbol, disease id, S06 verdict or S07 label is an identifier or a vocabulary word. A sentence in one of those fields is refused as input, so it can
never be printed inside the report's own message as if the platform had said it. A probability outside [0, 1], or NaN, is refused, not raised.
"""

import math

import pytest

from ._helpers import assemble, codes, envelope

ADVICE = "give 50 mg daily"


def _s05(raw):
    return envelope(raw, "S05")["payload"]


def _gene(raw):
    _s05(raw)["hypotheses"][0]["gene_symbol"] = f"GENE_A {ADVICE}"


def _disease(raw):
    _s05(raw)["hypotheses"][0]["disease_id"] = f"SYNTH:0001 {ADVICE}"


def _s06(raw):
    for item in envelope(raw, "S06")["payload"]["verdicts"]:
        item["verdict"] = ADVICE


def _s06_gene(raw):
    envelope(raw, "S06")["payload"]["verdicts"][0]["gene"] = f"GENE_A {ADVICE}"


def _s07(raw):
    for item in envelope(raw, "S07")["payload"]["candidates"]:
        item["label"] = ADVICE


@pytest.mark.parametrize("mutate", [_gene, _disease, _s06, _s06_gene, _s07])
def test_a_sentence_in_an_identifier_or_vocabulary_field_is_refused_and_never_echoed(mutate):
    report, refusals = assemble(mutate)
    assert report is None and codes(refusals) == ["INPUT"]
    assert all(ADVICE not in (r.message or "") for r in refusals)


@pytest.mark.parametrize("value", [-0.5, 1.7, math.nan, math.inf])
def test_a_posterior_outside_zero_to_one_or_not_a_number_is_refused_not_raised(value):
    report, refusals = assemble(lambda raw: _s05(raw)["hypotheses"][0].__setitem__("posterior", value))
    assert report is None and codes(refusals) == ["INPUT"]


@pytest.mark.parametrize("field", ["confidence", "threshold", "target_risk"])
def test_a_gate_number_outside_zero_to_one_is_refused(field):
    report, refusals = assemble(lambda raw: _s05(raw)["gate"].__setitem__(field, 1.5))
    assert report is None and codes(refusals) == ["INPUT"]


def test_the_example_still_assembles_with_the_shape_rules_in_force():
    report, refusals = assemble()
    assert report is not None and not refusals
