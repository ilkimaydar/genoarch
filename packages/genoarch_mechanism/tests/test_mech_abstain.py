"""Abstention wording: the section 5 table's own text with its placeholders filled; scope-guard lint on every message."""

from __future__ import annotations

import pytest
from genoarch_mechanism import abstain as A
from genoarch_mechanism.constants import FORBIDDEN_WORDS
from genoarch_mechanism.lint import forbidden_hits

TABLE_TISSUE = (
    "Mechanism could not be assessed for {gene}: the tissues and cell types implied by this phenotype ({set}) are not measured in any expression resource "
    "consulted at the {stage} stage. Missing expression data is not evidence against a mechanism, so no expression-based support or contradiction was counted."
)
TABLE_FAMILY = "Fewer than two independent evidence families have data for {gene}, so no verdict was issued. Available: {families}."
TABLE_INCONCLUSIVE = "The evidence for {gene} neither supports nor contradicts a mechanism (likelihood ratio {lo} to {hi})."
TABLE_WITHHELD = (
    "The evidence for {gene} points against a mechanism (likelihood ratio {lr}), but this stratum has {n} calibration cases and an implausible verdict "
    "needs 100 to carry an error guarantee. The evidence is shown, not counted."
)
TABLE_GATE = "{module} was not run because its licence does not allow this deployment; the verdict was computed without it."


def test_tissue_not_covered_is_the_table_text():
    got = A.tissue_not_covered("GENE_X", ["UBERON:0000955"], ["CL:0000540"], "neonatal_onset")
    assert got.code == "TISSUE_NOT_COVERED"
    assert got.message == TABLE_TISSUE.format(gene="GENE_X", set="UBERON:0000955, CL:0000540", stage="neonatal")
    assert [s.action for s in got.resolves_with][0].startswith("name the affected tissue")
    assert len(got.resolves_with) == 3


def test_tissue_not_covered_with_an_empty_set():
    got = A.tissue_not_covered("GENE_X", [], [], "unknown_onset")
    assert "none could be mapped" in got.message


def test_family_coverage_low_is_the_table_text():
    got = A.family_coverage_low("GENE_B", ["expression"], {"network": None, "organism": None, "variant_effect": "splice predictor"}, 2)
    assert got.message == TABLE_FAMILY.format(gene="GENE_B", families="expression")
    actions = [s.action for s in got.resolves_with]
    assert any("splice predictor" in a for a in actions)
    assert any("network" in a for a in actions)


def test_family_coverage_low_follows_min_families():
    assert A.family_coverage_low("G", [], {"expression": None}, 3).message.startswith("Fewer than three")
    assert "Available: none." in A.family_coverage_low("G", [], {"expression": None}, 2).message


def test_inconclusive_is_the_table_text():
    got = A.inconclusive("GENE_X", -0.5, 1.2, ["network"])
    assert got.message == TABLE_INCONCLUSIVE.format(gene="GENE_X", lo="0.61", hi="3.32")
    assert [s.action for s in got.resolves_with] == ["add evidence from the network family"]


def test_implausible_withheld_is_the_table_text_and_counts_the_missing_cases():
    got = A.implausible_withheld("GENE_C", -0.9, 62, "nervous_system")
    assert got.message == TABLE_WITHHELD.format(gene="GENE_C", lr="0.41", n=62)
    step = got.resolves_with[0]
    assert step.quantity == 38 and "nervous_system" in step.action


def test_licence_gate_is_the_table_text():
    got = A.licence_gate("spliceai")
    assert got.message == TABLE_GATE.format(module="spliceai")
    assert got.code == "LICENCE_GATE" and got.resolves_with


@pytest.mark.parametrize(("llr", "text"), [(0.0, "1.00"), (1.0, "2.72"), (-0.9, "0.41"), (5.0, "148"), (-6.0, "2.5e-03")])
def test_format_lr(llr, text):
    assert A.format_lr(llr) == text


def test_stage_word():
    assert A.stage_word("neonatal_onset") == "neonatal"
    assert A.stage_word("adult_stage") == "adult stage"


def test_every_message_passes_the_scope_lint():
    samples = [
        A.tissue_not_covered("G", ["UBERON:0000955"], [], "neonatal_onset"),
        A.family_coverage_low("G", ["expression"], {"network": None, "variant_effect": "splice predictor", "organism": None}, 2),
        A.inconclusive("G", -1.0, 1.0, ["network", "organism"]),
        A.implausible_withheld("G", -2.0, 10, "s"),
        A.licence_gate("alphagenome"),
    ]
    for item in samples:
        assert forbidden_hits(item.model_dump(mode="json")) == []
    assert forbidden_hits({"text": "this gives a diagnosis"})  # the lint is not vacuous
    assert "diagnosis" in FORBIDDEN_WORDS or any("diagnos" in w for w in FORBIDDEN_WORDS)


def test_a10_reason_covers_the_stage_codes_and_not_the_gate():
    from genoarch_schema import AbstentionReason

    allowed = {r.value for r in AbstentionReason}
    assert set(A.A10_REASON) == {"TISSUE_NOT_COVERED", "FAMILY_COVERAGE_LOW", "INCONCLUSIVE", "IMPLAUSIBLE_WITHHELD"}
    assert set(A.A10_REASON.values()) <= allowed
