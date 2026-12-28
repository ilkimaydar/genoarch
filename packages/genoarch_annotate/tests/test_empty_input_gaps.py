"""VER11-011 (documented gaps): an empty variant list gives 'complete' with no abstention, and a proband with no genotype is removed under the quality reason.

Both fixes need a spec decision, so neither is made here: S03 section 5 has no abstention code for "no variant is left" (the finding proposes
no_evidence_found, which needs a new code in the section), and a distinct exclusion reason for a missing proband genotype changes the closed reason list and the
`counts` keys of the output. The strict expected failures record the gaps and fail loudly when one is closed, so the marker is removed then.
Every input is SYNTHETIC.
"""

import pytest

from .test_pipeline import raw_input, run

PROBAND = "SYN-0001-P"


def empty_variants():
    raw = raw_input()
    raw["variants"] = []
    return raw


def proband_missing():
    raw = raw_input()
    for variant in raw["variants"]:
        variant["gt"].pop(PROBAND, None)
    return raw


def test_an_empty_variant_list_today_returns_complete_with_nothing_in_it():
    result = run(empty_variants())
    assert result["verdict"] == "complete" and result["abstentions"] == [] and result["counts"]["in"] == 0 and result["variants"] == []


@pytest.mark.xfail(strict=True, reason="IMP83-N03 (VER11-011): S03 section 5 has no abstention code for an empty variant list; needs a spec decision")
def test_an_empty_variant_list_does_not_read_as_a_complete_negative_result():
    result = run(empty_variants())
    assert result["verdict"] != "complete" or result["abstentions"]


def test_a_proband_with_no_genotype_today_is_removed_under_the_quality_reason_for_every_variant():
    result = run(proband_missing())
    reasons = {row["reason"] for row in result["excluded"]}
    assert reasons == {"proband_genotype_fails_quality_gate"} and result["counts"]["quality_removed"] == result["counts"]["in"] > 0


@pytest.mark.xfail(strict=True, reason="IMP83-N03 (VER11-011): a distinct reason changes the closed exclusion list and the counts keys; needs a spec decision")
def test_a_missing_proband_genotype_has_its_own_reason_apart_from_a_failed_quality_gate():
    result = run(proband_missing())
    assert "proband_genotype_fails_quality_gate" not in {row["reason"] for row in result["excluded"]}
