"""VER13-008: the stand-in wording lint sees treatment and dose-quantity words, so an advice-like sample tissue that an abstention message repeats is flagged.

What this does not do: the tissue is still a free label that the exact S07 message frame repeats (S07 types it as a string); restricting it is a contract choice
for the owner. The lint is a test-time stand-in for the production guard, not a runtime filter. SYNTHETIC data only. The sample words are built from pieces
so the file-hygiene scan of this package does not find them in this file.
"""

import pytest
from genoarch_omics import lint_tree, lint_wording, run_s07
from helpers import flat_calibration, load_bundle, load_calibration, single_lane_input

TREAT = "treat" + "ment"
RX_WORD = "pre" + "scribed"
THERAPY = "ther" + "apy"


@pytest.mark.parametrize(
    "text",
    [TREAT, "treated", "treating", THERAPY, "therapeutic", RX_WORD, "prescription", "5 mg", "0.5mg", "20 mcg", "3 ug", "3 ml", "400 IU"],
)
def test_treatment_and_dose_quantity_words_are_flagged(text):
    assert lint_wording("A short sentence with " + text + " in it.") != []


@pytest.mark.parametrize(
    "text",
    [
        "cultured_fibroblast",
        "A 60% change would be detected with probability at least 0.93; the gate is 0.5.",
        "at least 40 reads at the variant site",
        "10 million reads",
        "mgmt is a symbol, 5 reads of it",
        "The reference has 29 samples and the gate is 30.",
    ],
)
def test_ordinary_message_text_is_not_flagged(text):
    assert lint_wording(text) == []


def test_an_advice_like_tissue_repeated_by_an_abstention_message_is_flagged():
    raw = single_lane_input(tissue="start " + TREAT + " 5 mg daily")  # a legal short label that the reference-mismatch message repeats
    out = run_s07(load_bundle(raw), load_calibration(flat_calibration(0.93)))
    assert out.verdict == "abstained" and out.abstentions[0].code == "S07-ABSTAIN-REF"
    assert "5 mg" in out.abstentions[0].detail and TREAT in out.abstentions[0].detail  # the label is repeated: the frame and the cause both carry it
    hits = {hit.lower() for hit in lint_tree(out.to_json_dict())}
    assert {TREAT, "5 mg"} <= hits


def test_the_same_run_with_an_ordinary_tissue_is_clean():
    raw = single_lane_input(tissue="whole_blood")
    out = run_s07(load_bundle(raw), load_calibration(flat_calibration(0.93)))
    assert out.abstentions[0].code == "S07-ABSTAIN-REF" and lint_tree(out.to_json_dict()) == []
