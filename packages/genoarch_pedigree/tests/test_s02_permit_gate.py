"""VER12-008: the S02 segregation permit is read strictly. A permit that is present and is not `True` (False, or the S02 word "n/a") withholds segregation,
as the Step 4 bridge and SB4 section 7 do ("blocked, never inferred"). Everything here is SYNTHETIC."""
from __future__ import annotations

import pytest
from genoarch_pedigree import run
from genoarch_pedigree.shims import S02Report

from ._helpers import syn_request


def codes(out) -> list[str]:
    return [a["code"] for a in out["abstentions"]]


@pytest.mark.parametrize("permit", [False, "n/a"])
def test_a_permit_that_is_not_true_withholds_segregation(permit) -> None:
    out = run(syn_request(), s02=S02Report({"segregation": permit}, ()))
    assert out["verdict"] == "abstained" and codes(out) == ["PEDIGREE_INCONSISTENT"] and out["segregation"] is None
    assert "Step 2 did not permit segregation" in out["abstentions"][0]["message"]


def test_a_true_permit_lets_the_run_through() -> None:
    out = run(syn_request(), s02=S02Report({"segregation": True}, ()))
    assert out["verdict"] == "complete" and out["segregation"]["status"] == "OK"


def test_no_s02_report_and_a_report_without_the_key_are_unchanged() -> None:
    """Not part of the finding: without a report, or with a permits block that does not mention segregation, there is no permit value to read."""
    assert run(syn_request())["verdict"] == "complete"
    assert run(syn_request(), s02=S02Report({}, ()))["verdict"] == "complete"
    assert run(syn_request(), s02=S02Report({"mito": "n/a"}, ()))["verdict"] == "complete"
