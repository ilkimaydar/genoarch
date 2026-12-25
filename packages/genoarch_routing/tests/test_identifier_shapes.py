"""VER13-009: a gene symbol and a case id are plain tokens, not free text or identifiers (S08 section 2 keeps both out of the case record).

Covered: the case id of the contract, the candidate of the routing state (route_case) and the qualifying hits of 8e. Not covered, see the closure table: the 8d
held-back list and the 8g reply fields. `Candidate.gene_symbol` of the contract stays a plain string on purpose: S08 section 5 (i) has the export gate deny an
identifier or free text in the payload with `identifier_detected` (tested in test_exports), so the value must reach the gate. A refused value is never repeated.
"""

from __future__ import annotations

import copy
from datetime import date

import pytest
from genoarch_routing import RoutingError, cohort, run_cohort
from genoarch_routing.contract import GENE_SYMBOL_PATTERN, Candidate, S08Input
from genoarch_routing.exports import export_gate
from genoarch_routing.routing import CandidateState
from pydantic import ValidationError

from ._helpers import S08, SB7, load_clean

FREE_TEXT = "this is free text with spaces"  # a sentence, not a symbol or an id
GOOD_SYMBOLS = ["SYNTHG1", "HLA-A", "C9orf72", "MT-ND1", "A" * 31]
BAD_SYMBOLS = [FREE_TEXT, "A" * 32, "", " SYNTHG1", "gene/with/slashes", "-ABC"]
GOOD_CASE_IDS = ["SYN-0001", "case_abcdefgh12", "C-01", "x" * 64]
BAD_CASE_IDS = [FREE_TEXT, "x" * 65, "", "1234567890123", "SYN 0001", "case/0001"]


def base_input():
    return load_clean(S08, "example_r0.input.json")


def refused_without_echo(build, value):
    with pytest.raises(ValidationError) as caught:
        build()
    if value:
        assert value not in str(caught.value)


@pytest.mark.parametrize("symbol", GOOD_SYMBOLS)
def test_a_plain_gene_symbol_is_accepted_by_the_routing_state(symbol):
    assert CandidateState(gene_symbol=symbol, s06_verdict="plausible").gene_symbol == symbol


@pytest.mark.parametrize("symbol", BAD_SYMBOLS)
def test_free_text_is_refused_as_a_gene_symbol_by_the_routing_state(symbol):
    refused_without_echo(lambda: CandidateState(gene_symbol=symbol, s06_verdict="plausible"), symbol)


@pytest.mark.parametrize("symbol", [s for s in BAD_SYMBOLS if s])
def test_the_contract_lets_such_a_symbol_reach_the_export_gate_which_denies_it(symbol):
    candidate = Candidate(gene_symbol=symbol, evidence_edge_ids=[], s06_verdict="plausible").model_dump()
    inp = S08Input.model_validate(dict(base_input(), candidates=[candidate]))
    denied = export_gate(inp, {"genes": [symbol], "level": 1}, on=date(2026, 12, 23))
    assert denied is not None and denied["reason"] == "identifier_detected" and symbol not in str(denied)


@pytest.mark.parametrize("symbol", [s for s in BAD_SYMBOLS if s])
def test_free_text_as_a_gene_symbol_in_a_cohort_hit_is_refused_without_repeating_it(symbol):
    cohort_input = copy.deepcopy(load_clean(SB7, "8e_input.synthetic.json"))
    hit = next(case for case in cohort_input["cases"] if case["qualifying"])["qualifying"][0]
    hit["gene_symbol"] = symbol
    with pytest.raises(RoutingError) as caught:
        run_cohort(cohort_input)
    assert symbol not in str(caught.value)


@pytest.mark.parametrize("case_id", GOOD_CASE_IDS)
def test_a_plain_case_token_is_accepted(case_id):
    assert S08Input.model_validate(dict(base_input(), case_id=case_id)).case_id == case_id


@pytest.mark.parametrize("case_id", BAD_CASE_IDS)
def test_free_text_or_a_long_digit_run_is_refused_as_a_case_id(case_id):
    refused_without_echo(lambda: S08Input.model_validate(dict(base_input(), case_id=case_id)), case_id)


def test_the_cohort_module_keeps_the_same_symbol_shape_as_the_contract():
    assert cohort._GENE.pattern == GENE_SYMBOL_PATTERN
