"""R15 pins for the CellGemma adapter: the gene symbol shape and the ChEMBL identifier shape (PIN15-models-011 and -012).

Inputs come from the stored SYNTHETIC example (SYNTHETIC, not a real person) and the response bodies are invented in the tests. No network, no model,
no key and no machine path is needed.
"""
import copy

import pytest
from genoarch_models import AdapterInputError, ResponseParseError, get_adapter

from ._helpers import FIXTURE_REVISION, TODAY, example

GOOD_SYMBOLS = ["A", "A" * 25, "GENE-A.1_B", "A" + "0" * 24, "G9"]
BAD_SYMBOLS = ["", "A" * 26, "a", "1A", "_A", "-A", ".A", "GENEa", "GENE A", "GENE/A", "GENE\u00c9"]
GOOD_CHEMBL = ["CHEMBL1", "CHEMBL25", "CHEMBL" + "1" * 10, "CHEMBL9999999999"]
BAD_CHEMBL = ["CHEMBL", "CHEMBL0", "CHEMBL01", "CHEMBL" + "1" * 11, "chembl25", "CHEMBL25a", "CHEMBL-25", " CHEMBL25"]


def cg(**changes):
    raw = copy.deepcopy(example("cellgemma"))
    raw.update(changes)
    return raw


def test_a_control_gene_symbol_is_one_to_twenty_five_upper_case_characters():
    """GENE_SYMBOL (cellgemma.py) is the shape of a gene symbol: 1 to 25 characters, the first a capital letter, the rest capitals, digits, dot,
    underscore or hyphen. The module docstring says the model card asks for upper-case HGNC symbols; no source states the limit 25. The test
    pins the current shape through the control-state field (a change is an owner decision, not a bug)."""
    adapter = get_adapter("cellgemma")
    for good in GOOD_SYMBOLS:
        validated = adapter.validate_input(cg(control_genes=[{"symbol": good, "value": 1.0}]))
        assert validated.control_genes[0].symbol == good
    for bad in BAD_SYMBOLS:
        with pytest.raises(AdapterInputError) as raised:
            adapter.validate_input(cg(control_genes=[{"symbol": bad, "value": 1.0}]))
        assert "symbol" in str(raised.value)


@pytest.mark.parametrize("kind", ["gene_knockdown", "cytokine"])
def test_a_perturbation_named_by_a_gene_symbol_uses_the_same_shape(kind):
    """GENE_SYMBOL is read a second time for the name of a gene knockdown or a cytokine perturbation (S13 admits identifiers only); the same 25
    character bound holds there. The test pins the current shape, as above."""
    adapter = get_adapter("cellgemma")
    for good in GOOD_SYMBOLS:
        assert adapter.validate_input(cg(perturbation={"kind": kind, "name": good})).perturbation.name == good
    for bad in BAD_SYMBOLS:
        if not bad:
            continue  # an empty name is refused by the length rule of the name field, not by the symbol shape
        with pytest.raises(AdapterInputError) as raised:
            adapter.validate_input(cg(perturbation={"kind": kind, "name": bad}))
        assert "upper-case gene symbol" in str(raised.value)


def test_a_ranked_gene_in_a_response_uses_the_same_shape():
    """GENE_SYMBOL is read a third time for each gene in a ranked response (the gene after the sign). The test pins the current shape, as above."""
    adapter = get_adapter("cellgemma")
    request = adapter.prepare_request(adapter.validate_input(example("cellgemma")), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True)
    for good in GOOD_SYMBOLS:
        assert adapter.parse_response({"ranked_tokens": ["+" + good]}, request).result["up"] == [good]
        assert adapter.parse_response({"ranked_tokens": ["-" + good]}, request).result["down"] == [good]
    for bad in BAD_SYMBOLS:
        with pytest.raises(ResponseParseError):
            adapter.parse_response({"ranked_tokens": ["+" + bad]}, request)


def test_a_drug_perturbation_is_named_by_chembl_and_one_to_ten_digits_without_a_leading_zero():
    """CHEMBL_ID (cellgemma.py) is the shape of a ChEMBL identifier: the letters CHEMBL, then 1 to 10 digits, the first not zero. The source comment
    says only that the shape is checked and not whether the identifier exists; no source states the limit of ten digits. The test pins the current
    shape (a change is an owner decision, not a bug)."""
    adapter = get_adapter("cellgemma")
    for good in GOOD_CHEMBL:
        assert adapter.validate_input(cg(perturbation={"kind": "drug", "name": good})).perturbation.name == good
    for bad in BAD_CHEMBL:
        with pytest.raises(AdapterInputError) as raised:
            adapter.validate_input(cg(perturbation={"kind": "drug", "name": bad}))
        assert "ChEMBL identifier" in str(raised.value)
