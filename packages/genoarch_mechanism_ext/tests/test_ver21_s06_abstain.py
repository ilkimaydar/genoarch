"""Review VER21 (S06 task 11): tests that pin the A10 reason of each stage code and the word-boundary cut of the detail. SYNTHETIC data only."""

from __future__ import annotations

import pytest
from genoarch_mechanism.models import AbstentionOut
from genoarch_mechanism_ext import fit_detail, to_envelope
from genoarch_mechanism_ext.s06_abstain import S06_CODE_REASONS

# IFC04 AM06 and theme TH13 option a: IMP28's own picks, kept; they wait for the owner's confirmation, so a change must be deliberate
A10_REASONS = {
    "TISSUE_NOT_COVERED": "input_out_of_domain",
    "FAMILY_COVERAGE_LOW": "no_evidence_found",
    "INCONCLUSIVE": "below_threshold",
    "IMPLAUSIBLE_WITHHELD": "below_threshold",
}


def test_the_reason_table_is_the_literal_one_not_read_back_from_itself():
    assert S06_CODE_REASONS == {**A10_REASONS, "LICENCE_GATE": None}


@pytest.mark.parametrize("code, reason", sorted(A10_REASONS.items()))
def test_each_stage_code_reaches_the_envelope_with_its_literal_a10_reason(code, reason):
    env = to_envelope(AbstentionOut(code=code, message="A short message that fits.", resolves_with=()))
    assert env.abstention is not None and env.abstention.reason.value == reason


def test_fit_detail_cuts_at_a_word_and_never_inside_a_number():
    message = "a " * 140 + "12345678901234567890" + " tail"  # the cut at 297 would fall inside the number
    shown = fit_detail(message)
    assert shown.endswith("...") and len(shown) <= 300
    assert "1234" not in shown and all(word == "a" for word in shown[:-3].split())


def test_fit_detail_never_ends_a_cut_in_the_middle_of_a_word():
    words = shown = fit_detail("abcdefghij " * 40)
    assert shown.endswith("...") and all(word == "abcdefghij" for word in words[:-3].split())
