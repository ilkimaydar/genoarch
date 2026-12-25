"""VER18-025: `collapse_moi` refuses a word outside the five that S09 reads and counts equal duplicates once.

S09 section 2 names five words (AD, AR, XLD, XLR, MT). Before this change a word outside them was dropped without a word, so a list of one valid and one invalid
word was read as a single mode, and a bare `XL` or a misspelling gave `unknown` as if no mode were listed. The same word listed twice counted as several modes.
The default of `moi_when_several` (TH06) and the refusal for several different modes are not touched.
"""

from __future__ import annotations

from datetime import date

import pytest
from genoarch_handoff_target import HandoffRefused, Settings
from genoarch_handoff_target.ids import GeneTables
from genoarch_handoff_target.s05_s09 import collapse_moi, hypothesis_to_target
from genoarch_reconcile.models_s05 import Hypothesis

CANARY = "FOOZq7"
DEFAULT = Settings()
REFUSE = Settings(moi_when_several="refuse")


@pytest.mark.parametrize("settings", [DEFAULT, REFUSE], ids=["default", "refuse"])
@pytest.mark.parametrize(
    "words",
    [["AD", CANARY], [CANARY], ["XL"], ["ad"], [""], ["AD", "AR", "xld"]],
    ids=["valid-and-invalid", "invalid", "bare-XL", "lower-case", "empty", "three"],
)
def test_a_word_outside_the_five_is_refused_and_never_repeated(words, settings):
    with pytest.raises(HandoffRefused) as caught:
        collapse_moi({"G": words}, "G", settings)
    refusal = caught.value.refusal
    assert refusal.code == "HO_BAD_SHAPE" and refusal.rows == ("IFC03-L003",)
    assert CANARY not in refusal.detail and "xld" not in refusal.detail


@pytest.mark.parametrize("settings", [DEFAULT, REFUSE], ids=["default", "refuse"])
@pytest.mark.parametrize(
    "words,expected", [(["AD", "AD"], "AD"), (["MT", "MT", "MT"], "MT"), (["AR"], "AR"), ([], "unknown")], ids=["twice", "three-times", "single", "none"]
)
def test_equal_duplicates_count_once_and_a_single_mode_is_kept(words, expected, settings):
    assert collapse_moi({"G": words}, "G", settings) == expected


def test_a_gene_without_a_listing_and_other_genes_do_not_matter():
    assert collapse_moi({"OTHER": [CANARY]}, "G", REFUSE) == "unknown"


def test_several_different_modes_still_give_unknown_or_the_refusal_by_the_setting():
    assert collapse_moi({"G": ["AR", "AD", "AR"]}, "G", DEFAULT) == "unknown"
    with pytest.raises(HandoffRefused) as caught:
        collapse_moi({"G": ["AR", "AD", "AR"]}, "G", REFUSE)
    assert caught.value.refusal.code == "HO_MOI_AMBIGUOUS" and "2 modes" in caught.value.refusal.detail


def hand_over(words):
    hypothesis = Hypothesis(
        rank=1, disease_id="MONDO:0000000", gene_symbol="GENE_C", variants=["1-100-A-T"], posterior=0.6, log_lr_phenotype=0.0, log_lr_genotype=0.0,
        evidence_ids=["e1"],
    )
    tables = GeneTables(ensembl_by_symbol={"GENE_C": "SYNTH:GENE_C"}, hgnc_by_symbol={"GENE_C": "HGNC:0"})
    return hypothesis_to_target(
        hypothesis, case_date=date(2026, 12, 25), tables=tables, gene_moi={"GENE_C": words}, variant_annotations={"1-100-A-T": {"consequence": "stop_gained"}}
    )


def test_the_hand_over_labels_the_several_modes_choice_only_when_the_modes_differ():
    same = hand_over(["AD", "AD"])
    assert same.target.moi == "AD" and not any("moi_when_several" in label for label in same.default_assumed)
    differ = hand_over(["AD", "AR"])
    assert differ.target.moi == "unknown" and any(label.startswith("DEFAULT_ASSUMED:moi_when_several=unknown") for label in differ.default_assumed)
    with pytest.raises(HandoffRefused) as caught:
        hand_over(["AD", CANARY])
    assert caught.value.refusal.code == "HO_BAD_SHAPE"
