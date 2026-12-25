"""Spec numbers that the other tests reach only through example files that spell them out: the gate edge (S05 section 5), the carry-forward cap
(section 7), the input defaults of 5a and 5b (SB5 sections 4 and 5), and the rule that an answered gate carries no abstention."""
import copy

import pytest
from _util import certificate, example, ontology, resources, s05_input
from genoarch_reconcile import S5aInput, S5bInput, build_checklist, rank_candidates, reconcile
from genoarch_reconcile._base import dump
from genoarch_reconcile.models_s05 import S05Result
from pydantic import ValidationError


def with_tau(value):
    return certificate(tau=[{**entry, "tau": value} for entry in example("s05_certificate.synthetic.json")["tau"]])


def test_gate_answers_exactly_when_the_top_probability_reaches_tau():
    inp = s05_input("s05_abstained.input.json")
    top = reconcile(inp, resources(), certificate()).output.gate.confidence
    below = reconcile(inp, resources(), with_tau(round(top + 0.002, 4))).output.gate
    above = reconcile(inp, resources(), with_tau(round(top - 0.002, 4))).output.gate
    assert not below.answered and below.withheld_because == "below_threshold"
    assert above.answered and above.withheld_because is None


def test_carry_forward_keeps_at_most_three_hypotheses_even_when_more_reach_the_floor():
    doc = copy.deepcopy(example("s05_abstained.input.json"))
    doc["phenotype"]["diseases"] = [{"id": f"SYNTH:00{n:02d}", "name": f"Synthetic disease {n}", "posterior": 0.18} for n in range(2, 7)]
    doc["variants"] = None
    res = reconcile(s05_input_from(doc), resources(), certificate())
    reaching_floor = [h.rank for h in res.output.hypotheses if h.posterior >= 0.05]
    assert not res.output.gate.answered and len(reaching_floor) >= 4
    assert res.output.carry_forward == [1, 2, 3]


def s05_input_from(doc):
    from genoarch_reconcile import S05Input

    return S05Input(**doc)


def annotation(term):
    return {"source_db": "OMIM", "hpo_id": term, "qualifier": "", "evidence": "PCS", "frequency": "", "onset": None, "reference": "PMID:SYNTH"}


def test_5a_floor_defaults_to_five_distinct_terms_when_the_input_does_not_say():
    doc = {key: value for key, value in example("5a.input.json").items() if key != "min_terms"}
    terms = ["HP:0001166", "HP:0000098", "HP:0000767", "HP:0001634", "HP:0002650"]
    out4 = build_checklist(S5aInput(**{**doc, "annotations": [annotation(t) for t in terms[:4]]}), ontology())
    out5 = build_checklist(S5aInput(**{**doc, "annotations": [annotation(t) for t in terms]}), ontology())
    assert out4.abstained and out4.code == "ANNOTATION_SPARSE" and not out5.abstained


def test_5b_noise_floor_defaults_are_2000_draws_at_the_95th_percentile():
    doc = {key: value for key, value in example("5b.input.json").items() if key not in ("null_draws", "null_quantile")}
    assert dump(rank_candidates(S5bInput(**doc))) == dump(rank_candidates(S5bInput(**example("5b.input.json"))))
    parsed = S5bInput(**doc)
    assert (parsed.null_draws, parsed.null_quantile) == (2000, 0.95)


def test_an_answered_gate_cannot_carry_an_abstention():
    res = reconcile(s05_input("s05_answered.input.json"), resources(), certificate())
    assert res.output.gate.answered
    with pytest.raises(ValidationError, match="answered gate cannot carry an abstention"):
        S05Result(output=res.output, features=res.features, context=res.context, message=res.message, abstention={"reason": "below_threshold"}, flags=res.flags)
