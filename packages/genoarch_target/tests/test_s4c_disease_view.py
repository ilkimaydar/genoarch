"""SB2-12: the disease-to-genes view of the pinned 4c output (no second reader of the GenCC file)."""

from __future__ import annotations

from genoarch_target.models import S4cOutput

from ._helpers import s4c_full


def walked_by_the_loop(output: S4cOutput, disease: str):
    """The loop that the 3c panel builder walks over the 4c record: every pair of every gene, filtered by disease."""
    return [(gene.hgnc, pair.disease_mondo) for gene in output.genes for pair in gene.pairs if pair.disease_mondo == disease]


def test_the_view_returns_the_same_gene_and_pair_set_as_the_loop_for_every_disease_of_the_synthetic_output():
    output = S4cOutput.model_validate(s4c_full())
    diseases = {pair.disease_mondo for gene in output.genes for pair in gene.pairs}
    assert len(diseases) >= 5
    for disease in sorted(diseases):
        view = output.genes_for_disease(disease)
        assert sorted((gene.hgnc, pair.disease_mondo) for gene, pair in view) == sorted(walked_by_the_loop(output, disease))
        assert view, disease


def test_an_unknown_disease_gives_an_empty_list():
    output = S4cOutput.model_validate(s4c_full())
    assert output.genes_for_disease("SYNTH:DIS_NOT_THERE") == []
    assert S4cOutput().genes_for_disease("SYNTH:DIS_3") == []


def test_the_view_is_sorted_by_gene_symbol_and_keeps_every_pair_of_a_shared_disease():
    raw = s4c_full()
    shared = raw["genes"][0]["pairs"][0]["disease_mondo"]
    for gene in raw["genes"][1:4]:
        gene["pairs"].append({"disease_mondo": shared, "state": "OK"})
    output = S4cOutput.model_validate(raw)
    view = output.genes_for_disease(shared)
    symbols = [gene.hgnc for gene, _ in view]
    assert len(view) == 4 and symbols == sorted(symbols)
    assert all(pair.disease_mondo == shared for _, pair in view)
