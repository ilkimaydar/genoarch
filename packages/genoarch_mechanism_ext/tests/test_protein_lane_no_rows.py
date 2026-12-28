"""VER21-018: a protein lane with no usable row is an abstention with a reason, not a built lane with zero rows. SYNTHETIC inputs only."""

from __future__ import annotations

import pytest
from genoarch_mechanism_ext import ProteinCall, ProteinInput, build_protein_lane, non_rna_reference
from genoarch_mechanism_ext.s07_protein import lane_summary


def protein(calls) -> ProteinInput:
    reference = non_rna_reference("byo", 60, "SYNTHETIC", "D", "synthetic_tissue")
    return ProteinInput(mode="results", pipeline={"tool": "synthetic-tool", "version": "1", "params_sha256": "SYNTHETIC"}, reference=reference, calls=calls)


def call(cid="c1", seen=10, of=10) -> ProteinCall:
    return ProteinCall(candidate_id=cid, p=0.01, log2_ratio=-1.0, n_observed=seen, n_samples=of)


@pytest.mark.parametrize(
    ("calls", "dropped_ids"),
    [([], []), ([call("c1", seen=2)], ["c1"]), ([call("c1", seen=2), call("c2", seen=1)], ["c1", "c2"])],
    ids=["empty call list", "one call, dropped", "every call dropped"],
)
def test_a_lane_with_no_usable_row_abstains_with_a_reason_and_no_lane(calls, dropped_ids):
    lane, report = build_protein_lane(protein(calls))
    assert lane is None and report.status == "abstained"
    assert report.used == () and [item[0] for item in report.dropped] == dropped_ids
    assert report.reason and report.reason.startswith("input_out_of_domain:")
    assert report.denial is None and report.labels  # the decision labels stay on the report
    summary = lane_summary(lane, report)
    assert summary["status"] == "abstained" and summary["rows"] == 0 and summary["reason"] == report.reason


def test_the_two_reasons_tell_an_empty_input_from_a_dropped_one():
    empty = build_protein_lane(protein([]))[1].reason
    dropped = build_protein_lane(protein([call("c1", seen=2)]))[1].reason
    assert empty != dropped and "no protein call" in empty and "not testable" in dropped


def test_one_usable_row_among_dropped_ones_still_builds_the_lane():
    lane, report = build_protein_lane(protein([call("c1", seen=2), call("c2")]))
    assert report.status == "built" and report.reason is None and report.used == ("c2",)
    assert [row.candidate_id for row in lane.rows] == ["c2"] and [item[0] for item in report.dropped] == ["c1"]
